"""Construcción del índice: exclusiones, problemas, caché y reproducibilidad."""
import dataclasses
import hashlib

from django.test import TestCase

from poi.models import PoiImage

from ..importers import index as builder
from ..services.index import VisualIndex
from .support import CatalogFixture, FakeEmbedder, make_experiment, np, setUpModule, tearDownModule  # noqa: F401


class BuildIndexTests(TestCase):
    def setUp(self):
        self.fx = CatalogFixture()
        self.addCleanup(self.fx.cleanup)
        self.red, self.blue = self.fx.place('Q1', 'Roja'), self.fx.place('Q2', 'Azul')
        self.images = [self.fx.photo(self.red, 'Q1', 1, (220, 20, 20)), self.fx.photo(self.red, 'Q1', 2, (200, 40, 30)),
                       self.fx.photo(self.blue, 'Q2', 3, (20, 20, 220))]
        self.experiment = make_experiment()
        self.embedder = FakeEmbedder(self.experiment.model_id)

    def build(self, experiment=None):
        return builder.build(experiment or self.experiment, self.fx.write_manifest(), self.fx.media,
                             self.fx.data_dir, self.embedder)

    def test_second_build_uses_cache_and_is_reproducible(self):
        first, report = self.build()
        self.assertEqual((report['indexed'], report['computed'], report['cached']), (3, 3, 0))
        second, report = self.build()
        self.assertEqual((report['computed'], report['cached'], self.embedder.calls), (0, 3, 3))
        np.testing.assert_array_equal(first.vectors, second.vectors)
        loaded = VisualIndex.load(builder.index_dir(self.experiment, self.fx.data_dir), self.experiment.model_id)
        self.assertEqual([r.image_id for r in loaded.references], [i.pk for i in self.images])
        self.assertEqual(loaded.metadata['experiment_sha256'], self.experiment.config_sha256)

    def test_exclusions_are_configurable_and_recorded(self):
        excluded = dataclasses.replace(self.experiment, exclusions={self.images[1].pk: 'casi duplicada'})
        index, report = self.build(excluded)
        self.assertEqual(len(index), 2)
        self.assertEqual(report['excluded'], {self.images[1].pk: 'casi duplicada'})
        self.assertEqual(index.metadata['excluded'], {str(self.images[1].pk): 'casi duplicada'})

    def test_problems_and_undecodable_files_are_skipped_without_changing_the_catalog(self):
        broken = self.images[2]
        path = self.fx.media / broken.file.name
        path.write_bytes(b'no decodificable')
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        PoiImage.objects.filter(pk=broken.pk).update(sha256=sha)  # coherente con la base, pero ilegible
        self.fx.rows[2]['hash_sha256'] = sha
        before = list(PoiImage.objects.order_by('pk').values_list('curation_status', 'sha256', 'file'))
        index, report = self.build()
        self.assertEqual(len(index), 2)
        self.assertIn('decodificar', report['problems'][broken.pk][0])
        self.assertEqual(list(PoiImage.objects.order_by('pk').values_list('curation_status', 'sha256', 'file')), before)
        self.assertEqual(path.read_bytes(), b'no decodificable')

    def test_changing_the_model_id_uses_a_separate_cache_and_index(self):
        self.build()
        other = dataclasses.replace(self.experiment, preprocessing=dataclasses.replace(
            self.experiment.preprocessing, version=99))
        self.assertNotEqual(builder.cache_dir(other, self.fx.data_dir), builder.cache_dir(self.experiment, self.fx.data_dir))
        self.embedder.model_id = other.model_id
        _, report = self.build(other)
        self.assertEqual(report['computed'], 3)
