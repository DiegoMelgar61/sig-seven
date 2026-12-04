"""Banco de evaluación: manifiesto, contaminación, ejecución, métricas, umbrales y calidad de referencias."""
import csv
import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from poi.services.image_hash import dhash

from ..importers import evaluation as manifests
from ..integrations import dinov2
from ..services import experiment as experiments
from ..services import metrics
from ..services.contracts import EvaluationCategory, EvaluationSplit, Reference
from ..services.evaluation import run, save_run
from ..services.images import load_image
from ..services.index import VisualIndex
from ..services.preprocessing import load_and_preprocess
from ..services.reference_quality import analyze
from ..validations.evaluation import check_evaluation
from .support import FakeEmbedder, make_experiment, np, save_image, setUpModule, tearDownModule  # noqa: F401

RED, BLUE = (220, 20, 20), (20, 20, 220)


class EvaluationBench(SimpleTestCase):
    """Índice de dos lugares (rojo Q1, azul Q2) y una carpeta de evaluación temporal."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.eval_dir = self.root / 'evaluation'
        self.experiment = make_experiment(min_similarity=0.9, min_margin=0.0001)
        self.embedder = FakeEmbedder(self.experiment.model_id)
        refs, arrays = [], []
        for image_id, (qid, color) in enumerate([('Q1', RED), ('Q2', BLUE)], start=1):
            path = save_image(self.root / 'refs' / f'{image_id}.jpg', color)
            refs.append(Reference(image_id=image_id, poi_id=image_id, qid=qid, poi_name=f'Lugar {qid}',
                                  file=path.name, sha256=manifests.file_hashes(path)[0]))
            arrays.append(load_and_preprocess(path, self.experiment.preprocessing))
        self.ref_paths = [self.root / 'refs' / '1.jpg', self.root / 'refs' / '2.jpg']
        self.index = VisualIndex(self.embedder.embed(arrays), refs, self.experiment.model_id)

    def draft(self, rows):
        self.eval_dir.mkdir(parents=True, exist_ok=True)
        with open(self.eval_dir / manifests.DRAFT_NAME, 'w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, manifests.DRAFT_COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow({'source': 'campo propio', 'authorization': 'autor del proyecto'} | row)
        return self.eval_dir / manifests.DRAFT_NAME

    def photo(self, name, color, size=(400, 300)):
        return save_image(self.eval_dir / name, color, size=size)

    def photos(self, *rows):
        photos, errors = manifests.prepare_manifest(self.draft(rows), self.eval_dir)
        self.assertEqual(errors, [])
        return photos

    def check(self, photos):
        return check_evaluation(photos, self.eval_dir, {'Q1', 'Q2'}, {r.sha256 for r in self.index.references},
                                {r.image_id: dhash(load_image(p)) for r, p in zip(self.index.references, self.ref_paths)})


class ManifestTests(EvaluationBench):
    def test_prepare_freezes_hashes_and_round_trips(self):
        self.photo('a.jpg', (200, 40, 40))
        photos = self.photos({'photo_id': 'e1', 'file': 'a.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA',
                              'qid': 'Q1', 'tags': 'placa; distancia'})
        self.assertEqual((len(photos[0].sha256), len(photos[0].perceptual_hash)), (64, 16))
        self.assertEqual(photos[0].tags, ('placa', 'distancia'))
        manifests.write_manifest(photos, self.eval_dir / manifests.MANIFEST_NAME)
        self.assertEqual(manifests.read_manifest(self.eval_dir / manifests.MANIFEST_NAME), photos)

    def test_invalid_rows_missing_files_and_location_fields(self):
        self.photo('a.jpg', RED)
        (self.eval_dir / 'roto.jpg').write_bytes(b'no es imagen')
        photos, errors = manifests.prepare_manifest(self.draft([
            {'photo_id': 'e1', 'file': 'a.jpg', 'category': 'OTRA', 'split': 'PRUEBA'},
            {'photo_id': 'e2', 'file': 'falta.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA', 'qid': 'Q1'},
            {'photo_id': 'e3', 'file': 'roto.jpg', 'category': 'CONOCIDO', 'split': 'VALIDACION', 'qid': 'Q1'},
        ]), self.eval_dir)
        self.assertEqual((photos, len(errors)), ([], 3))
        (self.eval_dir / manifests.DRAFT_NAME).write_text('photo_id,file,lat\n', encoding='utf-8')
        with self.assertRaisesMessage(manifests.EvaluationManifestError, 'ubicación'):
            manifests.prepare_manifest(self.eval_dir / manifests.DRAFT_NAME, self.eval_dir)
        (self.eval_dir / 'm.jsonl').write_text('{"photo_id": "x"}\n', encoding='utf-8')
        with self.assertRaisesMessage(manifests.EvaluationManifestError, 'falta el campo'):
            manifests.read_manifest(self.eval_dir / 'm.jsonl')


class ContaminationTests(EvaluationBench):
    def test_detects_copies_duplicates_near_duplicates_and_bad_metadata(self):
        (self.eval_dir).mkdir(parents=True)
        (self.eval_dir / 'copia.jpg').write_bytes(self.ref_paths[0].read_bytes())
        self.ref_paths_resized = load_image(self.ref_paths[1]).resize((160, 120))
        self.ref_paths_resized.save(self.eval_dir / 'reescalada.jpg', quality=70)
        self.photo('val.jpg', (120, 200, 40))
        (self.eval_dir / 'dup.jpg').write_bytes((self.eval_dir / 'val.jpg').read_bytes())
        self.photo('test.jpg', (121, 199, 41))
        photos = self.photos(
            {'photo_id': 'copia', 'file': 'copia.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA', 'qid': 'Q1'},
            {'photo_id': 'resc', 'file': 'reescalada.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA', 'qid': 'Q2'},
            {'photo_id': 'val', 'file': 'val.jpg', 'category': 'FUERA_CATALOGO', 'split': 'VALIDACION'},
            {'photo_id': 'dup', 'file': 'dup.jpg', 'category': 'FUERA_CATALOGO', 'split': 'VALIDACION'},
            {'photo_id': 'test', 'file': 'test.jpg', 'category': 'FUERA_CATALOGO', 'split': 'PRUEBA'},
        )
        photos.append(dataclasses.replace(photos[2], photo_id='malo', qid='Q9', category=EvaluationCategory.KNOWN,
                                          tags=('inventada',), source=''))
        errors, flags = self.check(photos)
        self.assertIn('Copia exacta', ' '.join(errors['copia']))
        self.assertIn('Duplicado exacto de val', ' '.join(errors['dup']))
        # Las fotos sintéticas comparten estructura: el dHash es grueso y marca ambas referencias
        self.assertIn('Posible casi-duplicado de referencia', ' '.join(flags['resc']))
        self.assertIn('VALIDACION val', ' '.join(flags['test']))
        bad = ' '.join(errors['malo'])
        for expected in ('Q9', 'inventada', 'autorización'):
            self.assertIn(expected, bad)
        self.assertNotIn('val', errors)

    def test_changed_file_and_unsafe_paths_are_errors(self):
        self.photo('a.jpg', RED)
        photo = self.photos({'photo_id': 'e1', 'file': 'a.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA',
                             'qid': 'Q1'})[0]
        self.photo('a.jpg', (10, 200, 10))
        unsafe = dataclasses.replace(photo, photo_id='e2', file='../refs/1.jpg')
        errors, _ = self.check([photo, unsafe])
        self.assertIn('archivo cambiado', errors['e1'][0])
        self.assertIn('relativa', errors['e2'][0])


class RunAndMetricsTests(EvaluationBench):
    def setUp(self):
        super().setUp()
        for name, color in (('k1.jpg', (215, 25, 22)), ('k2.jpg', (25, 22, 210)), ('k3.jpg', (25, 22, 212)),
                            ('u1.jpg', (128, 128, 128))):
            self.photo(name, color)
        (self.eval_dir / 'roto.jpg').write_bytes(b'no decodificable')
        rows = [{'photo_id': 'k1', 'file': 'k1.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA', 'qid': 'Q1'},
                # k2 es azul pero se declara Q1: un error de reconocimiento conocido
                {'photo_id': 'k2', 'file': 'k2.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA', 'qid': 'Q1',
                 'tags': 'placa'},
                {'photo_id': 'k3', 'file': 'k3.jpg', 'category': 'CONOCIDO', 'split': 'VALIDACION', 'qid': 'Q2'},
                {'photo_id': 'u1', 'file': 'u1.jpg', 'category': 'FUERA_CATALOGO', 'split': 'PRUEBA',
                 'place_label': 'Cine Center'}]
        self.photos_list = self.photos(*rows)
        broken = manifests.EvaluationPhoto(photo_id='roto', file='roto.jpg', category=EvaluationCategory.KNOWN,
                                           split=EvaluationSplit.TEST, qid='Q1', source='x', authorization='x')
        self.photos_list.append(dataclasses.replace(broken, sha256=manifests.file_hashes(self.ref_paths[0])[0]))

    def evaluate(self, experiment=None, derivative_similarity=1.01):
        # Con colores lisos todo supera 0,95; la alerta de derivado se prueba aparte
        return run(self.photos_list, self.eval_dir, self.index, self.embedder, experiment or self.experiment,
                   derivative_similarity=derivative_similarity)

    def test_rows_metrics_confusion_and_errors(self):
        rows = {r['photo_id']: r for r in self.evaluate()}
        self.assertIn('decodificar', rows['roto']['error'])
        self.assertEqual(rows['k1']['top_qids'][0], 'Q1')
        self.assertTrue(rows['k1']['correct_top1'])
        self.assertFalse(rows['k2']['correct_top1'])
        summary = metrics.summarize([r for r in rows.values() if r['split'] == 'PRUEBA'])
        known = summary['known']
        self.assertEqual((known['top1']['k'], known['top1']['n']), (1, 2))
        self.assertEqual((known['top3']['k'], known['top3']['n']), (2, 2))  # con 2 lugares, Q1 siempre está en el top-3
        self.assertEqual(known['confusion']['Q1'].get('Q2', 0) + known['confusion']['Q1'].get('Q1', 0)
                         + sum(v for k, v in known['confusion']['Q1'].items() if k not in ('Q1', 'Q2')), 2)
        self.assertEqual(known['top1_by_tag']['placa']['k'], 0)
        self.assertEqual(summary['photos'], {'total': 4, 'usable': 3, 'with_error': 1, 'flagged': 0})
        unknown = summary['out_of_catalog']
        self.assertEqual(unknown['false_identification']['n'], 1)
        self.assertEqual(unknown['false_identification']['k'] + unknown['rejected']['k'] + unknown['ambiguous']['k'], 1)
        self.assertIsNotNone(summary['time_ms']['median'])

    def test_false_positive_of_unknown_is_counted(self):
        lenient = dataclasses.replace(self.experiment, policy=dataclasses.replace(self.experiment.policy,
                                                                                  min_similarity=-1.0, min_margin=0.0))
        rows = self.evaluate(lenient)
        unknown = [r for r in rows if r['photo_id'] == 'u1'][0]
        self.assertTrue(unknown['false_identification'])
        self.assertEqual(metrics.summarize([unknown])['out_of_catalog']['false_identification']['k'], 1)

    def test_runs_are_reproducible_and_saved_with_metadata(self):
        strip = lambda rows: [{k: v for k, v in r.items() if k != 'time_ms'} for r in rows]  # noqa: E731
        first, second = self.evaluate(), self.evaluate()
        self.assertEqual(strip(first), strip(second))
        out = save_run(self.root / 'run', first, metrics.summarize(first), {'model_id': self.experiment.model_id})
        self.assertEqual(len((out / 'results.jsonl').read_text(encoding='utf-8').splitlines()), len(first))
        self.assertEqual(json.loads((out / 'summary.json').read_text(encoding='utf-8'))['model_id'],
                         self.experiment.model_id)

    def test_near_identical_similarity_is_flagged_as_possible_derivative(self):
        rows = {r['photo_id']: r for r in self.evaluate(derivative_similarity=0.95)}
        self.assertIn('posible derivado', ' '.join(rows['k1']['flags']))
        self.assertEqual(metrics.summarize([rows['k1']])['photos']['flagged'], 1)

    def test_flagged_rows_are_excluded_unless_requested(self):
        rows = self.evaluate()
        for row in rows:
            if row['photo_id'] == 'k1':
                row['flags'] = ['posible derivado']
        test_rows = [r for r in rows if r['split'] == 'PRUEBA']
        self.assertEqual(metrics.summarize(test_rows)['known']['top1']['n'], 1)
        self.assertEqual(metrics.summarize(test_rows, include_flagged=True)['known']['top1']['n'], 2)

    def test_threshold_sweep_only_accepts_validation(self):
        rows = self.evaluate()
        with self.assertRaisesMessage(ValueError, 'VALIDACION'):
            metrics.sweep_thresholds(rows, [0.5], [0.0])
        table = metrics.sweep_thresholds([r for r in rows if r['split'] == 'VALIDACION'], [0.0, 1.01], [0.0])
        self.assertEqual([t['known_accepted']['k'] for t in table], [1, 0])


class MetricHelpersTests(SimpleTestCase):
    def test_wilson_interval_and_empty_sets(self):
        self.assertEqual(metrics.proportion(0, 0), {'k': 0, 'n': 0, 'rate': None, 'ci95': None})
        five = metrics.proportion(5, 5)
        self.assertEqual(five['rate'], 1.0)
        self.assertLess(five['ci95'][0], 0.6)  # 5 de 5 no permite afirmar más de ~57 %
        self.assertEqual(metrics.summarize([])['known']['top1']['rate'], None)
        self.assertEqual(metrics.summarize([])['time_ms'], {'mean': None, 'median': None})


class ExclusionsAndQualityTests(SimpleTestCase):
    def test_temporary_exclusions_get_their_own_name_and_hash(self):
        base = make_experiment()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.json'
            path.write_text(json.dumps({'name': 'prueba_x', 'exclusions': [{'image_id': 7, 'reason': 'r'}]}),
                            encoding='utf-8')
            overlay = experiments.with_exclusions(base, path)
            self.assertEqual((overlay.name, overlay.exclusions[7], overlay.model_id), ('prueba_x', 'r', base.model_id))
            self.assertNotEqual(overlay.config_sha256, base.config_sha256)
            path.write_text(json.dumps({'name': 'base', 'exclusions': []}), encoding='utf-8')
            with self.assertRaises(ValueError):
                experiments.with_exclusions(base, path)

    def test_reference_quality_flags_isolated_confusable_and_near_duplicates(self):
        def ref(i, qid):
            return Reference(image_id=i, poi_id=1, qid=qid, poi_name=qid, file='', sha256=str(i))
        vectors = np.asarray([[1, 0, 0], [0.999, 0.04, 0], [0, 1, 0], [0.3, 0.95, 0]], dtype=np.float32)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        index = VisualIndex(vectors, [ref(1, 'A'), ref(2, 'A'), ref(3, 'A'), ref(4, 'B')], 'm')
        rows, places = analyze(index, {})
        by_id = {r['image_id']: r for r in rows}
        self.assertIn('casi_duplicada', by_id[1]['review_reasons'])
        self.assertIn('aislada', by_id[3]['review_reasons'])
        self.assertTrue(any(r.startswith('confundible') for r in by_id[3]['review_reasons']))
        self.assertIn('pocas_referencias', places[0]['notes'])


@unittest.skipUnless(dinov2.weights_path(make_experiment().model, settings.RECOGNITION_DATA_DIR).is_file(),
                     'Pesos no descargados: ejecutar fetch_visual_model')
class RealModelEvaluationTests(EvaluationBench):
    def test_evaluation_runs_with_the_real_model(self):
        real = dinov2.Dinov2Embedder(self.experiment, settings.RECOGNITION_DATA_DIR)
        refs = [load_and_preprocess(p, self.experiment.preprocessing) for p in self.ref_paths]
        index = VisualIndex(real.embed(refs), self.index.references, real.model_id)
        self.photo('k.jpg', (210, 30, 25))
        photos = self.photos({'photo_id': 'k', 'file': 'k.jpg', 'category': 'CONOCIDO', 'split': 'PRUEBA',
                              'qid': 'Q1'})
        row = run(photos, self.eval_dir, index, real, self.experiment)[0]
        self.assertIsNone(row['error'])
        self.assertEqual(len(row['top_qids']), 2)
        self.assertTrue(-1.0 <= row['top1_similarity'] <= 1.0)
