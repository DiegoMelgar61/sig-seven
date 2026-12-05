"""Fase 1: catálogo extensible. Escrita a mano para controlar el orden y la migración de datos."""
import unicodedata

import django.contrib.gis.db.models.fields
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models
from django.db.models import Q

# Copias congeladas: la migración no debe cambiar si el modelo evoluciona
CATEGORIES = [
    ('RELIGIOSO', 'Religioso'), ('MONUMENTO', 'Monumento'), ('EDIFICIO', 'Edificio'),
    ('CULTURAL', 'Cultural'), ('MUSEO', 'Museo'), ('PLAZA', 'Plaza'), ('PARQUE', 'Parque'),
    ('COMERCIAL', 'Comercial'), ('TRANSPORTE', 'Transporte'), ('EDUCATIVO', 'Educativo'),
    ('SALUD', 'Salud'), ('GUBERNAMENTAL', 'Gubernamental'), ('DEPORTIVO', 'Deportivo'),
    ('ENTRETENIMIENTO', 'Entretenimiento'), ('OTRO', 'Otro'),
]
SOURCES = [('WIKIDATA', 'Wikidata'), ('OSM', 'OpenStreetMap'), ('CAMPO', 'Relevamiento de campo'),
           ('OFICIAL', 'Fuente oficial')]
LOCATION_STATUS = [('PROVISIONAL', 'Provisional'), ('VERIFICADA', 'Verificada'), ('RECHAZADA', 'Rechazada')]
VERIFICATION = [('GPS_CAMPO', 'GPS en campo'), ('REVISION_CARTOGRAFICA', 'Revisión cartográfica'),
                ('FUENTE_OFICIAL', 'Fuente oficial')]
HERITAGE = [('NO_EVALUADO', 'No evaluado'), ('FUENTE_SECUNDARIA', 'Fuente secundaria (no oficial)'),
            ('CONFIRMADO_OFICIAL', 'Confirmado por fuente oficial'), ('NO_PATRIMONIAL', 'No patrimonial')]
MATCH_METHOD = [('IDENTIFICADOR_DIRECTO', 'Identificador directo'),
                ('ETIQUETA_WIKIDATA', 'Etiqueta wikidata en OSM'), ('NOMBRE', 'Coincidencia por nombre'),
                ('MANUAL', 'Asociación manual')]
MATCH_STATUS = [('CONFIRMADA', 'Confirmada'), ('PENDIENTE_REVISION', 'Pendiente de revisión'),
                ('RECHAZADA', 'Rechazada')]
PURPOSE = [('REFERENCIA', 'Referencia'), ('EVALUACION', 'Evaluación'), ('FUERA_CATALOGO', 'Fuera de catálogo')]
ORIGIN = [('COMMONS', 'Wikimedia Commons'), ('CAMPO', 'Fotografía propia de campo')]
CURATION = [('PENDIENTE', 'Pendiente'), ('APROBADA', 'Aprobada'), ('RECHAZADA', 'Rechazada')]
REJECTION = [('INTERIOR', 'Interior'), ('PERSONAS', 'Personas identificables'),
             ('DUPLICADO', 'Duplicado o casi duplicado'), ('BAJA_RESOLUCION', 'Baja resolución'),
             ('NO_REPRESENTA', 'No representa el lugar'), ('LICENCIA', 'Licencia no válida'), ('OTRO', 'Otro')]


def _key(text):
    plain = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return plain.strip().upper()


CODE_BY_KEY = {_key(label): code for code, label in CATEGORIES} | {code: code for code, _ in CATEGORIES}
LABEL_BY_CODE = dict(CATEGORIES)


def forward(apps, schema_editor):
    Poi = apps.get_model('poi', 'Poi')
    # No se inventan datos de verificación: un verified=True previo exige revisión humana
    if Poi.objects.filter(verified=True).exists():
        raise RuntimeError('Hay POI con verified=True: registrar método, fecha y evidencia antes de migrar.')
    unknown = sorted({c for c in Poi.objects.values_list('category', flat=True) if _key(c) not in CODE_BY_KEY})
    if unknown:
        raise RuntimeError(f'Categorías sin equivalencia: {unknown}. Mapearlas antes de migrar.')
    for poi in Poi.objects.all():
        poi.category = CODE_BY_KEY[_key(poi.category)]
        poi.save(update_fields=['category'])


def backward(apps, schema_editor):
    Poi = apps.get_model('poi', 'Poi')
    for poi in Poi.objects.all():
        poi.category = LABEL_BY_CODE.get(poi.category, poi.category)
        poi.verified = poi.location_status == 'VERIFICADA'
        poi.save(update_fields=['category', 'verified'])


