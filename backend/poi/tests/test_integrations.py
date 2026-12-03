"""Cliente HTTP de servicios externos."""
import urllib.error
from unittest import mock

from django.test import TestCase

from ..integrations import http
from .support import setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class HttpTests(TestCase):
    def _ok(self, body):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        return response

    def test_retries_on_429_then_succeeds(self):
        error = urllib.error.HTTPError('u', 429, 'Too Many', {}, None)
        sleeps = []
        with mock.patch('urllib.request.urlopen', side_effect=[error, self._ok(b'{"a": 1}')]):
            self.assertEqual(http.fetch_json('https://x.org', sleep=sleeps.append), {'a': 1})
        self.assertEqual(len(sleeps), 1)

    def test_rate_limit_never_returns_empty(self):
        error = urllib.error.HTTPError('u', 429, 'Too Many', {}, None)
        with mock.patch('urllib.request.urlopen', side_effect=error), self.assertRaises(http.ExternalServiceError):
            http.fetch_json('https://x.org', retries=2, sleep=lambda s: None)

    def test_client_errors_fail_without_retry(self):
        error = urllib.error.HTTPError('u', 404, 'Not Found', {}, None)
        with mock.patch('urllib.request.urlopen', side_effect=error) as urlopen, \
                self.assertRaises(http.ExternalServiceError):
            http.fetch_json('https://x.org', sleep=lambda s: None)
        self.assertEqual(urlopen.call_count, 1)

    def test_oversized_response_is_rejected(self):
        with mock.patch('urllib.request.urlopen', return_value=self._ok(b'x' * 11)), \
                self.assertRaises(http.ExternalServiceError):
            http.fetch_bytes('https://x.org', max_bytes=10)
