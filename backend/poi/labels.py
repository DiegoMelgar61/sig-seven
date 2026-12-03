"""Etiquetas en español para el admin y los formularios.

Se aplican en tiempo de ejecución (PoiConfig.ready) y no en models.py: así el estado
de migraciones no cambia y no se generan migraciones solo por textos.
"""
from django.apps import apps

MODELS = {
    'Poi': ('lugar', 'lugares', {
        'name': 'nombre', 'category': 'categoría', 'year': 'año', 'description': 'descripción',
        'image': 'imagen', 'location': 'ubicación', 'location_source': 'fuente de la ubicación',
        'location_status': 'estado de la ubicación', 'location_verification_method': 'método de verificación',
        'location_accuracy_m': 'precisión de la ubicación (m)', 'location_verified_at': 'fecha de verificación',
        'location_evidence': 'evidencia de la ubicación', 'heritage_status': 'estado patrimonial',
        'heritage_reference': 'referencia patrimonial', 'ai_story': 'relato generado por IA',
        'created_at': 'fecha de creación', 'updated_at': 'fecha de actualización',
    }),
    'PoiSource': ('fuente', 'fuentes', {
        'poi': 'lugar', 'source': 'fuente', 'external_id': 'identificador externo',
        'match_method': 'método de asociación', 'match_status': 'estado de asociación',
        'source_url': 'URL de origen', 'source_revision': 'revisión de origen', 'retrieved_at': 'fecha de consulta',
        'source_data': 'datos de origen', 'data_license': 'licencia de los datos',
    }),
    'PoiImage': ('imagen de lugar', 'imágenes de lugares', {
        'poi': 'lugar', 'purpose': 'finalidad', 'origin': 'procedencia', 'commons_pageid': 'ID de página en Commons',
        'source_title': 'título de origen', 'source_url': 'URL de origen', 'file_url': 'URL del archivo',
        'author': 'autor', 'uploader': 'usuario que la subió', 'attribution': 'atribución', 'license': 'licencia',
        'license_url': 'URL de la licencia', 'captured_at': 'fecha de captura', 'capture_location': 'lugar de captura',
        'width_px': 'ancho (px)', 'height_px': 'alto (px)', 'source_sha1': 'SHA-1 de origen', 'sha256': 'SHA-256',
        'perceptual_hash': 'hash perceptual', 'file': 'archivo', 'curation_status': 'estado de curación',
        'rejection_reason': 'motivo de rechazo', 'curation_notes': 'notas de curación',
        'created_at': 'fecha de creación',
    }),
}


def apply():
    for model_name, (singular, plural, fields) in MODELS.items():
        meta = apps.get_model('poi', model_name)._meta
        meta.verbose_name, meta.verbose_name_plural = singular, plural
        for field_name, label in fields.items():
            meta.get_field(field_name).verbose_name = label
