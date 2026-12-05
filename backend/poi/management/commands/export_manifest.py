import hashlib
import json

from django.core.management.base import BaseCommand, CommandError

from poi.models import CurationStatus, ImagePurpose, PoiImage, PoiSource, SourceKind


class Command(BaseCommand):
    help = ('Exporta en JSON Lines (blueprint §6) las imágenes APROBADAS con archivo descargado. '
            'Verifica que cada archivo exista y que su SHA-256 coincida; si algo falla, no escribe.')

    def add_arguments(self, parser):
        parser.add_argument('output', help='Ruta del archivo .jsonl a generar.')
        parser.add_argument('--purpose', default=ImagePurpose.REFERENCE, choices=ImagePurpose.values)

    def handle(self, *args, **options):
        qids = dict(PoiSource.objects.filter(source=SourceKind.WIKIDATA).values_list('poi_id', 'external_id'))
        rows = (PoiImage.objects.select_related('poi')
                .filter(curation_status=CurationStatus.APPROVED, purpose=options['purpose']).exclude(file=''))
        records, errors = [], []
        for image in rows:
            try:
                with image.file.open('rb') as handle:
                    digest = hashlib.sha256(handle.read()).hexdigest()
            except OSError:
                errors.append(f'#{image.pk}: falta el archivo {image.file.name}')
                continue
            if digest != image.sha256:
                errors.append(f'#{image.pk}: el SHA-256 del archivo no coincide con la base')
                continue
            records.append(self._record(image, qids.get(image.poi_id)))
        if errors:
            raise CommandError('Manifiesto no generado:\n- ' + '\n- '.join(errors))
        records.sort(key=lambda r: (r['poi_wikidata'] or '', r['commons_pageid'] or 0))
        with open(options['output'], 'w', encoding='utf-8', newline='\n') as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, sort_keys=False) + '\n')
        self.stdout.write(self.style.SUCCESS(f'{len(records)} imagen(es) verificadas en {options["output"]}'))

    @staticmethod
    def _record(image, qid):
        # 'archivo' es relativo a MEDIA_ROOT: nunca una ruta absoluta de la máquina
        return {
            'poi_wikidata': qid, 'poi_nombre': image.poi.name if image.poi else None,
            'imagen_id': image.pk, 'finalidad': image.purpose, 'origen': image.origin,
            'commons_pageid': image.commons_pageid, 'titulo_origen': image.source_title,
            'url_origen': image.source_url, 'url_archivo': image.file_url, 'archivo': image.file.name,
            'autor': image.author, 'cargador': image.uploader, 'atribucion': image.attribution,
            'licencia': image.license, 'url_licencia': image.license_url,
            'fecha_captura': image.captured_at.isoformat() if image.captured_at else None,
            'ancho_px': image.width_px, 'alto_px': image.height_px,
            'hash_sha1_origen': image.source_sha1, 'hash_sha256': image.sha256,
            'hash_perceptual': image.perceptual_hash, 'estado_curacion': image.curation_status,
        }
