"""Levantamiento de campo (CSV de data/plantilla_levantamiento.csv) → elementos espaciales y su unidad.

Planifica sin escribir; la aplicación usa el mismo plan en una transacción (importers/plan.py).
El identificador de levantamiento es el código estable del elemento: reimportar el mismo archivo no duplica.
"""
import csv
from datetime import datetime
from pathlib import Path

from django.contrib.gis.geos import GEOSException, GEOSGeometry, Point
from django.core.exceptions import ValidationError
from django.utils import timezone

from ..models import (Category, DataSource, OrganizationalUnit, ReuseStatus, SpatialElement, UnitLocation,
                      UnitRole, VerificationStatus, Zone)
from .plan import BLOCKED, REJECTED, Change, Ref, plan_row

TEMPLATE = Path(__file__).resolve().parent.parent / 'data' / 'plantilla_levantamiento.csv'
COLUMNS = ('id_levantamiento', 'nombre', 'categoria', 'zona', 'tipo_geometria', 'lat', 'lon', 'geometria_wkt',
           'referencia_posicion', 'elemento_padre', 'piso', 'metodo_captura', 'fuente', 'autor', 'fecha_captura',
           'precision_m', 'estado_verificacion', 'unidad', 'funcion_unidad', 'descripcion', 'observaciones')
POINT, POLYGON, PENDING = 'PUNTO', 'POLIGONO', 'PENDIENTE'
# Qué representa un punto: el lugar, su acceso o solo dónde estaba quien midió (esto último no se carga)
PLACE, ACCESS, OBSERVER = 'LUGAR', 'ACCESO', 'OBSERVADOR'
POSITION_LABELS = {PLACE: 'el lugar', ACCESS: 'su acceso'}
METHODS = {
    'GPS_CELULAR': 'GPS de celular',
    'GPS_DEDICADO': 'receptor GNSS dedicado',
    'MEDICION_TERRESTRE': 'medición terrestre (cinta o estación total)',
}
ENTRANCE = 'ENTRADA'
GROUP, UNITS_GROUP = 'levantamiento', 'ubicación de unidades'


class SurveyFileError(Exception):
    """Archivo ausente o con columnas distintas de la plantilla: no se planifica nada."""


def read_rows(path):
    path = Path(path)
    if not path.is_file():
        raise SurveyFileError(f'No existe el archivo {path}.')
    try:
        # utf-8-sig: las planillas exportadas desde Excel agregan BOM
        with open(path, encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                raise SurveyFileError(f'{path.name}: faltan columnas de la plantilla: {", ".join(missing)}.')
            return [{k: (v or '').strip() for k, v in row.items() if k} for row in reader]
    except UnicodeDecodeError as error:
        raise SurveyFileError(f'{path.name}: el archivo debe estar en UTF-8.') from error


def _float(text, name):
    try:
        return float(text.replace(',', '.'))
    except ValueError:
        raise ValueError(f'{name} no es un número: {text!r}.') from None


def _geometry(row):
    kind = row['tipo_geometria'].upper()
    coords = row['lat'] or row['lon'] or row['geometria_wkt']
    if kind == PENDING:
        if coords:
            raise ValueError('una fila PENDIENTE no lleva coordenadas.')
        return None
    if kind == POINT:
        if row['geometria_wkt']:
            raise ValueError('un PUNTO se registra con lat y lon, no con geometria_wkt.')
        if not (row['lat'] and row['lon']):
            raise ValueError('un PUNTO necesita lat y lon.')
        lat, lon = _float(row['lat'], 'lat'), _float(row['lon'], 'lon')
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('lat o lon fuera de rango.')
        return Point(lon, lat, srid=4326)
    if kind == POLYGON:
        if row['lat'] or row['lon']:
            raise ValueError('un POLIGONO se registra en geometria_wkt (lon lat), sin lat/lon sueltos.')
        try:
            geometry = GEOSGeometry(row['geometria_wkt'], srid=4326)
        except (GEOSException, ValueError) as error:
            raise ValueError('geometria_wkt ilegible.') from error
        if geometry.geom_type not in ('Polygon', 'MultiPolygon'):
            raise ValueError(f'geometria_wkt es {geometry.geom_type}; se esperaba POLYGON o MULTIPOLYGON.')
        return geometry
    raise ValueError(f'tipo_geometria debe ser {POINT}, {POLYGON} o {PENDING}.')


def _captured_at(text):
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f'fecha_captura no es AAAA-MM-DD ni AAAA-MM-DDTHH:MM: {text!r}.') from None
    # Sin zona horaria se interpreta como hora local de la sede (TIME_ZONE)
    return timezone.make_aware(value) if value.tzinfo is None else value


def _notes(row, geometry):
    """Descripción + metadatos de captura; la precisión solo se anota si el dispositivo la informó."""
    lines = [row['descripcion']] if row['descripcion'] else []
    if geometry is not None:
        accuracy = (f'precisión informada por el dispositivo {_float(row["precision_m"], "precision_m"):g} m'
                    if row['precision_m'] else 'precisión no informada')
        position = (f'; el punto corresponde a {POSITION_LABELS[row["referencia_posicion"].upper()]}'
                    if geometry.geom_type == 'Point' else '')
        lines.append(f'Captura: {METHODS[row["metodo_captura"].upper()]}{position}; {accuracy}; '
                     f'autor: {row["autor"]}; levantamiento {row["id_levantamiento"]}.')
    else:
        lines.append(f'Ubicación pendiente de levantamiento; registrado por {row["autor"]}.')
    if row['observaciones']:
        lines.append(row['observaciones'])
    return '\n'.join(lines)


