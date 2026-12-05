"""Datos SIG sintéticos y utilidades compartidas; nunca se leen los archivos reales."""
import json
import tempfile
from pathlib import Path

from django.contrib.gis.geos import LineString, MultiPolygon, Point, Polygon

from ..importers import catalog
from ..models import Campus, Category, DataSource, ReuseStatus, Zone

# Cuadrado de ~1 km alrededor de la Ciudadela (lon, lat)
SQUARE = [[-63.200, -17.780], [-63.190, -17.780], [-63.190, -17.770], [-63.200, -17.770], [-63.200, -17.780]]


def zone_feature(code='MOD', ring=SQUARE, osm_id=326801503, version=7):
    return {'type': 'Feature', 'geometry': {'type': 'MultiPolygon', 'coordinates': [[ring]]},
            'properties': {'zona': code, 'nombre_zona': f'Zona {code}', 'partes': 1, 'estado': 'preliminar',
                           'fecha_descarga': '2026-12-02T05:35:33Z', 'licencia': 'ODbL 1.0',
                           'fuentes_osm': [{'nombre_osm': 'x', 'osm_tipo': 'way', 'osm_id': osm_id,
                                            'osm_version': version, 'osm_fecha_edicion': '2023-09-25T22:37:36Z'}]}}


def path_feature(osm_id, coords, zone='MOD', tipo='peatonal', part=1, version=1):
    return {'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': coords},
            'properties': {'zona': zone, 'tipo': tipo, 'highway': 'footway', 'superficie': None, 'nombre': None,
                           'osm_id': osm_id, 'osm_parte': part, 'osm_version': version,
                           'osm_fecha_edicion': '2020-01-01T00:00:00Z', 'fecha_descarga': '2026-12-03T03:26:34Z'}}


def food_feature(code):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [-63.195, -17.775]},
            'properties': {'codigo': code, 'categoria': 'cafeteria', 'app_gps': 'Google Maps'}}


def collection(features):
    return {'type': 'FeatureCollection', 'features': features}


DEFAULT_PATHS = [
    path_feature(1, [[-63.199, -17.779], [-63.198, -17.778]]),
    path_feature(2, [[-63.198, -17.778], [-63.197, -17.777]]),
    path_feature(3, [[-63.193, -17.773], [-63.192, -17.772]]),  # tramo aislado
]


class GisDir:
    """Carpeta temporal con los seis archivos de la consigna, editables por test."""

    def __init__(self, zones=None, paths=None, food=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        self.write('predios_osm.geojson', collection(zones if zones is not None else [zone_feature()]))
        self.write('senderos_osm.geojson', collection(paths if paths is not None else DEFAULT_PATHS))
        foods = food if food is not None else [food_feature('MOD-001'), food_feature('MOD-002')]
        self.write('establecimientos.geojson', collection(foods))
        self.write('superficies_establecimientos.geojson', collection(foods))
        (self.path / 'superficies_zonas.csv').write_text(
            'zona,parte,nombre_parte,area_m2,area_ha,perimetro_m\nMOD,1,x,1176500.0,117.65,4300\nMOD,total,s/d,1176500.0,117.65,4300\n', encoding='utf-8')
        (self.path / 'superficies_establecimientos.csv').write_text('codigo,area_m2\nMOD-001,21.3\n', encoding='utf-8')

    def write(self, name, data):
        (self.path / name).write_text(json.dumps(data), encoding='utf-8')

    def cleanup(self):
        self.tmp.cleanup()


def seed_base():
    """Fuentes, sede y categorías mínimas para pruebas de modelo y API."""
    osm = DataSource.objects.create(code='OSM', name='OSM', license='ODbL 1.0', attribution='© OSM',
                                    reuse_status=ReuseStatus.AUTHORIZED)
    blocked = DataSource.objects.create(code='BLOQ', name='Bloqueada', license='?', reuse_status=ReuseStatus.BLOCKED)
    campus = Campus.objects.create(code='SCZ', name='Santa Cruz')
    zone = Zone.objects.create(campus=campus, code='MOD', name='Módulos', source=osm, source_ref='way/1',
                               geometry=MultiPolygon(Polygon(SQUARE), srid=4326))
    group = Category.objects.create(code='EDIFICACION', name='Edificaciones')
    building = Category.objects.create(code='EDIFICIO', name='Edificio', parent=group, geometry_kind='POLIGONO')
    office = Category.objects.create(code='OFICINA', name='Oficina', parent=group)
    return {'osm': osm, 'blocked': blocked, 'campus': campus, 'zone': zone, 'building': building, 'office': office}


def building_polygon(dx=0.0):
    return Polygon(((-63.199 + dx, -17.779), (-63.198 + dx, -17.779), (-63.198 + dx, -17.778),
                    (-63.199 + dx, -17.778), (-63.199 + dx, -17.779)), srid=4326)


def point():
    return Point(-63.195, -17.775, srid=4326)


def line():
    return LineString((-63.199, -17.779), (-63.198, -17.778), srid=4326)


def real_catalog():
    return catalog.load()
