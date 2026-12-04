"""W5: mantenimiento SIG autorizado por Django Admin y contrato de capacidades para la Web.

Todas las escrituras ocurren en la base de pruebas aislada de Django; nunca en DEV.
"""
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.contrib.gis.geos import Point, Polygon
from django.test import TestCase

from ..models import Category, DataSource, ReuseStatus, SpatialElement
from .support import building_polygon, point, seed_base

ADMIN = '/admin/infraestructura/spatialelement/'
CAPABILITIES = '/api/infraestructura/capacidades/'
ELEMENTS = '/api/infraestructura/elementos/'
EDITOR_PERMISSIONS = ('view_spatialelement', 'add_spatialelement', 'change_spatialelement')


def metric_rectangle(width_m, height_m, center=(-63.195, -17.775)):
    """Rectángulo exacto en UTM 20S (EPSG:32720) llevado a WGS84: su superficie esperada es conocida."""
    origin = Point(*center, srid=4326).transform(32720, clone=True)
    x, y = origin.x, origin.y
    ring = ((x, y), (x + width_m, y), (x + width_m, y + height_m), (x, y + height_m), (x, y))
    return Polygon(ring, srid=32720).transform(4326, clone=True)


def staff(username, *codenames):
    user = User.objects.create_user(username, f'{username}@example.test', 'clave-de-prueba', is_staff=True)
    user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
    return user


class MaintenanceBase(TestCase):
    def setUp(self):
        self.b = seed_base()
        self.field = DataSource.objects.create(code='CAMPO', name='Levantamiento de campo', license='Propia',
                                               reuse_status=ReuseStatus.AUTHORIZED)
        self.entrance = Category.objects.create(code='ENTRADA', name='Entrada', geometry_kind='PUNTO')
        self.sport = Category.objects.create(code='CAMPO_DEPORTIVO', name='Campo deportivo', geometry_kind='POLIGONO')

    def form(self, geometry, **fields):
        return {
            'zone': self.b['zone'].pk, 'category': self.entrance.pk, 'code': 'W5-PRUEBA-1',
            'name': 'Registro sintético de prueba', 'floor': '', 'source': self.field.pk,
            'source_ref': 'prueba/w5-1', 'source_version': '', 'captured_at': '',
            'geometry': geometry.ewkt if geometry else '', 'verification_status': 'IMPORTADO',
            'notes': 'Registro sintético: solo existe en la base de pruebas.',
            'placements-TOTAL_FORMS': 0, 'placements-INITIAL_FORMS': 0,
            'services-TOTAL_FORMS': 0, 'services-INITIAL_FORMS': 0,
            **fields,
        }

    def api_feature(self, element):
        body = self.client.get(ELEMENTS, {'zona': 'MOD'}).json()
        return next(f for f in body['features'] if f['id'] == element.pk)


class AuthorizationTests(MaintenanceBase):
    def test_anonymous_is_sent_to_login_and_nothing_is_written(self):
        response = self.client.post(f'{ADMIN}add/', self.form(point()))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])
        self.assertFalse(SpatialElement.objects.exists())

    def test_authenticated_user_without_permissions_cannot_add_or_change(self):
        self.client.force_login(staff('sin_permisos'))
        self.assertEqual(self.client.get(f'{ADMIN}add/').status_code, 403)
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point())).status_code, 403)
        self.assertFalse(SpatialElement.objects.exists())

    def test_view_only_user_cannot_modify_attributes(self):
        element = SpatialElement.objects.create(zone=self.b['zone'], category=self.entrance, code='W5-E',
                                                name='Original', source=self.field, geometry=point())
        self.client.force_login(staff('consulta', 'view_spatialelement'))
        url = f'{ADMIN}{element.pk}/change/'
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, self.form(point(), code='W5-E', name='Cambiado')).status_code, 403)
        element.refresh_from_db()
        self.assertEqual(element.name, 'Original')

    def test_editor_without_delete_permission_cannot_delete(self):
        element = SpatialElement.objects.create(zone=self.b['zone'], category=self.entrance, code='W5-E',
                                                name='Conservado', source=self.field, geometry=point())
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        url = f'{ADMIN}{element.pk}/delete/'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(SpatialElement.objects.filter(pk=element.pk).exists())


