import json
from math import isfinite

from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from ocr.services.images import InvalidPhoto, prepare_photo

from ..models import Campus, Category, ElementService, OrganizationalUnit, Path, SpatialElement, Zone
from ..services.route_network import DEFAULT_MAX_SNAP_M, MAX_SNAP_LIMIT_M

PROVENANCE = ('verification_status', 'source', 'attribution')
# Identificador y versión en la fuente (p. ej. way/123 de OSM); vacíos si la fuente no los informa
ORIGIN = ('source_ref', 'source_version')


class ProvenanceMixin(serializers.Serializer):
    source = serializers.CharField(source='source.code', read_only=True)
    # ODbL exige mostrar la atribución junto a los datos de OSM
    attribution = serializers.CharField(source='source.attribution', read_only=True)


class AreaMixin(serializers.Serializer):
    area_m2 = serializers.FloatField(source='area', read_only=True, allow_null=True)
    area_status = serializers.SerializerMethodField()

    def get_area_status(self, obj):
        if obj.invalid_geometry:
            return 'INVALID_GEOMETRY'
        return 'AVAILABLE' if obj.area is not None else 'UNAVAILABLE'


class CampusSerializer(serializers.ModelSerializer):
    zones = serializers.SlugRelatedField(many=True, read_only=True, slug_field='code')

    class Meta:
        model = Campus
        fields = ('id', 'code', 'name', 'zones')


class ZoneSerializer(AreaMixin, ProvenanceMixin, GeoFeatureModelSerializer):
    campus = serializers.CharField(source='campus.code', read_only=True)

    class Meta:
        model = Zone
        geo_field = 'geometry'
        fields = ('id', 'code', 'name', 'campus', 'coverage_status', 'area_m2', 'area_status') + PROVENANCE + ORIGIN
        read_only_fields = ORIGIN


class CategorySerializer(serializers.ModelSerializer):
    parent = serializers.CharField(source='parent.code', default=None, read_only=True)

    class Meta:
        model = Category
        fields = ('id', 'code', 'name', 'parent', 'geometry_kind')


class ElementSerializer(AreaMixin, ProvenanceMixin, GeoFeatureModelSerializer):
    zone = serializers.CharField(source='zone.code', read_only=True)
    category = serializers.CharField(source='category.code', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    parent = serializers.CharField(source='parent.code', default=None, read_only=True)

    class Meta:
        model = SpatialElement
        geo_field = 'geometry'
        fields = ('id', 'code', 'name', 'zone', 'category', 'category_name', 'parent', 'floor',
                  'area_m2', 'area_status', 'captured_at', 'notes') + PROVENANCE + ORIGIN
        read_only_fields = ORIGIN


class UnitLocationSerializer(serializers.Serializer):
    element_id = serializers.IntegerField(source='element.id')
    element = serializers.CharField(source='element.code')
    zone = serializers.CharField(source='element.zone.code')
    role = serializers.CharField()
    reference = serializers.CharField()


class UnitSerializer(ProvenanceMixin, serializers.ModelSerializer):
    parent = serializers.CharField(source='parent.code', default=None, read_only=True)
    campus = serializers.CharField(source='campus.code', default=None, read_only=True)
    # Sin geometría propia: la ubicación se obtiene de sus elementos; lista vacía = sin ubicar
    locations = UnitLocationSerializer(source='placements', many=True, read_only=True)

    class Meta:
        model = OrganizationalUnit
        fields = ('id', 'code', 'name', 'unit_type', 'parent', 'campus', 'locations') + PROVENANCE


class ServiceSerializer(serializers.ModelSerializer):
    element_id = serializers.IntegerField(source='element.id', read_only=True)
    element = serializers.CharField(source='element.code', read_only=True)
    zone = serializers.CharField(source='element.zone.code', read_only=True)
    category = serializers.CharField(source='category.code', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = ElementService
        fields = ('id', 'element_id', 'element', 'zone', 'category', 'category_name', 'schedule')


class PathSerializer(ProvenanceMixin, GeoFeatureModelSerializer):
    zone = serializers.CharField(source='zone.code', read_only=True)
    length_m = serializers.SerializerMethodField()

    class Meta:
        model = Path
        geo_field = 'geometry'
        fields = ('id', 'zone', 'path_type', 'osm_class', 'surface', 'name', 'length_m') + PROVENANCE + ORIGIN
        read_only_fields = ORIGIN

    def get_length_m(self, obj):
        return obj.length.m


def require_finite(value):
    if not isfinite(value):
        raise serializers.ValidationError('Debe ser un número finito.')


class CoordinateSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90, validators=[require_finite])
    lon = serializers.FloatField(min_value=-180, max_value=180, validators=[require_finite])


class RouteRequestSerializer(serializers.Serializer):
    """Entrada de /rutas/calcular/; la salida la arma services.route_network."""
    origin = CoordinateSerializer()
    destination = CoordinateSerializer()
    include_internal_roads = serializers.BooleanField(default=False)
    avoid_steps = serializers.BooleanField(default=False)
    max_snap_m = serializers.FloatField(default=DEFAULT_MAX_SNAP_M, min_value=1, max_value=MAX_SNAP_LIMIT_M,
                                        validators=[require_finite])


class PhotoUploadSerializer(serializers.Serializer):
    photo = serializers.FileField()

    def validate_photo(self, photo):
        try:
            return prepare_photo(photo)
        except InvalidPhoto as error:
            raise serializers.ValidationError(str(error)) from error


def serialize_candidate(candidate):
    element = candidate.element
    entity = candidate.target if candidate.kind != 'service' else element
    geometry = element.geometry if element is not None else None
    return {
        'kind': candidate.kind,
        'id': candidate.target.pk,
        'code': entity.code if candidate.kind != 'service' else None,
        'name': candidate.target.category.name if candidate.kind == 'service' else entity.name,
        'category': element.category.name if candidate.kind == 'element' else (
            candidate.target.category.name if candidate.kind == 'service' else entity.get_unit_type_display()),
        'element_id': element.pk if element is not None else None,
        'element_code': element.code if element is not None else None,
        'zone': element.zone.code if element is not None else None,
        'geometry': json.loads(geometry.geojson) if geometry is not None else None,
        'source': entity.source.code,
        'attribution': entity.source.attribution,
        'verification_status': entity.verification_status,
        'evidence': {'type': candidate.evidence_type, 'label': candidate.evidence},
    }
