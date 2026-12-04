"""Django Admin: páginas en español y validaciones del modelo en los formularios."""
from django.contrib.auth.models import User
from django.test import TestCase

from ..models import DataSource, SpatialElement
from .support import seed_base

MODELS = ('datasource', 'campus', 'zone', 'category', 'spatialelement', 'organizationalunit',
          'elementservice')


class AdminTests(TestCase):
    def setUp(self):
        self.base = seed_base()
        user = User.objects.create_superuser('admin', 'admin@example.com', 'x')
        self.client.force_login(user)

    def test_changelists_and_add_forms_load(self):
        for model in MODELS:
            for page in ('', 'add/'):
                response = self.client.get(f'/admin/infraestructura/{model}/{page}')
                self.assertEqual(response.status_code, 200, f'{model} {page}')
        self.assertEqual(self.client.get('/admin/infraestructura/path/').status_code, 200)
        self.assertEqual(self.client.get('/admin/infraestructura/path/add/').status_code, 403)

    def test_labels_are_spanish(self):
        response = self.client.get('/admin/infraestructura/')
        self.assertContains(response, 'Infraestructura universitaria')
        self.assertContains(response, 'Elementos espaciales')
        self.assertContains(response, 'Unidades organizacionales')

    def test_form_rejects_point_for_polygon_category(self):
        b = self.base
        response = self.client.post('/admin/infraestructura/spatialelement/add/', {
            'zone': b['zone'].pk, 'category': b['building'].pk, 'code': 'ED-X', 'name': 'Edificio X',
            'geometry': 'SRID=4326;POINT(-63.195 -17.775)', 'source': b['osm'].pk,
            'verification_status': 'IMPORTADO',
            'placements-TOTAL_FORMS': 0, 'placements-INITIAL_FORMS': 0,
            'services-TOTAL_FORMS': 0, 'services-INITIAL_FORMS': 0,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tipo de geometría no admitido')
        self.assertFalse(SpatialElement.objects.exists())

    def test_element_registered_in_admin_reaches_the_api_with_unit_and_provenance(self):
        from ..models import OrganizationalUnit, UnitType
        from .support import building_polygon
        b = self.base
        field = DataSource.objects.create(code='CAMPO', name='Levantamiento de campo', license='Propia',
                                          reuse_status='AUTORIZADA')
        unit = OrganizationalUnit.objects.create(code='FAC', name='Facultad', unit_type=UnitType.FACULTY,
                                                 source=b['osm'])
        response = self.client.post('/admin/infraestructura/spatialelement/add/', {
            'zone': b['zone'].pk, 'category': b['building'].pk, 'code': 'ED-1', 'name': 'Edificio 1',
            'geometry': building_polygon().ewkt, 'source': field.pk, 'source_ref': 'way/9',
            'verification_status': 'IMPORTADO', 'notes': 'Contorno de prueba.',
            'placements-TOTAL_FORMS': 1, 'placements-INITIAL_FORMS': 0,
            'placements-0-unit': unit.pk, 'placements-0-role': 'DECANATURA',
            'services-TOTAL_FORMS': 0, 'services-INITIAL_FORMS': 0,
        })
        self.assertEqual(response.status_code, 302, response.content[:2000])
        feature = self.client.get('/api/infraestructura/elementos/').json()['features'][0]
        self.assertEqual((feature['geometry']['type'], feature['properties']['source']), ('Polygon', 'CAMPO'))
        unit_json = self.client.get('/api/infraestructura/unidades/').json()['results'][0]
        self.assertEqual(unit_json['locations'][0]['element'], 'ED-1')
