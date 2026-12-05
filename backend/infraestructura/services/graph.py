"""Grafo de la red de senderos, sin E/S: nodos = vértices compartidos, aristas = tramos entre nodos.

Regla de conectividad: dos tramos se conectan solo si comparten un vértice (mismas coordenadas
redondeadas a PRECISION decimales, ≈1 cm). Un cruce sin vértice común (posible puente o error de
digitalización) NO se conecta, y un extremo cercano a otro tramo tampoco: no se inventan uniones.
"""
from dataclasses import dataclass, field
from collections import Counter
from math import hypot

# 7 decimales de grado ≈ 1,1 cm: absorbe solo el redondeo de la fuente, no une tramos separados
PRECISION = 7


@dataclass(frozen=True)
class Segment:
    """Tramo original. lonlat en WGS84 y xy en metros (proyección métrica) con los mismos vértices."""
    path_id: int
    zone: str
    path_type: str
    osm_class: str
    lonlat: tuple
    xy: tuple


@dataclass
class Edge:
    index: int
    u: tuple
    v: tuple
    segment: Segment
    lonlat: list
    xy: list
    cumulative: list  # distancia acumulada (m) en cada vértice de xy

    @property
    def length(self):
        return self.cumulative[-1]


@dataclass
class Graph:
    edges: list = field(default_factory=list)
    adjacency: dict = field(default_factory=dict)  # nodo -> [(arista, nodo vecino)]
    component: dict = field(default_factory=dict)  # nodo -> id de componente

    @property
    def component_count(self):
        return len(set(self.component.values()))

    def edge_component(self, edge):
        return self.component[edge.u]

    def component_sizes(self):
        """Tramos originales por componente, de mayor a menor."""
        paths = {}
        for edge in self.edges:
            paths.setdefault(self.edge_component(edge), set()).add(edge.segment.path_id)
        return sorted((len(p) for p in paths.values()), reverse=True)


def node_key(lon, lat, precision=PRECISION):
    return round(lon, precision), round(lat, precision)


def _cumulative(xy):
    total, result = 0.0, [0.0]
    for (x1, y1), (x2, y2) in zip(xy, xy[1:]):
        total += hypot(x2 - x1, y2 - y1)
        result.append(total)
    return result


def build_graph(segments, precision=PRECISION):
    """Divide cada tramo en sus vértices compartidos; no modifica ni une geometrías."""
    segments = list(segments)
    keys = [[node_key(lon, lat, precision) for lon, lat in s.lonlat] for s in segments]
    uses = Counter(k for segment_keys in keys for k in segment_keys)
    graph = Graph()
    for segment, segment_keys in zip(segments, keys):
        last = len(segment_keys) - 1
        cuts = [i for i, k in enumerate(segment_keys) if i in (0, last) or uses[k] > 1]
        for a, b in zip(cuts, cuts[1:]):
            xy = list(segment.xy[a:b + 1])
            cumulative = _cumulative(xy)
            if cumulative[-1] == 0:
                continue  # vértices repetidos: no hay tramo transitable
            edge = Edge(len(graph.edges), segment_keys[a], segment_keys[b], segment,
                        list(segment.lonlat[a:b + 1]), xy, cumulative)
            graph.edges.append(edge)
            graph.adjacency.setdefault(edge.u, []).append((edge, edge.v))
            graph.adjacency.setdefault(edge.v, []).append((edge, edge.u))
    _label_components(graph)
    return graph


def _label_components(graph):
    label = 0
    for start in graph.adjacency:
        if start in graph.component:
            continue
        stack = [start]
        graph.component[start] = label
        while stack:
            node = stack.pop()
            for _, neighbour in graph.adjacency[node]:
                if neighbour not in graph.component:
                    graph.component[neighbour] = label
                    stack.append(neighbour)
        label += 1
