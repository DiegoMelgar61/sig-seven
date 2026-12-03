"""Datos y sustitutos compartidos por los tests. Toda respuesta externa es simulada."""
import io
from unittest import mock

from PIL import Image

from ..importers import places
from ..importers.pilot import CatalogEntry
from ..integrations import http
from ..models import Category


QID = 'Q1'
LAT, LON = -17.7840, -63.1820


# Red bloqueada: cualquier llamada real no simulada hace fallar el test
_guards = []


def setUpModule():
    guard = mock.patch('urllib.request.urlopen', side_effect=AssertionError('red bloqueada en tests'))
    guard.start()
    _guards.append(guard)


def tearDownModule():
    _guards.pop().stop()


def wd_entity(qid=QID, lat=LAT, lon=LON, rev=100, label='Lugar', heritage=True):
    claims = {'P625': [{'mainsnak': {'datavalue': {'value': {'latitude': lat, 'longitude': lon}}}}],
              'P373': [{'mainsnak': {'datavalue': {'value': 'Lugar category'}}}]}
    if heritage:
        claims['P1435'] = [{'mainsnak': {'datavalue': {'value': {'id': 'Q2'}}}}]
    return {'id': qid, 'lastrevid': rev, 'labels': {'es': {'value': label}}, 'claims': claims}


def osm_node(node_id, lat, lon, version=1, tags=None):
    return {'elements': [{'type': 'node', 'id': node_id, 'lat': lat, 'lon': lon, 'version': version,
                          'tags': tags or {'name': 'Lugar'}}]}


class FakeApis:
    """Sustituto de http.fetch_json con respuestas en memoria."""

    def __init__(self, entities=None, osm=None):
        self.entities = entities if entities is not None else {QID: wd_entity()}
        self.osm = osm or {}

    def __call__(self, url, params=None):
        if 'wikidata.org' in url:
            ids = params['ids'].split('|')
            return {'entities': {q: self.entities.get(q, {'id': q, 'missing': ''}) for q in ids}}
        if 'openstreetmap.org' in url:
            ref = url.split('/api/0.6/')[1].replace('.json', '')
            if ref not in self.osm:
                raise http.ExternalServiceError(f'HTTP 404 en {url}')
            return self.osm[ref]
        raise AssertionError(f'URL inesperada {url}')


def entry(osm=(), qid=QID, category=Category.MONUMENT):
    return CatalogEntry(qid=qid, category=category, label='Lugar', osm=list(osm))


def run_import(apis, entries=None, apply=True):
    plans = places.build_plan(entries or [entry()], fetch_json=apis)
    if apply:
        places.apply_plan(plans)
    return plans


def commons_page(pageid, sha1, license_name='CC BY-SA 4.0', mime='image/jpeg', artist='<a href="#">Ana</a>'):
    meta = {'LicenseShortName': {'value': license_name}, 'Artist': {'value': artist},
            'DateTimeOriginal': {'value': '2019-05-04 10:00'}, 'GPSLatitude': {'value': str(LAT)},
            'GPSLongitude': {'value': str(LON)}}
    return {'pageid': pageid, 'title': f'File:{pageid}.jpg', 'imageinfo': [{
        'url': f'https://upload.wikimedia.org/{pageid}.jpg', 'descriptionurl': f'https://commons.wikimedia.org/{pageid}',
        'width': 2000, 'height': 1500, 'sha1': sha1, 'mime': mime, 'user': 'Uploader', 'extmetadata': meta}]}


class FakeCommons:
    def __init__(self, pages):
        self.pages = {p['pageid']: p for p in pages}

    def __call__(self, url, params=None):
        if params.get('list') == 'search':
            return {'query': {'search': [{'pageid': i, 'title': p['title']} for i, p in self.pages.items()]}}
        if params.get('list') == 'categorymembers':
            return {'query': {'categorymembers': []}}
        ids = map(int, params['pageids'].split('|'))
        return {'query': {'pages': {str(i): self.pages[i] for i in ids}}}


def png_bytes(color=(200, 30, 30), size=(64, 48)):
    buffer = io.BytesIO()
    Image.new('RGB', size, color).save(buffer, 'PNG')
    return buffer.getvalue()
