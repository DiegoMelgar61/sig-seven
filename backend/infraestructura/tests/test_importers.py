"""Importación reproducible: dry-run, idempotencia, rechazos, protección y bloqueo por fuente."""
import io

from django.core.management import CommandError, call_command
from django.test import TestCase

from ..importers import uagrm
from ..importers.gis import GisFileError
from ..importers.plan import BLOCKED, CREATE, PROTECTED, REJECTED, UNCHANGED, UPDATE, apply_changes
from ..models import (DataSource, OrganizationalUnit, Path, ReuseStatus, SpatialElement, UnitType,
                      VerificationStatus, Zone)
from .support import GisDir, collection, path_feature, real_catalog, zone_feature


def actions(plan, group):
    return [c.action for c in plan.changes if c.group == group]


class ImporterTests(TestCase):
    def setUp(self):
        self.gis = GisDir()
        self.addCleanup(self.gis.cleanup)
        self.catalog = real_catalog()

    def plan(self):
        return uagrm.build_plan(self.gis.path, self.catalog)

    def run_import(self):
        plan = self.plan()
        apply_changes(plan.changes)
        return plan

    def test_dry_run_writes_nothing(self):
        plan = self.plan()
        self.assertTrue(all(a == CREATE for a in actions(plan, 'senderos')))
        self.assertFalse(Zone.objects.exists() or Path.objects.exists() or DataSource.objects.exists())

    def test_apply_then_repeat_is_idempotent(self):
        self.run_import()
        self.assertEqual(Zone.objects.count(), 1)
        self.assertEqual(Path.objects.count(), 3)
        again = self.run_import()
        self.assertTrue(all(c.action == UNCHANGED for c in again.changes if c.model))
        self.assertEqual(Path.objects.count(), 3)

    def test_changed_source_updates_same_row(self):
        self.run_import()
        pk = Path.objects.get(source_ref='way/1/1').pk
        self.gis.write('senderos_osm.geojson', collection([
            path_feature(1, [[-63.199, -17.779], [-63.1985, -17.7785]], version=2)]))
        plan = self.run_import()
        change = next(c for c in plan.changes if c.label == 'way/1/1')
        self.assertEqual(change.action, UPDATE)
        self.assertIn('geometry', change.changed)
        self.assertEqual(Path.objects.get(source_ref='way/1/1').pk, pk)

    def test_verified_rows_are_protected(self):
        self.run_import()
        Path.objects.filter(source_ref='way/1/1').update(
            verification_status=VerificationStatus.VERIFIED, notes='Recorrido con GPS')
        self.gis.write('senderos_osm.geojson', collection([
            path_feature(1, [[-63.199, -17.779], [-63.1985, -17.7785]], version=2)]))
        plan = self.run_import()
        self.assertEqual(next(c for c in plan.changes if c.label == 'way/1/1').action, PROTECTED)
        self.assertEqual(Path.objects.get(source_ref='way/1/1').source_version, '1')

    def test_invalid_rows_are_rejected_not_imported(self):
        self.gis.write('senderos_osm.geojson', collection([
            path_feature(1, [[-63.199, -17.779], [-63.198, -17.778]]),
            path_feature(1, [[-63.199, -17.779], [-63.197, -17.778]]),          # identificador repetido
            path_feature(2, [[-63.199, -17.779], [-63.198, -17.778]], zone='XYZ'),
            path_feature(3, [[-63.199, -17.779]]),                               # geometría ilegible
            path_feature(4, [[-63.199, -17.779], [-63.198, -17.778]], tipo='aéreo'),
            path_feature(None, [[-63.199, -17.779], [-63.198, -17.778]]),       # sin identificador
        ]))
        plan = self.run_import()
        self.assertEqual(actions(plan, 'senderos'), [CREATE] + [REJECTED] * 5)
        self.assertEqual(Path.objects.count(), 1)

    def test_invalid_zone_geometry_is_rejected(self):
        bowtie = [[-63.20, -17.78], [-63.19, -17.77], [-63.19, -17.78], [-63.20, -17.77], [-63.20, -17.78]]
        self.gis.write('predios_osm.geojson', collection([zone_feature(ring=bowtie)]))
        plan = self.plan()
        self.assertEqual(actions(plan, 'zonas'), [REJECTED])
        # Sin zona válida, sus senderos también se rechazan
        self.assertEqual(set(actions(plan, 'senderos')), {REJECTED})

    def test_blocked_source_is_reported_and_not_imported(self):
        plan = self.run_import()
        self.assertEqual(actions(plan, 'establecimientos'), [BLOCKED, BLOCKED])
        self.assertEqual(SpatialElement.objects.count(), 0)
        self.assertEqual(DataSource.objects.get(code='LEVANTAMIENTO_COMIDA_2026').reuse_status, ReuseStatus.BLOCKED)
        self.assertTrue(any('bloqueada' in m for m in plan.messages))

    def test_faculties_exist_without_locations(self):
        self.run_import()
        faculties = OrganizationalUnit.objects.filter(unit_type=UnitType.FACULTY)
        self.assertEqual(faculties.count(), 18)
        self.assertFalse(faculties.filter(placements__isnull=False).exists())
        self.assertFalse(faculties.filter(campus__isnull=False).exists())
        self.assertEqual(set(faculties.values_list('source__code', flat=True)), {'CONSIGNA_INF442'})

    def test_provenance_is_recorded(self):
        self.run_import()
        zone = Zone.objects.get(code='MOD')
        self.assertEqual((zone.source.code, zone.source_ref, zone.source_version), ('OSM', 'way/326801503', '7'))
        self.assertEqual(zone.verification_status, VerificationStatus.IMPORTED)
        self.assertIsNotNone(zone.captured_at)
        self.assertIn('preliminar', zone.notes)

    def test_zone_area_is_checked_against_csv_ignoring_total_rows(self):
        messages = self.plan().messages
        self.assertTrue(any(m.startswith('Zona MOD: área') and 'coincide' in m for m in messages), messages)

    def test_paths_are_stored_without_topology_repair(self):
        self.run_import()
        isolated = Path.objects.get(source_ref='way/3/1')
        self.assertEqual(isolated.geometry.coords, ((-63.193, -17.773), (-63.192, -17.772)))

    def test_missing_file_stops_everything(self):
        (self.gis.path / 'senderos_osm.geojson').unlink()
        with self.assertRaises(GisFileError):
            self.plan()

    def test_non_wgs84_crs_is_rejected(self):
        data = collection([zone_feature()])
        data['crs'] = {'type': 'name', 'properties': {'name': 'urn:ogc:def:crs:EPSG::32720'}}
        self.gis.write('predios_osm.geojson', data)
        with self.assertRaises(GisFileError):
            self.plan()

    def test_unreadable_json_is_reported(self):
        (self.gis.path / 'predios_osm.geojson').write_text('{no es json', encoding='utf-8')
        with self.assertRaises(GisFileError):
            self.plan()


