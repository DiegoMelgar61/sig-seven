"""Plan completo de la importación UAGRM-1: catálogo base, zonas y senderos, respetando el bloqueo por fuente."""
from dataclasses import dataclass, field
from pathlib import Path

from ..models import ReuseStatus
from . import catalog, gis, osm_elements
from .plan import REJECTED

GROUPS = {'zones': 'zonas', 'paths': 'senderos', 'food_points': 'establecimientos',
          'food_footprints': 'superficies de establecimientos'}


@dataclass
class ImportPlan:
    changes: list = field(default_factory=list)
    messages: list = field(default_factory=list)


def build_plan(directory, catalog_data):
    directory = Path(directory)
    result = ImportPlan(catalog.plan(catalog_data))
    reuse = {s['code']: s['reuse_status'] for s in catalog_data['sources']}
    files = catalog_data['gis_files']
    importable = {spec['kind']: name for name, spec in files.items()
                  if reuse[spec['source']] == ReuseStatus.AUTHORIZED}

    zones = []
    if 'zones' in importable:
        zones = gis.plan_zones(gis.read_collection(directory / importable['zones']))
        result.changes += zones
        result.messages += gis.check_zone_areas(directory, zones)
    if 'paths' in importable:
        zone_codes = {c.label for c in zones if c.action != REJECTED}
        result.changes += gis.plan_paths(gis.read_collection(directory / importable['paths']), zone_codes)
    elements_file = directory / importable['elements'] if 'elements' in importable else None
    if elements_file and not elements_file.is_file():
        # Descarga opcional (fetch_osm_infrastructure): sin ella se importa lo demás
        result.messages.append(f'{elements_file.name}: no encontrado; ejecutar fetch_osm_infrastructure.')
    elif elements_file:
        changes, messages = osm_elements.plan(gis.read_collection(elements_file))
        result.changes += changes
        result.messages += messages

    for name, spec in files.items():
        source = spec['source']
        if reuse[source] == ReuseStatus.AUTHORIZED:
            if spec['kind'] not in ('zones', 'paths', 'zone_areas', 'elements'):
                result.messages.append(f'{name}: sin importador en UAGRM-1; no se incorpora.')
            continue
        changes, message = gis.blocked_file(directory, name, GROUPS.get(spec['kind'], spec['kind']), source,
                                            reuse[source])
        result.changes += changes
        if message:
            result.messages.append(message)
    return result
