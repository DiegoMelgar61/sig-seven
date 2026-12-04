"""Inventario OSM: conversión de Overpass, clasificación, identidad, accesos, duplicados e idempotencia.

Los objetos OSM son sintéticos (ids inventados dentro del cuadrado de prueba); nunca se llama a Overpass.
"""
from django.test import SimpleTestCase, TestCase

from ..importers import osm_elements
from ..importers.plan import CREATE, PROTECTED, REJECTED, UNCHANGED, apply_changes
from ..integrations import overpass
from ..models import (Category, ElementService, OrganizationalUnit, SpatialElement, UnitLocation, UnitType,
                      VerificationStatus)
from .support import seed_base


def ring(x0, y0, size=0.0004):
    pts = [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size), (x0, y0)]
    return [{'lon': x, 'lat': y} for x, y in pts]


def way(osm_id, geometry, nodes=None, **tags):
    return {'type': 'way', 'id': osm_id, 'version': 3, 'timestamp': '2024-01-01T00:00:00Z',
            'nodes': nodes or [], 'geometry': geometry, 'tags': tags}


def node(osm_id, lon, lat, **tags):
    return {'type': 'node', 'id': osm_id, 'version': 1, 'lon': lon, 'lat': lat, 'tags': tags}


FACULTY = way(10, ring(-63.199, -17.779), nodes=[1, 2, 3, 4, 1], building='university',
              name='Facultad de Ciencias Exactas y Tecnologia')  # sin tilde: coincide normalizado
OVERPASS = {'elements': [
    FACULTY,
    way(11, ring(-63.197, -17.779), building='yes', amenity='toilets'),
    way(12, ring(-63.195, -17.779), building='university', name='Facultad de Veterinaria'),
    way(13, ring(-63.193, -17.779), building='roof'),
    way(14, ring(-63.199, -17.775, 0.002), landuse='grass'),
    way(15, ring(-63.150, -17.700), building='yes'),  # fuera de la zona
    way(16, ring(-63.19899, -17.77899, 0.00038), building='yes'),  # duplica físicamente a way/10
    node(1, -63.199, -17.779, entrance='main'),  # vértice del contorno de way/10
    node(20, -63.200, -17.775, barrier='gate', access='private'),
    node(21, -63.191, -17.771, amenity='library', name='Biblioteca X'),
    node(22, -63.191, -17.772, amenity='theatre'),
    {'type': 'relation', 'id': 30, 'version': 2, 'tags': {'type': 'multipolygon', 'amenity': 'parking'},
     'members': [
         {'type': 'way', 'role': 'outer', 'geometry': ring(-63.196, -17.773)[:3]},
         {'type': 'way', 'role': 'outer', 'geometry': ring(-63.196, -17.773)[2:]},
     ]},
]}


class OverpassTests(SimpleTestCase):
    def test_query_asks_infrastructure_keys_and_gates_per_bbox(self):
        query = overpass.build_query([(-17.78, -63.2, -17.77, -63.19)])
        self.assertIn('building', query)
        self.assertIn('node[barrier=gate](-17.7800000,-63.2000000,-17.7700000,-63.1900000)', query)
        self.assertTrue(query.endswith('out meta geom;'))

    def test_download_uses_shared_client_restricted_to_overpass(self):
        calls = []
        overpass.download([(0, 0, 1, 1)], fetch_json=lambda url, params, **kw: calls.append((url, kw)) or {})
        self.assertEqual(calls[0][1]['allowed_hosts'], {'overpass-api.de'})

    def test_conversion_assembles_multipolygon_and_marks_building_vertex(self):
        features, errors = overpass.to_features(OVERPASS, '2026-12-04T00:00:00+00:00')
        self.assertEqual(errors, [])
        by_ref = {f'{f["properties"]["osm_tipo"]}/{f["properties"]["osm_id"]}': f for f in features}
        self.assertEqual(by_ref['relation/30']['geometry']['type'], 'Polygon')
        self.assertEqual(by_ref['way/10']['geometry']['type'], 'Polygon')
        self.assertEqual(by_ref['node/1']['properties']['osm_edificios'], ['way/10'])
        self.assertEqual(by_ref['way/10']['properties']['etiquetas']['building'], 'university')

    def test_open_multipolygon_is_reported_not_invented(self):
        broken = {'elements': [{'type': 'relation', 'id': 31, 'tags': {'type': 'multipolygon', 'building': 'yes'},
                                'members': [{'type': 'way', 'role': 'outer', 'geometry': ring(0, 0)[:3]}]}]}
        features, errors = overpass.to_features(broken, 'x')
        self.assertEqual((features, len(errors)), ([], 1))


