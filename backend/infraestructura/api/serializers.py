from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from ..models import Campus, Category, ElementService, OrganizationalUnit, Path, SpatialElement, Zone
from ..services.route_network import DEFAULT_MAX_SNAP_M, MAX_SNAP_LIMIT_M

PROVENANCE = ('verification_status', 'source', 'attribution')


class ProvenanceMixin(serializers.Serializer):
    source = serializers.CharField(source='source.code', read_only=True)
    # ODbL exige mostrar la atribución junto a los datos de OSM
    attribution = serializers.CharField(source='source.attribution', read_only=True)


def _round(value):
    return round(value.sq_m if hasattr(value, 'sq_m') else value.m, 1)


class CampusSerializer(serializers.ModelSerializer):
    zones = serializers.SlugRelatedField(many=True, read_only=True, slug_field='code')

    class Meta:
        model = Campus
        fields = ('id', 'code', 'name', 'zones')


class ZoneSerializer(ProvenanceMixin, GeoFeatureModelSerializer):
    campus = serializers.CharField(source='campus.code', read_only=True)
    area_m2 = serializers.SerializerMethodField()

    class Meta:
        model = Zone
        geo_field = 'geometry'
        fields = ('id', 'code', 'name', 'campus', 'coverage_status', 'area_m2') + PROVENANCE

    def get_area_m2(self, obj):
        return _round(obj.area)


class CategorySerializer(serializers.ModelSerializer):
    parent = serializers.CharField(source='parent.code', default=None, read_only=True)

    class Meta:
        model = Category
        fields = ('id', 'code', 'name', 'parent', 'geometry_kind')


class ElementSerializer(ProvenanceMixin, GeoFeatureModelSerializer):
    zone = serializers.CharField(source='zone.code', read_only=True)
    category = serializers.CharField(source='category.code', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    parent = serializers.CharField(source='parent.code', default=None, read_only=True)
    area_m2 = serializers.SerializerMethodField()

    class Meta:
        model = SpatialElement
        geo_field = 'geometry'
        fields = ('id', 'code', 'name', 'zone', 'category', 'category_name', 'parent', 'floor',
                  'area_m2', 'captured_at', 'notes') + PROVENANCE

    def get_area_m2(self, obj):
        # Solo los polígonos tienen superficie; un punto o un elemento sin ubicar da null
        if obj.geometry is None or obj.geometry.geom_type == 'Point':
            return None
        return _round(obj.area)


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
        fields = ('id', 'zone', 'path_type', 'osm_class', 'surface', 'name', 'length_m') + PROVENANCE

    def get_length_m(self, obj):
        return _round(obj.length)


class CoordinateSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class RouteRequestSerializer(serializers.Serializer):
    """Entrada de /rutas/calcular/; la salida la arma services.route_network."""
    origin = CoordinateSerializer()
    destination = CoordinateSerializer()
    include_internal_roads = serializers.BooleanField(default=False)
    avoid_steps = serializers.BooleanField(default=False)
    max_snap_m = serializers.FloatField(default=DEFAULT_MAX_SNAP_M, min_value=1, max_value=MAX_SNAP_LIMIT_M)
