"""Importación Wikidata + OSM: plan sin escrituras y aplicación atómica del mismo plan."""
from dataclasses import asdict, dataclass, field

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db import transaction
from django.utils import timezone

from ..services.geo import distance_m
from ..models import HeritageStatus, LocationStatus, MatchMethod, MatchStatus, Poi, PoiSource, SourceKind
from ..integrations import http, osm, wikidata

# Heurística provisional: la distancia indica posible discrepancia, no prueba identidad
DEFAULT_THRESHOLD_M = 50.0
MIN_MOVE_M = 0.5

CREATE, UPDATE, UNCHANGED, CONFLICT, ERROR = 'CREAR', 'ACTUALIZAR', 'SIN_CAMBIOS', 'CONFLICTO', 'ERROR'


@dataclass
class OsmCheck:
    link: object
    place: object = None
    distance_m: float | None = None
    problem: str = ''  # discrepancia de identidad o posición
    error: str = ''    # fallo de lectura

    @property
    def blocking(self):
        # Solo una asociación confirmada con discrepancia bloquea el POI
        return bool(self.problem) and self.link.match_status == MatchStatus.CONFIRMED


@dataclass
class PlacePlan:
    entry: object
    action: str = ''
    wikidata: object = None
    osm: list = field(default_factory=list)
    poi: object = None
    changes: list = field(default_factory=list)
    messages: list = field(default_factory=list)

    @property
    def writable(self):
        return self.action in (CREATE, UPDATE)


def build_plan(entries, *, fetch_json=None, threshold_m=DEFAULT_THRESHOLD_M):
    """Lee las fuentes y compara con la BD; no escribe nada."""
    fetch_json = fetch_json or http.fetch_json  # se resuelve al llamar, para poder simularlo
    entities = wikidata.fetch_entities([e.qid for e in entries], fetch_json)
    return [_plan_place(e, entities.get(e.qid), fetch_json, threshold_m) for e in entries]


def apply_plan(plans):
    """Aplica todo el plan en una sola transacción: o se escribe todo, o nada."""
    now = timezone.now()
    with transaction.atomic():
        for plan in plans:
            if plan.writable:
                _apply_place(plan, now)


def _plan_place(entry, entity, fetch_json, threshold_m):
    plan = PlacePlan(entry)
    if entity is None:
        plan.action = ERROR
        plan.messages.append('La entidad no existe en Wikidata.')
        return plan
    try:
        plan.wikidata = wikidata.normalize(entity)
    except ValueError as error:
        plan.action = ERROR
        plan.messages.append(str(error))
        return plan
    _note_research_drift(plan, threshold_m)
    plan.osm = [_check_osm(link, plan.wikidata, fetch_json, threshold_m) for link in entry.osm]
    for check in plan.osm:
        _note_osm(plan, check)
    conflicts = _ownership_conflicts(plan) + _duplicate_candidates(plan, threshold_m)
    if conflicts or any(check.blocking for check in plan.osm):
        plan.messages.extend(conflicts)
        plan.action = CONFLICT
        return plan
    _diff_with_database(plan)
    return plan


def _check_osm(link, wd, fetch_json, threshold_m):
    check = OsmCheck(link)
    try:
        check.place = osm.fetch_element(link.ref, fetch_json)
    except http.ExternalServiceError as error:
        check.error = str(error)
        return check
    check.distance_m = round(distance_m(wd.lat, wd.lon, check.place.lat, check.place.lon), 1)
    tag = check.place.tags.get('wikidata')
    if tag and tag != wd.qid:
        check.problem = f'su etiqueta wikidata es {tag}, no {wd.qid}'
    elif link.match_method == MatchMethod.WIKIDATA_TAG and tag != wd.qid:
        check.problem = 'se esperaba la etiqueta wikidata y no está'
    elif check.distance_m > threshold_m:
        check.problem = f'a {check.distance_m} m de Wikidata (umbral {threshold_m} m)'
    return check


def _note_osm(plan, check):
    ref = check.link.ref
    if check.error:
        plan.messages.append(f'OSM {ref}: no se pudo leer; no se registrará ({check.error})')
    elif check.problem:
        suffix = '' if check.blocking else ' — asociación pendiente, no bloquea'
        plan.messages.append(f'OSM {ref}: {check.problem}{suffix}')
    if check.link.match_status != MatchStatus.CONFIRMED and not check.error:
        note = f' ({check.link.note})' if check.link.note else ''
        plan.messages.append(f'OSM {ref}: asociación {check.link.match_status}{note}')


def _note_research_drift(plan, threshold_m):
    entry, wd = plan.entry, plan.wikidata
    if entry.research_lat is None:
        return
    moved = distance_m(entry.research_lat, entry.research_lon, wd.lat, wd.lon)
    if moved > threshold_m:
        plan.messages.append(f'Wikidata se movió {moved:.0f} m desde la investigación: revisar')


def _ownership_conflicts(plan):
    # Un identificador externo no puede pertenecer a dos POI distintos
    refs = [(SourceKind.WIKIDATA, plan.wikidata.qid)] + [(SourceKind.OSM, c.link.ref) for c in plan.osm]
    existing = {(s.source, s.external_id): s.poi_id for s in PoiSource.objects.filter(
        external_id__in=[ref for _, ref in refs])}
    owner = existing.get((SourceKind.WIKIDATA, plan.wikidata.qid))
    return [f'{kind} {ref} ya está asociado al POI #{poi_id}'
            for (kind, ref), poi_id in existing.items()
            if (kind, ref) in refs and poi_id != owner]


