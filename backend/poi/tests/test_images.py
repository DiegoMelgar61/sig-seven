"""Registro, descarga y deduplicación de imágenes."""
import hashlib
import io
import tempfile
from unittest import mock

from django.contrib.gis.geos import Point
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from PIL import Image

from ..importers import images
from ..integrations import commons, http
from ..models import Category, CurationStatus, ImageOrigin, ImagePurpose, Poi, PoiImage
from ..services import image_hash
from ..validations import integrity
from .support import LAT, LON, QID, commons_page, FakeCommons, png_bytes, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class ImageTests(TestCase):
    def setUp(self):
        self.poi = Poi.objects.create(name='Lugar', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326))

    def _image(self, **kwargs):
        defaults = {'poi': self.poi, 'purpose': ImagePurpose.REFERENCE, 'origin': ImageOrigin.FIELD,
                    'author': 'Ana', 'attribution': 'Ana, CC-BY-4.0', 'license': 'CC-BY-4.0'}
        return PoiImage.objects.create(**(defaults | kwargs))

    def test_license_normalization(self):
        self.assertEqual(commons.normalize_license('CC BY-SA 4.0'), 'CC-BY-SA-4.0')
        self.assertEqual(commons.normalize_license('CC0'), 'CC0-1.0')
        self.assertEqual(commons.normalize_license('Public domain'), 'PD')

    def test_registration_is_pending_with_attribution_and_skips_bad_licenses(self):
        fake = FakeCommons([commons_page(1, 'a' * 40), commons_page(2, 'b' * 40, license_name='GFDL'),
                            commons_page(3, 'c' * 40, mime='image/tiff')])
        decisions = images.plan_registration(QID, 'Lugar category', fetch_json=fake, pause=lambda: None)
        self.assertEqual([d.action for d in decisions], [images.REGISTER, images.SKIPPED, images.SKIPPED])
        self.assertEqual(PoiImage.objects.count(), 0)
        self.assertEqual(images.apply_registration(self.poi, decisions), 1)
        row = PoiImage.objects.get()
        self.assertEqual((row.curation_status, row.purpose, row.author, row.license),
                         (CurationStatus.PENDING, ImagePurpose.REFERENCE, 'Ana', 'CC-BY-SA-4.0'))
        self.assertIn('via Wikimedia Commons', row.attribution)
        self.assertEqual((row.capture_location.x, row.capture_location.y), (LON, LAT))

    def test_registration_detects_existing_pageid_and_duplicate_sha1(self):
        self._image(origin=ImageOrigin.COMMONS, commons_pageid=1, source_sha1='a' * 40)
        fake = FakeCommons([commons_page(1, 'a' * 40), commons_page(2, 'a' * 40)])
        decisions = images.plan_registration(QID, '', fetch_json=fake, pause=lambda: None)
        self.assertEqual([d.action for d in decisions], [images.EXISTS, images.DUPLICATE])

    def test_dry_run_detects_duplicates_across_places_of_the_batch(self):
        fake = FakeCommons([commons_page(1, 'a' * 40)])
        claimed = {'pageids': set(), 'sha1': set()}
        first = images.plan_registration('Q1', '', fetch_json=fake, pause=lambda: None, claimed=claimed)
        images.claim(claimed, first)
        second = images.plan_registration('Q2', '', fetch_json=fake, pause=lambda: None, claimed=claimed)
        self.assertEqual((first[0].action, second[0].action), (images.REGISTER, images.EXISTS))
        self.assertEqual(second[0].reason, 'asignada a otro lugar del lote')

    def test_approved_image_requires_attribution(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._image(curation_status=CurationStatus.APPROVED, attribution='')

    def test_out_of_catalog_image_has_no_poi(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._image(purpose=ImagePurpose.OUT_OF_CATALOG)
        self._image(poi=None, purpose=ImagePurpose.OUT_OF_CATALOG)

    def test_only_approved_images_are_downloadable(self):
        self._image(file_url='https://x.org/1.png')
        approved = self._image(file_url='https://x.org/2.png', curation_status=CurationStatus.APPROVED)
        self.assertEqual(list(images.downloadable()), [approved])

    def test_download_verifies_hash_and_content(self):
        data = png_bytes()
        row = self._image(file_url='https://x.org/1.png', curation_status=CurationStatus.APPROVED,
                          origin=ImageOrigin.COMMONS, commons_pageid=7, source_sha1=hashlib.sha1(data).hexdigest())
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            with self.assertRaises(ValueError):
                images.download_image(row, fetch_bytes=lambda url, **kw: data + b'x')
            with self.assertRaises(ValueError):
                row.source_sha1 = ''
                images.download_image(row, fetch_bytes=lambda url, **kw: b'no es imagen')
            images.download_image(row, fetch_bytes=lambda url, **kw: data)
            row.refresh_from_db()
            self.assertEqual(row.sha256, hashlib.sha256(data).hexdigest())
            self.assertEqual((row.width_px, row.height_px, len(row.perceptual_hash)), (64, 48, 16))
            self.assertTrue(row.file.name.startswith(f'catalog/poi_{self.poi.pk}/7'))

    def test_download_only_from_https_commons_including_redirects(self):
        hosts = images.ALLOWED_DOWNLOAD_HOSTS
        for url in ('http://upload.wikimedia.org/a.jpg', 'https://evil.org/a.jpg'):
            with self.assertRaises(http.ExternalServiceError):
                http.fetch_bytes(url, allowed_hosts=hosts)
        redirected = mock.MagicMock()
        redirected.__enter__.return_value.geturl.return_value = 'https://evil.org/a.jpg'
        with mock.patch('urllib.request.urlopen', return_value=redirected), \
                self.assertRaisesMessage(http.ExternalServiceError, 'evil.org'):
            http.fetch_bytes('https://upload.wikimedia.org/a.jpg', allowed_hosts=hosts)

    def test_failed_row_save_leaves_no_orphan_file(self):
        data = png_bytes()
        row = self._image(file_url='https://x.org/1.png', curation_status=CurationStatus.APPROVED,
                          origin=ImageOrigin.COMMONS, commons_pageid=8)
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media), \
                mock.patch.object(PoiImage, 'save', side_effect=IntegrityError('choque')):
            with self.assertRaises(IntegrityError):
                images.download_image(row, fetch_bytes=lambda url, **kw: data)
            self.assertEqual([f for _, _, files in __import__('os').walk(media) for f in files], [])

    def test_manifest_exports_verified_files_with_relative_paths(self):
        data = png_bytes()
        row = self._image(file_url='https://x.org/1.png', curation_status=CurationStatus.APPROVED,
                          origin=ImageOrigin.COMMONS, commons_pageid=9)
        self._image(origin=ImageOrigin.COMMONS, commons_pageid=10)  # pendiente: no se exporta
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            images.download_image(row, fetch_bytes=lambda url, **kw: data)
            target = f'{media}/manifest.jsonl'
            call_command('export_manifest', target, stdout=io.StringIO())
            lines = open(target, encoding='utf-8').read().splitlines()
            self.assertEqual(len(lines), 1)
            record = __import__('json').loads(lines[0])
            self.assertEqual((record['archivo'], record['hash_sha256'], record['estado_curacion']),
                             (f'catalog/poi_{self.poi.pk}/9.png', row.sha256, CurationStatus.APPROVED))
            row.refresh_from_db()
            row.file.delete(save=False)
            with self.assertRaises(CommandError):
                call_command('export_manifest', target, stdout=io.StringIO())

    def test_dhash_is_stable_and_hamming_counts_bits(self):
        gradient = Image.linear_gradient('L').rotate(90).resize((64, 64))
        self.assertEqual(image_hash.dhash(gradient), image_hash.dhash(gradient.resize((128, 128))))
        self.assertEqual(image_hash.hamming('f0', '0f'), 8)

    def test_evaluation_near_duplicate_of_reference_is_an_error(self):
        self._image(perceptual_hash='ffff0000ffff0000', uploader='Juan')
        self._image(perceptual_hash='ffff0000ffff0001', uploader='Juan', purpose=ImagePurpose.EVALUATION)
        problems = integrity.check_evaluation_leaks()
        self.assertEqual(sorted(level for level, _ in problems), [integrity.ERROR, integrity.ERROR])
