"""Levantamiento de campo: plantilla, validaciones, idempotencia, procedencia y visibilidad en la API.

Las filas son sintéticas (cuadrado de prueba de support.py); no representan lugares reales.
"""
import csv
import tempfile
from io import StringIO
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from ..importers import survey
from ..importers.plan import BLOCKED, CREATE, PROTECTED, REJECTED, UNCHANGED, UPDATE, apply_changes
from ..models import (Category, DataSource, OrganizationalUnit, ReuseStatus, SpatialElement, UnitLocation,
                      UnitType, VerificationStatus)
from .support import building_polygon, seed_base

BUILDING_WKT = building_polygon().wkt


def row(**values):
    base = {c: '' for c in survey.COLUMNS}
    base.update({'id_levantamiento': 'LEV-001', 'nombre': 'Edificio de prueba', 'categoria': 'EDIFICIO',
                 'zona': 'MOD', 'tipo_geometria': 'POLIGONO', 'geometria_wkt': BUILDING_WKT,
                 'metodo_captura': 'GPS_CELULAR', 'fuente': 'CAMPO', 'autor': 'Equipo SIG',
                 'fecha_captura': '2026-12-05'})
    base.update(values)
    return base


def entrance(**values):
    return row(**{'id_levantamiento': 'LEV-002', 'nombre': 'Entrada norte', 'categoria': 'ENTRADA',
                  'tipo_geometria': 'PUNTO', 'geometria_wkt': '', 'lat': '-17.7778', 'lon': '-63.1985',
                  'referencia_posicion': 'ACCESO', 'elemento_padre': 'LEV-001', **values})


