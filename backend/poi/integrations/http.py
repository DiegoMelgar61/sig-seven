"""Cliente HTTP mínimo para servicios externos, con reintentos y fallo explícito."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

# Wikimedia y OSM piden un User-Agent identificable; se usa el repositorio, no datos personales
USER_AGENT = 'SIG-SEVEN-catalog/0.1 (+https://github.com/brahiamsinho/sig-seven)'
RETRY_STATUS = {429, 500, 502, 503, 504}


class ExternalServiceError(Exception):
    """Un servicio externo no respondió correctamente tras los reintentos."""


def _retry_delay(error, attempt, backoff):
    # Respeta Retry-After cuando el servidor lo envía
    retry_after = error.headers.get('Retry-After') if getattr(error, 'headers', None) else None
    if retry_after and retry_after.isdigit():
        return min(int(retry_after), 120)
    return backoff * (2 ** attempt)


def _check_host(url, allowed_hosts):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != 'https' or parts.hostname not in allowed_hosts:
        raise ExternalServiceError(f'Destino no permitido: {parts.scheme}://{parts.hostname}')


def fetch_bytes(url, params=None, *, retries=4, backoff=2.0, timeout=60, max_bytes=None, sleep=time.sleep,
                allowed_hosts=None):
    """Descarga bytes; nunca devuelve vacío ante un error: lanza ExternalServiceError.

    Con allowed_hosts se exige HTTPS y se valida el dominio inicial y el final tras redirecciones.
    """
    if params:
        url = f'{url}?{urllib.parse.urlencode(params)}'
    if allowed_hosts:
        _check_host(url, allowed_hosts)
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    last_error = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if allowed_hosts:
                    _check_host(response.geturl(), allowed_hosts)
                data = response.read(max_bytes + 1 if max_bytes else -1)
            if max_bytes and len(data) > max_bytes:
                raise ExternalServiceError(f'Respuesta mayor a {max_bytes} bytes: {url}')
            return data
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUS:
                raise ExternalServiceError(f'HTTP {error.code} en {url}') from error
            last_error = error
            delay = _retry_delay(error, attempt, backoff)
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            delay = backoff * (2 ** attempt)
        if attempt < retries:
            sleep(delay)
    raise ExternalServiceError(f'Sin respuesta válida tras {retries + 1} intentos: {url} ({last_error})')


def fetch_json(url, params=None, **kwargs):
    data = fetch_bytes(url, params, **kwargs)
    try:
        return json.loads(data)
    except ValueError as error:
        raise ExternalServiceError(f'Respuesta no JSON: {url}') from error
