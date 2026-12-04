"""Aceptación HTTP contra DEV. Solo lee el catálogo; las fotos son sintéticas y se generan en memoria."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
from json import dumps, loads
from math import isclose
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from django.apps import apps
from django.contrib.gis.geos import GEOSGeometry, LineString
from django.db import connection, transaction

from infraestructura.services.measure import METRIC_SRID
from infraestructura.services.route_network import TransitOptions, network
from .test_photo_search import photo

ORIGIN = 'http://127.0.0.1:8000'
CATALOG = '/api/infraestructura/'
ROUTES = CATALOG + 'rutas/calcular/'
PHOTO = CATALOG + 'buscar-por-foto/'


def call(path, *, data=None, mime='application/json', expect=200, retry_throttle=False):
    url = urlsplit(path)
    request = Request(ORIGIN + url.path + ('?' + url.query if url.query else ''),
                      data=data, headers={'Content-Type': mime})
    for attempt in range(2):
        try:
            response = urlopen(request, timeout=25)
        except HTTPError as error:
            response = error
        with response:
            code = response.status
            if code == 429 and retry_throttle and attempt == 0:
                sleep(min(60, max(1, int(response.headers.get('Retry-After', '60')))))
                continue
            assert code == expect, f'{url.path}: esperaba HTTP {expect}, devolvió {code}'
            return loads(response.read()), response.headers


def pages(resource):
    url = f'{CATALOG}{resource}/?page_size=50'
    records, seen = {}, set()
    for _ in range(100):
        assert url not in seen, 'Paginación cíclica'
        seen.add(url)
        body, _ = call(url)
        for item in body['features']:
            assert item['id'] not in records, f'Fila repetida en {resource}'
            records[item['id']] = item
        if not body['next']:
            assert len(records) == body['count'], f'Conteo distinto en {resource}'
            return records, len(seen)
        url = body['next']
    raise AssertionError('La paginación no terminó')


def snapshot():
    """Huella sobre todas las columnas de ambos catálogos, sin volcar su contenido."""
    fingerprint = sha256()
    counts = {}
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute('SET TRANSACTION READ ONLY')
        cursor.execute('SHOW server_version')
        postgres = cursor.fetchone()[0]
        cursor.execute('SELECT PostGIS_Lib_Version()')
        postgis = cursor.fetchone()[0]
        for app in ('infraestructura', 'poi'):
            for model in sorted(apps.get_app_config(app).get_models(), key=lambda m: m._meta.db_table):
                table = model._meta.db_table
                name = connection.ops.quote_name(table)
                pk = connection.ops.quote_name(model._meta.pk.column)
                cursor.execute(f'SELECT row_to_json(t)::text FROM {name} AS t ORDER BY {pk}')
                rows = cursor.fetchall()
                counts[table] = len(rows)
                fingerprint.update(f'{table}\n'.encode())
                for row, in rows:
                    fingerprint.update(row.encode())
                    fingerprint.update(b'\n')
    return postgres, postgis, counts, fingerprint.hexdigest()


def verify_catalog(counts):
    elements, element_pages = pages('elementos')
    paths, path_pages = pages('senderos')
    zones, _ = call(CATALOG + 'zonas/')
    historic, _ = call('/api/poi/')
    units, _ = call(CATALOG + 'unidades/')
    services, _ = call(CATALOG + 'servicios/')
    assert len(zones['features']) == counts['ZONA']
    assert len(elements) == counts['ELEMENTO_ESPACIAL']
    assert len(paths) == counts['SENDERO']
    assert len(units['results']) == counts['UNIDAD_ORGANIZACIONAL']
    assert len(services['results']) == counts['ELEMENTO_SERVICIO']
    assert len(historic['features']) == counts['POI']
    geometry_types = Counter(f['geometry']['type'] if f['geometry'] else 'null' for f in elements.values())
    for f in (*zones['features'], *elements.values(), *paths.values()):
        p = f['properties']
        if p['source'] == 'OSM':
            assert p['attribution'] and p['verification_status'] in ('IMPORTADO', 'VERIFICADO', 'RECHAZADO')
        geometry = f['geometry']
        if not geometry:
            continue
        projected = GEOSGeometry(dumps(geometry)).transform(METRIC_SRID, clone=True)
        if geometry['type'] in ('Polygon', 'MultiPolygon'):
            assert p['area_status'] == 'AVAILABLE' and isclose(p['area_m2'], projected.area, abs_tol=0.05)
        elif geometry['type'] == 'Point':
            assert p['area_m2'] is None and p['area_status'] == 'UNAVAILABLE'
        else:
            assert isclose(p['length_m'], projected.length, abs_tol=0.05)
    target, = (f for f in elements.values() if f['properties']['code'] == 'OSM-W250729567')
    detail, _ = call(f'{CATALOG}elementos/{target["id"]}/')
    assert detail == target
    p = target['properties']
    assert p['name'] == 'Módulo 243' and p['area_m2'] > 0
    filtered, _ = call(CATALOG + 'elementos/?zona=MOD&categoria=EDIFICIO&page_size=500')
    matching = {f['id'] for f in elements.values() if (f['properties']['zone'], f['properties']['category'])
                == ('MOD', 'EDIFICIO')}
    assert {f['id'] for f in filtered['features']} == matching
    print(f'Catálogo: {len(zones["features"])} zonas; {len(elements)} elementos/{element_pages} páginas; '
          f'{len(paths)} senderos/{path_pages} páginas; {dict(geometry_types)}; '
          f'{len(units["results"])} unidades; {len(services["results"])} servicios.')
    print(f'Módulo 243: id {target["id"]}, {p["code"]}, {p["area_m2"]:.1f} m²; filtro MOD + EDIFICIO {len(matching)}.')
    print('Categorías con elementos:', dict(sorted(Counter(
        f['properties']['category'] for f in elements.values()).items())))
    print(f'Catálogo histórico: {len(historic["features"])} monumentos.')
    call(CATALOG + 'elementos/', data=b'{}', expect=405)
    return target, paths


def midpoint(edge, fraction=0.5):
    point = LineString(edge.xy, srid=METRIC_SRID).interpolate(edge.length * fraction)
    point.srid = METRIC_SRID
    lon, lat = point.transform(4326, clone=True).coords
    return {'lat': lat, 'lon': lon}


def path_pair(graph, zone):
    candidates = (
        (a, b) for incident in graph.adjacency.values()
        for (a, _), (b, _) in combinations(incident, 2)
        if a.segment.path_id != b.segment.path_id and a.segment.zone == b.segment.zone == zone
    )
    return max(candidates, key=lambda pair: min(edge.length for edge in pair))


def post_route(label, origin, destination, paths, *, include_roads=False, status='RUTA_ENCONTRADA'):
    payload = {'origin': origin, 'destination': destination, 'include_internal_roads': include_roads, 'max_snap_m': 1}
    result, _ = call(ROUTES, data=dumps(payload).encode())
    assert result['status'] == status, (label, result['status'])
    if status != 'RUTA_ENCONTRADA':
        assert result['route'] is None and result['distance_m'] is None and not result['path_ids']
        print(f'Ruta {label}: {status}; sin geometría.')
        return result
    assert result['path_ids'] and result['warnings']
    line = GEOSGeometry(dumps(result['route']['geometry'])).transform(METRIC_SRID, clone=True)
    assert isclose(line.length, result['distance_m'], abs_tol=0.15)
    coverage = None
    for pk in result['path_ids']:
        path = paths[pk]
        props = path['properties']
        assert include_roads or props['path_type'] == 'PEATONAL'
        assert props['verification_status'] != 'RECHAZADO'
        projected = GEOSGeometry(dumps(path['geometry'])).transform(METRIC_SRID, clone=True)
        coverage = projected if coverage is None else coverage.union(projected)
    assert line.difference(coverage.buffer(0.15)).empty, f'{label}: ruta fuera de trazas declaradas'
    coords = result['route']['geometry']['coordinates']
    for name, endpoint in (('origin', coords[0]), ('destination', coords[-1])):
        snap = result[name]['snapped']
        assert endpoint == [snap['lon'], snap['lat']]
    print(f'Ruta {label}: {status}; {result["distance_m"]:.1f} m, tramos {result["path_ids"]}.')
    return result


def verify_routes(paths):
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute('SET TRANSACTION READ ONLY')
        pedestrian, _, _ = network(TransitOptions())
        all_paths, _, _ = network(TransitOptions(include_internal_roads=True))
    cam, mod, val = path_pair(pedestrian, 'CAM'), path_pair(pedestrian, 'MOD'), path_pair(all_paths, 'VAL')
    for zone, pair in [('CAM', cam), ('MOD', mod), ('VAL', val)]:
        result = post_route(zone, midpoint(pair[0]), midpoint(pair[1]), paths, include_roads=zone == 'VAL')
        assert result['zones'] == [zone] and len(result['path_ids']) >= 2
    edge = cam[0]
    result = post_route('mismo tramo', midpoint(edge, 0.3), midpoint(edge, 0.7), paths)
    assert result['path_ids'] == [edge.segment.path_id]
    assert isclose(result['distance_m'], edge.length * 0.4, abs_tol=0.15)
    assert pedestrian.edge_component(cam[0]) != pedestrian.edge_component(mod[0])
    post_route('CAM–MOD', midpoint(cam[0]), midpoint(mod[0]), paths, status='COMPONENTES_DESCONECTADAS')
    # Punto sintético de consulta (no se incorpora al inventario), lejos de las tres zonas.
    post_route('origen fuera', {'lat': -17.8, 'lon': -63.3}, midpoint(mod[0]), paths, status='ORIGEN_FUERA_DE_RED')
    invalid = {'origin': midpoint(cam[0]), 'destination': midpoint(cam[1]), 'max_snap_m': 'NaN'}
    body, _ = call(ROUTES, data=dumps(invalid).encode(), expect=400)
    assert 'max_snap_m' in body
    print('Ruta con radio no finito: HTTP 400.')


def upload(data, expect=200):
    header = (b'--sig-acceptance\r\nContent-Disposition: form-data; name="photo"; '
              b'filename="acceptance-uagrm10.png"\r\nContent-Type: image/png\r\n\r\n')
    return call(PHOTO, data=header + data + b'\r\n--sig-acceptance--\r\n',
                mime='multipart/form-data; boundary=sig-acceptance', expect=expect, retry_throttle=True)


def verify_ocr(target):
    for label, text, expected in [
        ('Módulo 243', 'UAGRM MODULO 243', 'MATCH'),
        ('dos módulos', 'MODULO 243   MODULO 212', 'AMBIGUOUS'),
        ('genérico', 'BIBLIOTECA', 'AMBIGUOUS'),
        ('ajeno', 'ESTACION FERROVIARIA QA-91720', 'INSUFFICIENT'),
        ('sin texto', None, 'INSUFFICIENT'),
    ]:
        result, headers = upload(photo(text, size=(1450, 300)).read())
        assert result['status'] == expected, (label, result['status'])
        assert headers['Cache-Control'] == 'no-store'
        if expected == 'INSUFFICIENT':
            assert not result['candidates']
        if label == 'Módulo 243':
            candidate, = result['candidates']
            assert candidate['element_id'] == target['id'] and candidate['geometry'] == target['geometry']
            assert candidate['element_code'] == target['properties']['code']
        if label == 'dos módulos':
            assert {c['name'] for c in result['candidates']} == {'Módulo 243', 'Módulo 212'}
        print(f'OCR {label}: {expected} ({len(result["candidates"])} candidatos).')
    upload(b'invalid PNG', expect=400)
    upload(b'x' * (8 * 1024 * 1024 + 20000), expect=413)
    print('OCR inválida/Excesiva: HTTP 400/413.')


def main():
    before = snapshot()
    print(f'PostgreSQL {before[0]}; PostGIS {before[1]}.')
    target, paths = verify_catalog(before[2])
    verify_routes(paths)
    verify_ocr(target)
    after = snapshot()
    assert before == after, 'Cambió el contenido del inventario durante la prueba.'
    print(f'Inventario universitario e histórico sin escrituras observadas: SHA-256 {after[3]}.')


if __name__ == '__main__':
    main()
