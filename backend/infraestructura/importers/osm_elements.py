"""Infraestructura OSM (archivo de fetch_osm_infrastructure) → elementos espaciales, servicios y ubicaciones.

Reglas:
- La categoría sale solo de las etiquetas OSM; nunca del nombre.
- Un objeto sin nombre recibe una etiqueta descriptiva del tipo físico, nunca un nombre académico.
- Una facultad se asocia a un edificio solo si el nombre OSM del edificio coincide exactamente (sin tildes ni
  mayúsculas) con el nombre oficial de la unidad; nunca por cercanía.
- Un acceso se vincula a un edificio solo si el nodo es vértice de su contorno en OSM.
- Todo queda IMPORTADO (provisional); los registros verificados no se sobrescriben (plan_row).
"""
import json
import unicodedata

from django.contrib.gis.geos import GEOSGeometry

from ..models import (ZONE_TOLERANCE_M, Category, DataSource, ElementService, OrganizationalUnit, SpatialElement,
                      UnitLocation, UnitRole, UnitType, Zone)
from ..services.measure import METRIC_SRID
from .gis import _timestamp
from .plan import REJECTED, Change, Ref, plan_row

GROUP, SERVICES_GROUP, UNITS_GROUP = 'elementos OSM', 'servicios OSM', 'ubicación de facultades'
SOURCE = 'OSM'
# Valores de building que no son una edificación cerrada utilizable como lugar
NOT_BUILDINGS = {'roof', 'no'}
POINT_CATEGORIES = {
    ('amenity', 'library'): 'BIBLIOTECA', ('amenity', 'doctors'): 'CENTRO_MEDICO',
    ('amenity', 'clinic'): 'CENTRO_MEDICO', ('amenity', 'food_court'): 'COMEDOR',
    ('amenity', 'restaurant'): 'RESTAURANTE', ('amenity', 'cafe'): 'CAFETERIA', ('shop', 'kiosk'): 'QUIOSCO',
    ('shop', 'copyshop'): 'FOTOCOPIADORA', ('amenity', 'toilets'): 'SANITARIO',
    ('emergency', 'fire_extinguisher'): 'EXTINTOR', ('emergency', 'assembly_point'): 'PUNTO_ENCUENTRO',
}
# Servicio declarado en el mismo objeto OSM que el edificio
BUILDING_SERVICES = {('amenity', 'toilets'): 'SANITARIO', ('amenity', 'parking'): 'PARQUEO',
                     ('amenity', 'library'): 'BIBLIOTECA'}
LABELS = {'EDIFICIO': 'Edificio sin nombre en OSM', 'PARQUEO': 'Parqueo', 'CAMPO_DEPORTIVO': 'Cancha',
          'AREA_VERDE': 'Área verde', 'ENTRADA': 'Entrada', 'OFICINA': 'Oficina'}
# Debajo de esta fracción de superficie dentro de la zona, el objeto se informa como conflicto de límite
INSIDE_WARNING = 0.5
# Un punto a esta distancia del límite está sobre él (redondeo de proyección); más lejos, hasta la
# tolerancia del modelo, se informa para verificar en campo pero no se importa
BOUNDARY_ROUNDING_M = 0.5
# Sobre esta fracción de solape entre dos polígonos de la misma categoría se considera duplicado físico
DUPLICATE_OVERLAP = 0.9


def normalize(text):
    text = unicodedata.normalize('NFKD', text or '')
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).lower().split())


