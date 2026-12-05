"""Ajuste a la red y camino mínimo (Dijkstra) sobre el grafo de senderos, sin E/S.

Las coordenadas de consulta llegan ya proyectadas a metros. El origen y el destino se insertan como
nodos virtuales sobre la arista más cercana; nunca se persisten ni se unen en línea recta.
"""
import heapq
from dataclasses import dataclass, field
from math import hypot

FOUND = 'RUTA_ENCONTRADA'
ORIGIN_OFF_NETWORK = 'ORIGEN_FUERA_DE_RED'
DESTINATION_OFF_NETWORK = 'DESTINO_FUERA_DE_RED'
DISCONNECTED = 'COMPONENTES_DESCONECTADAS'
NO_PATH = 'SIN_RECORRIDO'
NO_DATA = 'DATOS_INSUFICIENTES'

# Un punto se puede ajustar a otros tramos si están a lo sumo este margen más lejos que el más cercano:
# evita decidir la conectividad por un único segmento cuando hay dos casi equidistantes
CANDIDATE_MARGIN_M = 10.0


@dataclass
class Snap:
    edge: object
    offset: float      # metros desde edge.u a lo largo de la arista
    distance: float    # metros desde el punto pedido hasta la red
    lonlat: tuple      # punto usado sobre la red


@dataclass
class RouteResult:
    status: str
    origin: Snap = None
    destination: Snap = None
    lonlat: list = field(default_factory=list)
    distance_m: float = 0.0
    path_ids: list = field(default_factory=list)
    component: int = None
    nearest_origin: Snap = None
    nearest_destination: Snap = None


def _project(point, edge):
    """Punto más cercano de la arista: (distancia, desplazamiento desde u, lonlat)."""
    px, py = point
    best = None
    for i, ((x1, y1), (x2, y2)) in enumerate(zip(edge.xy, edge.xy[1:])):
        dx, dy = x2 - x1, y2 - y1
        span = dx * dx + dy * dy
        t = 0.0 if span == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / span))
        distance = hypot(px - (x1 + t * dx), py - (y1 + t * dy))
        if best is None or distance < best[0]:
            best = (distance, i, t)
    distance, i, t = best
    (lon1, lat1), (lon2, lat2) = edge.lonlat[i], edge.lonlat[i + 1]
    offset = edge.cumulative[i] + t * (edge.cumulative[i + 1] - edge.cumulative[i])
    # Interpolación lineal en lon/lat con la misma fracción: error despreciable en tramos de metros
    return distance, offset, (lon1 + t * (lon2 - lon1), lat1 + t * (lat2 - lat1))


def snap_candidates(graph, point, max_distance):
    """Aristas a menos de max_distance, la mejor por componente, ordenadas por distancia."""
    best = {}
    for edge in graph.edges:
        distance, offset, lonlat = _project(point, edge)
        if distance > max_distance:
            continue
        component = graph.edge_component(edge)
        if component not in best or distance < best[component].distance:
            best[component] = Snap(edge, offset, distance, lonlat)
    candidates = sorted(best.values(), key=lambda s: s.distance)
    if not candidates:
        return []
    limit = candidates[0].distance + CANDIDATE_MARGIN_M
    return [c for c in candidates if c.distance <= limit]


def _cut(edge, a, b):
    """Geometría (lonlat) de la arista entre los desplazamientos a y b; invertida si a > b."""
    low, high = min(a, b), max(a, b)
    points = [_at(edge, low)]
    points += [edge.lonlat[i] for i, c in enumerate(edge.cumulative) if low < c < high]
    points.append(_at(edge, high))
    return points if a <= b else points[::-1]


def _at(edge, offset):
    c = edge.cumulative
    for i in range(len(c) - 1):
        if offset <= c[i + 1] or i == len(c) - 2:
            span = c[i + 1] - c[i]
            t = 0.0 if span == 0 else (offset - c[i]) / span
            (lon1, lat1), (lon2, lat2) = edge.lonlat[i], edge.lonlat[i + 1]
            return lon1 + t * (lon2 - lon1), lat1 + t * (lat2 - lat1)
    return edge.lonlat[0]


