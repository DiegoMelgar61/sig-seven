import json
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recognition.importers.index import index_dir
from recognition.integrations import dinov2
from recognition.services import experiment as experiments
from recognition.services.images import InvalidImageError
from recognition.services.index import IndexMismatchError, VisualIndex
from recognition.services.recognition import recognize


class Command(BaseCommand):
    help = ('EXPERIMENTAL. Devuelve los lugares visualmente más próximos a una foto local. '
            'Las puntuaciones son similitudes, no probabilidades. La foto no se guarda.')

    def add_arguments(self, parser):
        parser.add_argument('path', help='Ruta de la fotografía dentro del contenedor.')
        parser.add_argument('--top-k', type=int, default=5, help='Candidatos a devolver (1 = solo el Top-1).')
        experiments.add_arguments(parser)

    def handle(self, *args, **options):
        if options['top_k'] < 1:
            raise CommandError('--top-k debe ser al menos 1.')
        experiment = experiments.load_with_options(options)
        tick = time.perf_counter()
        try:
            index = VisualIndex.load(index_dir(experiment, settings.RECOGNITION_DATA_DIR), experiment.model_id)
            embedder = dinov2.Dinov2Embedder(experiment, settings.RECOGNITION_DATA_DIR)
        except FileNotFoundError as error:
            raise CommandError('No hay índice para este modelo. Ejecutar build_visual_index.') from error
        except (IndexMismatchError, dinov2.WeightsError) as error:
            raise CommandError(str(error)) from error
        load_ms = (time.perf_counter() - tick) * 1000
        try:
            result = recognize(options['path'], index, embedder, experiment, top_k=options['top_k'])
        except InvalidImageError as error:
            raise CommandError(str(error)) from error
        output = result.to_dict()
        output['timings_ms']['model_and_index_load'] = round(load_ms, 1)
        self.stdout.write(json.dumps(output, ensure_ascii=False, indent=2))