class DigitizingTests(MaintenanceBase):
    def setUp(self):
        super().setUp()
        self.editor = staff('editor', *EDITOR_PERMISSIONS)
        self.client.force_login(self.editor)

    def test_point_is_digitized_with_provenance_audit_and_reaches_the_api(self):
        response = self.client.post(f'{ADMIN}add/', self.form(point()))
        self.assertEqual(response.status_code, 302)
        element = SpatialElement.objects.get(code='W5-PRUEBA-1')
        self.assertEqual(element.geometry.geom_type, 'Point')
        self.assertEqual(element.geometry.srid, 4326)
        self.assertEqual((element.source.code, element.source_ref, element.verification_status),
                         ('CAMPO', 'prueba/w5-1', 'IMPORTADO'))
        self.assertTrue(LogEntry.objects.filter(user=self.editor, object_id=str(element.pk),
                                                action_flag=ADDITION).exists())
        feature = self.api_feature(element)
        self.assertEqual(feature['geometry']['type'], 'Point')
        self.assertEqual(feature['properties']['category'], 'ENTRADA')
        self.assertIsNone(feature['properties']['area_m2'])
        self.assertEqual(feature['properties']['area_status'], 'UNAVAILABLE')

    def test_polygon_area_comes_from_postgis_and_is_shown_in_admin(self):
        rectangle = metric_rectangle(30, 20)
        response = self.client.post(f'{ADMIN}add/', self.form(
            rectangle, code='W5-PRUEBA-2', category=self.sport.pk, source_ref='prueba/w5-2'))
        self.assertEqual(response.status_code, 302)
        element = SpatialElement.objects.get(code='W5-PRUEBA-2')
        properties = self.api_feature(element)['properties']
        self.assertAlmostEqual(properties['area_m2'], 600.0, delta=0.01)
        self.assertEqual(properties['area_status'], 'AVAILABLE')
        change = self.client.get(f'{ADMIN}{element.pk}/change/')
        self.assertContains(change, 'Superficie (PostGIS, EPSG:32720)')
        self.assertContains(change, '600,00 m²')

    def test_invalid_polygon_is_rejected_without_silent_repair(self):
        bowtie = Polygon(((-63.199, -17.779), (-63.198, -17.778), (-63.198, -17.779), (-63.199, -17.778),
                          (-63.199, -17.779)), srid=4326)
        response = self.client.post(f'{ADMIN}add/', self.form(bowtie, category=self.sport.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'errornote')
        self.assertFalse(SpatialElement.objects.exists())

    def test_geometry_outside_the_campus_is_rejected(self):
        far = Point(-63.100, -17.700, srid=4326)
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(far)).status_code, 200)
        self.assertFalse(SpatialElement.objects.exists())

    def test_point_for_polygon_category_is_rejected(self):
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point(), category=self.sport.pk)).status_code, 200)
        self.assertFalse(SpatialElement.objects.exists())

    def test_blocked_source_is_rejected(self):
        response = self.client.post(f'{ADMIN}add/', self.form(point(), source=self.b['blocked'].pk))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SpatialElement.objects.exists())

    def test_duplicate_code_is_rejected(self):
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point())).status_code, 302)
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point(), source_ref='prueba/otro')).status_code, 200)
        self.assertEqual(SpatialElement.objects.count(), 1)

    def test_geometry_can_be_entered_as_text_from_field_coordinates(self):
        form = self.client.get(f'{ADMIN}add/').content.decode()
        self.assertIn('name="geometry"', form)
        self.assertNotRegex(form, r'name="geometry"\s+hidden')
        self.assertIn('SRID=4326;POINT (longitud latitud)', form)
        # El widget lee texto sin SRID en EPSG:3857: grados como GeoJSON caen lejos y la zona los rechaza
        geojson = '{"type": "Point", "coordinates": [-63.195, -17.775]}'
        response = self.client.post(f'{ADMIN}add/', {**self.form(None), 'geometry': geojson})
        self.assertEqual(response.status_code, 200)
        self.assertIn('de la zona MOD', str(response.context['adminform'].form.errors['geometry']))
        self.assertFalse(SpatialElement.objects.exists())
        # EWKT con SRID explícito conserva longitud y latitud tal como se levantaron
        ewkt = 'SRID=4326;POINT (-63.195 -17.775)'
        self.assertEqual(self.client.post(f'{ADMIN}add/', {**self.form(None), 'geometry': ewkt}).status_code, 302)
        self.assertEqual(SpatialElement.objects.get().geometry.coords, (-63.195, -17.775))


