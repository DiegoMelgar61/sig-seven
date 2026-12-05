"""Lectura y validación de los archivos SIG de la UAGRM; produce cambios planificados sin escribir."""
import csv
import json
from datetime import datetime
from pathlib import Path

from django.contrib.gis.geos import GEOSException, GEOSGeometry, MultiPolygon

from ..models import Campus, DataSource, Path as PathModel, PathType, ReuseStatus, Zone
from ..services.measure import area_m2
from .plan import BLOCKED, REJECTED, Change, Ref, plan_row

ZONES_FILE, PATHS_FILE, ZONE_AREAS_FILE = 'predios_osm.geojson', 'senderos_osm.geojson', 'superficies_zonas.csv'
CAMPUS = 'SCZ'
ACCEPTED_CRS = {'urn:ogc:def:crs:OGC:1.3:CRS84', 'urn:ogc:def:crs:EPSG::4326', 'EPSG:4326'}
PATH_TYPES = {'peatonal': PathType.PEDESTRIAN, 'vehicular interno': PathType.INTERNAL_ROAD}
# Tolerancia relativa entre el área calculada y la declarada en el CSV
AREA_TOLERANCE = 0.005


class GisFileError(Exception):
    """Archivo ausente o ilegible: se detiene la importación sin escribir nada."""


def read_collection(path):
    path = Path(path)
    if not path.is_file():
        raise GisFileError(f'No existe el archivo {path}.')
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GisFileError(f'{path.name}: no es un GeoJSON legible ({error}).') from error
    if data.get('type') != 'FeatureCollection' or not isinstance(data.get('features'), list):
        raise GisFileError(f'{path.name}: se esperaba un FeatureCollection.')
    crs = (data.get('crs') or {}).get('properties', {}).get('name')
    # Sin miembro crs, RFC 7946 fija WGS84 (lon, lat)
    if crs and crs not in ACCEPTED_CRS:
        raise GisFileError(f'{path.name}: sistema de referencia no admitido ({crs}); se requiere EPSG:4326.')
    return data['features']


def _geometry(feature, expected):
    """Devuelve (geometría, motivo de rechazo)."""
    try:
        geometry = GEOSGeometry(json.dumps(feature.get('geometry')), srid=4326)
    except (GEOSException, ValueError, TypeError):
        return None, 'geometría ilegible'
    if geometry.geom_type not in expected:
        return None, f'tipo {geometry.geom_type}, se esperaba {"/".join(expected)}'
    if geometry.empty:
        return None, 'geometría vacía'
    if not geometry.valid:
        return None, f'geometría inválida ({geometry.valid_reason})'
    xmin, ymin, xmax, ymax = geometry.extent
    if not (-180 <= xmin <= xmax <= 180 and -90 <= ymin <= ymax <= 90):
        return None, 'coordenadas fuera de rango WGS84 (lon, lat)'
    return geometry, ''


