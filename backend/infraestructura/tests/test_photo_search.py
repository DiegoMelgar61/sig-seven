from io import BytesIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import resolve
from PIL import Image, ImageDraw, ImageFont

from infraestructura.models import Category, OrganizationalUnit, SpatialElement, UnitLocation
from ocr.integrations.tesseract import OcrUnavailable

from .support import building_polygon, seed_base

URL = '/api/infraestructura/buscar-por-foto/'


def photo(label=None, size=(1100, 300), format='PNG', exif=None):
    image = Image.new('RGB', size, 'white')
    if label:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 72)
        ImageDraw.Draw(image).text((35, 95), label, fill='black', font=font)
    stream = BytesIO()
    image.save(stream, format=format, **({'exif': exif} if exif else {}))
    return SimpleUploadedFile('photo', stream.getvalue())


class PhotoSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        base = seed_base()
        cls.source = base['osm']
        location = dict(zone=base['zone'], category=base['building'], source=cls.source)
        cls.module = SpatialElement.objects.create(
            code='MOD-243', name='Módulo 243', geometry=building_polygon(), **location)
        SpatialElement.objects.create(code='MOD-241', name='Módulo 241', geometry=building_polygon(), **location)
        library = Category.objects.create(code='BIBLIOTECA', name='Biblioteca')
        SpatialElement.objects.create(code='BIB', name='Biblioteca Central', **{**location, 'category': library})
        cls.unit = OrganizationalUnit.objects.create(
            code='FAC-TEST', name='Facultad de Ingeniería', source=cls.source, unit_type='FACULTAD')

    def setUp(self):
        cache.clear()

    def upload(self, file, **kwargs):
        return self.client.post(URL, {'photo': file}, secure=True, **kwargs)

    def recognized(self, text, image=None):
        with patch.dict(resolve(URL).func.view_initkwargs, extractor=lambda _: text):
            return self.upload(image if image is not None else photo())

    def test_real_engine_and_read_only(self):
        counts = (SpatialElement.objects.count(), OrganizationalUnit.objects.count(),
                  UnitLocation.objects.count())
        with CaptureQueriesContext(connection) as queries:
            response = self.upload(photo('UAGRM  MODULO 243'))
        self.assertTrue(queries.captured_queries)
        self.assertTrue(all(q['sql'].lstrip().upper().startswith('SELECT') for q in queries.captured_queries))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        body = response.json()
        self.assertEqual(body['status'], 'MATCH', body)
        candidate, = body['candidates']
        self.assertEqual(candidate['element_id'], self.module.pk)
        self.assertEqual(candidate['geometry']['type'], 'Polygon')
        self.assertEqual(candidate['source'], 'OSM')
        self.assertEqual(candidate['verification_status'], 'IMPORTADO')
        self.assertNotIn('UAGRM', str(candidate['evidence']))
        self.assertEqual(counts, (SpatialElement.objects.count(), OrganizationalUnit.objects.count(),
                                  UnitLocation.objects.count()))

    def test_real_blank(self):
        self.assertEqual(self.upload(photo()).json()['status'], 'INSUFFICIENT')

    def test_specific_tokens_and_ambiguity(self):
        self.assertEqual(self.recognized('MÓD.-243').json()['status'], 'MATCH')
        self.assertEqual(self.recognized('Módulo N° 243').json()['status'], 'MATCH')
        self.assertEqual(self.recognized('Módulo 24').json()['status'], 'INSUFFICIENT')
        self.assertEqual(self.recognized('Módulo 241 / Módulo 243').json()['status'], 'AMBIGUOUS')
        self.assertEqual(self.recognized('Biblioteca').json()['status'], 'AMBIGUOUS')
        self.assertEqual(self.recognized('Estación ferroviaria extranjera').json()['status'], 'INSUFFICIENT')

    def test_unlocated_and_explicit_unit_link(self):
        result = self.recognized('BIBLIOTECA CENTRAL').json()
        self.assertEqual(result['status'], 'UNLOCATED')
        self.assertIsNone(result['candidates'][0]['geometry'])
        result = self.recognized('FAC. DE INGENIERIA').json()
        self.assertEqual(result['status'], 'UNLOCATED')
        self.assertEqual(result['candidates'][0]['kind'], 'unit')
        UnitLocation.objects.create(unit=self.unit, element=self.module, role='OTRO')
        result = self.recognized('Facultad de Ingeniería').json()
        self.assertEqual(result['status'], 'MATCH')
        self.assertEqual(result['candidates'][0]['evidence']['type'], 'UNIT_LINK')
        self.assertEqual(result['candidates'][0]['element_id'], self.module.pk)

    def test_invalid_uploads(self):
        for example in [SimpleUploadedFile('corrupt.png', b'broken'), photo(format='GIF'),
                        photo(size=(6100, 40)), photo(size=(4500, 4500))]:
            with self.subTest(size=example.size):
                response = self.upload(example)
                self.assertEqual(response.status_code, 400)
                self.assertIn('photo', response.json())
        huge = SimpleUploadedFile('oversize.png', b'x' * (8 * 1024 * 1024 + 20000))
        self.assertEqual(self.upload(huge).status_code, 413)

    def test_exif_is_not_used_or_returned(self):
        exif = Image.Exif()
        exif[270] = 'Módulo 243'
        result = self.upload(photo(format='JPEG', exif=exif)).json()
        self.assertEqual(result['status'], 'INSUFFICIENT')
        self.assertNotIn('243', str(result))

    def test_local_failure_is_sanitized(self):
        def fail(_):
            raise OcrUnavailable('private input')

        with patch.dict(resolve(URL).func.view_initkwargs, extractor=fail):
            response = self.upload(photo())
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b'private input', response.content)

    @override_settings(DEBUG=False)
    def test_https_required_outside_debug(self):
        self.assertEqual(self.client.post(URL, {'photo': photo()}).status_code, 403)

    def test_rate_limit_and_concurrency(self):
        from infraestructura.api.photo_search import _slots

        self.assertTrue(_slots.acquire(blocking=False))
        self.assertTrue(_slots.acquire(blocking=False))
        try:
            self.assertEqual(self.upload(photo()).status_code, 503)
        finally:
            _slots.release()
            _slots.release()
        for _ in range(7):
            self.assertEqual(self.recognized('').status_code, 200)
        self.assertEqual(self.upload(photo()).status_code, 429)
