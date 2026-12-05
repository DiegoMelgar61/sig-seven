from io import StringIO

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.geos import GEOSGeometry, LineString, MultiPolygon, Point, Polygon
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Value
from django.test import TestCase

from ..importers import catalog
from ..importers.plan import apply_changes
from ..models import Category, DataSource, Path, SpatialElement
from ..services.measure import METRIC_SRID, with_area
from .support import building_polygon, line, point, seed_base

ELEMENTS = '/api/infraestructura/elementos/'
ADMIN = '/admin/infraestructura/spatialelement/'


def rectangle(x, y, width, height):
    return ((x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y))


class GisMetricsTests(TestCase):
    def setUp(self):
        self.b = seed_base()

    def element(self, code, geometry, category='building'):
        return SpatialElement.objects.create(
            zone=self.b['zone'], category=self.b[category], code=code, name=code,
            geometry=geometry, source=self.b['osm'],
        )

    def test_utm_area_for_polygon_hole_and_multipart(self):
        x, y = (round(v) for v in point().transform(METRIC_SRID, clone=True).coords)
        shell = rectangle(x, y, 40.123, 50)
        hole = rectangle(x + 5, y + 5, 10, 10)
        polygon = Polygon(shell, hole, srid=METRIC_SRID)
        other = Polygon(rectangle(x + 60, y, 12, 20), srid=METRIC_SRID)
        multi = MultiPolygon(polygon, other, srid=METRIC_SRID)
        for code, geometry, expected in [('HOLE', polygon, 1906.15), ('MULTI', multi, 2146.15)]:
            element = self.element(code, geometry.transform(4326, clone=True))
            feature = self.client.get(f'{ELEMENTS}{element.pk}/').json()
            self.assertAlmostEqual(feature['properties']['area_m2'], expected, places=4)
            self.assertEqual(feature['properties']['area_status'], 'AVAILABLE')
            self.assertEqual(feature['geometry']['type'], geometry.geom_type)

    def test_missing_and_point_are_not_invalid_and_have_no_area(self):
        self.element('MISSING', None, 'office')
        self.element('POINT', point(), 'office')
        rows = self.client.get(ELEMENTS).json()['features']
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIsNone(row['properties']['area_m2'])
            self.assertEqual(row['properties']['area_status'], 'UNAVAILABLE')

    def test_invalid_area_is_null_without_trying_to_repair_geometry(self):
        element = self.element('VALID', building_polygon())
        bad = GEOSGeometry('SRID=4326;POLYGON((0 0,1 1,0 1,1 0,0 0))')
        # Una expresión de prueba evita insertar una geometría que la restricción rechazaría.
        row = with_area(SpatialElement.objects.filter(pk=element.pk).alias(
            sample=Value(bad, output_field=GeometryField(srid=4326)),
        ), field='sample').get()
        self.assertIsNone(row.area)
        self.assertTrue(row.invalid_geometry)

    def test_metric_path_length_keeps_precision(self):
        x, y = point().transform(METRIC_SRID, clone=True).coords
        geometry = LineString((x, y), (x + 13.456, y), srid=METRIC_SRID).transform(4326, clone=True)
        path = Path.objects.create(zone=self.b['zone'], source=self.b['osm'],
                                   path_type='PEATONAL', geometry=geometry)
        feature = self.client.get(f'/api/infraestructura/senderos/{path.pk}/').json()
        self.assertAlmostEqual(feature['properties']['length_m'], 13.456, places=5)

    def test_combined_zone_and_descendant_category(self):
        child = Category.objects.create(code='CHILD', name='Hija', parent=self.b['building'])
        e = self.element('IN', building_polygon())
        e.category = child
        e.save(update_fields=['category'])
        self.element('OUT', point(), 'office')
        rows = self.client.get(ELEMENTS, {'zona': 'MOD', 'categoria': 'EDIFICACION'}).json()['features']
        self.assertEqual({row['properties']['code'] for row in rows}, {'IN', 'OUT'})
        rows = self.client.get(ELEMENTS, {'zona': 'MOD', 'categoria': 'EDIFICIO'}).json()['features']
        self.assertEqual([row['properties']['code'] for row in rows], ['IN'])
        self.assertEqual(self.client.get(ELEMENTS, {'zona': 'X'}).status_code, 400)