def _timestamp(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')) if value else None


def plan_zones(features):
    changes, seen = [], set()
    for index, feature in enumerate(features, 1):
        props = feature.get('properties') or {}
        code = props.get('zona')
        label = code or f'registro {index}'
        geometry, reason = _geometry(feature, ('Polygon', 'MultiPolygon'))
        refs = [f'{s["osm_tipo"]}/{s["osm_id"]}' for s in props.get('fuentes_osm') or [] if s.get('osm_id')]
        if not reason and not code:
            reason = 'sin código de zona'
        if not reason and code in seen:
            reason = 'código de zona duplicado en el archivo'
        if not reason and not refs:
            reason = 'sin identificador OSM de origen'
        if reason:
            changes.append(Change('zonas', label, REJECTED, reason=reason))
            continue
        seen.add(code)
        if geometry.geom_type == 'Polygon':
            geometry = MultiPolygon(geometry, srid=4326)
        sources = props['fuentes_osm']
        values = {
            'campus': Ref(Campus, CAMPUS), 'name': props.get('nombre_zona') or code, 'geometry': geometry,
            'source': Ref(DataSource, 'OSM'), 'source_ref': '+'.join(refs),
            'source_version': '+'.join(str(s.get('osm_version', '')) for s in sources),
            'captured_at': _timestamp(props.get('fecha_descarga')),
            'notes': f'Estado en origen: {props.get("estado", "-")}. Partes: {props.get("partes", "-")}. OSM: '
                     + '; '.join(f'{s.get("nombre_osm", "")} ({s["osm_tipo"]}/{s["osm_id"]}, '
                                 f'editado {s.get("osm_fecha_edicion", "-")})' for s in sources),
        }
        changes.append(plan_row('zonas', code, Zone, {'code': code}, values))
    return changes


def plan_paths(features, zone_codes):
    changes, seen = [], set()
    for index, feature in enumerate(features, 1):
        props = feature.get('properties') or {}
        ref = f'way/{props.get("osm_id")}/{props.get("osm_parte", 1)}' if props.get('osm_id') else ''
        label = ref or f'registro {index}'
        geometry, reason = _geometry(feature, ('LineString',))
        if not reason and not ref:
            reason = 'sin identificador OSM de origen'
        if not reason and ref in seen:
            reason = 'identificador de origen duplicado en el archivo'
        if not reason and props.get('zona') not in zone_codes:
            reason = f'zona desconocida {props.get("zona")!r}'
        if not reason and props.get('tipo') not in PATH_TYPES:
            reason = f'tipo desconocido {props.get("tipo")!r}'
        if reason:
            changes.append(Change('senderos', label, REJECTED, reason=reason))
            continue
        seen.add(ref)
        values = {
            'zone': Ref(Zone, props['zona']), 'path_type': PATH_TYPES[props['tipo']],
            'osm_class': props.get('highway') or '', 'surface': props.get('superficie') or '',
            'name': props.get('nombre') or '', 'geometry': geometry,
            'source_version': str(props.get('osm_version') or ''),
            'captured_at': _timestamp(props.get('fecha_descarga')),
            'notes': f'Edición OSM: {props.get("osm_fecha_edicion") or "-"}.',
        }
        # Identidad estable: fuente + way OSM + parte, nunca el nombre
        lookup = {'source': Ref(DataSource, 'OSM'), 'source_ref': ref}
        changes.append(plan_row('senderos', ref, PathModel, lookup, values))
    return changes


def blocked_file(directory, name, group, source_code, reuse_status):
    """Registra cada registro de una fuente no autorizada como bloqueado, sin leer su geometría al catálogo."""
    path = Path(directory) / name
    if not path.is_file():
        return [], f'{name}: no encontrado.'
    if reuse_status == ReuseStatus.AUTHORIZED:
        return [], ''
    if path.suffix == '.csv':
        with open(path, encoding='utf-8', newline='') as handle:
            rows = list(csv.DictReader(handle))
        return [], f'{name}: {len(rows)} filas no utilizadas (fuente {source_code} bloqueada).'
    reason = f'fuente {source_code} bloqueada: reutilización no acreditada'
    changes = [Change(group, (f.get('properties') or {}).get('codigo') or f'registro {i}', BLOCKED, reason=reason)
               for i, f in enumerate(read_collection(path), 1)]
    return changes, ''


def check_zone_areas(directory, zone_changes):
    """Contrasta el área calculada con superficies_zonas.csv; devuelve avisos, no rechaza."""
    path = Path(directory) / ZONE_AREAS_FILE
    if not path.is_file():
        return [f'{ZONE_AREAS_FILE}: no encontrado; áreas sin contrastar.']
    declared = {}
    with open(path, encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle):
            # Las filas 'total' resumen las partes; sumarlas duplicaría el área
            if not row['parte'].isdigit():
                continue
            declared[row['zona']] = declared.get(row['zona'], 0.0) + float(row['area_m2'])
    messages = []
    for change in zone_changes:
        if change.action == REJECTED:
            continue
        computed = area_m2(change.values['geometry'])
        expected = declared.get(change.label)
        if expected is None:
            messages.append(f'Zona {change.label}: sin área declarada en {ZONE_AREAS_FILE}.')
        elif abs(computed - expected) > AREA_TOLERANCE * expected:
            messages.append(f'Zona {change.label}: área calculada {computed} m² ≠ declarada {expected} m².')
        else:
            messages.append(f'Zona {change.label}: área {computed} m² coincide con {ZONE_AREAS_FILE}.')
    return messages