class OsmElementsTests(TestCase):
    def setUp(self):
        base = seed_base()
        self.osm = base['osm']
        access = Category.objects.create(code='ACCESO', name='Accesos')
        Category.objects.create(code='ENTRADA', name='Entrada', parent=access, geometry_kind='PUNTO')
        for code, kind in (('PARQUEO', 'POLIGONO'), ('BIBLIOTECA', ''), ('SANITARIO', ''),
                           ('CAMPO_DEPORTIVO', 'POLIGONO'), ('AREA_VERDE', '')):
            Category.objects.create(code=code, name=code, geometry_kind=kind)
        for code, name in (('FAC_EXACTAS', 'Facultad de Ciencias Exactas y Tecnología'),
                           ('FAC_VETERINARIAS', 'Facultad de Ciencias Veterinarias')):
            OrganizationalUnit.objects.create(code=code, name=name, unit_type=UnitType.FACULTY, source=self.osm)
        self.features, _ = overpass.to_features(OVERPASS, '2026-12-04T00:00:00+00:00')

    def plan(self):
        return osm_elements.plan(self.features)

    def test_classification_identity_and_exclusions(self):
        changes, _ = self.plan()
        by_label = {(c.group, c.label): c for c in changes}
        element = lambda ref: by_label[(osm_elements.GROUP, ref)]
        self.assertEqual(element('way/10').values['category'].code, 'EDIFICIO')
        self.assertEqual(element('way/11').values['name'], 'Edificio sin nombre en OSM (way/11)')
        self.assertEqual(element('node/20').values['name'], 'Portón de acceso al predio')
        self.assertEqual(element('node/21').values['category'].code, 'BIBLIOTECA')
        self.assertEqual(element('relation/30').values['category'].code, 'PARQUEO')
        for ref in ('way/13', 'way/14', 'node/22'):
            self.assertEqual(element(ref).action, REJECTED, ref)
        self.assertIn('duplica físicamente a way/10', element('way/16').reason)
        self.assertNotIn((osm_elements.GROUP, 'way/15'), by_label)  # fuera de zona: ni se lista

    def test_apply_links_entrance_by_vertex_and_faculty_by_exact_name_only(self):
        apply_changes(self.plan()[0])
        door = SpatialElement.objects.get(code='OSM-N1')
        self.assertEqual(door.parent.code, 'OSM-W10')
        self.assertIsNone(SpatialElement.objects.get(code='OSM-N20').parent)
        self.assertEqual(list(UnitLocation.objects.values_list('unit__code', 'element__code')),
                         [('FAC_EXACTAS', 'OSM-W10')])  # «Facultad de Veterinaria» no coincide: pendiente
        self.assertTrue(ElementService.objects.filter(element__code='OSM-W11', category__code='SANITARIO').exists())
        faculty = SpatialElement.objects.get(code='OSM-W10')
        self.assertEqual((faculty.source.code, faculty.source_ref, faculty.source_version),
                         ('OSM', 'way/10', '3'))
        self.assertEqual(faculty.verification_status, VerificationStatus.IMPORTED)
        self.assertIn('building=university', faculty.notes)

    def test_reimport_is_idempotent_and_respects_verified(self):
        apply_changes(self.plan()[0])
        self.assertTrue(all(c.action in (UNCHANGED, REJECTED) for c in self.plan()[0]))
        SpatialElement.objects.filter(code='OSM-W10').update(verification_status=VerificationStatus.VERIFIED,
                                                             notes='Verificado en campo.')
        actions = {c.label: c.action for c in self.plan()[0] if c.group == osm_elements.GROUP}
        self.assertEqual(actions['way/10'], PROTECTED)
        self.assertEqual(actions['way/11'], UNCHANGED)

    def test_first_plan_creates(self):
        actions = {c.label: c.action for c in self.plan()[0] if c.group == osm_elements.GROUP}
        self.assertEqual(actions['way/10'], CREATE)