def _check(row, geometry):
    """Reglas de la plantilla que el modelo no conoce. Devuelve el motivo de rechazo o ''."""
    required = ['id_levantamiento', 'nombre', 'categoria', 'zona', 'fuente', 'autor']
    if geometry is not None:
        required += ['metodo_captura', 'fecha_captura']
    if missing := [c for c in required if not row[c]]:
        return f'faltan datos obligatorios: {", ".join(missing)}.'
    if geometry is not None and row['metodo_captura'].upper() not in METHODS:
        return f'metodo_captura debe ser uno de {", ".join(METHODS)}.'
    position = row['referencia_posicion'].upper()
    if geometry is not None and geometry.geom_type == 'Point':
        if position == OBSERVER:
            return ('la coordenada es la posición del observador, no la del lugar ni la de su acceso; '
                    'registrar la fila como PENDIENTE con una observación.')
        if position not in (PLACE, ACCESS):
            return f'referencia_posicion debe ser {PLACE} o {ACCESS} para un punto.'
        # Un acceso es un elemento propio (ENTRADA), nunca la posición de un edificio ni su centroide
        if (position == ACCESS) != (row['categoria'] == ENTRANCE):
            return f'un punto de acceso se registra con la categoría {ENTRANCE} (y elemento_padre si pertenece a un edificio).'
    if row['precision_m'] and _float(row['precision_m'], 'precision_m') <= 0:
        return 'precision_m debe ser positiva o quedar vacía.'
    if row['funcion_unidad'] and not row['unidad']:
        return 'funcion_unidad sin unidad.'
    if row['unidad'] and row['funcion_unidad'].upper() not in UnitRole.values:
        return f'funcion_unidad debe ser una de {", ".join(UnitRole.values)}.'
    if row['estado_verificacion'] and row['estado_verificacion'].upper() not in VerificationStatus.values:
        return f'estado_verificacion debe ser uno de {", ".join(VerificationStatus.values)}.'
    if row['estado_verificacion'].upper() == VerificationStatus.VERIFIED and not row['observaciones']:
        return 'un registro VERIFICADO necesita la evidencia en observaciones.'
    return ''


def _reject(label, reason):
    return Change(GROUP, label, REJECTED, reason=reason)


def plan(rows):
    """Cambios planificados por fila; los padres se planifican antes que sus hijos."""
    changes, seen, accepted = [], set(), set()
    zones = {z.code: z for z in Zone.objects.all()}
    categories = {c.code: c for c in Category.objects.all()}
    sources = {s.code: s for s in DataSource.objects.all()}
    units = set(OrganizationalUnit.objects.values_list('code', flat=True))
    existing = set(SpatialElement.objects.values_list('code', flat=True))
    for row in sorted(rows, key=lambda r: bool(r['elemento_padre'])):
        label = row['id_levantamiento'] or f'(fila sin id: {row["nombre"]!r})'
        if label in seen:
            changes.append(_reject(label, 'id_levantamiento repetido en el archivo.'))
            continue
        seen.add(label)
        try:
            geometry = _geometry(row)
            reason = _check(row, geometry)
            when = _captured_at(row['fecha_captura']) if row['fecha_captura'] else None
        except ValueError as error:
            changes.append(_reject(label, str(error)))
            continue
        zone, category, source = (zones.get(row['zona']), categories.get(row['categoria']),
                                  sources.get(row['fuente']))
        reason = reason or next((msg for ok, msg in (
            (zone, f'zona desconocida: {row["zona"]!r}.'),
            (category, f'categoría desconocida: {row["categoria"]!r}.'),
            (source, f'fuente desconocida: {row["fuente"]!r}.'),
            (not row['unidad'] or row['unidad'] in units, f'unidad desconocida: {row["unidad"]!r}.'),
            (not row['elemento_padre'] or row['elemento_padre'] in existing | accepted,
             f'elemento_padre desconocido o rechazado: {row["elemento_padre"]!r}.'),
        ) if not ok), '')
        if reason:
            changes.append(_reject(label, reason))
            continue
        if source.reuse_status == ReuseStatus.BLOCKED:
            changes.append(Change(GROUP, label, BLOCKED, reason=f'Fuente {source.code} bloqueada: no se incorpora.'))
            continue
        status = row['estado_verificacion'].upper() or VerificationStatus.IMPORTED
        values = {
            'zone': Ref(Zone, zone.code), 'category': Ref(Category, category.code),
            'parent': Ref(SpatialElement, row['elemento_padre']) if row['elemento_padre'] else None,
            'name': row['nombre'], 'floor': row['piso'], 'geometry': geometry,
            'source': Ref(DataSource, source.code), 'source_ref': label, 'captured_at': when,
            'verification_status': status, 'notes': _notes(row, geometry),
        }
        # Las reglas del modelo (tipo según categoría, validez, zona) se evalúan ya en el dry-run
        try:
            SpatialElement(code=label, zone=zone, category=category, source=source, geometry=geometry,
                           verification_status=status, notes=values['notes']).clean()
        except ValidationError as error:
            changes.append(_reject(label, '; '.join(m for msgs in error.message_dict.values() for m in msgs)))
            continue
        accepted.add(label)
        changes.append(plan_row(GROUP, label, SpatialElement, {'code': label}, values))
        if row['unidad']:
            lookup = {'unit': Ref(OrganizationalUnit, row['unidad']), 'element': Ref(SpatialElement, label),
                      'role': row['funcion_unidad'].upper()}
            changes.append(plan_row(UNITS_GROUP, f'{row["unidad"]} → {label}', UnitLocation, lookup, {}))
    return changes
