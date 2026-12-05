import time

from django.core.management.base import BaseCommand

from poi.importers import images
from poi.integrations import http

MAX_LIMIT = 50


class Command(BaseCommand):
    help = ('Descarga solo imágenes APROBADAS con licencia permitida y sin archivo. '
            f'Lote máximo de {MAX_LIMIT}. Por defecto dry-run; --apply descarga.')

    def add_arguments(self, parser):
        parser.add_argument('--poi', type=int, action='append', help='Limitar a uno o más POI por id.')
        parser.add_argument('--limit', type=int, default=10, help=f'Cantidad máxima (tope {MAX_LIMIT}).')
        parser.add_argument('--pause', type=float, default=2.0, help='Segundos de espera entre descargas.')
        parser.add_argument('--apply', action='store_true', help='Descargar y guardar en MEDIA_ROOT.')

    def handle(self, *args, **options):
        queryset = images.downloadable()
        if options['poi']:
            queryset = queryset.filter(poi_id__in=options['poi'])
        rows = list(queryset[:max(1, min(options['limit'], MAX_LIMIT))])
        self.stdout.write(f'{len(rows)} imagen(es) aprobadas pendientes de descarga en este lote.')
        if not options['apply']:
            for row in rows:
                self.stdout.write(f'  - #{row.pk} {row.source_title} ({row.license})')
            self.stdout.write(self.style.WARNING('DRY-RUN: no se descargó nada. Usar --apply para descargar.'))
            return
        ok = 0
        for index, row in enumerate(rows):
            if index:
                time.sleep(options['pause'])  # uso respetuoso de upload.wikimedia.org
            try:
                images.download_image(row)
                ok += 1
                self.stdout.write(f'  ok #{row.pk} → {row.file.name}')
            except (http.ExternalServiceError, ValueError) as error:
                # Un archivo inválido no detiene el lote ni se guarda
                self.stdout.write(self.style.ERROR(f'  error #{row.pk}: {error}'))
        self.stdout.write(self.style.SUCCESS(f'Descargadas {ok} de {len(rows)}.'))
