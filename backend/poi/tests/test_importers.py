"""Importación de lugares desde Wikidata y OpenStreetMap."""
import io
from unittest import mock

from django.contrib.gis.geos import Point
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from ..importers import pilot, places
from ..importers.pilot import OsmLink
from ..integrations import http
from ..models import Category, HeritageStatus, LocationStatus, MatchMethod, MatchStatus, Poi, PoiSource, SourceKind, VerificationMethod
from .support import LAT, LON, QID, entry, FakeApis, osm_node, run_import, setUpModule, tearDownModule, wd_entity  # noqa: F401 (guardia de red del módulo)


class ImporterTests(TestCase):
    def test_dry_run_writes_nothing(self):
        plans = run_import(FakeApis(), apply=False)
        self.assertEqual(plans[0].action, places.CREATE)
        self.assertEqual((Poi.objects.count(), PoiSource.objects.count()), (0, 0))

    def test_apply_creates_provisional_poi_with_provenance(self):
        run_import(FakeApis())
        poi = Poi.objects.get()
        self.assertEqual((poi.location.x, poi.location.y), (LON, LAT))
        self.assertEqual(poi.location_status, LocationStatus.PROVISIONAL)
        self.assertEqual(poi.location_source, SourceKind.WIKIDATA)
        # WLM es fuente secundaria: nunca se marca oficial
        self.assertEqual(poi.heritage_status, HeritageStatus.SECONDARY_SOURCE)
        source = poi.sources.get()
        self.assertEqual((source.external_id, source.source_revision, source.data_license), (QID, '100', 'CC0-1.0'))

    def test_import_is_idempotent(self):
        run_import(FakeApis())
        plans = run_import(FakeApis())
        self.assertEqual(plans[0].action, places.UNCHANGED)
        self.assertEqual((Poi.objects.count(), PoiSource.objects.count()), (1, 1))

    def test_confirmed_osm_far_away_is_a_conflict_and_blocks_only_that_place(self):
        far = osm_node(10, LAT + 0.001, LON, tags={'name': 'Lugar', 'wikidata': QID})  # ~111 m
        apis = FakeApis({QID: wd_entity(), 'Q9': wd_entity('Q9', LAT - 0.01, LON)}, {'node/10': far})
        entries = [entry([OsmLink('node/10', MatchMethod.WIKIDATA_TAG, MatchStatus.CONFIRMED)]), entry(qid='Q9')]
        plans = run_import(apis, entries)
        self.assertEqual([p.action for p in plans], [places.CONFLICT, places.CREATE])
        self.assertEqual(list(PoiSource.objects.values_list('external_id', flat=True)), ['Q9'])

    def test_wrong_wikidata_tag_on_osm_is_a_conflict(self):
        apis = FakeApis(osm={'node/10': osm_node(10, LAT, LON, tags={'wikidata': 'Q777'})})
        plans = run_import(apis, [entry([OsmLink('node/10', MatchMethod.WIKIDATA_TAG, MatchStatus.CONFIRMED)])])
        self.assertEqual(plans[0].action, places.CONFLICT)
        self.assertEqual(Poi.objects.count(), 0)

    def test_pending_name_match_is_stored_pending_and_does_not_block(self):
        apis = FakeApis(osm={'node/10': osm_node(10, LAT + 0.001, LON)})
        plans = run_import(apis, [entry([OsmLink('node/10', MatchMethod.NAME, MatchStatus.PENDING, 'rotonda')])])
        self.assertEqual(plans[0].action, places.CREATE)
        self.assertTrue(any('no bloquea' in m for m in plans[0].messages))
        osm_source = PoiSource.objects.get(source=SourceKind.OSM)
        self.assertEqual(osm_source.match_status, MatchStatus.PENDING)
        self.assertEqual(osm_source.source_data['note'], 'rotonda')

    def test_unreadable_osm_does_not_block_wikidata(self):
        plans = run_import(FakeApis(), [entry([OsmLink('node/99', MatchMethod.NAME, MatchStatus.PENDING)])])
        self.assertEqual(plans[0].action, places.CREATE)
        self.assertEqual(PoiSource.objects.filter(source=SourceKind.OSM).count(), 0)

    def test_missing_entity_is_an_error_without_writes(self):
        plans = run_import(FakeApis(entities={}))
        self.assertEqual(plans[0].action, places.ERROR)
        self.assertEqual(Poi.objects.count(), 0)

    def test_wikidata_outage_raises_before_any_write(self):
        def down(url, params=None):
            raise http.ExternalServiceError('HTTP 503')
        with self.assertRaises(http.ExternalServiceError):
            run_import(down)
        self.assertEqual(Poi.objects.count(), 0)

    def test_verified_location_and_manual_review_are_preserved(self):
        apis = FakeApis(osm={'node/10': osm_node(10, LAT, LON)})
        run_import(apis, [entry([OsmLink('node/10', MatchMethod.NAME, MatchStatus.PENDING)])])
        poi = Poi.objects.get()
        poi.location = Point(LON + 0.0001, LAT, srid=4326)
        poi.location_status, poi.location_source = LocationStatus.VERIFIED, SourceKind.FIELD
        poi.location_verification_method = VerificationMethod.FIELD_GPS
        poi.location_accuracy_m, poi.location_verified_at = 4, timezone.now()
        poi.location_evidence, poi.name = 'Visita de campo', 'Nombre revisado'
        poi.save()
        PoiSource.objects.filter(source=SourceKind.OSM).update(match_status=MatchStatus.CONFIRMED)
        apis.entities[QID] = wd_entity(rev=200, lat=LAT + 0.0005)
        apis.osm['node/10'] = osm_node(10, LAT, LON, version=2)
        plans = run_import(apis, [entry([OsmLink('node/10', MatchMethod.NAME, MatchStatus.PENDING)])])
        self.assertEqual(plans[0].action, places.UPDATE)
        poi.refresh_from_db()
        self.assertEqual((poi.location.x, poi.name, poi.location_status),
                         (LON + 0.0001, 'Nombre revisado', LocationStatus.VERIFIED))
        osm_source = PoiSource.objects.get(source=SourceKind.OSM)
        self.assertEqual((osm_source.match_status, osm_source.source_revision), (MatchStatus.CONFIRMED, '2'))
        self.assertEqual(PoiSource.objects.get(source=SourceKind.WIKIDATA).source_revision, '200')

    def test_provisional_wikidata_location_follows_the_source(self):
        apis = FakeApis()
        run_import(apis)
        apis.entities[QID] = wd_entity(rev=101, lat=LAT + 0.0002)
        run_import(apis)
        self.assertAlmostEqual(Poi.objects.get().location.y, LAT + 0.0002)

    def test_nearby_poi_without_source_is_reported_as_possible_duplicate(self):
        Poi.objects.create(name='Semilla', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326))
        plans = run_import(FakeApis())
        self.assertEqual(plans[0].action, places.CONFLICT)
        self.assertEqual(Poi.objects.count(), 1)

    def test_osm_already_owned_by_another_poi_is_a_conflict(self):
        other = Poi.objects.create(name='Otro', category=Category.MONUMENT, location=Point(LON, LAT - 0.01, srid=4326))
        PoiSource.objects.create(poi=other, source=SourceKind.OSM, external_id='node/10', match_method=MatchMethod.MANUAL,
                                 match_status=MatchStatus.CONFIRMED, source_url='https://x.org', retrieved_at=timezone.now(),
                                 data_license='ODbL-1.0')
        apis = FakeApis(osm={'node/10': osm_node(10, LAT, LON)})
        plans = run_import(apis, [entry([OsmLink('node/10', MatchMethod.NAME, MatchStatus.PENDING)])])
        self.assertEqual(plans[0].action, places.CONFLICT)

    def test_command_defaults_to_dry_run(self):
        out = io.StringIO()
        with mock.patch.object(http, 'fetch_json', FakeApis()), \
                mock.patch.object(pilot, 'load_catalog', return_value=[entry()]):
            call_command('import_catalog', stdout=out)
        self.assertIn('DRY-RUN', out.getvalue())
        self.assertEqual(Poi.objects.count(), 0)