class SurveyTests(TestCase):
    def setUp(self):
        self.base = seed_base()
        DataSource.objects.create(code='CAMPO', name='Campo', license='Propia', reuse_status=ReuseStatus.AUTHORIZED)
        access = Category.objects.create(code='ACCESO', name='Accesos')
        Category.objects.create(code='ENTRADA', name='Entrada', parent=access, geometry_kind='PUNTO')
        self.faculty = OrganizationalUnit.objects.create(code='FCET', name='Facultad de prueba',
                                                         unit_type=UnitType.FACULTY, source=self.base['osm'])

    def plan(self, *rows):
        return survey.plan(list(rows))

    def apply(self, *rows):
        changes = self.plan(*rows)
        apply_changes(changes)
        return changes

    def reasons(self, *rows):
        return [c.reason for c in self.plan(*rows) if c.action == REJECTED]

    def test_template_has_exactly_the_expected_columns(self):
        with open(survey.TEMPLATE, encoding='utf-8-sig', newline='') as handle:
            self.assertEqual(tuple(next(csv.reader(handle))), survey.COLUMNS)

    def test_building_with_entrance_and_unit_keeps_provenance(self):
        self.apply(row(unidad='FCET', funcion_unidad='DECANATURA', precision_m='4'), entrance())
        building = SpatialElement.objects.get(code='LEV-001')
        door = SpatialElement.objects.get(code='LEV-002')
        self.assertEqual(building.geometry.geom_type, 'Polygon')
        self.assertEqual((door.parent, door.category.code), (building, 'ENTRADA'))
        self.assertEqual((building.source.code, building.source_ref), ('CAMPO', 'LEV-001'))
        self.assertEqual(building.verification_status, VerificationStatus.IMPORTED)
        self.assertEqual(building.captured_at.date().isoformat(), '2026-12-05')
        self.assertIn('precisión informada por el dispositivo 4 m', building.notes)
        self.assertIn('corresponde a su acceso', door.notes)
        self.assertTrue(UnitLocation.objects.filter(unit=self.faculty, element=building, role='DECANATURA').exists())

    def test_accuracy_is_never_invented(self):
        self.apply(row())
        self.assertIn('precisión no informada', SpatialElement.objects.get(code='LEV-001').notes)

    def test_pending_row_is_registered_without_coordinates(self):
        self.apply(row(tipo_geometria='PENDIENTE', geometria_wkt='', metodo_captura='', fecha_captura=''))
        element = SpatialElement.objects.get(code='LEV-001')
        self.assertIsNone(element.geometry)
        self.assertIn('pendiente', element.notes)

    def test_reimport_is_idempotent_and_updates_unverified(self):
        self.apply(row(), entrance())
        self.assertEqual({c.action for c in self.plan(row(), entrance())}, {UNCHANGED})
        changes = self.apply(row(nombre='Edificio renombrado'), entrance())
        self.assertEqual(changes[0].action, UPDATE)
        self.assertEqual(SpatialElement.objects.count(), 2)

    def test_verified_record_is_protected(self):
        self.apply(row(estado_verificacion='VERIFICADO', observaciones='Recorrido el 2026-12-05.'))
        changes = self.plan(row(nombre='Otro nombre'))
        self.assertEqual(changes[0].action, PROTECTED)

    def test_invalid_rows_are_rejected_with_a_reason(self):
        cases = {
            'observador': entrance(referencia_posicion='OBSERVADOR'),
            'categoría ENTRADA': row(id_levantamiento='X1', categoria='OFICINA', tipo_geometria='PUNTO',
                                     geometria_wkt='', lat='-17.775', lon='-63.195', referencia_posicion='ACCESO'),
            'Point': row(id_levantamiento='X2', tipo_geometria='PUNTO', geometria_wkt='', lat='-17.775',
                         lon='-63.195', referencia_posicion='LUGAR'),  # EDIFICIO exige polígono
            'zona MOD': row(id_levantamiento='X3', categoria='OFICINA', tipo_geometria='PUNTO', geometria_wkt='',
                            lat='-63.195', lon='-17.775', referencia_posicion='LUGAR'),  # lat/lon invertidos
            'PENDIENTE no lleva': row(id_levantamiento='X4', tipo_geometria='PENDIENTE'),
            'metodo_captura': row(id_levantamiento='X5', metodo_captura='GOOGLE_MAPS'),
            'evidencia': row(id_levantamiento='X6', estado_verificacion='VERIFICADO'),
            'categoría desconocida': row(id_levantamiento='X7', categoria='NAVE'),
            'elemento_padre': entrance(id_levantamiento='X8', elemento_padre='NO-EXISTE'),
            'precision_m': row(id_levantamiento='X9', precision_m='-3'),
            'ilegible': row(id_levantamiento='X10', geometria_wkt='POLYGON((1 2'),
        }
        for expected, case in cases.items():
            with self.subTest(expected):
                reasons = self.reasons(case)
                self.assertEqual(len(reasons), 1, reasons)
                self.assertIn(expected, reasons[0])

    def test_duplicate_ids_in_file_are_rejected(self):
        changes = self.plan(row(), row(nombre='Duplicado'))
        self.assertEqual([c.action for c in changes], [CREATE, REJECTED])

    def test_blocked_source_is_not_incorporated(self):
        self.assertEqual(self.plan(row(fuente='BLOQ'))[0].action, BLOCKED)

    def test_command_dry_run_writes_nothing_and_apply_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'lev.csv'
            with open(path, 'w', encoding='utf-8', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=survey.COLUMNS)
                writer.writeheader()
                writer.writerows([row(), entrance()])
            out = StringIO()
            call_command('import_survey', str(path), stdout=out)
            self.assertIn('DRY-RUN', out.getvalue())
            self.assertFalse(SpatialElement.objects.exists())
            call_command('import_survey', str(path), '--apply', stdout=StringIO())
            self.assertEqual(SpatialElement.objects.count(), 2)

    def test_imported_element_is_served_by_the_api(self):
        self.apply(row(descripcion='Bloque de aulas', unidad='FCET', funcion_unidad='DECANATURA'), entrance())
        client = APIClient()
        features = client.get('/api/infraestructura/elementos/').json()['features']
        building = next(f for f in features if f['properties']['code'] == 'LEV-001')
        props = building['properties']
        self.assertEqual(building['geometry']['type'], 'Polygon')
        self.assertEqual((props['source'], props['verification_status']), ('CAMPO', 'IMPORTADO'))
        self.assertIn('Bloque de aulas', props['notes'])
        self.assertIsNotNone(props['captured_at'])
        door = next(f for f in features if f['properties']['code'] == 'LEV-002')
        self.assertEqual((door['geometry']['type'], door['properties']['parent']), ('Point', 'LEV-001'))
        units = client.get('/api/infraestructura/unidades/').json()['results']
        self.assertEqual(next(u for u in units if u['code'] == 'FCET')['locations'][0]['element'], 'LEV-001')


class ZoneContainmentTests(TestCase):
    def test_admin_validation_rejects_geometry_far_from_its_zone(self):
        base = seed_base()
        far = SpatialElement(zone=base['zone'], category=base['building'], code='F', name='Lejos',
                             source=base['osm'], geometry=building_polygon(dx=0.05))
        with self.assertRaises(ValidationError) as ctx:
            far.full_clean()
        self.assertIn('zona MOD', ctx.exception.message_dict['geometry'][0])
