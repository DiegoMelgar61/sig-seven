"""Superficies y longitudes en metros, medidas en UTM 20S (EPSG:32720), que cubre Santa Cruz."""
from django.contrib.gis.db.models.functions import Area, Length, Transform

METRIC_SRID = 32720


def area_m2(geometry):
    return round(geometry.transform(METRIC_SRID, clone=True).area, 1)


def length_m(geometry):
    return round(geometry.transform(METRIC_SRID, clone=True).length, 1)


def with_area(queryset):
    return queryset.annotate(area=Area(Transform('geometry', METRIC_SRID)))


def with_length(queryset):
    return queryset.annotate(length=Length(Transform('geometry', METRIC_SRID)))
