"""Dobles y datos compartidos por los tests del motor visual. Sin red ni modelo real."""
import dataclasses
import hashlib
import json
import tempfile
from pathlib import Path
from unittest import mock

import numpy as np
from django.contrib.gis.geos import Point
from django.utils import timezone
from PIL import Image

from poi.models import (Category, CurationStatus, ImageOrigin, ImagePurpose, MatchMethod, MatchStatus, Poi, PoiImage,
                        PoiSource, SourceKind)

from ..services import experiment as experiments

_guards = []


def setUpModule():
    guard = mock.patch('urllib.request.urlopen', side_effect=AssertionError('red bloqueada en tests'))
    guard.start()
    _guards.append(guard)


def tearDownModule():
    _guards.pop().stop()


def make_experiment(**policy):
    experiment = experiments.load()
    if policy:
        experiment = dataclasses.replace(experiment, policy=dataclasses.replace(experiment.policy, **policy))
    return experiment


def save_image(path, color=(200, 30, 30), size=(320, 240), fmt=None, exif=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new('RGB', size, color)
    # Una franja oscura distinta por color evita que imágenes de un tono sean idénticas
    image.paste((color[2], color[0], color[1]), (0, 0, size[0] // 3, size[1]))
    kwargs = {'exif': exif} if exif is not None else {}
    image.save(path, fmt or ('JPEG' if path.suffix == '.jpg' else 'PNG'), **kwargs)
    return path


class FakeEmbedder:
    """Embedding determinista de 12 dimensiones: medias por canal en cuatro cuadrantes, normalizado."""

    dim = 12

    def __init__(self, model_id):
        self.model_id = model_id
        self.calls = 0

    def embed(self, arrays):
        self.calls += len(arrays)
        out = []
        for array in arrays:
            h, w = array.shape[1] // 2, array.shape[2] // 2
            quads = [array[:, :h, :w], array[:, :h, w:], array[:, h:, :w], array[:, h:, w:]]
            vector = np.concatenate([q.mean(axis=(1, 2)) for q in quads]).astype(np.float32) + 3.0
            out.append(vector / np.linalg.norm(vector))
        return np.stack(out)


class CatalogFixture:
    """Lugares, fotos aprobadas y manifiesto en un MEDIA_ROOT temporal."""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.media = self.root / 'media'
        self.data_dir = self.root / 'data'
        self.manifest = self.root / 'manifest.jsonl'
        self.rows = []

    def cleanup(self):
        self._tmp.cleanup()

    def place(self, qid, name):
        poi = Poi.objects.create(name=name, category=Category.MONUMENT, location=Point(-63.18, -17.78, srid=4326))
        PoiSource.objects.create(poi=poi, source=SourceKind.WIKIDATA, external_id=qid,
                                 match_method=MatchMethod.DIRECT_ID, match_status=MatchStatus.CONFIRMED,
                                 source_url=f'https://www.wikidata.org/wiki/{qid}', retrieved_at=timezone.now(),
                                 data_license='CC0-1.0')
        return poi

    def photo(self, poi, qid, pageid, color, **overrides):
        relative = f'catalog/poi_{poi.pk}/{pageid}.jpg'
        path = save_image(self.media / relative, color)
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        fields = {'poi': poi, 'purpose': ImagePurpose.REFERENCE, 'origin': ImageOrigin.COMMONS, 'author': 'Ana',
                  'attribution': 'Ana', 'license': 'CC-BY-4.0', 'commons_pageid': pageid,
                  'source_title': f'File:{pageid}.jpg', 'curation_status': CurationStatus.APPROVED,
                  'sha256': sha256, 'file': relative}
        image = PoiImage.objects.create(**(fields | overrides))
        self.rows.append({'imagen_id': image.pk, 'poi_wikidata': qid, 'poi_nombre': poi.name, 'archivo': relative,
                          'hash_sha256': sha256, 'commons_pageid': pageid, 'licencia': image.license,
                          'finalidad': image.purpose, 'estado_curacion': image.curation_status})
        return image

    def write_manifest(self, rows=None):
        lines = [json.dumps(r, ensure_ascii=False) for r in (self.rows if rows is None else rows)]
        self.manifest.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return self.manifest
