"""Esquema y restricciones de los modelos."""
from django.contrib.gis.geos import Point
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from ..models import Category, CurationStatus, HeritageStatus, ImageOrigin, ImagePurpose, LocationStatus, MatchMethod, Poi, PoiImage, PoiSource, SourceKind, VerificationMethod
from ..validations import integrity
from .support import LAT, LON, QID, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class SchemaTests(TestCase):
    def test_tables_and_columns_are_spanish_uppercase(self):
        with connection.cursor() as cursor:
            tables = connection.introspection.table_names(cursor)
            for table in ('POI', 'POI_FUENTE', 'POI_IMAGEN'):
                self.assertIn(table, tables)
                columns = [c.name for c in connection.introspection.get_table_description(cursor, table)]
                self.assertEqual([c for c in columns if c != 'id' and c != c.upper()], [], table)
            self.assertNotIn('poi_poi', tables)
            poi_columns = [c.name for c in connection.introspection.get_table_description(cursor, 'POI')]
        self.assertNotIn('verified', poi_columns)
        self.assertIn('UBICACION', poi_columns)

    def test_named_constraints_and_index_exist(self):
        with connection.cursor() as cursor:
            names = set()
            for table in ('POI', 'POI_FUENTE', 'POI_IMAGEN'):
                names |= set(connection.introspection.get_constraints(cursor, table))
        expected = {'CK_POI_UBICACION_VERIFICADA', 'CK_POI_GPS_CON_PRECISION', 'CK_POI_PRECISION_POSITIVA',
                    'CK_POI_PATRIMONIO_OFICIAL', 'UQ_POI_FUENTE_FUENTE_ID_EXTERNO', 'CK_POI_IMAGEN_FINALIDAD_POI',
                    'CK_POI_IMAGEN_RECHAZO_MOTIVO', 'CK_POI_IMAGEN_COMMONS_PAGEID',
                    'CK_POI_IMAGEN_APROBADA_ATRIBUCION', 'UQ_POI_IMAGEN_COMMONS_PAGEID',
                    'UQ_POI_IMAGEN_HASH_SHA256', 'UQ_POI_IMAGEN_HASH_SHA1_ORIGEN', 'IX_POI_IMAGEN_POI_FINALIDAD'}
        self.assertEqual(expected - names, set())

    def test_verified_location_requires_method_and_date(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Poi.objects.create(name='A', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326),
                               location_status=LocationStatus.VERIFIED)

    def test_gps_verification_requires_accuracy(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Poi.objects.create(name='A', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326),
                               location_status=LocationStatus.VERIFIED, location_verified_at=timezone.now(),
                               location_verification_method=VerificationMethod.FIELD_GPS)

    def test_remaining_constraints_reject_inconsistent_rows(self):
        poi = Poi.objects.create(name='A', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326))
        source = {'poi': poi, 'source': SourceKind.WIKIDATA, 'external_id': QID, 'source_url': 'https://x.org',
                  'match_method': MatchMethod.DIRECT_ID, 'retrieved_at': timezone.now(), 'data_license': 'CC0-1.0'}
        PoiSource.objects.create(**source)
        image = {'poi': poi, 'purpose': ImagePurpose.REFERENCE, 'origin': ImageOrigin.COMMONS, 'author': 'Ana',
                 'attribution': 'Ana', 'license': 'CC-BY-4.0', 'commons_pageid': 1, 'sha256': 'f' * 64}
        PoiImage.objects.create(**image)
        invalid = {
            'UQ_POI_FUENTE_FUENTE_ID_EXTERNO': lambda: PoiSource.objects.create(**source),
            'UQ_POI_IMAGEN_COMMONS_PAGEID': lambda: PoiImage.objects.create(**image | {'sha256': None}),
            'UQ_POI_IMAGEN_HASH_SHA256': lambda: PoiImage.objects.create(**image | {'commons_pageid': 2}),
            'CK_POI_IMAGEN_COMMONS_PAGEID': lambda: PoiImage.objects.create(
                **image | {'commons_pageid': None, 'sha256': None}),
            'CK_POI_IMAGEN_RECHAZO_MOTIVO': lambda: PoiImage.objects.create(
                **image | {'commons_pageid': 3, 'sha256': None, 'curation_status': CurationStatus.REJECTED}),
            'CK_POI_PRECISION_POSITIVA': lambda: Poi.objects.filter(pk=poi.pk).update(location_accuracy_m=0),
            'CK_POI_PATRIMONIO_OFICIAL': lambda: Poi.objects.filter(pk=poi.pk).update(
                heritage_status=HeritageStatus.OFFICIAL),
        }
        for name, operation in invalid.items():
            with self.subTest(name), self.assertRaisesMessage(IntegrityError, name), transaction.atomic():
                operation()

    def test_postgis_is_reachable(self):
        self.assertIn('POSTGIS=', integrity.check_postgis())
