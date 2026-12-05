"""Red transitable desde la base (solo lectura) con caché en memoria, y cálculo de rutas.

La caché se valida en cada consulta con una huella de los senderos (id, tipo, clase y geometría):
si un sendero cambia, se agrega o se elimina, el grafo se reconstruye. No escribe en la base ni
registra las coordenadas consultadas.
"""
import hashlib
import threading
import time
from dataclasses import dataclass

from django.contrib.gis.geos import Point

from ..models import Path, PathType, VerificationStatus
from .graph import Segment, build_graph
from .measure import METRIC_SRID
from . import routing

DEFAULT_MAX_SNAP_M = 25.0
MAX_SNAP_LIMIT_M = 100.0
# Se avisa cuando el punto usado sobre la red queda a más de esta distancia del pedido
SNAP_WARNING_M = 5.0
ALTERNATIVE_WARNING_M = 0.5
STEPS = 'steps'


@dataclass(frozen=True)
class TransitOptions:
    include_internal_roads: bool = False
    avoid_steps: bool = False

    def allows(self, path_type, osm_class):
        if path_type == PathType.INTERNAL_ROAD and not self.include_internal_roads:
            return False
        return not (self.avoid_steps and osm_class == STEPS)


_cache = {}
_lock = threading.Lock()


def _rows():
    # Un sendero rechazado en la verificación no es transitable
    return list(Path.objects.exclude(verification_status=VerificationStatus.REJECTED)
                .select_related('zone').order_by('id'))


def _signature(rows):
    digest = hashlib.sha256()
    for p in rows:
        digest.update(f'{p.pk}|{p.path_type}|{p.osm_class}|{p.zone.code}|'.encode())
        digest.update(bytes(p.geometry.wkb))
    return digest.hexdigest()


def _segment(path):
    metric = path.geometry.transform(METRIC_SRID, clone=True)
    return Segment(path.pk, path.zone.code, path.path_type, path.osm_class,
                   tuple(path.geometry.coords), tuple(metric.coords))


def network(options):
    """Grafo para las opciones dadas; reconstruido solo si los senderos cambiaron."""
    rows = _rows()
    signature = _signature(rows)
    with _lock:
        cached = _cache.get(options)
        if cached and cached[0] == signature:
            return cached[1], 0.0, True
        started = time.perf_counter()
        graph = build_graph(_segment(p) for p in rows if options.allows(p.path_type, p.osm_class))
        build_ms = (time.perf_counter() - started) * 1000
        _cache[options] = (signature, graph)
        return graph, build_ms, False


def clear_cache():
    with _lock:
        _cache.clear()


def _metric(lat, lon):
    return Point(lon, lat, srid=4326).transform(METRIC_SRID, clone=True).coords


def _snap_json(snap):
    if snap is None:
        return None
    lon, lat = snap.lonlat
    return {'lat': round(lat, 7), 'lon': round(lon, 7), 'snap_distance_m': round(snap.distance, 1),
            'path_id': snap.edge.segment.path_id}


MESSAGES = {
    routing.FOUND: 'Recorrido calculado sobre los senderos disponibles.',
    routing.ORIGIN_OFF_NETWORK: 'El origen está demasiado lejos de los senderos cartografiados.',
    routing.DESTINATION_OFF_NETWORK: 'El destino está demasiado lejos de los senderos cartografiados.',
    routing.DISCONNECTED: 'No encontramos un recorrido conectado entre estos puntos con los senderos disponibles.',
    routing.NO_PATH: 'No existe un recorrido transitable entre estos puntos.',
    routing.NO_DATA: 'No hay senderos cargados para calcular recorridos con estas opciones.',
}


def plan_route(origin, destination, options=TransitOptions(), max_snap_m=DEFAULT_MAX_SNAP_M):
    """origin y destination: (lat, lon). Devuelve un dict listo para el contrato HTTP."""
    graph, build_ms, cached = network(options)
    started = time.perf_counter()
    result = routing.find_route(graph, _metric(*origin), _metric(*destination), max_snap_m)
    search_ms = (time.perf_counter() - started) * 1000

    warnings = []
    if result.status == routing.FOUND:
        for label, snap, nearest in (('origen', result.origin, result.nearest_origin),
                                     ('destino', result.destination, result.nearest_destination)):
            if snap.distance > SNAP_WARNING_M:
                warnings.append(f'El {label} se ajustó {snap.distance:.0f} m hasta el sendero más cercano; '
                                'ese tramo de aproximación no forma parte del recorrido calculado.')
            # Solo se avisa si el tramo elegido queda apreciablemente más lejos que el más cercano
            if snap.distance - nearest.distance > ALTERNATIVE_WARNING_M:
                warnings.append(f'Para el {label} se usó un sendero a {snap.distance:.0f} m porque el más cercano '
                                f'({nearest.distance:.0f} m) no conecta con el otro extremo.')
        if any(e.segment.path_type == PathType.INTERNAL_ROAD for e in graph.edges
               if e.segment.path_id in set(result.path_ids)):
            warnings.append('El recorrido usa vías internas vehiculares; su tránsito peatonal no está confirmado.')
        warnings.append('Senderos importados de OpenStreetMap sin verificación en campo.')
    elif not options.include_internal_roads and result.status in (
            routing.DISCONNECTED, routing.ORIGIN_OFF_NETWORK, routing.DESTINATION_OFF_NETWORK):
        # Pista honesta: se comprueba en la red con vías internas, sin usarla para trazar nada
        wider, _, _ = network(TransitOptions(True, options.avoid_steps))
        retry = routing.find_route(wider, _metric(*origin), _metric(*destination), max_snap_m)
        if retry.status == routing.FOUND:
            warnings.append('Existiría un recorrido incluyendo vías internas vehiculares; no se usaron porque '
                            'su tránsito peatonal no está confirmado.')

    paths = {e.segment.path_id: e.segment for e in graph.edges}
    used = [paths[i] for i in result.path_ids]
    return {
        'status': result.status,
        'message': MESSAGES[result.status],
        'route': None if result.status != routing.FOUND else {
            'type': 'Feature',
            'geometry': {'type': 'LineString', 'coordinates': [[round(x, 7), round(y, 7)] for x, y in result.lonlat]},
            'properties': {'distance_m': round(result.distance_m, 1)},
        },
        'distance_m': round(result.distance_m, 1) if result.status == routing.FOUND else None,
        'origin': {'requested': {'lat': origin[0], 'lon': origin[1]},
                   'snapped': _snap_json(result.origin or result.nearest_origin)},
        'destination': {'requested': {'lat': destination[0], 'lon': destination[1]},
                        'snapped': _snap_json(result.destination or result.nearest_destination)},
        'component': None if result.component is None else {
            'id': result.component,
            'paths': len({e.segment.path_id for e in graph.edges if graph.edge_component(e) == result.component}),
        },
        'zones': sorted({s.zone for s in used}),
        'path_ids': result.path_ids,
        'options': {'include_internal_roads': options.include_internal_roads, 'avoid_steps': options.avoid_steps,
                    'max_snap_m': max_snap_m},
        'warnings': warnings,
        'timing_ms': {'graph_build': round(build_ms, 1), 'search': round(search_ms, 1), 'graph_cached': cached},
    }
