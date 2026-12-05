"""Contrato GeoJSON de solo lectura bajo /api/infraestructura/."""
from django.contrib.gis.geos import Point
from django.test import TestCase
from rest_framework.test import APIClient

from poi.models import Category as PoiCategory, Poi

from ..models import ElementService, OrganizationalUnit, Path, PathType, SpatialElement, UnitLocation, UnitType
from .support import building_polygon, line, point, seed_base

BASE = '/api/infraestructura/'


class ApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.base = seed_base()
        b = self.base
        self.building = SpatialElement.objects.create(zone=b['zone'], category=b['building'], code='ED-1',
                                                      name='Edificio 1', source=b['osm'], geometry=building_polygon())
        self.office = SpatialElement.objects.create(zone=b['zone'], category=b['office'], code='OF-1',
                                                    name='Oficina sin ubicar', source=b['osm'], parent=self.building)
        self.faculty = OrganizationalUnit.objects.create(code='FAC', name='Facultad', unit_type=UnitType.FACULTY,
                                                         source=b['osm'])
        OrganizationalUnit.objects.create(code='FAC2', name='Facultad regional', unit_type=UnitType.FACULTY,
                                          source=b['osm'])
        UnitLocation.objects.create(unit=self.faculty, element=self.building, role='DECANATURA')
        ElementService.objects.create(element=self.building, category=b['office'], schedule='8–12')
        for i, tipo in enumerate((PathType.PEDESTRIAN, PathType.PEDESTRIAN, PathType.INTERNAL_ROAD)):
            Path.objects.create(zone=b['zone'], path_type=tipo, geometry=line(), source=b['osm'],
                                source_ref=f'way/{i}/1')

    def get(self, path, status=200, **params):
        response = self.client.get(BASE + path, params)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_zones_are_geojson_with_area_and_attribution(self):
        data = self.get('zonas/')
        self.assertEqual(data['type'], 'FeatureCollection')
        feature = data['features'][0]
        self.assertEqual(feature['geometry']['type'], 'MultiPolygon')
        lon, lat = feature['geometry']['coordinates'][0][0][0]
        self.assertTrue(-64 < lon < -63 and -18 < lat < -17)   # orden (lon, lat)
        props = feature['properties']
        self.assertEqual(props['code'], 'MOD')
        self.assertGreater(props['area_m2'], 1_000_000)
        self.assertEqual(props['attribution'], '© OSM')
        self.assertEqual(props['verification_status'], 'IMPORTADO')
        self.assertNotIn('notes', props)

    def test_campuses_and_categories(self):
        self.assertEqual(self.get('sedes/')[0]['zones'], ['MOD'])
        categories = {c['code']: c for c in self.get('categorias/')}
        self.assertEqual(categories['EDIFICIO']['parent'], 'EDIFICACION')
        self.assertIsNone(categories['EDIFICACION']['parent'])

    def test_elements_paginated_and_unlocated_have_null_geometry(self):
        data = self.get('elementos/')
        self.assertEqual(data['count'], 2)
        features = {f['properties']['code']: f for f in data['features']}
        self.assertIsNone(features['OF-1']['geometry'])
        self.assertIsNone(features['OF-1']['properties']['area_m2'])
        self.assertEqual(features['OF-1']['properties']['parent'], 'ED-1')
        self.assertGreater(features['ED-1']['properties']['area_m2'], 0)

    def test_element_filters(self):
        self.assertEqual(self.get('elementos/', categoria='EDIFICIO')['count'], 1)
        self.assertEqual(self.get('elementos/', categoria='EDIFICACION')['count'], 2)  # incluye hijas
        self.assertEqual(self.get('elementos/', zona='MOD')['count'], 2)
        self.assertEqual(self.get('elementos/', status=400, zona='NOPE'), {'zona': 'Código desconocido: NOPE.'})

    def test_element_detail(self):
        data = self.get(f'elementos/{self.building.pk}/')
        self.assertEqual(data['type'], 'Feature')
        self.assertEqual(data['properties']['category_name'], 'Edificio')
        self.get('elementos/999999/', status=404)

    def test_units_without_location_have_no_geometry(self):
        data = self.get('unidades/', tipo='FACULTAD')
        self.assertEqual(data['count'], 2)
        units = {u['code']: u for u in data['results']}
        self.assertEqual(units['FAC2']['locations'], [])
        self.assertEqual(units['FAC']['locations'][0]['element'], 'ED-1')
        self.assertNotIn('geometry', units['FAC2'])
        self.get('unidades/', status=400, tipo='PLANETA')

    def test_services(self):
        data = self.get('servicios/', zona='MOD')
        self.assertEqual(data['results'][0]['element'], 'ED-1')
        self.assertEqual(self.get('servicios/', categoria='EDIFICIO')['count'], 0)

    def test_paths_filter_length_and_page_size(self):
        data = self.get('senderos/', tipo='PEATONAL')
        self.assertEqual(data['count'], 2)
        self.assertEqual(data['features'][0]['geometry']['type'], 'LineString')
        self.assertGreater(data['features'][0]['properties']['length_m'], 100)
        page = self.get('senderos/', page_size=1)
        self.assertEqual(len(page['features']), 1)
        self.assertIsNotNone(page['next'])
        self.get('senderos/', status=400, tipo='AEREO')

    def test_read_only(self):
        response = self.client.post(BASE + 'zonas/', {})
        self.assertEqual(response.status_code, 405)

    def test_historical_poi_api_unchanged(self):
        Poi.objects.create(name='Catedral', category=PoiCategory.RELIGIOUS, location=Point(-63.182, -17.784))
        response = self.client.get('/api/poi/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['type'], 'FeatureCollection')
        nearby = self.client.get('/api/poi/nearby/', {'lat': -17.784, 'lon': -63.182})
        self.assertEqual(nearby.status_code, 200)
        self.assertEqual(self.client.get('/api/').status_code, 200)
