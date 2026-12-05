"""Navegación interna: grafo, ajuste a la red, Dijkstra, casos sin ruta, caché y contrato HTTP."""
from django.contrib.gis.geos import LineString
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from ..models import Path, PathType
from ..services import route_network as rn
from ..services import routing
from ..services.graph import Segment, build_graph
from .support import seed_base

ROUTE_URL = '/api/infraestructura/rutas/calcular/'


def seg(path_id, *xy, path_type=PathType.PEDESTRIAN, osm_class='footway'):
    """Tramo sintético en metros; lonlat ficticio proporcional (solo sirve como clave de nodo)."""
    return Segment(path_id, 'MOD', path_type, osm_class, tuple((x / 1e5, y / 1e5) for x, y in xy), tuple(xy))


class GraphTests(SimpleTestCase):
    def test_shared_vertex_connects_and_lengths_are_metric(self):
        g = build_graph([seg(1, (0, 0), (100, 0)), seg(2, (100, 0), (100, 50))])
        self.assertEqual((len(g.edges), g.component_count), (2, 1))
        self.assertEqual(sorted(e.length for e in g.edges), [50.0, 100.0])

    def test_crossing_without_shared_vertex_is_not_connected(self):
        g = build_graph([seg(1, (0, 50), (100, 50)), seg(2, (50, 0), (50, 100))])
        self.assertEqual(g.component_count, 2)

    def test_t_junction_at_interior_vertex_splits_the_segment(self):
        g = build_graph([seg(1, (0, 0), (50, 0), (100, 0)), seg(2, (50, 0), (50, 80))])
        self.assertEqual((len(g.edges), g.component_count), (3, 1))

    def test_near_miss_is_never_joined(self):
        g = build_graph([seg(1, (0, 0), (100, 0)), seg(2, (100.5, 0), (200, 0))])
        self.assertEqual(g.component_count, 2)

    def test_zero_length_segment_is_skipped(self):
        self.assertEqual(build_graph([seg(1, (5, 5), (5, 5))]).edges, [])


class SnapTests(SimpleTestCase):
    def setUp(self):
        self.g = build_graph([seg(1, (0, 0), (100, 0)), seg(2, (0, 8), (100, 8))])

    def test_projection_distance_and_offset(self):
        best = routing.snap_candidates(self.g, (40, -3), 25)[0]
        self.assertAlmostEqual(best.distance, 3)
        self.assertAlmostEqual(best.offset, 40)

    def test_max_distance_excludes(self):
        self.assertEqual(routing.snap_candidates(self.g, (40, -30), 25), [])

    def test_point_between_two_segments_keeps_one_candidate_per_component(self):
        candidates = routing.snap_candidates(self.g, (40, 3), 25)
        self.assertEqual([c.edge.segment.path_id for c in candidates], [1, 2])


class DijkstraTests(SimpleTestCase):
    def route(self, segments, a, b, max_snap=25):
        return routing.find_route(build_graph(segments), a, b, max_snap)

    def test_same_edge_route_and_geometry_ends_at_snapped_points(self):
        r = self.route([seg(1, (0, 0), (100, 0))], (20, 5), (70, -5))
        self.assertEqual(r.status, routing.FOUND)
        self.assertAlmostEqual(r.distance_m, 50)  # el ajuste de 5 m no se suma
        self.assertEqual(r.lonlat[0], r.origin.lonlat)
        self.assertEqual(r.lonlat[-1], r.destination.lonlat)
        self.assertEqual(r.path_ids, [1])

    def test_connected_segments(self):
        r = self.route([seg(1, (0, 0), (100, 0)), seg(2, (100, 0), (100, 100))], (50, 0), (100, 50))
        self.assertAlmostEqual(r.distance_m, 100)
        self.assertEqual(r.path_ids, [1, 2])

    def test_picks_the_shortest_alternative(self):
        square = [seg(1, (0, 0), (100, 0)), seg(2, (100, 0), (100, 100)),
                  seg(3, (0, 0), (0, 300)), seg(4, (0, 300), (100, 300)), seg(5, (100, 300), (100, 100))]
        r = self.route(square, (0, 0), (100, 100))
        self.assertAlmostEqual(r.distance_m, 200)
        self.assertEqual(r.path_ids, [1, 2])

    def test_crossing_is_not_a_shortcut(self):
        r = self.route([seg(1, (0, 50), (100, 50)), seg(2, (50, 0), (50, 100))], (10, 50), (50, 90), max_snap=5)
        self.assertEqual(r.status, routing.DISCONNECTED)

    def test_no_route_statuses(self):
        line = [seg(1, (0, 0), (100, 0))]
        self.assertEqual(self.route(line, (0, 200), (50, 0)).status, routing.ORIGIN_OFF_NETWORK)
        self.assertEqual(self.route(line, (50, 0), (0, 200)).status, routing.DESTINATION_OFF_NETWORK)
        self.assertEqual(self.route([], (0, 0), (1, 1)).status, routing.NO_DATA)


