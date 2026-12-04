from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (Campus, Category, DataSource, ElementService, OrganizationalUnit, Path, SpatialElement,
                     UnitLocation, Zone)

PROVENANCE_FIELDSET = ('Procedencia', {'fields': (
    'source', 'source_ref', 'source_version', 'captured_at', 'verification_status', 'notes')})


class UnitLocationInline(admin.TabularInline):
    model = UnitLocation
    extra = 0
    autocomplete_fields = ('unit', 'element')


class ElementServiceInline(admin.TabularInline):
    model = ElementService
    extra = 0
    autocomplete_fields = ('category',)


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'license', 'reuse_status')
    list_filter = ('reuse_status',)
    search_fields = ('code', 'name')


@admin.register(Campus)
class CampusAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')


@admin.register(Zone)
class ZoneAdmin(GISModelAdmin):
    list_display = ('code', 'name', 'campus', 'coverage_status', 'verification_status')
    list_filter = ('campus', 'coverage_status', 'verification_status')
    search_fields = ('code', 'name')
    fieldsets = ((None, {'fields': ('campus', 'code', 'name', 'coverage_status', 'geometry')}), PROVENANCE_FIELDSET)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'parent', 'geometry_kind')
    list_filter = ('parent', 'geometry_kind')
    search_fields = ('code', 'name')


@admin.register(SpatialElement)
class SpatialElementAdmin(GISModelAdmin):
    list_display = ('code', 'name', 'zone', 'category', 'verification_status', 'located')
    list_filter = ('zone', 'category', 'verification_status')
    search_fields = ('code', 'name')
    autocomplete_fields = ('category', 'parent')
    inlines = (UnitLocationInline, ElementServiceInline)
    fieldsets = ((None, {'fields': ('zone', 'category', 'parent', 'code', 'name', 'floor', 'geometry')}),
                 PROVENANCE_FIELDSET)

    @admin.display(boolean=True, description='ubicado')
    def located(self, obj):
        return obj.geometry is not None


@admin.register(OrganizationalUnit)
class OrganizationalUnitAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'unit_type', 'campus', 'verification_status')
    list_filter = ('unit_type', 'campus', 'verification_status')
    search_fields = ('code', 'name')
    autocomplete_fields = ('parent',)
    inlines = (UnitLocationInline,)
    fieldsets = ((None, {'fields': ('code', 'name', 'unit_type', 'parent', 'campus')}), PROVENANCE_FIELDSET)


@admin.register(ElementService)
class ElementServiceAdmin(admin.ModelAdmin):
    list_display = ('category', 'element', 'schedule')
    list_filter = ('category',)
    search_fields = ('element__code', 'element__name', 'category__name')
    autocomplete_fields = ('element', 'category')


@admin.register(Path)
class PathAdmin(GISModelAdmin):
    list_display = ('__str__', 'zone', 'path_type', 'osm_class', 'verification_status')
    list_filter = ('zone', 'path_type', 'osm_class', 'verification_status')
    search_fields = ('source_ref', 'name')
    fieldsets = ((None, {'fields': ('zone', 'path_type', 'osm_class', 'surface', 'name', 'geometry')}),
                 PROVENANCE_FIELDSET)
