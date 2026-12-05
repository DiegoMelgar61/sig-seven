from threading import BoundedSemaphore

from django.conf import settings
from django.core.files.uploadhandler import MemoryFileUploadHandler
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from ocr.services.images import MAX_PHOTO_BYTES

from ..models import VerificationStatus
from ..services.photo_matching import resolve_photo_text
from .serializers import PhotoUploadSerializer, serialize_candidate

MAX_REQUEST_BYTES = MAX_PHOTO_BYTES + 16384
_slots = BoundedSemaphore(2)


class PhotoTooLarge(APIException):
    status_code = 413
    default_detail = 'La fotografía debe pesar como máximo 8 MiB.'


class PhotoUnavailable(APIException):
    status_code = 503
    default_detail = 'No se pudo analizar la fotografía. Inténtalo de nuevo.'


class PhotoThrottle(SimpleRateThrottle):
    rate = '8/min'
    scope = 'photo_search'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': request.META.get('REMOTE_ADDR', 'unknown')}


class InMemoryPhotoUpload(MemoryFileUploadHandler):
    def handle_raw_input(self, input_data, META, content_length, boundary, encoding=None):
        if content_length > MAX_REQUEST_BYTES:
            raise PhotoTooLarge()
        self.activated = True


class PhotoParser(MultiPartParser):
    def parse(self, stream, media_type=None, parser_context=None):
        request = parser_context['request']
        request.upload_handlers[:] = [InMemoryPhotoUpload(request)]
        result = super().parse(stream, media_type, parser_context)
        if result.data or set(result.files) != {'photo'} or len(result.files.getlist('photo')) != 1:
            raise ValidationError({'photo': ['Envía exactamente una fotografía en el campo photo.']})
        return result


class PhotoSearchView(APIView):
    parser_classes = [PhotoParser]
    renderer_classes = [JSONRenderer]
    authentication_classes = []
    throttle_classes = [PhotoThrottle]
    extractor = None
    extractor_error = ()

    def post(self, request):
        if not settings.DEBUG and not request.is_secure():
            raise PermissionDenied('La búsqueda por fotografía requiere HTTPS.')
        try:
            length = int(request.META.get('CONTENT_LENGTH') or '')
            if length <= 0:
                raise ValueError
        except ValueError as error:
            raise ValidationError({'photo': ['La carga debe indicar el tamaño de la solicitud.']}) from error
        if length > MAX_REQUEST_BYTES:
            raise PhotoTooLarge()
        if not _slots.acquire(blocking=False):
            raise PhotoUnavailable('Hay otros análisis en curso. Inténtalo de nuevo.')
        try:
            upload = PhotoUploadSerializer(data=request.data)
            upload.is_valid(raise_exception=True)
            try:
                content = self.extractor(upload.validated_data['photo'])
            except self.extractor_error:
                raise PhotoUnavailable() from None
            status, candidates = resolve_photo_text(content)
            return Response({
                'status': status,
                'candidates': [serialize_candidate(item) for item in candidates],
                'warnings': [
                    'La coincidencia se basa en el texto del cartel; no verifica dónde se tomó la foto.',
                    *(['Hay datos importados o sin verificación de campo.']
                      if any((c.element if c.kind == 'service' else c.target).verification_status != VerificationStatus.VERIFIED
                             for c in candidates) else []),
                    *(['Las asociaciones entre unidades y edificios proceden del catálogo y pueden ser provisionales.']
                      if any(c.evidence_type == 'UNIT_LINK' for c in candidates) else []),
                ],
            }, headers={'Cache-Control': 'no-store'})
        finally:
            _slots.release()
