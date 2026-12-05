"""Cálculos geográficos: rumbo y distancia."""
from django.test import TestCase

from ..services.geo import bearing, distance_m
from .support import LAT, LON, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class BearingTests(TestCase):
    def test_cardinal_directions(self):
        self.assertAlmostEqual(bearing(0, 0, 1, 0), 0, places=3)      # norte
        self.assertAlmostEqual(bearing(0, 0, 0, 1), 90, places=3)     # este
        self.assertAlmostEqual(bearing(0, 0, -1, 0), 180, places=3)   # sur
        self.assertAlmostEqual(bearing(0, 0, 0, -1), 270, places=3)   # oeste


class GeoTests(TestCase):
    def test_distance_known_values(self):
        # 0,001° de latitud ≈ 111,2 m
        self.assertAlmostEqual(distance_m(0, 0, 0.001, 0), 111.2, delta=0.2)
        self.assertEqual(distance_m(LAT, LON, LAT, LON), 0)
