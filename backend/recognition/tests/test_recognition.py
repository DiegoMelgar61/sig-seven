"""Operación de reconocimiento de punta a punta con un modelo simulado."""
import tempfile
from pathlib import Path

from django.test import TestCase

from ..importers import index as builder
from ..services.contracts import Outcome
from ..services.images import InvalidImageError
from ..services.recognition import recognize
from .support import CatalogFixture, FakeEmbedder, make_experiment, save_image, setUpModule, tearDownModule  # noqa: F401


class RecognitionTests(TestCase):
    def setUp(self):
        self.fx = CatalogFixture()
        self.addCleanup(self.fx.cleanup)
        red, blue = self.fx.place('Q1', 'Roja'), self.fx.place('Q2', 'Azul')
        self.fx.photo(red, 'Q1', 1, (220, 20, 20))
        self.fx.photo(blue, 'Q2', 2, (20, 20, 220))
        self.experiment = make_experiment(min_similarity=0.5, min_margin=0.0001)
        self.embedder = FakeEmbedder(self.experiment.model_id)
        self.index, _ = builder.build(self.experiment, self.fx.write_manifest(), self.fx.media, self.fx.data_dir,
                                      self.embedder)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.query = save_image(Path(self._tmp.name) / 'consulta.png', (210, 30, 25), size=(500, 400))

    def test_returns_ranked_candidates_with_traceability_and_timings(self):
        result = recognize(self.query, self.index, self.embedder, self.experiment, top_k=2)
        data = result.to_dict()
        self.assertEqual([c['qid'] for c in data['candidates']], ['Q1', 'Q2'])
        self.assertGreater(data['candidates'][0]['similarity'], data['candidates'][1]['similarity'])
        self.assertEqual(data['candidates'][0]['supporting_references'][0]['commons_pageid'], 1)
        self.assertEqual(data['model_id'], self.experiment.model_id)
        self.assertEqual(data['decision']['outcome'], Outcome.IDENTIFIED)
        self.assertEqual(set(data['timings_ms']), {'load_preprocess', 'embed', 'search', 'rank', 'total'})
        self.assertEqual(len(recognize(self.query, self.index, self.embedder, self.experiment, top_k=1).candidates), 1)

    def test_query_photo_is_not_cached(self):
        cached = set(builder.cache_dir(self.experiment, self.fx.data_dir).iterdir())
        recognize(self.query, self.index, self.embedder, self.experiment)
        self.assertEqual(set(builder.cache_dir(self.experiment, self.fx.data_dir).iterdir()), cached)

    def test_errors(self):
        with self.assertRaises(InvalidImageError):
            recognize(Path(self._tmp.name) / 'falta.jpg', self.index, self.embedder, self.experiment)
        self.embedder.model_id = 'otro-modelo'
        with self.assertRaisesMessage(ValueError, 'otro-modelo'):
            recognize(self.query, self.index, self.embedder, self.experiment)