def classify(tags, geom_type):
    """(código de categoría, motivo de exclusión). Solo un motivo vacío permite importar."""
    polygon = geom_type in ('Polygon', 'MultiPolygon')
    if 'building' in tags:
        if tags['building'] in NOT_BUILDINGS:
            return None, f'building={tags["building"]}: cubierta, no edificación'
        if not polygon:
            return None, 'edificio cartografiado solo como punto (EDIFICIO exige polígono)'
        return 'EDIFICIO', ''
    if tags.get('amenity') == 'parking':
        return ('PARQUEO', '') if polygon else (None, 'parqueo solo como punto (PARQUEO exige polígono)')
    if tags.get('leisure') == 'pitch':
        return ('CAMPO_DEPORTIVO', '') if polygon else (None, 'cancha solo como punto')
    if tags.get('leisure') == 'park' and polygon:
        return 'AREA_VERDE', ''
    if geom_type == 'Point':
        if 'entrance' in tags or tags.get('barrier') == 'gate':
            return 'ENTRADA', ''
        for key_value, code in POINT_CATEGORIES.items():
            if tags.get(key_value[0]) == key_value[1]:
                return code, ''
        if 'office' in tags:
            return 'OFICINA', ''
    if tags.get('amenity') == 'university':
        return None, 'predio universitario (área de campus o facultad, no un lugar puntual)'
    if 'landuse' in tags:
        return None, f'uso de suelo landuse={tags["landuse"]}: no es infraestructura'
    main = next((f'{k}={tags[k]}' for k in ('amenity', 'leisure', 'shop', 'office', 'barrier', 'man_made')
                 if k in tags), 'sin etiqueta principal')
    return None, f'{main}: sin categoría compatible en el catálogo'


def _name(tags, category, ref):
    if tags.get('name'):
        return tags['name'][:200]
    if category == 'ENTRADA' and tags.get('barrier') == 'gate':
        return 'Portón de acceso al predio'
    return LABELS.get(category, 'Lugar sin nombre en OSM') + f' ({ref})'


def _notes(props, tags):
    shown = '; '.join(f'{k}={v}' for k, v in sorted(tags.items()))
    return (f'Importado de OpenStreetMap ({props["osm_tipo"]}/{props["osm_id"]}, versión '
            f'{props.get("osm_version")}, editado {props.get("osm_fecha_edicion") or "-"}). '
            f'Sin verificación en campo. Etiquetas OSM: {shown}.')


def _zone(geometry, zones):
    """Zona con más superficie (o la que contiene el punto) y la fracción dentro; None si no toca ninguna.

    Un punto a menos de BOUNDARY_ROUNDING_M se asigna con fracción 0: es el redondeo de la proyección en un
    objeto sobre el límite, como un portón que es vértice del muro perimetral. Nada más se acerca a la zona.
    """
    best = (None, 0.0)
    for zone, metric in zones:
        if not metric.intersects(geometry):
            if best[0] is None and geometry.geom_type == 'Point' and metric.distance(geometry) <= BOUNDARY_ROUNDING_M:
                best = (zone, 0.0)
            continue
        fraction = (metric.intersection(geometry).area / geometry.area) if geometry.area else 1.0
        if fraction > best[1]:
            best = (zone, fraction)
    return best


