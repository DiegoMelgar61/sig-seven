"""Agrupación por lugar, ranking, política de decisión y contrato del resultado."""
from django.test import SimpleTestCase

from ..services.contracts import Decision, Match, Outcome, RecognitionResult, Reference
from ..services.decision import decide
from ..services.ranking import rank_places
from .support import make_experiment, setUpModule, tearDownModule  # noqa: F401 (guardia de red)


def match(image_id, qid, similarity):
    return Match(Reference(image_id=image_id, poi_id=int(qid[1:]), qid=qid, poi_name=f'Lugar {qid}',
                           file=f'{image_id}.jpg', sha256=str(image_id)), similarity)


class RankingTests(SimpleTestCase):
    def test_groups_by_place_and_ranks_by_best_reference(self):
        candidates = rank_places([match(1, 'Q1', 0.9), match(2, 'Q2', 0.7), match(3, 'Q1', 0.4), match(4, 'Q2', 0.6)])
        self.assertEqual([(c.qid, c.similarity, c.references_in_index) for c in candidates],
                         [('Q1', 0.9, 2), ('Q2', 0.7, 2)])
        self.assertEqual([m.reference.image_id for m in candidates[0].supporting], [1, 3])

    def test_many_photos_or_near_duplicates_do_not_win_by_count(self):
        duplicates = [match(i, 'Q2', 0.80) for i in range(10, 30)]  # veinte casi-duplicados
        candidates = rank_places([match(1, 'Q1', 0.82)] + duplicates)
        self.assertEqual(candidates[0].qid, 'Q1')
        self.assertEqual(len(candidates[1].supporting), 3)

    def test_top_k_and_deterministic_ties(self):
        matches = [match(i, f'Q{i}', 0.5) for i in (3, 1, 2)]
        self.assertEqual([c.qid for c in rank_places(matches, top_k=2)], ['Q1', 'Q2'])
        self.assertEqual(len(rank_places(matches, top_k=1)), 1)
        self.assertEqual(rank_places([]), [])


class DecisionTests(SimpleTestCase):
    policy = make_experiment(min_similarity=0.5, min_margin=0.05).policy

    def outcome(self, *scores):
        return decide(rank_places([match(i, f'Q{i}', s) for i, s in enumerate(scores, start=1)]), self.policy)

    def test_three_outcomes(self):
        self.assertEqual(self.outcome(0.9, 0.6).outcome, Outcome.IDENTIFIED)
        self.assertEqual(self.outcome(0.9, 0.88).outcome, Outcome.AMBIGUOUS)
        self.assertEqual(self.outcome(0.3, 0.1).outcome, Outcome.INSUFFICIENT)
        self.assertEqual(self.outcome().outcome, Outcome.INSUFFICIENT)
        self.assertEqual(self.outcome(0.9).outcome, Outcome.IDENTIFIED)
        self.assertTrue(self.outcome(0.9).policy['experimental'])

    def test_result_reports_similarity_not_probability(self):
        candidates = rank_places([match(1, 'Q1', 0.912345)])
        result = RecognitionResult('foto.jpg', 'm', candidates, Decision(Outcome.IDENTIFIED, 'x', {}), {'total': 1.23})
        data = result.to_dict()
        self.assertEqual(data['score_kind'], 'similitud_coseno')
        self.assertIn('No es una probabilidad', data['score_note'])
        self.assertEqual(data['candidates'][0]['similarity'], 0.9123)
        self.assertNotIn('probability', str(data).lower())
        self.assertTrue(data['experimental'])
