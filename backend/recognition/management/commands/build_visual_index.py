import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recognition.importers import index as builder
from recognition.importers.references import ManifestError
from recognition.integrations import dinov2
from recognition.services import experiment as experiments


class Command(BaseCommand):
    help = ('Construye el índice visual con las referencias APROBADAS del manifiesto. '
            'Solo lee el catálogo y las fotos; reutiliza los embeddings en caché.')

    def add_arguments(self, parser):
        parser.add_argument('--manifest', default=str(settings.RECOGNITION_MANIFEST))
        experiments.add_arguments(parser)

    def handle(self, *args, **options):
        experiment = experiments.load_with_options(options)
        tick = time.perf_counter()
        try:
            embedder = dinov2.Dinov2Embedder(experiment, settings.RECOGNITION_DATA_DIR)
        except dinov2.WeightsError as error:
            raise CommandError(str(error)) from error
        load_s = time.perf_counter() - tick
        try:
            index, report = builder.build(experiment, options['manifest'], settings.MEDIA_ROOT,
                                          settings.RECOGNITION_DATA_DIR, embedder)
        except (OSError, ManifestError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f'Modelo: {experiment.model_id} (carga {load_s:.2f} s)')
        self.stdout.write(f'Manifiesto: {report["manifest"]} · indexadas: {report["indexed"]} · '
                          f'excluidas por configuración: {len(report["excluded"])} · con problemas: {len(report["problems"])}')
        for image_id, reason in report['excluded'].items():
            self.stdout.write(f'  excluida #{image_id}: {reason}')
        for image_id, found in report['problems'].items():
            self.stdout.write(self.style.WARNING(f'  omitida #{image_id}: {"; ".join(found)}'))
        mean = f'{report["embed_ms_mean"]:.0f} ms/imagen' if report['embed_ms_mean'] else 'sin cálculo nuevo'
        self.stdout.write(f'Embeddings calculados: {report["computed"]} ({mean}) · desde caché: {report["cached"]}')
        self.stdout.write(f'Tiempo total {report["total_s"]:.2f} s · memoria pico {report["peak_rss_mb"]:.0f} MB · '
                          f'índice {report["index_bytes"] / 1024:.0f} KB en {builder.index_dir(experiment, settings.RECOGNITION_DATA_DIR)}')
