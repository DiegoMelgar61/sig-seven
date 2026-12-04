"""Lectura del manifiesto y validación de referencias contra la base y los archivos."""
from django.test import TestCase

from poi.models import CurationStatus

from ..importers.references import ManifestError, load_references, read_manifest
from ..validations.references import check_references
from .support import CatalogFixture, setUpModule, tearDownModule  # noqa: F401 (guardia de red)


class ReferenceTests(TestCase):
    def setUp(self):
        self.fx = CatalogFixture()
        self.addCleanup(self.fx.cleanup)
        self.poi = self.fx.place('Q1', 'Catedral')
        self.ok = self.fx.photo(self.poi, 'Q1', 101, (200, 30, 30))

    def test_loads_references_linked_to_their_poi(self):
        refs = load_references(self.fx.write_manifest())
        self.assertEqual([(r.image_id, r.poi_id, r.qid, r.poi_name) for r in refs],
                         [(self.ok.pk, self.poi.pk, 'Q1', 'Catedral')])
        self.assertEqual(check_references(refs, self.fx.media), {})

    def test_reports_each_problem_without_touching_the_catalog(self):
        pending = self.fx.photo(self.poi, 'Q1', 102, (30, 200, 30), curation_status=CurationStatus.PENDING)
        missing = self.fx.photo(self.poi, 'Q1', 103, (30, 30, 200))
        (self.fx.media / missing.file.name).unlink()
        altered = self.fx.photo(self.poi, 'Q1', 104, (90, 90, 90))
        (self.fx.media / altered.file.name).write_bytes(b'otro contenido')
        wrong_place = self.fx.photo(self.poi, 'Q1', 105, (10, 10, 10))
        rows = self.fx.rows + [dict(self.fx.rows[0], imagen_id=999999)]
        rows[-2] = dict(rows[-2], poi_wikidata='Q2')  # la foto 105 declarada en otro lugar
        problems = check_references(load_references(self.fx.write_manifest(rows)), self.fx.media)
        self.assertNotIn(self.ok.pk, problems)
        self.assertIn('APROBADA', ' '.join(problems[pending.pk]))
        self.assertIn('Falta el archivo', ' '.join(problems[missing.pk]))
        self.assertIn('SHA-256', ' '.join(problems[altered.pk]))
        self.assertIn('Q2', ' '.join(problems[wrong_place.pk]))
        self.assertIn('no existe', ' '.join(problems[999999]))
        pending.refresh_from_db()
        self.assertEqual(pending.curation_status, CurationStatus.PENDING)

    def test_invalid_manifest(self):
        self.fx.manifest.write_text('{"imagen_id": 1}\n', encoding='utf-8')
        with self.assertRaisesMessage(ManifestError, 'faltan'):
            read_manifest(self.fx.manifest)
        self.fx.manifest.write_text('no es json\n', encoding='utf-8')
        with self.assertRaisesMessage(ManifestError, 'JSON'):
            read_manifest(self.fx.manifest)