class AttributeEditingTests(MaintenanceBase):
    def setUp(self):
        super().setUp()
        self.editor = staff('editor', *EDITOR_PERMISSIONS)
        self.client.force_login(self.editor)

    def test_classification_change_is_audited_and_visible_in_the_api(self):
        rectangle = metric_rectangle(12, 10)
        element = SpatialElement.objects.create(zone=self.b['zone'], category=self.sport, code='W5-P', name='Cancha',
                                                source=self.field, source_ref='prueba/p', geometry=rectangle)
        response = self.client.post(f'{ADMIN}{element.pk}/change/', self.form(
            rectangle, code='W5-P', source_ref='prueba/p', category=self.b['building'].pk,
            name='Edificio de prueba', notes='Reclasificado en la prueba.'))
        self.assertEqual(response.status_code, 302)
        properties = self.api_feature(element)['properties']
        self.assertEqual((properties['category'], properties['name']), ('EDIFICIO', 'Edificio de prueba'))
        self.assertAlmostEqual(properties['area_m2'], 120.0, delta=0.01)
        self.assertTrue(LogEntry.objects.filter(user=self.editor, object_id=str(element.pk),
                                                action_flag=CHANGE).exists())

    def test_manipulated_request_cannot_change_protected_osm_identity_or_geometry(self):
        original = building_polygon()
        element = SpatialElement.objects.create(zone=self.b['zone'], category=self.b['building'], code='OSM-W1',
                                                name='Edificio OSM', source=self.b['osm'], source_ref='way/1',
                                                source_version='3', geometry=original)
        response = self.client.post(f'{ADMIN}{element.pk}/change/', self.form(
            building_polygon(dx=0.002), category=self.b['building'].pk, code='FALSO', name='Nombre corregido',
            source=self.field.pk, source_ref='campo/falso', source_version='99'))
        self.assertEqual(response.status_code, 302)
        element.refresh_from_db()
        self.assertEqual(element.name, 'Nombre corregido')
        self.assertEqual((element.code, element.source.code, element.source_ref, element.source_version),
                         ('OSM-W1', 'OSM', 'way/1', '3'))
        self.assertTrue(element.geometry.equals_exact(original, tolerance=1e-12))


class CapabilitiesTests(MaintenanceBase):
    def assert_closed(self, body):
        self.assertEqual(body['maintenance'], {'available': False, 'admin_url': None,
                                               'can_add_element': False, 'can_change_element': False})

    def test_anonymous_gets_a_closed_contract_without_cache(self):
        response = self.client.get(CAPABILITIES)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        body = response.json()
        self.assertFalse(body['authenticated'])
        self.assert_closed(body)

    def test_user_without_element_permissions_sees_no_maintenance(self):
        self.client.force_login(staff('consulta', 'view_spatialelement'))
        body = self.client.get(CAPABILITIES).json()
        self.assertTrue(body['authenticated'])
        self.assert_closed(body)

    def test_non_staff_user_with_permissions_sees_no_maintenance(self):
        user = staff('externo', *EDITOR_PERMISSIONS)
        user.is_staff = False
        user.save()
        self.client.force_login(user)
        self.assert_closed(self.client.get(CAPABILITIES).json())

    def test_editor_gets_admin_link_and_no_personal_data(self):
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        response = self.client.get(CAPABILITIES)
        self.assertEqual(response.json(), {
            'authenticated': True,
            'maintenance': {'available': True, 'admin_url': ADMIN, 'can_add_element': True,
                            'can_change_element': True},
        })
        self.assertNotIn(b'editor', response.content)

    def test_contract_is_read_only(self):
        methods = lambda: (self.client.post, self.client.put, self.client.patch, self.client.delete)
        for method in methods():
            self.assertEqual(method(CAPABILITIES).status_code, 405)
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        for method in methods():
            self.assertEqual(method(CAPABILITIES).status_code, 405)


DELETER_PERMISSIONS = (*EDITOR_PERMISSIONS, 'delete_spatialelement')