class CommandTests(TestCase):
    def setUp(self):
        self.gis = GisDir()
        self.addCleanup(self.gis.cleanup)

    def call(self, *args):
        out = io.StringIO()
        call_command('import_infrastructure', '--dir', str(self.gis.path), *args, stdout=out)
        return out.getvalue()

    def test_default_is_dry_run(self):
        out = self.call()
        self.assertIn('DRY-RUN', out)
        self.assertFalse(Zone.objects.exists())

    def test_apply_and_report(self):
        out = self.call('--apply')
        self.assertIn('senderos: INSERTAR 3', out)
        self.assertIn('establecimientos: BLOQUEADO 2', out)
        self.assertIn('Aplicado', out)
        self.assertIn('senderos: SIN_CAMBIOS 3', self.call('--apply'))

    def test_dry_run_and_apply_are_exclusive(self):
        with self.assertRaises(CommandError):
            self.call('--dry-run', '--apply')

    def test_missing_directory_is_command_error(self):
        out = io.StringIO()
        with self.assertRaises(CommandError):
            call_command('import_infrastructure', '--dir', str(self.gis.path / 'no-existe'), stdout=out)

    def test_check_command_reports_network_not_validated(self):
        self.call('--apply')
        out = io.StringIO()
        call_command('check_infrastructure', stdout=out)
        self.assertIn('MOD: 3 tramos, 2 componente(s)', out.getvalue())
        self.assertIn('no apta todavía para navegación', out.getvalue())
