"""Modelo geográfico: relaciones, geometrías, procedencia y restricciones físicas."""
from django.contrib.gis.geos import LineString
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase

from ..models import (ElementService, OrganizationalUnit, SpatialElement, UnitLocation, UnitRole, UnitType,
                      VerificationStatus, Zone)
from .support import building_polygon, line, point, seed_base


class ModelTests(TestCase):
    def setUp(self):
        self.base = seed_base()

    def element(self, code='E1', category='building', geometry=None, **extra):
        values = dict(zone=self.base['zone'], category=self.base[category], code=code, name=code,
                      source=self.base['osm'], geometry=geometry)
        values.update(extra)
        return SpatialElement(**values)

    def test_physical_names_are_spanish_uppercase(self):
        tables = set(connection.introspection.table_names())
        for table in ('FUENTE_DATOS', 'SEDE', 'ZONA', 'CATEGORIA', 'ELEMENTO_ESPACIAL', 'UNIDAD_ORGANIZACIONAL',
                      'UBICACION_UNIDAD', 'ELEMENTO_SERVICIO', 'SENDERO'):
            self.assertIn(table, tables)
        columns = [c.name for c in connection.introspection.get_table_description(connection.cursor(), 'SENDERO')]
        self.assertIn('GEOMETRIA', columns)
        self.assertIn('ID_ORIGEN', columns)

    def test_element_without_location_is_allowed(self):
        element = self.element(category='office')
        element.full_clean()
        element.save()
        self.assertIsNone(SpatialElement.objects.get(pk=element.pk).geometry)

    def test_category_restricts_geometry_type(self):
        with self.assertRaises(ValidationError) as ctx:
            self.element(geometry=point()).full_clean()
        self.assertIn('geometry', ctx.exception.message_dict)
        self.element(geometry=building_polygon()).full_clean()

    def test_database_rejects_line_as_element(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            SpatialElement.objects.create(zone=self.base['zone'], category=self.base['office'], code='L',
                                          name='L', source=self.base['osm'], geometry=line())

    def test_database_rejects_invalid_polygon(self):
        bowtie = 'POLYGON((-63.199 -17.779, -63.198 -17.778, -63.198 -17.779, -63.199 -17.778, -63.199 -17.779))'
        with self.assertRaises(IntegrityError), transaction.atomic():
            SpatialElement.objects.create(zone=self.base['zone'], category=self.base['building'], code='B',
                                          name='B', source=self.base['osm'], geometry=bowtie)

    def test_blocked_source_cannot_be_used(self):
        with self.assertRaises(ValidationError) as ctx:
            self.element(source=self.base['blocked']).full_clean()
        self.assertIn('source', ctx.exception.message_dict)

    def test_verified_requires_evidence(self):
        with self.assertRaises(ValidationError) as ctx:
            self.element(verification_status=VerificationStatus.VERIFIED).full_clean()
        self.assertIn('notes', ctx.exception.message_dict)

    def test_parent_must_be_in_same_zone(self):
        zone = self.base['zone']
        other_zone = Zone.objects.create(campus=zone.campus, code='CAM', name='Campo', source=zone.source,
                                         source_ref='way/2', geometry=zone.geometry)
        parent = self.element(code='P', geometry=building_polygon())
        parent.save()
        child = self.element(code='C', category='office', parent=parent, zone=other_zone)
        with self.assertRaises(ValidationError):
            child.full_clean()

    def test_unit_in_many_buildings_and_building_with_many_units(self):
        b1, b2 = self.element('B1', geometry=building_polygon()), self.element('B2', geometry=building_polygon(0.002))
        b1.save()
        b2.save()
        faculty = OrganizationalUnit.objects.create(code='FAC', name='Facultad', unit_type=UnitType.FACULTY,
                                                    source=self.base['osm'])
        career = OrganizationalUnit.objects.create(code='CAR', name='Carrera', unit_type=UnitType.CAREER,
                                                   parent=faculty, source=self.base['osm'])
        UnitLocation.objects.create(unit=faculty, element=b1, role=UnitRole.DEANERY)
        UnitLocation.objects.create(unit=faculty, element=b2, role=UnitRole.TEACHING)
        UnitLocation.objects.create(unit=career, element=b1, role=UnitRole.CAREER_OFFICE)
        self.assertEqual(set(faculty.locations.values_list('code', flat=True)), {'B1', 'B2'})
        self.assertEqual(set(b1.units.values_list('code', flat=True)), {'FAC', 'CAR'})
        with self.assertRaises(IntegrityError), transaction.atomic():
            UnitLocation.objects.create(unit=faculty, element=b1, role=UnitRole.DEANERY)

    def test_service_linked_once_per_element(self):
        building = self.element(geometry=building_polygon())
        building.save()
        ElementService.objects.create(element=building, category=self.base['office'])
        with self.assertRaises(IntegrityError), transaction.atomic():
            ElementService.objects.create(element=building, category=self.base['office'])

    def test_path_source_ref_is_unique_per_source(self):
        from ..models import Path, PathType
        Path.objects.create(zone=self.base['zone'], path_type=PathType.PEDESTRIAN, geometry=line(),
                            source=self.base['osm'], source_ref='way/9/1')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Path.objects.create(zone=self.base['zone'], path_type=PathType.PEDESTRIAN,
                                geometry=LineString((-63.19, -17.77), (-63.191, -17.771), srid=4326),
                                source=self.base['osm'], source_ref='way/9/1')
