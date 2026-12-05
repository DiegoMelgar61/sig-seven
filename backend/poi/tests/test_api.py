"""Contrato de la API de lugares."""
import io

from django.contrib.gis.geos import Point
from django.core.management import call_command
from django.test import TestCase

from ..models import Category, LocationStatus, Poi
from .support import LAT, LON, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class NearbyApiTests(TestCase):
    def setUp(self):
        # ~55 m al norte del usuario, y otro a ~2 km
        Poi.objects.create(name='Cerca', category='x',
                           location=Point(-63.182, -17.7835, srid=4326))
        Poi.objects.create(name='Lejos', category='x',
                           location=Point(-63.182, -17.7655, srid=4326))

    def test_nearby_returns_only_points_in_radius_with_distance_and_bearing(self):
        r = self.client.get('/api/poi/nearby/',
                            {'lat': -17.784, 'lon': -63.182, 'radius': 150})
        self.assertEqual(r.status_code, 200)
        features = r.json()['features']
        self.assertEqual([f['properties']['name'] for f in features], ['Cerca'])
        props = features[0]['properties']
        self.assertAlmostEqual(props['distance_m'], 55, delta=3)
        self.assertAlmostEqual(props['bearing'], 0, delta=1)

    def test_missing_params_returns_400(self):
        r = self.client.get('/api/poi/nearby/', {'lon': -63.182})
        self.assertEqual(r.status_code, 400)
        self.assertIn('lat', r.json())

    def test_list_and_detail_are_geojson(self):
        r = self.client.get('/api/poi/')
        self.assertEqual(r.json()['type'], 'FeatureCollection')
        pk = Poi.objects.get(name='Cerca').pk
        d = self.client.get(f'/api/poi/{pk}/').json()
        self.assertEqual(d['geometry']['type'], 'Point')


class ApiCompatibilityTests(TestCase):
    def test_contract_keeps_verified_and_readable_category(self):
        poi = Poi.objects.create(name='Plaza', category=Category.SQUARE, location=Point(LON, LAT, srid=4326),
                                 location_evidence='privado')
        props = self.client.get(f'/api/poi/{poi.pk}/').json()['properties']
        self.assertEqual((props['category'], props['category_code'], props['verified']), ('Plaza', 'PLAZA', False))
        self.assertEqual(props['location_status'], LocationStatus.PROVISIONAL)
        for hidden in ('location_evidence', 'sources', 'images', 'location_accuracy_m'):
            self.assertNotIn(hidden, props)
        nearby = self.client.get('/api/poi/nearby/', {'lat': LAT, 'lon': LON}).json()['features'][0]
        self.assertEqual(nearby['geometry']['coordinates'], [LON, LAT])

    def test_check_catalog_command_passes_on_clean_data(self):
        out = io.StringIO()
        call_command('check_catalog', stdout=out)
        self.assertIn('Sin errores graves', out.getvalue())
