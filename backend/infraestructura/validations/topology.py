"""Diagnóstico topológico de la red de senderos (solo lectura): informa, no corrige ni conecta."""
from itertools import combinations

from django.contrib.gis.geos import LineString, Point

from ..models import Path
from ..services.graph import Segment, build_graph, node_key
from ..services.measure import METRIC_SRID
from ..services.route_network import TransitOptions

# Distancias para listar extremos sueltos cercanos a otro tramo: evidencia para revisar en campo,
# nunca para unir automáticamente
NEAR_MISS_M = (0.5, 1.0, 2.0, 5.0)
# Debajo de esto, un extremo "toca" otro tramo sin compartir vértice (unión sin nodo en la fuente)
TOUCH_M = 0.05


def _load():
    rows = list(Path.objects.select_related('zone').order_by('id'))
    segments, metric, refs = [], {}, {}
    for p in rows:
        refs[p.pk] = p.source_ref or str(p.pk)
        m = p.geometry.transform(METRIC_SRID, clone=True)
        segments.append(Segment(p.pk, p.zone.code, p.path_type, p.osm_class, tuple(p.geometry.coords),
                                tuple(m.coords)))
        metric[p.pk] = m
    return segments, metric, refs


def _lonlat(metric_point):
    p = metric_point.transform(4326, clone=True)
    return round(p.x, 7), round(p.y, 7)


def _issue(kind, path_ids, refs, point, distance, check):
    lon, lat = _lonlat(point)
    return {'tipo': kind, 'senderos': ' '.join(map(str, path_ids)),
            'id_origen': ' '.join(refs[i] for i in path_ids), 'lat': lat, 'lon': lon,
            'distancia_m': '' if distance is None else round(distance, 2), 'verificar': check}


def analyze():
    segments, metric, refs = _load()
    issues = []
    vertices = {s.path_id: {node_key(*c) for c in s.lonlat} for s in segments}
    duplicates, overlaps, crossings, touches = [], [], [], []
    for a, b in combinations(segments, 2):
        ga, gb = metric[a.path_id], metric[b.path_id]
        if not ga.envelope.buffer(NEAR_MISS_M[-1]).intersects(gb.envelope):
            continue
        if ga.equals(gb):
            duplicates.append((a.path_id, b.path_id))
            continue
        if not ga.intersects(gb):
            continue
        shared = vertices[a.path_id] & vertices[b.path_id]
        inter = ga.intersection(gb)
        if inter.length > 0:
            overlaps.append((a.path_id, b.path_id, round(inter.length, 1)))
        elif not shared:
            # Se cruzan sin vértice común: puede ser un puente o un error; no se conectan
            crossings.append((a.path_id, b.path_id))
            issues.append(_issue('CRUCE_SIN_VERTICE', (a.path_id, b.path_id), refs, inter.centroid, None,
                                 '¿Se puede pasar de un tramo al otro o hay desnivel (puente, escalera)?'))

    graph_all = build_graph(segments)
    dangling = []
    for s in segments:
        for end_xy, end_ll in ((s.xy[0], s.lonlat[0]), (s.xy[-1], s.lonlat[-1])):
            if len(graph_all.adjacency.get(node_key(*end_ll), [])) == 1:
                dangling.append((s, Point(end_xy, srid=METRIC_SRID)))
    near = {d: 0 for d in NEAR_MISS_M}
    for s, end in dangling:
        others = [metric[o.path_id].distance(end) for o in segments if o.path_id != s.path_id
                  and metric[o.path_id].envelope.buffer(NEAR_MISS_M[-1]).intersects(end)]
        closest = min(others, default=None)
        if closest is None:
            continue
        if closest <= TOUCH_M:
            touches.append(s.path_id)
        if closest <= NEAR_MISS_M[-1]:
            issues.append(_issue('EXTREMO_CERCANO', (s.path_id,), refs, end, closest,
                                 '¿El sendero continúa hasta el tramo vecino o termina aquí?'))
        for d in NEAR_MISS_M:
            if closest <= d:
                near[d] += 1

    modes = {
        'todas las vías': TransitOptions(include_internal_roads=True),
        'solo peatonal': TransitOptions(),
        'peatonal sin escalones': TransitOptions(avoid_steps=True),
    }
    by_mode = {}
    for label, options in modes.items():
        graph = build_graph(s for s in segments if options.allows(s.path_type, s.osm_class))
        by_zone = {}
        for zone in sorted({s.zone for s in segments}):
            zone_graph = build_graph(s for s in segments
                                     if s.zone == zone and options.allows(s.path_type, s.osm_class))
            by_zone[zone] = {'components': zone_graph.component_count,
                             'sizes': zone_graph.component_sizes(), 'edges': len(zone_graph.edges)}
        by_mode[label] = {'components': graph.component_count, 'edges': len(graph.edges), 'zones': by_zone}
    # Tramos fuera de la componente principal de su zona y escaleras: puntos a revisar en campo
    for zone in sorted({s.zone for s in segments}):
        zone_graph = build_graph(s for s in segments if s.zone == zone)
        groups = {}
        for edge in zone_graph.edges:
            groups.setdefault(zone_graph.edge_component(edge), set()).add(edge.segment.path_id)
        for ids in sorted(groups.values(), key=len, reverse=True)[1:]:
            ids = sorted(ids)
            issues.append(_issue('COMPONENTE_AISLADA', ids, refs, metric[ids[0]].interpolate_normalized(0.5), None,
                                 f'¿Estos {len(ids)} tramo(s) de {zone} se conectan con la red principal?'))
    for seg in segments:
        if seg.osm_class == 'steps':
            issues.append(_issue('ESCALERA', (seg.path_id,), refs, metric[seg.path_id].interpolate_normalized(0.5),
                                 None, '¿Existe rampa o recorrido alternativo sin escalones?'))
    return {
        'segments': len(segments), 'duplicates': duplicates, 'overlaps': overlaps, 'crossings': crossings,
        'dangling_ends': len(dangling), 'touching_without_vertex': sorted(set(touches)),
        'near_miss': near, 'modes': by_mode, 'issues': issues,
        'total_length_m': round(sum(LineString(s.xy).length for s in segments), 1),
    }