class PlanRouteTests(TestCase):
    """Red real en coordenadas WGS84: P1–P2(escalera) conectados, R1 vial hasta P3 aislado a pie."""

    def setUp(self):
        rn.clear_cache()
        b = seed_base()
        self.add = lambda ref, coords, kind=PathType.PEDESTRIAN, cls='footway': Path.objects.create(
            zone=b['zone'], path_type=kind, osm_class=cls, source=b['osm'], source_ref=ref,
            geometry=LineString(*coords, srid=4326))
        self.p1 = self.add('way/1/1', ((-63.1950, -17.7750), (-63.1940, -17.7750)))
        self.add('way/2/1', ((-63.1940, -17.7750), (-63.1940, -17.7740)), cls='steps')
        self.add('way/3/1', ((-63.1900, -17.7750), (-63.1890, -17.7750)))
        self.add('way/4/1', ((-63.1940, -17.7740), (-63.1900, -17.7750)), kind=PathType.INTERNAL_ROAD, cls='service')
        self.client = APIClient()

    def test_found_route_contract(self):
        data = rn.plan_route((-17.7750, -63.1945), (-17.7745, -63.1940))
        self.assertEqual(data['status'], routing.FOUND)
        self.assertEqual(data['route']['geometry']['type'], 'LineString')
        self.assertEqual(data['route']['geometry']['coordinates'][0], [-63.1945, -17.775])  # [lon, lat]
        self.assertGreater(data['distance_m'], 100)
        self.assertEqual(data['zones'], ['MOD'])

    def test_pedestrian_mode_hints_internal_roads_without_using_them(self):
        data = rn.plan_route((-17.7750, -63.1945), (-17.7750, -63.1895))
        self.assertEqual(data['status'], routing.DISCONNECTED)
        self.assertIsNone(data['route'])
        self.assertTrue(any('vías internas' in w for w in data['warnings']))
        with_roads = rn.plan_route((-17.7750, -63.1945), (-17.7750, -63.1895), rn.TransitOptions(True))
        self.assertEqual(with_roads['status'], routing.FOUND)

    def test_avoid_steps_leaves_destination_off_network(self):
        data = rn.plan_route((-17.7750, -63.1945), (-17.7744, -63.1940), rn.TransitOptions(avoid_steps=True))
        self.assertEqual(data['status'], routing.DESTINATION_OFF_NETWORK)

    def test_cache_is_reused_and_invalidated_when_a_path_changes(self):
        rn.plan_route((-17.7750, -63.1945), (-17.7745, -63.1940))
        self.assertTrue(rn.plan_route((-17.7750, -63.1945), (-17.7745, -63.1940))['timing_ms']['graph_cached'])
        self.p1.geometry = LineString((-63.1950, -17.7751), (-63.1940, -17.7750), srid=4326)
        self.p1.save()
        self.assertFalse(rn.plan_route((-17.7750, -63.1945), (-17.7745, -63.1940))['timing_ms']['graph_cached'])

    def test_api_returns_status_and_never_writes(self):
        body = {'origin': {'lat': -17.7750, 'lon': -63.1945}, 'destination': {'lat': -17.7745, 'lon': -63.1940}}
        with CaptureQueriesContext(connection) as queries:
            response = self.client.post(ROUTE_URL, body, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['status'], routing.FOUND)
        writes = [q['sql'] for q in queries if q['sql'].split()[0].upper() in ('INSERT', 'UPDATE', 'DELETE')]
        self.assertEqual(writes, [])

    def test_api_validates_input(self):
        for body in ({'origin': {'lat': -95, 'lon': 0}, 'destination': {'lat': 0, 'lon': 0}},
                     {'origin': {'lat': 0, 'lon': 0}},
                     {'origin': {'lat': 0, 'lon': 0}, 'destination': {'lat': 0, 'lon': 0}, 'max_snap_m': 500}):
            response = self.client.post(ROUTE_URL, body, format='json')
            self.assertEqual(response.status_code, 400, body)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(ROUTE_URL).status_code, 405)

    def test_non_finite_inputs_are_rejected_before_routing(self):
        self.client.raise_request_exception = False
        origin = {'lat': -17.7750, 'lon': -63.1945}
        destination = {'lat': -17.7745, 'lon': -63.1940}
        for override, field in [
            ({'origin': {**origin, 'lat': 'NaN'}}, 'origin'),
            ({'destination': {**destination, 'lon': 'NaN'}}, 'destination'),
            ({'max_snap_m': 'NaN'}, 'max_snap_m'),
        ]:
            with self.subTest(field=field):
                response = self.client.post(ROUTE_URL, {'origin': origin, 'destination': destination, **override},
                                            format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
