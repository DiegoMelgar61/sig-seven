from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from ..services.geo import bearing
from ..models import Poi

FIELDS = (
    'id', 'name', 'category', 'year', 'description',
    'image', 'ai_story', 'verified',
    'category_code', 'location_status', 'heritage_status',
)


class PoiSerializer(GeoFeatureModelSerializer):
    # Contrato previo: 'category' es texto legible y 'verified' un booleano
    category = serializers.CharField(source='get_category_display', read_only=True)
    category_code = serializers.CharField(source='category', read_only=True)
    verified = serializers.BooleanField(source='is_verified', read_only=True)

    class Meta:
        model = Poi
        geo_field = 'location'
        fields = FIELDS


class PoiNearbySerializer(PoiSerializer):
    """Agrega distancia (m) y bearing (°) respecto al usuario.

    Espera en el contexto 'lat' y 'lon' del usuario, y que el queryset
    venga anotado con 'distance'.
    """
    distance_m = serializers.SerializerMethodField()
    bearing = serializers.SerializerMethodField()

    class Meta(PoiSerializer.Meta):
        fields = FIELDS + ('distance_m', 'bearing')

    def get_distance_m(self, obj):
        return round(obj.distance.m, 1)

    def get_bearing(self, obj):
        # location.x = longitud, location.y = latitud
        return round(bearing(
            self.context['lat'], self.context['lon'],
            obj.location.y, obj.location.x,
        ), 1)