class ControlledCurationTests(TestCase):
    def setUp(self):
        self.b = seed_base()
        self.user = User.objects.create_superuser('curator', 'test@example.test', 'test')
        self.client.force_login(self.user)
        self.field = DataSource.objects.create(code='CAMPO', name='Levantamiento de campo', license='Propia',
                                               reuse_status='AUTORIZADA')

    def form(self, geometry, **fields):
        return {
            'zone': self.b['zone'].pk, 'category': self.b['office'].pk, 'code': 'CUR-1',
            'name': 'Registro aislado', 'source': self.field.pk, 'source_ref': 'node/50',
            'geometry': geometry.ewkt, 'verification_status': 'IMPORTADO', 'notes': 'Descripción de prueba.',
            'placements-TOTAL_FORMS': 0, 'placements-INITIAL_FORMS': 0,
            'services-TOTAL_FORMS': 0, 'services-INITIAL_FORMS': 0,
            **fields,
        }

    def test_point_duplicate_identity_and_authorized_attribute_edit(self):
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point())).status_code, 302)
        element = SpatialElement.objects.get()
        before = bytes(element.geometry.ewkb)
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point(), code='CUR-2')).status_code, 200)
        # El Admin ya no crea registros OSM: se simula un elemento importado para probar su protección
        SpatialElement.objects.update(source=self.b['osm'])
        self.assertEqual(SpatialElement.objects.count(), 1)
        change_url = f'{ADMIN}{element.pk}/change/'
        modified = self.form(building_polygon(), name='Nombre revisado', source_ref='node/99',
                             category=self.b['office'].pk, verification_status='VERIFICADO')
        rejected = self.client.post(change_url, modified)
        self.assertContains(rejected, 'Registra evidencia nueva')
        element.refresh_from_db()
        self.assertEqual(element.verification_status, 'IMPORTADO')
        modified['verification_evidence'] = 'Acta de prueba: responsable, 2026-12-04, observación directa.'
        self.assertEqual(self.client.post(change_url, modified).status_code, 302)
        element.refresh_from_db()
        self.assertEqual(element.name, 'Nombre revisado')
        self.assertEqual(element.verification_status, 'VERIFICADO')
        self.assertIn('Descripción de prueba.', element.notes)
        self.assertIn('Verificación de campo:', element.notes)
        self.assertEqual(bytes(element.geometry.ewkb), before)
        self.assertEqual(element.source_ref, 'node/50')
        self.assertEqual(element.source.attribution, self.b['osm'].attribution)
        self.assertTrue(LogEntry.objects.filter(user=self.user, object_id=str(element.pk), action_flag=2).exists())

    def test_anonymous_cannot_edit_and_mobile_api_remains_readonly(self):
        self.client.logout()
        self.assertEqual(self.client.post(f'{ADMIN}add/', self.form(point())).status_code, 302)
        self.assertEqual(self.client.post(ELEMENTS, {}).status_code, 405)
        self.assertEqual(SpatialElement.objects.count(), 0)

    def test_attribute_only_edit_preserves_widget_roundtrip_geometry(self):
        field_source = self.field
        self.assertEqual(
            self.client.post(f'{ADMIN}add/', self.form(point(), source=field_source.pk)).status_code, 302)
        element = SpatialElement.objects.get()
        lon, lat = element.geometry.coords
        widget_roundtrip = Point(lon + 0.00000001, lat, srid=4326)
        response = self.client.post(f'{ADMIN}{element.pk}/change/', self.form(
            widget_roundtrip, source=field_source.pk, name='Atributo editado'))
        self.assertEqual(response.status_code, 302)
        element.refresh_from_db()
        self.assertEqual(element.name, 'Atributo editado')
        self.assertEqual(element.geometry.coords, (lon, lat))

    def test_path_geometry_cannot_be_edited_in_admin(self):
        path = Path.objects.create(zone=self.b['zone'], source=self.b['osm'], path_type='PEATONAL', geometry=line())
        url = f'/admin/infraestructura/path/{path.pk}/change/'
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {'geometry': point().ewkt}).status_code, 403)
        self.assertEqual(Path.objects.get(pk=path.pk).geometry, line())


class CategoryExtensionTests(TestCase):
    def setUp(self):
        apply_changes(catalog.plan(catalog.load()))

    def test_dry_run_apply_and_reapply_do_not_add_elements(self):
        before = Category.objects.count()
        output = StringIO()
        call_command('extend_infrastructure_categories', stdout=output)
        self.assertIn('DRY-RUN', output.getvalue())
        self.assertEqual(Category.objects.count(), before)
        call_command('extend_infrastructure_categories', '--apply', stdout=StringIO())
        changes = Category.objects.filter(code__in=['AUDITORIO', 'GIMNASIO', 'ESTADIO', 'GUARDERIA', 'HOSPITAL_VETERINARIO'])
        self.assertEqual(changes.count(), 5)
        call_command('extend_infrastructure_categories', '--apply', stdout=StringIO())
        self.assertEqual(Category.objects.count(), before + 5)
        self.assertFalse(SpatialElement.objects.exists())

    def test_conflicting_category_stops_without_any_insert(self):
        Category.objects.create(code='ESTADIO', name='Registro preexistente')
        before = Category.objects.count()
        with self.assertRaises(CommandError):
            call_command('extend_infrastructure_categories', '--apply', stdout=StringIO())
        self.assertEqual(Category.objects.count(), before)
