"""Metadatos de Wikimedia Commons: listado de archivos y licencia por imagen."""
import html
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone
from urllib.parse import urlsplit

from ..models import ALLOWED_IMAGE_LICENSES
from . import http

API_URL = 'https://commons.wikimedia.org/w/api.php'
UPLOAD_HOST = 'upload.wikimedia.org'
INFO_BATCH = 50
ALLOWED_MIME = ('image/jpeg', 'image/png')
EXTMETADATA = 'LicenseShortName|LicenseUrl|Artist|DateTimeOriginal|GPSLatitude|GPSLongitude|Restrictions'
TAG_PATTERN = re.compile(r'<[^>]+>')
DATE_PATTERN = re.compile(r'(\d{4})-(\d{2})-(\d{2})')


@dataclass
class CommonsImage:
    pageid: int
    title: str
    file_url: str
    description_url: str
    width: int
    height: int
    sha1: str
    mime: str
    uploader: str
    author: str
    license: str
    license_url: str
    captured_at: datetime | None
    lat: float | None
    lon: float | None
    restrictions: str

    @property
    def attribution(self):
        return f'{self.author}, {self.license}, via Wikimedia Commons'

    def ineligibility(self):
        """Motivo por el que no se registra, o '' si es registrable."""
        if self.mime not in ALLOWED_MIME:
            return f'formato {self.mime}'
        if self.license not in ALLOWED_IMAGE_LICENSES:
            return f'licencia no permitida ({self.license or "desconocida"})'
        if not self.author:
            return 'sin autor'
        return ''


def _query(params, fetch_json, pause):
    """Recorre la paginación 'continue' de la API de MediaWiki."""
    params = {'action': 'query', 'format': 'json', **params}
    while True:
        data = fetch_json(API_URL, params)
        if 'error' in data:
            raise http.ExternalServiceError(f"Commons: {data['error'].get('info', data['error'])}")
        yield data.get('query', {})
        if 'continue' not in data:
            return
        params = {**params, **data['continue']}
        pause()


def category_files(category, fetch_json=http.fetch_json, pause=lambda: time.sleep(1)):
    """Archivos directos de la categoría (sin subcategorías): {pageid: título}."""
    files = {}
    for query in _query({'list': 'categorymembers', 'cmtitle': f'Category:{category}',
                         'cmtype': 'file', 'cmlimit': 500}, fetch_json, pause):
        files.update({m['pageid']: m['title'] for m in query.get('categorymembers', [])})
    return files


def depicts_files(qid, fetch_json=http.fetch_json, pause=lambda: time.sleep(1)):
    """Archivos con la declaración estructurada 'representa' (P180) = QID."""
    files = {}
    for query in _query({'list': 'search', 'srsearch': f'haswbstatement:P180={qid}',
                         'srnamespace': 6, 'srlimit': 500}, fetch_json, pause):
        files.update({m['pageid']: m['title'] for m in query.get('search', [])})
    return files


def image_infos(pageids, fetch_json=http.fetch_json, pause=lambda: time.sleep(1)):
    """Metadatos normalizados por pageid; las páginas sin imageinfo quedan fuera."""
    infos = {}
    pageids = sorted(set(pageids))
    for start in range(0, len(pageids), INFO_BATCH):
        if start:
            pause()
        batch = pageids[start:start + INFO_BATCH]
        for query in _query({'pageids': '|'.join(map(str, batch)), 'prop': 'imageinfo',
                             'iiprop': 'url|size|sha1|mime|user|extmetadata',
                             'iiextmetadatafilter': EXTMETADATA}, fetch_json, pause):
            for page in query.get('pages', {}).values():
                if page.get('imageinfo'):
                    infos[page['pageid']] = normalize(page)
    return infos


THUMB_PATH = re.compile(r'^/wikipedia/commons/([0-9a-f])/([0-9a-f]{2})/([^/]+)$')


def thumbnail_url(file_url, width_px=None, size=330):
    """Miniatura servida por Commons (sin descargar el original); '' si la URL no es de Commons."""
    parts = urlsplit(file_url or '')
    match = THUMB_PATH.match(parts.path) if parts.scheme == 'https' and parts.netloc == UPLOAD_HOST else None
    if not match:
        return ''
    if width_px and width_px <= size:
        # Commons no amplía: si el original es más chico, se usa tal cual
        return f'https://{UPLOAD_HOST}{parts.path}'
    first, second, name = match.groups()
    return f'https://{UPLOAD_HOST}/wikipedia/commons/thumb/{first}/{second}/{name}/{size}px-{name}'


def _meta(extmetadata, key):
    value = extmetadata.get(key, {}).get('value', '') if isinstance(extmetadata, dict) else ''
    return html.unescape(TAG_PATTERN.sub('', str(value))).strip()


def normalize_license(short_name):
    """'CC BY-SA 4.0' → 'CC-BY-SA-4.0'; 'CC0' → 'CC0-1.0'; dominio público → 'PD'."""
    name = short_name.strip().upper()
    if name.startswith('PUBLIC DOMAIN') or name == 'PD':
        return 'PD'
    if name in ('CC0', 'CC0 1.0'):
        return 'CC0-1.0'
    return re.sub(r'\s+', '-', name)


def _float(value):
    try:
        return float(value)
    except ValueError:
        return None


def _date(value):
    match = DATE_PATTERN.search(value)
    if not match:
        return None
    try:
        return datetime(*map(int, match.groups()), tzinfo=dt_timezone.utc)
    except ValueError:
        return None


def normalize(page):
    info = page['imageinfo'][0]
    meta = info.get('extmetadata', {})
    return CommonsImage(
        pageid=page['pageid'], title=page['title'], file_url=info.get('url', ''),
        description_url=info.get('descriptionurl', ''), width=info.get('width', 0),
        height=info.get('height', 0), sha1=info.get('sha1', ''), mime=info.get('mime', ''),
        uploader=info.get('user', ''), author=_meta(meta, 'Artist')[:300],
        license=normalize_license(_meta(meta, 'LicenseShortName')), license_url=_meta(meta, 'LicenseUrl'),
        captured_at=_date(_meta(meta, 'DateTimeOriginal')),
        lat=_float(_meta(meta, 'GPSLatitude')), lon=_float(_meta(meta, 'GPSLongitude')),
        restrictions=_meta(meta, 'Restrictions'),
    )
