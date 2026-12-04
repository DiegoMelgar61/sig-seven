"""Diagnóstico de conectividad de la red de senderos; no repara ni inventa conexiones."""
from collections import Counter

# 7 decimales ≈ 1 cm: dos tramos se conectan solo si comparten un vértice
PRECISION = 7


def _key(coord):
    return round(coord[0], PRECISION), round(coord[1], PRECISION)


def diagnose(lines):
    """lines: iterable de (id, coordenadas [(lon, lat), ...]). Devuelve componentes y extremos sueltos."""
    lines = list(lines)
    parent = {}

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    degree = Counter()
    for _, coords in lines:
        keys = [_key(c) for c in coords]
        for key in keys:
            parent.setdefault(key, key)
        for a, b in zip(keys, keys[1:]):
            parent[find(a)] = find(b)
            degree[a] += 1
            degree[b] += 1
    components = {}
    for line_id, coords in lines:
        components.setdefault(find(_key(coords[0])), []).append(line_id)
    groups = sorted(components.values(), key=len, reverse=True)
    dangling = sum(1 for _, coords in lines for end in (coords[0], coords[-1]) if degree[_key(end)] == 1)
    return {'components': len(groups), 'component_sizes': [len(g) for g in groups],
            'isolated_ids': [i for g in groups[1:] for i in g], 'dangling_ends': dangling}
