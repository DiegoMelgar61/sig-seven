"""Superficies y longitudes en metros, medidas en UTM 20S (EPSG:32720), que cubre Santa Cruz."""
from django.contrib.gis.db.models.functions import Area, Length, Transform
from django.db.models import BooleanField, Case, CharField, FloatField, Func, Q, Value, When

METRIC_SRID = 32720


def area_m2(geometry):
    return geometry.transform(METRIC_SRID, clone=True).area


def length_m(geometry):
    return geometry.transform(METRIC_SRID, clone=True).length


def with_area(queryset, field='geometry'):
    polygon = {'metric_geometry_type__in': ('POLYGON', 'MULTIPOLYGON')}
    measurable = Q(**polygon, **{f'{field}__isvalid': True, f'{field}__isempty': False})
    return queryset.alias(
        metric_geometry_type=Func(field, function='GeometryType', output_field=CharField()),
    ).annotate(
        area=Case(When(measurable, then=Area(Transform(field, METRIC_SRID))), output_field=FloatField()),
        invalid_geometry=Case(
            When(Q(**{f'{field}__isvalid': False}), then=Value(True)),
            default=Value(False), output_field=BooleanField(),
        ),
    )


def with_length(queryset):
    return queryset.annotate(length=Length(Transform('geometry', METRIC_SRID)))