def plan(features):
    """Devuelve (cambios, mensajes de conflicto). No escribe."""
    zones = [(z, z.geometry.transform(METRIC_SRID, clone=True)) for z in Zone.objects.all()]
    categories = set(Category.objects.values_list('code', flat=True))
    units = {normalize(u.name): u.code for u in OrganizationalUnit.objects.filter(unit_type=UnitType.FACULTY)}
    changes, messages, seen, accepted = [], [], set(), {}
    # Polígonos antes que puntos: una entrada se vincula a un edificio ya aceptado
    ordered = sorted(features, key=lambda f: (f.get('geometry') or {}).get('type') == 'Point')
    for feature in ordered:
        props = feature.get('properties') or {}
        tags = props.get('etiquetas') or {}
        ref = f'{props.get("osm_tipo")}/{props.get("osm_id")}'
        try:
            geometry = GEOSGeometry(json.dumps(feature['geometry']), srid=4326)
        except (ValueError, KeyError, TypeError):
            changes.append(Change(GROUP, ref, REJECTED, reason='geometría ilegible'))
            continue
        metric = geometry.transform(METRIC_SRID, clone=True)
        zone, inside = _zone(metric, zones)
        if zone is None:
            # Fuera de todas las zonas (la descarga usa la extensión); un punto cercano se informa
            near = min((m.distance(metric) for _, m in zones), default=None)
            if geometry.geom_type == 'Point' and near is not None and near <= ZONE_TOLERANCE_M and tags:
                main = next((f'{k}={tags[k]}' for k in ('entrance', 'barrier', 'amenity', 'shop', 'office')
                             if k in tags), 'punto')
                messages.append(f'{ref} ({main}) a {near:.1f} m fuera del límite de zona: verificar en campo; '
                                'no se importa.')
            continue
        category, reason = classify(tags, geometry.geom_type)
        if not reason and category not in categories:
            reason = f'categoría {category} ausente del catálogo'
        if not reason and not geometry.valid:
            reason = f'geometría inválida ({geometry.valid_reason})'
        if not reason and ref in seen:
            reason = 'objeto OSM repetido en el archivo'
        if reason:
            changes.append(Change(GROUP, ref, REJECTED, reason=reason))
            continue
        seen.add(ref)
        duplicate = next((other for other, (other_cat, other_geom) in accepted.items()
                          if other_cat == category and metric.area and other_geom.area
                          and metric.intersects(other_geom)
                          and metric.intersection(other_geom).area / min(metric.area, other_geom.area)
                          > DUPLICATE_OVERLAP), None)
        if duplicate:
            changes.append(Change(GROUP, ref, REJECTED, reason=f'duplica físicamente a {duplicate}'))
            continue
        accepted[ref] = (category, metric)
        if inside < INSIDE_WARNING and geometry.geom_type != 'Point':
            messages.append(f'{ref} ({tags.get("name", category)}): solo {inside:.0%} dentro de {zone.code}; '
                            'revisar el límite de zona o la geometría.')
        code = f'OSM-{props["osm_tipo"][0].upper()}{props["osm_id"]}'
        parent = None
        if category == 'ENTRADA':
            buildings = [b for b in props.get('osm_edificios') or [] if b in accepted]
            if len(buildings) == 1:
                parent = Ref(SpatialElement, 'OSM-W' + buildings[0].split('/')[1])
            elif len(buildings) > 1:
                messages.append(f'{ref}: entrada compartida por {", ".join(buildings)}; queda sin edificio.')
        values = {
            'zone': Ref(Zone, zone.code), 'category': Ref(Category, category), 'parent': parent,
            'name': _name(tags, category, ref), 'floor': '', 'geometry': geometry,
            'source': Ref(DataSource, SOURCE), 'source_ref': ref,
            'source_version': str(props.get('osm_version') or ''),
            'captured_at': _timestamp(props.get('fecha_descarga')), 'notes': _notes(props, tags),
        }
        changes.append(plan_row(GROUP, ref, SpatialElement, {'code': code}, values))
        if category == 'EDIFICIO':
            for (key, value), service in BUILDING_SERVICES.items():
                if tags.get(key) == value:
                    lookup = {'element': Ref(SpatialElement, code), 'category': Ref(Category, service)}
                    changes.append(plan_row(SERVICES_GROUP, f'{service} en {ref}', ElementService, lookup,
                                            {'notes': f'Etiqueta OSM {key}={value} en el mismo objeto.'}))
            unit = units.get(normalize(tags.get('name')))
            if unit:
                lookup = {'unit': Ref(OrganizationalUnit, unit), 'element': Ref(SpatialElement, code),
                          'role': UnitRole.OTHER}
                reference = f'Edificio con el nombre oficial de la facultad en OSM ({ref}); sin verificar.'
                changes.append(plan_row(UNITS_GROUP, f'{unit} → {ref}', UnitLocation, lookup,
                                        {'reference': reference}))
    return changes, messages

