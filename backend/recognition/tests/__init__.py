"""Tests del motor visual. Se ejecutan en la imagen vision (numpy y PyTorch)."""
import unittest

try:
    import numpy  # noqa: F401
except ImportError as error:  # imagen web: se omiten en lugar de fallar
    raise unittest.SkipTest('Requiere la imagen vision: docker compose --profile vision run --rm vision ...') from error