class Migration(migrations.Migration):

    dependencies = [
        ('poi', '0001_initial'),
    ]

    operations = [
        # 1. Campos nuevos de POI (con valores por defecto seguros)
        migrations.AddField('poi', 'location_source', models.CharField(
            blank=True, choices=SOURCES, default='', max_length=20, db_column='FUENTE_UBICACION'),
            preserve_default=False),
        migrations.AddField('poi', 'location_status', models.CharField(
            choices=LOCATION_STATUS, default='PROVISIONAL', max_length=20, db_column='ESTADO_UBICACION')),
        migrations.AddField('poi', 'location_verification_method', models.CharField(
            blank=True, choices=VERIFICATION, default='', max_length=30,
            db_column='METODO_VERIFICACION_UBICACION'), preserve_default=False),
        migrations.AddField('poi', 'location_accuracy_m', models.DecimalField(
            blank=True, decimal_places=1, max_digits=6, null=True, db_column='PRECISION_UBICACION_M')),
        migrations.AddField('poi', 'location_verified_at', models.DateTimeField(
            blank=True, null=True, db_column='FECHA_VERIFICACION_UBICACION')),
        migrations.AddField('poi', 'location_evidence', models.TextField(
            blank=True, default='', db_column='EVIDENCIA_UBICACION'), preserve_default=False),
        migrations.AddField('poi', 'heritage_status', models.CharField(
            choices=HERITAGE, default='NO_EVALUADO', max_length=20, db_column='ESTADO_PATRIMONIAL')),
        migrations.AddField('poi', 'heritage_reference', models.TextField(
            blank=True, default='', db_column='REFERENCIA_PATRIMONIAL'), preserve_default=False),
        migrations.AddField('poi', 'created_at', models.DateTimeField(
            default=django.utils.timezone.now, editable=False, db_column='FECHA_CREACION')),
        migrations.AddField('poi', 'updated_at', models.DateTimeField(
            auto_now=True, default=django.utils.timezone.now, db_column='FECHA_ACTUALIZACION'),
            preserve_default=False),
        # 2. Datos: categorías libres → códigos; verified se valida antes de eliminarlo
        migrations.RunPython(forward, backward),
        migrations.RemoveField('poi', 'verified'),
        # 3. Columnas existentes en español y mayúsculas
        migrations.AlterField('poi', 'name', models.CharField(max_length=200, db_column='NOMBRE')),
        migrations.AlterField('poi', 'category', models.CharField(
            choices=CATEGORIES, max_length=30, db_column='CATEGORIA')),
        migrations.AlterField('poi', 'year', models.PositiveIntegerField(blank=True, null=True, db_column='ANIO')),
        migrations.AlterField('poi', 'description', models.TextField(blank=True, db_column='DESCRIPCION')),
        migrations.AlterField('poi', 'image', models.ImageField(
            blank=True, null=True, upload_to='poi/', db_column='IMAGEN_PRESENTACION')),
        migrations.AlterField('poi', 'location', django.contrib.gis.db.models.fields.PointField(
            srid=4326, db_column='UBICACION')),
        migrations.AlterField('poi', 'ai_story', models.TextField(blank=True, db_column='HISTORIA_IA')),
        migrations.AlterModelTable('poi', 'POI'),
        migrations.AddConstraint('poi', models.CheckConstraint(
            name='CK_POI_UBICACION_VERIFICADA',
            condition=~Q(location_status='VERIFICADA')
            | (~Q(location_verification_method='') & Q(location_verified_at__isnull=False)))),
        migrations.AddConstraint('poi', models.CheckConstraint(
            name='CK_POI_GPS_CON_PRECISION',
            condition=~Q(location_verification_method='GPS_CAMPO') | Q(location_accuracy_m__isnull=False))),
        migrations.AddConstraint('poi', models.CheckConstraint(
            name='CK_POI_PRECISION_POSITIVA',
            condition=Q(location_accuracy_m__isnull=True) | Q(location_accuracy_m__gt=0))),
        migrations.AddConstraint('poi', models.CheckConstraint(
            name='CK_POI_PATRIMONIO_OFICIAL',
            condition=~Q(heritage_status='CONFIRMADO_OFICIAL') | ~Q(heritage_reference=''))),
        # 4. Tablas nuevas
        migrations.CreateModel(
            name='PoiSource',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('source', models.CharField(choices=SOURCES, max_length=20, db_column='FUENTE')),
                ('external_id', models.CharField(max_length=100, db_column='ID_EXTERNO')),
                ('match_method', models.CharField(choices=MATCH_METHOD, max_length=30,
                                                  db_column='METODO_ASOCIACION')),
                ('match_status', models.CharField(choices=MATCH_STATUS, default='PENDIENTE_REVISION',
                                                  max_length=20, db_column='ESTADO_ASOCIACION')),
                ('source_url', models.URLField(max_length=500, db_column='URL_ORIGEN')),
                ('source_revision', models.CharField(blank=True, max_length=40, db_column='REVISION_ORIGEN')),
                ('retrieved_at', models.DateTimeField(db_column='FECHA_CONSULTA')),
                ('source_data', models.JSONField(default=dict, db_column='DATOS_ORIGEN')),
                ('data_license', models.CharField(max_length=40, db_column='LICENCIA_DATOS')),
                ('poi', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='sources',
                                          to='poi.poi', db_column='POI_ID')),
            ],
            options={
                'db_table': 'POI_FUENTE',
                'ordering': ['poi_id', 'source', 'external_id'],
                'constraints': [models.UniqueConstraint(fields=('source', 'external_id'),
                                                        name='UQ_POI_FUENTE_FUENTE_ID_EXTERNO')],
            },
        ),
        migrations.CreateModel(
            name='PoiImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('purpose', models.CharField(choices=PURPOSE, max_length=20, db_column='FINALIDAD')),
                ('origin', models.CharField(choices=ORIGIN, max_length=20, db_column='ORIGEN')),
                ('commons_pageid', models.BigIntegerField(blank=True, null=True, db_column='COMMONS_PAGEID')),
                ('source_title', models.CharField(blank=True, max_length=300, db_column='TITULO_ORIGEN')),
                ('source_url', models.URLField(blank=True, max_length=500, db_column='URL_ORIGEN')),
                ('file_url', models.URLField(blank=True, max_length=500, db_column='URL_ARCHIVO')),
                ('author', models.CharField(max_length=300, db_column='AUTOR')),
                ('uploader', models.CharField(blank=True, max_length=200, db_column='CARGADOR')),
                ('attribution', models.TextField(db_column='ATRIBUCION')),
                ('license', models.CharField(max_length=40, db_column='LICENCIA')),
                ('license_url', models.URLField(blank=True, max_length=300, db_column='URL_LICENCIA')),
                ('captured_at', models.DateTimeField(blank=True, null=True, db_column='FECHA_CAPTURA')),
                ('capture_location', django.contrib.gis.db.models.fields.PointField(
                    blank=True, null=True, srid=4326, db_column='UBICACION_CAPTURA')),
                ('width_px', models.PositiveIntegerField(blank=True, null=True, db_column='ANCHO_PX')),
                ('height_px', models.PositiveIntegerField(blank=True, null=True, db_column='ALTO_PX')),
                ('source_sha1', models.CharField(blank=True, max_length=40, db_column='HASH_SHA1_ORIGEN')),
                ('sha256', models.CharField(blank=True, max_length=64, null=True, db_column='HASH_SHA256')),
                ('perceptual_hash', models.CharField(blank=True, max_length=16, db_column='HASH_PERCEPTUAL')),
                ('file', models.FileField(blank=True, upload_to='catalog/', db_column='ARCHIVO')),
                ('curation_status', models.CharField(choices=CURATION, default='PENDIENTE', max_length=20,
                                                     db_column='ESTADO_CURACION')),
                ('rejection_reason', models.CharField(blank=True, choices=REJECTION, max_length=30,
                                                      db_column='MOTIVO_RECHAZO')),
                ('curation_notes', models.TextField(blank=True, db_column='NOTAS_CURACION')),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False,
                                                    db_column='FECHA_CREACION')),
                ('poi', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                          related_name='images', to='poi.poi', db_column='POI_ID')),
            ],
            options={
                'db_table': 'POI_IMAGEN',
                'ordering': ['poi_id', 'purpose', 'id'],
                'indexes': [models.Index(fields=['poi', 'purpose', 'curation_status'],
                                         name='IX_POI_IMAGEN_POI_FINALIDAD')],
                'constraints': [
                    models.CheckConstraint(
                        name='CK_POI_IMAGEN_FINALIDAD_POI',
                        condition=(Q(purpose='FUERA_CATALOGO') & Q(poi__isnull=True))
                        | (~Q(purpose='FUERA_CATALOGO') & Q(poi__isnull=False))),
                    models.CheckConstraint(
                        name='CK_POI_IMAGEN_RECHAZO_MOTIVO',
                        condition=~Q(curation_status='RECHAZADA') | ~Q(rejection_reason='')),
                    models.CheckConstraint(
                        name='CK_POI_IMAGEN_COMMONS_PAGEID',
                        condition=~Q(origin='COMMONS') | Q(commons_pageid__isnull=False)),
                    models.CheckConstraint(
                        name='CK_POI_IMAGEN_APROBADA_ATRIBUCION',
                        condition=~Q(curation_status='APROBADA')
                        | (~Q(author='') & ~Q(attribution='') & ~Q(license=''))),
                    models.UniqueConstraint(fields=('commons_pageid',), condition=Q(commons_pageid__isnull=False),
                                            name='UQ_POI_IMAGEN_COMMONS_PAGEID'),
                    models.UniqueConstraint(fields=('sha256',), condition=Q(sha256__isnull=False),
                                            name='UQ_POI_IMAGEN_HASH_SHA256'),
                    models.UniqueConstraint(fields=('source_sha1',), condition=~Q(source_sha1=''),
                                            name='UQ_POI_IMAGEN_HASH_SHA1_ORIGEN'),
                ],
            },
        ),
    ]
