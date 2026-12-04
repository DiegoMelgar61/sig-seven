from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework_gis.pagination import GeoJsonPagination

from ..models import (Campus, Category, ElementService, OrganizationalUnit, Path, PathType, SpatialElement,
                      UnitType, Zone)
from ..services.measure import with_area, with_length
from ..services.route_network import TransitOptions, plan_route
from . import serializers

PAGE_SIZE, MAX_PAGE_SIZE = 200, 1000


class GeoPagination(GeoJsonPagination):
    page_size, page_size_query_param, max_page_size = PAGE_SIZE, 'page_size', MAX_PAGE_SIZE


class ListPagination(PageNumberPagination):
    page_size, page_size_query_param, max_page_size = PAGE_SIZE, 'page_size', MAX_PAGE_SIZE


def _code_param(params, name, model):
    code = params.get(name)
    if code is None:
        return None
    if not model.objects.filter(code=code).exists():
        raise ValidationError({name: f'Código desconocido: {code}.'})
    return code


def _choice_param(params, name, choices):
    value = params.get(name)
    if value is not None and value not in choices.values:
        raise ValidationError({name: f'Valor no válido. Opciones: {", ".join(choices.values)}.'})
    return value


def _category_codes(code):
    # Una categoría incluye a sus hijas directas (por ejemplo, ALIMENTACION → CAFETERIA)
    return [code] + list(Category.objects.filter(parent__code=code).values_list('code', flat=True))


class CampusViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Campus.objects.prefetch_related('zones')
    serializer_class = serializers.CampusSerializer


class ZoneViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.ZoneSerializer

    def get_queryset(self):
        return with_area(Zone.objects.select_related('campus', 'source'))


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.select_related('parent')
    serializer_class = serializers.CategorySerializer


class ElementViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.ElementSerializer
    pagination_class = GeoPagination

    def get_queryset(self):
        qs = with_area(SpatialElement.objects.select_related('zone', 'category', 'parent', 'source'))
        params = self.request.query_params
        if zone := _code_param(params, 'zona', Zone):
            qs = qs.filter(zone__code=zone)
        if category := _code_param(params, 'categoria', Category):
            qs = qs.filter(category__code__in=_category_codes(category))
        return qs


class UnitViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.UnitSerializer
    pagination_class = ListPagination

    def get_queryset(self):
        qs = OrganizationalUnit.objects.select_related('parent', 'campus', 'source').prefetch_related(
            'placements__element__zone')
        if unit_type := _choice_param(self.request.query_params, 'tipo', UnitType):
            qs = qs.filter(unit_type=unit_type)
        return qs


class ServiceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.ServiceSerializer
    pagination_class = ListPagination

    def get_queryset(self):
        qs = ElementService.objects.select_related('element__zone', 'category')
        params = self.request.query_params
        if zone := _code_param(params, 'zona', Zone):
            qs = qs.filter(element__zone__code=zone)
        if category := _code_param(params, 'categoria', Category):
            qs = qs.filter(category__code__in=_category_codes(category))
        return qs


class PathViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.PathSerializer
    pagination_class = GeoPagination

    def get_queryset(self):
        qs = with_length(Path.objects.select_related('zone', 'source'))
        params = self.request.query_params
        if zone := _code_param(params, 'zona', Zone):
            qs = qs.filter(zone__code=zone)
        if path_type := _choice_param(params, 'tipo', PathType):
            qs = qs.filter(path_type=path_type)
        return qs


class RouteView(APIView):
    """Calcula un recorrido sobre los senderos; es una consulta: no escribe ni registra coordenadas."""

    def post(self, request):
        data = serializers.RouteRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        result = plan_route(
            (v['origin']['lat'], v['origin']['lon']),
            (v['destination']['lat'], v['destination']['lon']),
            TransitOptions(v['include_internal_roads'], v['avoid_steps']),
            v['max_snap_m'],
        )
        # Sin ruta también es una respuesta válida (200): el motivo va en 'status'
        return Response(result)