_ORIGIN, _DESTINATION = ('virtual', 'origen'), ('virtual', 'destino')


def _dijkstra(graph, origin, destination):
    """Camino mínimo entre dos ajustes; devuelve (distancia, geometría lonlat, ids de tramos) o None."""
    o, d = origin.edge, destination.edge
    # Arcos virtuales: (destino, costo, geometría, id del tramo original)
    extra = {_ORIGIN: [(o.u, origin.offset, _cut(o, origin.offset, 0), o.segment.path_id),
                       (o.v, o.length - origin.offset, _cut(o, origin.offset, o.length), o.segment.path_id)]}
    into_destination = {d.u: (destination.offset, _cut(d, 0, destination.offset)),
                        d.v: (d.length - destination.offset, _cut(d, d.length, destination.offset))}
    if o is d:
        extra[_ORIGIN].append((_DESTINATION, abs(destination.offset - origin.offset),
                               _cut(o, origin.offset, destination.offset), o.segment.path_id))

    distances = {_ORIGIN: 0.0}
    previous = {}
    queue = [(0.0, 0, _ORIGIN)]
    counter = 1
    while queue:
        cost, _, node = heapq.heappop(queue)
        if node == _DESTINATION:
            break
        if cost > distances.get(node, float('inf')):
            continue
        arcs = list(extra.get(node, []))
        for edge, neighbour in graph.adjacency.get(node, []):
            forward = edge.u == node and edge.v == neighbour
            arcs.append((neighbour, edge.length, edge.lonlat if forward else edge.lonlat[::-1],
                         edge.segment.path_id))
        if node in into_destination:
            length, geometry = into_destination[node]
            arcs.append((_DESTINATION, length, geometry, d.segment.path_id))
        for neighbour, length, geometry, path_id in arcs:
            candidate = cost + length
            if candidate < distances.get(neighbour, float('inf')):
                distances[neighbour] = candidate
                previous[neighbour] = (node, geometry, path_id)
                heapq.heappush(queue, (candidate, counter, neighbour))
                counter += 1
    if _DESTINATION not in previous:
        return None
    geometry, path_ids, node = [], [], _DESTINATION
    while node != _ORIGIN:
        node, part, path_id = previous[node]
        geometry = list(part) + geometry[1:] if geometry else list(part)
        if not path_ids or path_ids[0] != path_id:
            path_ids.insert(0, path_id)
    return distances[_DESTINATION], _dedupe(geometry), path_ids


def _dedupe(points):
    result = []
    for p in points:
        if not result or p != result[-1]:
            result.append(p)
    return result


def find_route(graph, origin_xy, destination_xy, max_snap_m):
    """Ruta mínima entre dos puntos en metros. El ajuste no se suma al recorrido."""
    if not graph.edges:
        return RouteResult(NO_DATA)
    origins = snap_candidates(graph, origin_xy, max_snap_m)
    destinations = snap_candidates(graph, destination_xy, max_snap_m)
    nearest_o = origins[0] if origins else None
    nearest_d = destinations[0] if destinations else None
    if not origins:
        return RouteResult(ORIGIN_OFF_NETWORK, nearest_destination=nearest_d)
    if not destinations:
        return RouteResult(DESTINATION_OFF_NETWORK, nearest_origin=nearest_o)
    pairs = [(o, d) for o in origins for d in destinations
             if graph.edge_component(o.edge) == graph.edge_component(d.edge)]
    if not pairs:
        return RouteResult(DISCONNECTED, nearest_origin=nearest_o, nearest_destination=nearest_d)
    best = None
    for o, d in pairs:
        found = _dijkstra(graph, o, d)
        if found is None:
            continue
        # Criterio de elección entre candidatos: recorrido + ajustes (el ajuste se informa aparte)
        score = found[0] + o.distance + d.distance
        if best is None or score < best[0]:
            best = (score, o, d, found)
    if best is None:
        return RouteResult(NO_PATH, nearest_origin=nearest_o, nearest_destination=nearest_d)
    _, o, d, (distance, geometry, path_ids) = best
    return RouteResult(FOUND, o, d, geometry, distance, path_ids, graph.edge_component(o.edge),
                       nearest_o, nearest_d)
