"""Diagnóstico de conectividad: detecta cortes sin repararlos."""
from django.test import SimpleTestCase

from ..services.network import diagnose


class NetworkTests(SimpleTestCase):
    def test_components_and_dangling_ends(self):
        result = diagnose([
            ('a', [(0, 0), (1, 0)]),
            ('b', [(1, 0), (2, 0)]),
            ('c', [(1, 0), (1, 1)]),   # cruce en T sobre el vértice compartido
            ('d', [(5, 5), (6, 5)]),   # aislado
        ])
        self.assertEqual(result['components'], 2)
        self.assertEqual(result['component_sizes'], [3, 1])
        self.assertEqual(result['isolated_ids'], ['d'])
        self.assertEqual(result['dangling_ends'], 5)

    def test_crossing_without_shared_vertex_is_not_connected(self):
        result = diagnose([('a', [(0, 0), (2, 2)]), ('b', [(0, 2), (2, 0)])])
        self.assertEqual(result['components'], 2)
