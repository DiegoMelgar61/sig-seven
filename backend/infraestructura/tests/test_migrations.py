"""La migración inicial se aplica y revierte sobre la base de pruebas sin tocar tablas históricas."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

NEW_TABLES = {'FUENTE_DATOS', 'SEDE', 'ZONA', 'CATEGORIA', 'ELEMENTO_ESPACIAL', 'UNIDAD_ORGANIZACIONAL',
              'UBICACION_UNIDAD', 'ELEMENTO_SERVICIO', 'SENDERO'}
HISTORICAL = {'POI', 'POI_FUENTE', 'POI_IMAGEN'}


class MigrationTests(TransactionTestCase):
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_rollback_removes_only_new_tables(self):
        executor = MigrationExecutor(connection)
        executor.migrate([('infraestructura', None)])
        tables = set(connection.introspection.table_names())
        self.assertFalse(NEW_TABLES & tables)
        self.assertTrue(HISTORICAL <= tables)
        executor.loader.build_graph()
        executor.migrate([('infraestructura', '0001_initial')])
        self.assertTrue(NEW_TABLES <= set(connection.introspection.table_names()))
