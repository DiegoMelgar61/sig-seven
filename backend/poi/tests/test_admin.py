"""Curación de imágenes en el admin."""
from django.contrib.gis.geos import Point
from django.test import TestCase

from ..integrations import commons
from ..models import Category, ImageOrigin, ImagePurpose, Poi, PoiImage
from .support import LAT, LON, setUpModule, tearDownModule  # noqa: F401 (guardia de red del módulo)


class CurationAdminTests(TestCase):
    FILE = 'https://upload.wikimedia.org/wikipedia/commons/2/28/A_%281%29.jpg?utm_source=x'

    def test_thumbnail_url_uses_commons_thumbs_and_rejects_other_hosts(self):
        self.assertEqual(commons.thumbnail_url(self.FILE, 4000, 120),
                         'https://upload.wikimedia.org/wikipedia/commons/thumb/2/28/A_%281%29.jpg/120px-A_%281%29.jpg')
        self.assertEqual(commons.thumbnail_url(self.FILE, 100, 120),
                         'https://upload.wikimedia.org/wikipedia/commons/2/28/A_%281%29.jpg')
        for bad in ('http://upload.wikimedia.org/wikipedia/commons/2/28/A.jpg', 'https://evil.org/wikipedia/commons/2/28/A.jpg',
                    'javascript:alert(1)', ''):
            self.assertEqual(commons.thumbnail_url(bad, 4000), '')

    def test_changelist_shows_escaped_preview_and_filters_batch(self):
        from django.contrib.auth.models import User
        from .. import admin as poi_admin
        poi = Poi.objects.create(name='Lugar', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326))
        batch_id = next(iter(poi_admin._batch_pageids('1')))
        common = {'poi': poi, 'purpose': ImagePurpose.REFERENCE, 'origin': ImageOrigin.COMMONS, 'author': 'Ana',
                  'attribution': 'Ana', 'license': 'CC-BY-4.0', 'file_url': self.FILE, 'width_px': 4000}
        PoiImage.objects.create(**common, commons_pageid=batch_id, source_title='File:"><script>x()</script>.jpg')
        PoiImage.objects.create(**common, commons_pageid=1, source_title='File:Fuera del lote.jpg')
        self.client.force_login(User.objects.create_superuser('revisor', 'r@example.org', 'x'))
        page = self.client.get('/admin/poi/poiimage/').content.decode()
        self.assertIn('/thumb/2/28/A_%281%29.jpg/120px-', page)
        self.assertNotIn('<script>x()', page)
        batch = self.client.get('/admin/poi/poiimage/', {'lote': '1'}).content.decode()
        self.assertNotIn('Fuera del lote', batch)
        self.assertEqual(self.client.get(f'/admin/poi/poiimage/{PoiImage.objects.first().pk}/change/').status_code, 200)

    def test_admin_labels_are_in_spanish(self):
        from django.contrib.auth.models import User
        poi = Poi.objects.create(name='Lugar', category=Category.MONUMENT, location=Point(LON, LAT, srid=4326))
        image = PoiImage.objects.create(poi=poi, purpose=ImagePurpose.REFERENCE, origin=ImageOrigin.COMMONS,
                                        commons_pageid=1, source_title='File:A.jpg', author='Ana',
                                        attribution='Ana', license='CC-BY-4.0', file_url=self.FILE)
        self.client.force_login(User.objects.create_superuser('revisor', 'r@example.org', 'x'))
        changelist = self.client.get('/admin/poi/poiimage/').content.decode()
        for label in ('Imágenes de lugares', 'Título de origen', 'Autor', 'Licencia', 'Estado de curación',
                      'Finalidad', 'Por estado de curación'):
            self.assertIn(label, changelist)
        self.assertIn('Catálogo de lugares', self.client.get('/admin/').content.decode())
        self.assertIn('Usuario que la subió', self.client.get(f'/admin/poi/poiimage/{image.pk}/change/').content.decode())
        poi_page = self.client.get(f'/admin/poi/poi/{poi.pk}/change/').content.decode()
        for label in ('Fuentes', 'Estado de la ubicación', 'Estado patrimonial'):
            self.assertIn(label, poi_page)
