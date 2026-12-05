"""Contrato por predio que comparten la Web y Flutter: selección de ZONA, filtros, paginación y procedencia.

Datos sintéticos en base aislada; no dependen del inventario de DEV.
"""
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.test import TestCase
from rest_framework.test import APIClient

from ..models import Campus, Category, OrganizationalUnit, Path, PathType, SpatialElement, UnitType, Zone
from ..services.measure import area_m2
from .support import building_polygon, line, point, seed_base

BASE = '/api/infraestructura/'
# Predio de dos partes separadas, como MOD en DEV (lon, lat)
WEST = [(-63.200, -17.780), (-63.195, -17.780), (-63.195, -17.775), (-63.200, -17.775), (-63.200, -17.780)]
EAST = [(-63.190, -17.780), (-63.185, -17.780), (-63.185, -17.775), (-63.190, -17.775), (-63.190, -17.780)]
FAR = [(-63.149, -17.700), (-63.141, -17.700), (-63.141, -17.695), (-63.149, -17.695), (-63.149, -17.700)]
# Campos que Flutter ya consume: no se renombran ni se quitan
ELEMENT_PROPERTIES = {'code', 'name', 'zone', 'category', 'category_name', 'parent', 'floor', 'area_m2',
                      'area_status', 'captured_at', 'notes', 'verification_status', 'source', 'attribution'}
PATH_PROPERTIES = {'zone', 'path_type', 'osm_class', 'surface', 'name', 'length_m', 'verification_status',
                   'source', 'attribution'}
UNIT_FIELDS = {'id', 'code', 'name', 'unit_type', 'parent', 'campus', 'locations', 'verification_status', 'source',
               'attribution'}
ZONE_PROPERTIES = {'code', 'name', 'campus', 'coverage_status', 'area_m2', 'area_status', 'verification_status',
                   'source', 'attribution'}


class MulticampusContractTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        b = self.base = seed_base()
        # seed_base crea MOD de una parte; se reemplaza por dos partes para probar el multipolígono
        Zone.objects.filter(pk=b['zone'].pk).update(
            geometry=MultiPolygon(Polygon(WEST), Polygon(EAST), srid=4326), source_version='15+6',
            source_ref='way/326801503+way/411738469')
        self.mod = Zone.objects.get(pk=b['zone'].pk)
        other = Campus.objects.create(code='ZZZ', name='Sede futura')
        self.val = Zone.objects.create(campus=other, code='VAL', name='Vallecitos', source=b['osm'],
                                       geometry=MultiPolygon(Polygon(FAR), srid=4326))
        building = b['building']
        self.entrance_kind = Category.objects.create(code='ENTRADA', name='Entrada', geometry_kind='PUNTO')
        self.mod_building = SpatialElement.objects.create(
            zone=self.mod, category=building, code='ED-MOD', name='Módulo 1', source=b['osm'],
            source_ref='way/250729567', source_version='4', geometry=building_polygon())
        self.unlocated = SpatialElement.objects.create(
            zone=self.mod, category=b['office'], code='OF-MOD', name='Oficina sin ubicar', source=b['osm'])
        self.door = SpatialElement.objects.create(
            zone=self.mod, category=self.entrance_kind, code='EN-MOD', name='Entrada', source=b['osm'],
            geometry=point())
        self.split = SpatialElement.objects.create(
            zone=self.mod, category=building, code='ED-DOBLE', name='Edificio de dos cuerpos', source=b['osm'],
            geometry=MultiPolygon(building_polygon(), building_polygon(0.002), srid=4326))
        SpatialElement.objects.create(zone=self.val, category=building, code='ED-VAL', name='Aula VAL',
                                      source=b['osm'], geometry=Polygon(
                                          ((-63.148, -17.699), (-63.147, -17.699), (-63.147, -17.698),
                                           (-63.148, -17.698), (-63.148, -17.699)), srid=4326))
        for i, kind in enumerate((PathType.PEDESTRIAN, PathType.INTERNAL_ROAD)):
            Path.objects.create(zone=self.mod, path_type=kind, geometry=line(), source=b['osm'],
                                source_ref=f'way/{i}/1', source_version='3')

    def get(self, path, status=200, **params):
        response = self.client.get(BASE + path, params)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def features(self, path, **params):
        return {f['properties']['code']: f for f in self.get(path, **params)['features']}

    def test_zones_listed_dynamically_with_stable_code_and_multipolygon(self):
        zones = self.features('zonas/')
        self.assertEqual(set(zones), {'MOD', 'VAL'})
        mod = zones['MOD']
        self.assertEqual(mod['id'], self.mod.pk)
        self.assertEqual(mod['geometry']['type'], 'MultiPolygon')
        self.assertEqual(len(mod['geometry']['coordinates']), 2)
        self.assertEqual(mod['geometry']['coordinates'][0][0][0], [-63.2, -17.78])  # [lon, lat]
        self.assertEqual(zones['VAL']['properties']['name'], 'Vallecitos')
        self.assertEqual(zones['VAL']['properties']['campus'], 'ZZZ')
        # La sede agrupa predios: el cliente arma el selector sin códigos fijos
        self.assertEqual({s['code']: s['zones'] for s in self.get('sedes/')}, {'SCZ': ['MOD'], 'ZZZ': ['VAL']})

    def test_multipolygon_zone_area_counts_both_parts(self):
        props = self.features('zonas/')['MOD']['properties']
        one_part = area_m2(MultiPolygon(Polygon(WEST), srid=4326))
        self.assertEqual(props['area_status'], 'AVAILABLE')
        self.assertAlmostEqual(props['area_m2'], 2 * one_part, delta=one_part * 0.01)

    def test_provenance_exposed_on_zones_elements_and_paths(self):
        zone = self.features('zonas/')['MOD']['properties']
        self.assertEqual((zone['source_ref'], zone['source_version']), ('way/326801503+way/411738469', '15+6'))
        element = self.features('elementos/', zona='MOD')['ED-MOD']['properties']
        self.assertEqual((element['source'], element['source_ref'], element['source_version']),
                         ('OSM', 'way/250729567', '4'))
        self.assertEqual(element['attribution'], '© OSM')
        # Sin valor en origen se informa vacío, no se inventa
        empty = self.features('elementos/', zona='MOD')['OF-MOD']['properties']
        self.assertEqual((empty['source_ref'], empty['source_version']), ('', ''))
        path = self.get('senderos/', zona='MOD', tipo='PEATONAL')['features'][0]['properties']
        self.assertEqual((path['source_ref'], path['source_version']), ('way/0/1', '3'))

    def test_previous_properties_are_preserved(self):
        element = self.features('elementos/')['ED-MOD']
        self.assertEqual(set(element), {'id', 'type', 'geometry', 'properties'})
        self.assertLessEqual(ELEMENT_PROPERTIES, set(element['properties']))
        self.assertLessEqual(PATH_PROPERTIES, set(self.get('senderos/')['features'][0]['properties']))
        self.assertLessEqual(ZONE_PROPERTIES, set(self.features('zonas/')['MOD']['properties']))
        # Las unidades no cambian su contrato
        OrganizationalUnit.objects.create(code='FAC', name='Facultad', unit_type=UnitType.FACULTY,
                                          source=self.base['osm'])
        self.assertEqual(set(self.get('unidades/')['results'][0]), UNIT_FIELDS)

    def test_elements_are_scoped_to_the_selected_zone(self):
        self.assertEqual(set(self.features('elementos/', zona='MOD')), {'ED-MOD', 'OF-MOD', 'EN-MOD', 'ED-DOBLE'})
        self.assertEqual(set(self.features('elementos/', zona='VAL')), {'ED-VAL'})
        self.assertTrue(all(f['properties']['zone'] == 'VAL'
                            for f in self.get('elementos/', zona='VAL')['features']))

    def test_hierarchical_category_and_combined_filters(self):
        self.assertEqual(set(self.features('elementos/', zona='MOD', categoria='EDIFICACION')),
                         {'ED-MOD', 'OF-MOD', 'ED-DOBLE'})
        self.assertEqual(set(self.features('elementos/', zona='MOD', categoria='EDIFICIO')), {'ED-MOD', 'ED-DOBLE'})
        self.assertEqual(set(self.features('elementos/', zona='VAL', categoria='ENTRADA')), set())

    def test_page_size_1000_returns_the_whole_zone_and_smaller_pages_chain(self):
        full = self.get('elementos/', zona='MOD', page_size=1000)
        self.assertEqual((full['count'], len(full['features']), full['next']), (4, 4, None))
        first = self.get('elementos/', zona='MOD', page_size=3)
        self.assertEqual(len(first['features']), 3)
        self.assertIn('zona=MOD', first['next'])
        rest = self.client.get(first['next']).json()
        self.assertIsNone(rest['next'])
        codes = [f['properties']['code'] for f in first['features'] + rest['features']]
        self.assertEqual(sorted(codes), sorted(set(codes)))  # sin repetidos ni perdidos
        self.assertEqual(len(codes), 4)
        # El máximo se respeta aunque se pida más
        self.assertEqual(len(self.get('elementos/', page_size=5000)['features']), 5)

    def test_null_geometry_and_area_status(self):
        elements = self.features('elementos/', zona='MOD')
        self.assertIsNone(elements['OF-MOD']['geometry'])
        self.assertEqual(elements['OF-MOD']['properties']['area_status'], 'UNAVAILABLE')
        self.assertEqual(elements['EN-MOD']['properties']['area_status'], 'UNAVAILABLE')  # punto
        self.assertIsNone(elements['EN-MOD']['properties']['area_m2'])
        double = elements['ED-DOBLE']['properties']['area_m2']
        single = elements['ED-MOD']['properties']['area_m2']
        self.assertAlmostEqual(double, 2 * single, delta=single * 0.01)

    def test_paths_filtered_by_zone_and_type(self):
        self.assertEqual(self.get('senderos/', zona='MOD')['count'], 2)
        self.assertEqual(self.get('senderos/', zona='MOD', tipo='VEHICULAR_INTERNO')['count'], 1)
        self.assertEqual(self.get('senderos/', zona='VAL')['count'], 0)

    def test_unknown_zone_is_400_everywhere(self):
        for path in ('elementos/', 'senderos/', 'servicios/'):
            self.assertEqual(self.get(path, status=400, zona='XYZ'), {'zona': 'Código desconocido: XYZ.'})

    def test_writes_are_not_allowed(self):
        detail = f'elementos/{self.mod_building.pk}/'
        for method, path in (('post', 'zonas/'), ('post', 'elementos/'), ('post', 'senderos/'),
                             ('put', detail), ('patch', detail), ('delete', detail)):
            self.assertEqual(getattr(self.client, method)(BASE + path, {}).status_code, 405, (method, path))
        self.assertTrue(SpatialElement.objects.filter(pk=self.mod_building.pk).exists())
