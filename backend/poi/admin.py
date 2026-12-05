from functools import lru_cache
from pathlib import Path

from django.contrib.admin import SimpleListFilter
from django.contrib.gis import admin
from django.utils.html import format_html

from .integrations.commons import thumbnail_url
from .models import Poi, PoiImage, PoiSource

# Mapa del admin centrado en el casco viejo de Santa Cruz
MAP_WIDGET = {'attrs': {'default_lon': -63.182, 'default_lat': -17.7839, 'default_zoom': 16}}
CURATION_BATCHES = {'1': Path(__file__).parent / 'data' / 'curation_batch_1.txt'}


@lru_cache
def _batch_pageids(batch):
    lines = CURATION_BATCHES[batch].read_text(encoding='utf-8').splitlines()
    return frozenset(int(line) for line in lines if line.strip() and not line.startswith('#'))


class CurationBatchFilter(SimpleListFilter):
    title = 'lote de curación'
    parameter_name = 'lote'

    def lookups(self, request, model_admin):
        return [(key, f'Lote {key} ({len(_batch_pageids(key))} candidatas)') for key in CURATION_BATCHES]

    def queryset(self, request, queryset):
        if self.value() in CURATION_BATCHES:
            return queryset.filter(commons_pageid__in=_batch_pageids(self.value()))
        return queryset


class PoiSourceInline(admin.TabularInline):
    model = PoiSource
    extra = 0
    fields = ('source', 'external_id', 'match_method', 'match_status', 'source_revision', 'retrieved_at')
    readonly_fields = ('source', 'external_id', 'source_revision', 'retrieved_at')
    can_delete = False

    def has_add_permission(self, request, obj=None):
        # Las fuentes llegan por import_catalog; aquí solo se revisa la asociación
        return False


class PoiImageInline(admin.TabularInline):
    model = PoiImage
    extra = 0
    fields = ('source_title', 'purpose', 'curation_status', 'license', 'author')
    readonly_fields = fields
    show_change_link = True
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Poi)
class PoiAdmin(admin.GISModelAdmin):
    list_display = ('name', 'category', 'location_status', 'heritage_status', 'year')
    list_filter = ('category', 'location_status', 'location_verification_method', 'heritage_status')
    search_fields = ('name', 'sources__external_id')
    readonly_fields = ('created_at', 'updated_at')
    gis_widget_kwargs = MAP_WIDGET
    inlines = (PoiSourceInline, PoiImageInline)
    fieldsets = (
        (None, {'fields': ('name', 'category', 'year', 'description', 'image', 'ai_story')}),
        # Verificar exige método, fecha y evidencia (Poi.clean y restricciones CK_POI_*)
        ('Ubicación', {'fields': ('location', 'location_source', 'location_status',
                                  'location_verification_method', 'location_accuracy_m',
                                  'location_verified_at', 'location_evidence')}),
        ('Patrimonio', {'fields': ('heritage_status', 'heritage_reference')}),
        ('Registro', {'fields': ('created_at', 'updated_at')}),
    )


def _thumbnail(image, size):
    url = thumbnail_url(image.file_url, image.width_px, size)
    if not url:
        return '—'
    # format_html escapa título y URL: el metadato de Commons nunca se inserta como HTML
    return format_html('<img src="{}" alt="{}" loading="lazy" referrerpolicy="no-referrer" '
                       'style="max-width:{}px;max-height:{}px">', url, image.source_title, size, size)


@admin.register(PoiImage)
class PoiImageAdmin(admin.GISModelAdmin):
    list_display = ('thumbnail', 'source_title', 'poi', 'author', 'license', 'resolution', 'curation_status',
                    'rejection_reason', 'purpose')
    list_display_links = ('thumbnail', 'source_title')
    list_filter = (CurationBatchFilter, 'curation_status', 'poi', 'purpose', 'license', 'origin')
    list_select_related = ('poi',)
    search_fields = ('source_title', 'author', 'uploader', 'poi__name', '=commons_pageid')
    list_per_page = 25
    gis_widget_kwargs = MAP_WIDGET
    # La procedencia y los hashes no se editan a mano
    readonly_fields = ('preview', 'commons_page', 'origin', 'commons_pageid', 'source_title', 'source_url',
                       'file_url', 'uploader', 'width_px', 'height_px', 'source_sha1', 'sha256', 'perceptual_hash',
                       'file', 'captured_at', 'capture_location', 'created_at')
    fieldsets = (
        ('Revisión visual', {'fields': ('preview', 'commons_page')}),
        (None, {'fields': ('poi', 'purpose', 'curation_status', 'rejection_reason', 'curation_notes')}),
        ('Licencia y atribución', {'fields': ('author', 'attribution', 'license', 'license_url')}),
        ('Origen', {'fields': ('origin', 'commons_pageid', 'source_title', 'source_url', 'file_url', 'uploader',
                               'captured_at', 'capture_location')}),
        ('Archivo', {'fields': ('file', 'width_px', 'height_px', 'source_sha1', 'sha256', 'perceptual_hash',
                                'created_at')}),
    )

    @admin.display(description='Vista previa')
    def thumbnail(self, image):
        return _thumbnail(image, 120)

    @admin.display(description='Vista previa (Commons)')
    def preview(self, image):
        return _thumbnail(image, 500)

    @admin.display(description='Resolución', ordering='width_px')
    def resolution(self, image):
        return f'{image.width_px} × {image.height_px}' if image.width_px else '—'

    @admin.display(description='Página en Commons')
    def commons_page(self, image):
        if not image.source_url.startswith('https://commons.wikimedia.org/'):
            return '—'
        return format_html('<a href="{}" target="_blank" rel="noopener noreferrer">{}</a>',
                           image.source_url, image.source_url)
