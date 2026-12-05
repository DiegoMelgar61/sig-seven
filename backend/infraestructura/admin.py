from django import forms
from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import (Campus, Category, DataSource, ElementService, OrganizationalUnit, Path, SpatialElement,
                     UnitLocation, VerificationStatus, Zone)
from .services.measure import METRIC_SRID, with_area

PROVENANCE_FIELDSET = ('Procedencia', {'fields': (
    'source', 'source_ref', 'source_version', 'captured_at', 'verification_status', 'notes')})
CURATION_FIELDSET = ('Procedencia', {'fields': (*PROVENANCE_FIELDSET[1]['fields'], 'verification_evidence')})


class GeographicCurationForm(forms.ModelForm):
    verification_evidence = forms.CharField(
        label='Evidencia de campo', required=False, max_length=500,
        help_text='Al marcar como verificado, registra responsable, fecha, método y referencia de la evidencia.',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._previous_status = self.instance.verification_status
        if self.instance.pk and self.instance.source.code == 'OSM' and 'geometry' in self.fields:
            self.fields['geometry'].disabled = True
            self.fields['geometry'].help_text = 'Geometría OSM protegida. No se redigitaliza desde este formulario.'
        elif 'geometry' in self.fields:
            # Sin SRID, el widget interpreta el texto en la proyección del mapa (EPSG:3857), no en grados
            self.fields['geometry'].help_text = (
                'Coordenadas levantadas en campo: escribir en el recuadro de texto '
                '«SRID=4326;POINT (longitud latitud)» o «SRID=4326;POLYGON ((lon lat, ...))».'
            )

    def clean(self):
        values = super().clean()
        source = values.get('source')
        if source and source.code == 'OSM':
            # OSM solo entra por la importación; el Admin no puede atribuirle (alta ni cambio) un registro manual
            self.add_error('source', 'La fuente OSM es de importación automática: '
                           'usa una fuente de levantamiento de campo.')
        if self.instance.pk and 'geometry' in values and 'geometry' not in self.changed_data:
            # El widget puede reproyectar una figura sin que la persona la haya editado.
            values['geometry'] = self.initial['geometry']
        if (values.get('verification_status') == VerificationStatus.VERIFIED
                and self._previous_status != VerificationStatus.VERIFIED):
            evidence = values.get('verification_evidence')
            if not evidence:
                self.add_error('verification_evidence', 'Registra evidencia nueva antes de verificar.')
            else:
                values['notes'] = '\n'.join(filter(None, [values.get('notes'), f'Verificación de campo: {evidence}']))
        return values


class CuratedGeometryAdmin(GISModelAdmin):
    form = GeographicCurationForm
    actions = None
    # Texto visible para cargar coordenadas de campo en EWKT (SRID=4326); el mapa arranca en Santa Cruz
    gis_widget_kwargs = {'attrs': {'display_raw': True, 'default_lon': -63.18, 'default_lat': -17.78,
                                   'default_zoom': 14}}

    def has_delete_permission(self, request, obj=None):
        # Los registros importados de OSM no se borran por el Admin, aunque el usuario tenga el permiso
        if obj is not None and obj.source.code == 'OSM':
            return False
        return super().has_delete_permission(request, obj)

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.source.code == 'OSM':
            return ('code', 'source', 'source_ref', 'source_version', 'captured_at')
        return super().get_readonly_fields(request, obj)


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

    # La protección de los registros importados depende del código OSM: no se renombra ni se borra
    def get_readonly_fields(self, request, obj=None):
        return ('code',) if obj and obj.code == 'OSM' else ()

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.code == 'OSM':
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Campus)
class CampusAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')


@admin.register(Zone)
class ZoneAdmin(CuratedGeometryAdmin):
    list_display = ('code', 'name', 'campus', 'coverage_status', 'verification_status')
    list_filter = ('campus', 'coverage_status', 'verification_status')
    search_fields = ('code', 'name')
    fieldsets = ((None, {'fields': ('campus', 'code', 'name', 'coverage_status', 'geometry')}), CURATION_FIELDSET)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'parent', 'geometry_kind')
    list_filter = ('parent', 'geometry_kind')
    search_fields = ('code', 'name')


@admin.register(SpatialElement)
class SpatialElementAdmin(CuratedGeometryAdmin):
    list_display = ('code', 'name', 'zone', 'category', 'verification_status', 'located')
    list_filter = ('zone', 'category', 'verification_status')
    search_fields = ('code', 'name')
    autocomplete_fields = ('category', 'parent')
    inlines = (UnitLocationInline, ElementServiceInline)
    fieldsets = ((None, {'fields': ('zone', 'category', 'parent', 'code', 'name', 'floor', 'geometry',
                                    'postgis_area')}),
                 CURATION_FIELDSET)

    def get_readonly_fields(self, request, obj=None):
        fields = (*super().get_readonly_fields(request, obj), 'postgis_area')
        return (*fields, 'zone') if obj and obj.source.code == 'OSM' else fields

    @admin.display(description=f'Superficie (PostGIS, EPSG:{METRIC_SRID})')
    def postgis_area(self, obj):
        # Misma medición que la API; el formulario no calcula superficies propias
        if not obj or not obj.pk:
            return 'Se calcula al guardar un polígono.'
        area = with_area(SpatialElement.objects.filter(pk=obj.pk)).values_list('area', flat=True).first()
        if area is None:
            return 'No aplica (punto o sin geometría poligonal válida).'
        return f'{area:,.2f} m²'.replace(',', ' ').replace('.', ',')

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

    # Las líneas se incorporan por el flujo de importación y diagnóstico topológico.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