def _duplicate_candidates(plan, threshold_m):
    # POI cercanos sin fuente Wikidata: posible duplicado que requiere asociación manual
    if PoiSource.objects.filter(source=SourceKind.WIKIDATA, external_id=plan.wikidata.qid).exists():
        return []
    point = Point(plan.wikidata.lon, plan.wikidata.lat, srid=4326)
    nearby = (Poi.objects.annotate(distance=Distance('location', point))
              .filter(distance__lte=D(m=threshold_m))
              .exclude(sources__source=SourceKind.WIKIDATA))
    return [f'Posible duplicado del POI #{p.pk} «{p.name}» a {p.distance.m:.0f} m (sin fuente Wikidata)'
            for p in nearby]


def _can_update_location(poi):
    # Solo se mueve una coordenada provisional que vino de Wikidata; lo manual y lo verificado se preserva
    return poi.location_status == LocationStatus.PROVISIONAL and poi.location_source == SourceKind.WIKIDATA


def _location_shift(poi, wd):
    return distance_m(poi.location.y, poi.location.x, wd.lat, wd.lon)


def _diff_with_database(plan):
    wd = plan.wikidata
    source = PoiSource.objects.select_related('poi').filter(
        source=SourceKind.WIKIDATA, external_id=wd.qid).first()
    if source is None:
        plan.action = CREATE
        plan.changes.append(f'nuevo POI «{wd.name}» ({plan.entry.category}), ubicación PROVISIONAL desde Wikidata')
        plan.changes += [f'nueva fuente OSM {c.link.ref} ({c.link.match_status})' for c in plan.osm if c.place]
        return
    poi = plan.poi = source.poi
    if source.source_revision != wd.revision:
        plan.changes.append(f'revisión Wikidata {source.source_revision} → {wd.revision}')
    shift = _location_shift(poi, wd)
    if shift > MIN_MOVE_M:
        if _can_update_location(poi):
            plan.changes.append(f'ubicación provisional movida {shift:.1f} m')
        else:
            plan.messages.append(f'Wikidata difiere {shift:.1f} m; se preserva la ubicación ({poi.location_status})')
    if poi.heritage_status == HeritageStatus.NOT_EVALUATED and wd.heritage_designations:
        plan.changes.append('patrimonio: NO_EVALUADO → FUENTE_SECUNDARIA')
    if poi.name != wd.name:
        plan.messages.append(f'el nombre difiere de Wikidata («{wd.name}»); no se sobrescribe')
    if poi.category != plan.entry.category:
        plan.messages.append(f'la categoría difiere del catálogo ({plan.entry.category}); no se sobrescribe')
    existing_osm = {s.external_id: s for s in poi.sources.filter(source=SourceKind.OSM)}
    for check in plan.osm:
        if not check.place:
            continue
        current = existing_osm.get(check.link.ref)
        if current is None:
            plan.changes.append(f'nueva fuente OSM {check.link.ref} ({check.link.match_status})')
        elif current.source_revision != check.place.version:
            plan.changes.append(f'revisión OSM {check.link.ref} {current.source_revision} → {check.place.version}')
    plan.action = UPDATE if plan.changes else UNCHANGED


def _apply_place(plan, now):
    wd, poi = plan.wikidata, plan.poi
    heritage = HeritageStatus.SECONDARY_SOURCE if wd.heritage_designations else HeritageStatus.NOT_EVALUATED
    if poi is None:
        poi = Poi(name=wd.name, category=plan.entry.category, location=Point(wd.lon, wd.lat, srid=4326),
                  location_source=SourceKind.WIKIDATA, heritage_status=heritage)
        poi.full_clean()
        poi.save()
    else:
        fields = []
        if _can_update_location(poi) and _location_shift(poi, wd) > MIN_MOVE_M:
            poi.location = Point(wd.lon, wd.lat, srid=4326)
            fields.append('location')
        if poi.heritage_status == HeritageStatus.NOT_EVALUATED and wd.heritage_designations:
            poi.heritage_status = heritage
            fields.append('heritage_status')
        if fields:
            poi.save(update_fields=fields + ['updated_at'])
    _upsert_source(poi, SourceKind.WIKIDATA, wd.qid, MatchMethod.DIRECT_ID, MatchStatus.CONFIRMED,
                   wd.url, wd.revision, asdict(wd), wikidata.DATA_LICENSE, now)
    for check in plan.osm:
        if check.place:
            data = {'name': check.place.name, 'lat': check.place.lat, 'lon': check.place.lon,
                    'tags': check.place.tags, 'distance_to_wikidata_m': check.distance_m, 'note': check.link.note}
            _upsert_source(poi, SourceKind.OSM, check.link.ref, check.link.match_method, check.link.match_status,
                           check.place.url, check.place.version, data, osm.DATA_LICENSE, now)


def _upsert_source(poi, kind, external_id, method, status, url, revision, data, license_id, now):
    source = PoiSource.objects.filter(source=kind, external_id=external_id).first()
    if source is None:
        PoiSource.objects.create(poi=poi, source=kind, external_id=external_id, match_method=method,
                                 match_status=status, source_url=url, source_revision=revision,
                                 retrieved_at=now, source_data=data, data_license=license_id)
    elif source.source_revision != revision:
        # La revisión humana (método y estado de asociación) no se toca
        source.source_url, source.source_revision = url, revision
        source.retrieved_at, source.source_data = now, data
        source.save(update_fields=['source_url', 'source_revision', 'retrieved_at', 'source_data'])