class ProtectedSourceTests(MaintenanceBase):
    """W7: las brechas S1 y S2 se bloquean en el servidor, no solo ocultando botones."""

    def osm_element(self):
        return SpatialElement.objects.create(zone=self.b['zone'], category=self.b['building'], code='OSM-W7',
                                             name='Edificio OSM', source=self.b['osm'], source_ref='way/7',
                                             geometry=building_polygon())

    def own_element(self):
        return SpatialElement.objects.create(zone=self.b['zone'], category=self.entrance, code='W7-PROPIO',
                                             name='Registro propio', source=self.field, geometry=point())

    def test_deleter_cannot_delete_protected_osm_element_even_with_forged_post(self):
        element = self.osm_element()
        self.client.force_login(staff('borrador', *DELETER_PERMISSIONS))
        url = f'{ADMIN}{element.pk}/delete/'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(SpatialElement.objects.filter(pk=element.pk).exists())
        self.assertFalse(LogEntry.objects.filter(object_id=str(element.pk)).exists())

    def test_deleter_can_delete_authorized_non_osm_element_and_it_is_audited(self):
        element = self.own_element()
        user = staff('borrador', *DELETER_PERMISSIONS)
        self.client.force_login(user)
        self.assertEqual(self.client.post(f'{ADMIN}{element.pk}/delete/', {'post': 'yes'}).status_code, 302)
        self.assertFalse(SpatialElement.objects.filter(pk=element.pk).exists())
        self.assertTrue(LogEntry.objects.filter(user=user, object_id=str(element.pk), action_flag=DELETION).exists())

    def test_bulk_delete_action_cannot_remove_protected_elements(self):
        protected, own = self.osm_element(), self.own_element()
        self.client.force_login(staff('borrador', *DELETER_PERMISSIONS))
        self.client.post(f'{ADMIN}', {'action': 'delete_selected', '_selected_action': [protected.pk, own.pk],
                                      'post': 'yes'})
        self.assertTrue(SpatialElement.objects.filter(pk=protected.pk).exists())
        self.assertTrue(SpatialElement.objects.filter(pk=own.pk).exists())
        self.assertNotContains(self.client.get(ADMIN), 'delete_selected')

    def test_admin_add_cannot_attribute_geometry_to_the_osm_source(self):
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        response = self.client.post(f'{ADMIN}add/', self.form(point(), source=self.b['osm'].pk))
        self.assertEqual(response.status_code, 200)
        self.assertIn('importación automática', str(response.context['adminform'].form.errors['source']))
        self.assertFalse(SpatialElement.objects.exists())

    def test_admin_change_cannot_switch_a_manual_record_to_the_osm_source(self):
        element = self.own_element()
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        response = self.client.post(f'{ADMIN}{element.pk}/change/', self.form(
            point(), code='W7-PROPIO', source=self.b['osm'].pk))
        self.assertEqual(response.status_code, 200)
        element.refresh_from_db()
        self.assertEqual(element.source.code, 'CAMPO')

    def test_admin_add_with_field_source_still_works_and_stays_unverified(self):
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point())).status_code, 302)
        self.assertEqual(SpatialElement.objects.get().verification_status, 'IMPORTADO')

    def test_verified_status_requires_written_evidence(self):
        self.client.force_login(staff('editor', *EDITOR_PERMISSIONS))
        response = self.client.post(f'{ADMIN}add/', self.form(point(), verification_status='VERIFICADO'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('evidencia', str(response.context['adminform'].form.errors['verification_evidence']))
        self.assertFalse(SpatialElement.objects.exists())

    def test_osm_source_cannot_be_renamed_or_deleted_to_bypass_protection(self):
        # Renombrar la fuente OSM anularía S1 y S2 para todos sus registros
        self.client.force_login(staff('curador', 'view_datasource', 'change_datasource', 'delete_datasource'))
        url = f'/admin/infraestructura/datasource/{self.b["osm"].pk}/'
        page = self.client.get(f'{url}change/')
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="code"')
        self.assertEqual(self.client.post(f'{url}delete/', {'post': 'yes'}).status_code, 403)
        self.b['osm'].refresh_from_db()
        self.assertEqual(self.b['osm'].code, 'OSM')
        # Las demás fuentes siguen siendo editables por código
        self.assertContains(self.client.get(f'/admin/infraestructura/datasource/{self.field.pk}/change/'), 'name="code"')
