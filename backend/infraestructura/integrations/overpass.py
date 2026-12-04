"""Descarga de infraestructura OSM (Overpass API) y conversión a GeoJSON, sin escribir en la base.

Usa el cliente HTTP compartido de poi.integrations.http (R05). La consulta pide los objetos con
etiquetas de infraestructura dentro de la extensión de cada zona; el recorte por polígono de zona
lo hace el importador, que es quien decide qué se incorpora.
"""
import json

from django.contrib.gis.geos import LinearRing, LineString, MultiLineString, MultiPolygon, Point, Polygon

from poi.integrations import http

OVERPASS_URL = 'https://overpass-api.de/api/interpreter'
OVERPASS_HOSTS = {'overpass-api.de'}
LICENSE = 'ODbL 1.0 — © colaboradores de OpenStreetMap'
# Claves que describen infraestructura; las demás (por ejemplo highway) no se piden
KEYS = ('building', 'building:part', 'entrance', 'amenity', 'office', 'leisure', 'sport', 'shop', 'emergency',
        'healthcare', 'tourism', 'man_made', 'landuse', 'indoor', 'craft', 'club')
# Un way cerrado con estas claves es un área; sin ellas sería una línea (por ejemplo, una cerca)
AREA_KEYS = {'building', 'building:part', 'amenity', 'leisure', 'landuse', 'shop', 'office', 'healthcare',
             'tourism', 'man_made'}


class OverpassFormatError(ValueError):
    """Objeto OSM sin geometría utilizable (anillo abierto, miembros incompletos)."""


def build_query(bboxes):
    """bboxes: [(sur, oeste, norte, este)] en grados WGS84."""
    keys = '|'.join(k.replace(':', '\\:') for k in KEYS)
    parts = []
    for south, west, north, east in bboxes:
        box = f'({south:.7f},{west:.7f},{north:.7f},{east:.7f})'
        parts.append(f'nwr[~"^({keys})$"~"."]{box};node[barrier=gate]{box};')
    return '[out:json][timeout:180];(' + ''.join(parts) + ');out meta geom;'


def download(bboxes, fetch_json=http.fetch_json):
    return fetch_json(OVERPASS_URL, {'data': build_query(bboxes)}, timeout=240, max_bytes=50_000_000,
                      allowed_hosts=OVERPASS_HOSTS)


def _coords(points):
    return [(p['lon'], p['lat']) for p in points]


def _rings(lines):
    """Une los ways de un multipolígono en anillos cerrados."""
    merged = MultiLineString([LineString(c) for c in lines]).merged
    parts = [merged] if merged.geom_type == 'LineString' else list(merged)
    rings = []
    for part in parts:
        if not part.closed:
            raise OverpassFormatError('anillo abierto en el multipolígono')
        rings.append(LinearRing(part.coords))
    return rings


def _relation_geometry(element):
    members = [m for m in element.get('members', []) if m.get('type') == 'way']
    if any('geometry' not in m for m in members):
        raise OverpassFormatError('miembros sin geometría')
    outers = _rings([_coords(m['geometry']) for m in members if m.get('role') in ('outer', '')])
    inner_lines = [_coords(m['geometry']) for m in members if m.get('role') == 'inner']
    inners = _rings(inner_lines) if inner_lines else []
    polygons = []
    for outer in outers:
        shell = Polygon(outer)
        polygons.append(Polygon(outer, *[i for i in inners if shell.contains(Polygon(i))]))
    if not polygons:
        raise OverpassFormatError('multipolígono sin anillo exterior')
    return polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)


def _geometry(element):
    kind, tags = element['type'], element.get('tags', {})
    if kind == 'node':
        return Point(element['lon'], element['lat'])
    if kind == 'way':
        coords = _coords(element.get('geometry') or [])
        if len(coords) < 2:
            raise OverpassFormatError('way sin geometría')
        if coords[0] == coords[-1] and len(coords) >= 4 and AREA_KEYS & tags.keys():
            return Polygon(coords)
        return LineString(coords)
    if kind == 'relation' and tags.get('type') == 'multipolygon':
        return _relation_geometry(element)
    raise OverpassFormatError(f'relación de tipo {tags.get("type")!r} no admitida')


def to_features(data, downloaded_at):
    """Overpass JSON → (features GeoJSON, errores). No filtra por zona ni clasifica."""
    ways_by_node = {}
    for e in data.get('elements', []):
        if e['type'] == 'way' and 'building' in e.get('tags', {}):
            # Un way cerrado repite su primer nodo al final
            for node in set(e.get('nodes', [])):
                ways_by_node.setdefault(node, []).append(e['id'])
    features, errors = [], []
    for e in data.get('elements', []):
        ref = f'{e["type"]}/{e["id"]}'
        try:
            geometry = _geometry(e)
        except (OverpassFormatError, ValueError) as error:
            errors.append(f'{ref}: {error}')
            continue
        properties = {
            'osm_tipo': e['type'], 'osm_id': e['id'], 'osm_version': e.get('version'),
            'osm_fecha_edicion': e.get('timestamp'), 'fecha_descarga': downloaded_at,
            'etiquetas': e.get('tags', {}),
        }
        if e['type'] == 'node' and e['id'] in ways_by_node:
            # Evidencia topológica de OSM: el nodo es vértice del contorno del edificio
            properties['osm_edificios'] = [f'way/{w}' for w in ways_by_node[e['id']]]
        features.append({'type': 'Feature', 'geometry': json.loads(geometry.json), 'properties': properties})
    return features, errors
