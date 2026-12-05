"""Lectura de elementos de OpenStreetMap por identificador explícito (API 0.6)."""
import re
from dataclasses import dataclass, field

from . import http

API_URL = 'https://api.openstreetmap.org/api/0.6'
DATA_LICENSE = 'ODbL-1.0'
REF_PATTERN = re.compile(r'^(node|way|relation)/(\d+)$')


@dataclass
class OsmPlace:
    ref: str
    lat: float
    lon: float
    version: str
    tags: dict = field(default_factory=dict)

    @property
    def name(self):
        return self.tags.get('name', '')

    @property
    def url(self):
        return f'https://www.openstreetmap.org/{self.ref}'


def parse_ref(ref):
    match = REF_PATTERN.match(ref or '')
    if not match:
        raise ValueError(f'Referencia OSM inválida: {ref!r} (se espera node/123, way/123 o relation/123)')
    return match.group(1), int(match.group(2))


def fetch_element(ref, fetch_json=http.fetch_json):
    """Lee el elemento; en vías y relaciones la coordenada es el promedio de sus nodos."""
    kind, element_id = parse_ref(ref)
    suffix = '.json' if kind == 'node' else '/full.json'
    data = fetch_json(f'{API_URL}/{kind}/{element_id}{suffix}')
    elements = data.get('elements', [])
    main = next((e for e in elements if e.get('type') == kind and e.get('id') == element_id), None)
    if main is None:
        raise http.ExternalServiceError(f'OSM no devolvió {ref}')
    if kind == 'node':
        lat, lon = main['lat'], main['lon']
    else:
        # ponytail: centroide simple de nodos; usar PostGIS si hacen falta polígonos reales
        nodes = {e['id']: e for e in elements if e.get('type') == 'node' and 'lat' in e}
        if not nodes:
            raise http.ExternalServiceError(f'OSM {ref} sin nodos con coordenadas')
        lat = sum(n['lat'] for n in nodes.values()) / len(nodes)
        lon = sum(n['lon'] for n in nodes.values()) / len(nodes)
    return OsmPlace(ref=ref, lat=float(lat), lon=float(lon), version=str(main.get('version', '')),
                    tags=main.get('tags', {}))
