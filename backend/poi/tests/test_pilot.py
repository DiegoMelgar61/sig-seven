"""Lectura del catálogo piloto."""
import tempfile

from django.test import TestCase

from ..importers import pilot
from .support import QID, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class PilotCatalogTests(TestCase):
    def test_pilot_catalog_has_eight_valid_places(self):
        entries = pilot.load_catalog()
        self.assertEqual(len(entries), 8)
        self.assertTrue(all(e.osm for e in entries))

    def test_invalid_catalog_reports_every_problem(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            f.write('{"places": [{"wikidata": "X1", "category": "NADA", "osm": [{"ref": "punto/1"}]},'
                    ' {"wikidata": "Q5", "category": "PLAZA"}, {"wikidata": "Q5", "category": "PLAZA"}]}')
        with self.assertRaises(ValueError) as ctx:
            pilot.load_catalog(f.name)
        for fragment in ('QID inválido', 'categoría desconocida', 'Referencia OSM inválida', 'QID repetidos'):
            self.assertIn(fragment, str(ctx.exception))
