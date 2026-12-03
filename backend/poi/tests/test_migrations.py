"""Migraciones del catálogo."""
from django.contrib.gis.geos import Point
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from .support import LAT, LON, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class MigrationTests(TransactionTestCase):
    """Aplica y revierte 0002 sobre la base de pruebas, nunca sobre DEV."""
    before, after = [('poi', '0001_initial')], [('poi', '0002_catalog')]

    def setUp(self):
        self.executor = MigrationExecutor(connection)
        self.executor.migrate(self.before)
        self.old_apps = self.executor.loader.project_state(self.before).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def _migrate(self, target):
        self.executor.loader.build_graph()
        self.executor.migrate(target)

    def _fetch(self, sql):
        with connection.cursor() as cursor:
            cursor.execute(sql)
            return cursor.fetchall()

    def test_forward_maps_categories_and_backward_restores_them(self):
        OldPoi = self.old_apps.get_model('poi', 'Poi')
        OldPoi.objects.create(name='Plaza', category='Plaza', location=Point(LON, LAT, srid=4326))
        OldPoi.objects.create(name='Iglesia', category='religioso', location=Point(LON, LAT, srid=4326))
        self._migrate(self.after)
        rows = self._fetch('SELECT "NOMBRE", "CATEGORIA", "ESTADO_UBICACION" FROM "POI" ORDER BY "NOMBRE"')
        self.assertEqual(rows, [('Iglesia', 'RELIGIOSO', 'PROVISIONAL'), ('Plaza', 'PLAZA', 'PROVISIONAL')])
        self._migrate(self.before)
        rows = self._fetch('SELECT name, category, verified FROM poi_poi ORDER BY name')
        self.assertEqual(rows, [('Iglesia', 'Religioso', False), ('Plaza', 'Plaza', False)])

    def test_forward_refuses_to_invent_verification(self):
        OldPoi = self.old_apps.get_model('poi', 'Poi')
        OldPoi.objects.create(name='A', category='Plaza', verified=True, location=Point(LON, LAT, srid=4326))
        with self.assertRaises(RuntimeError):
            self._migrate(self.after)
        # La migración fallida no dejó cambios: el dato sigue intacto
        self.assertEqual(self._fetch('SELECT verified FROM poi_poi'), [(True,)])
        OldPoi.objects.all().delete()

    def test_forward_refuses_unknown_categories(self):
        OldPoi = self.old_apps.get_model('poi', 'Poi')
        OldPoi.objects.create(name='A', category='Inventada', location=Point(LON, LAT, srid=4326))
        with self.assertRaises(RuntimeError):
            self._migrate(self.after)
        OldPoi.objects.all().delete()
