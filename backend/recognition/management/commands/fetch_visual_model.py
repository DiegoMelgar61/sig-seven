from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from poi.integrations.http import ExternalServiceError
from recognition.integrations import dinov2
from recognition.services import experiment as experiments


class Command(BaseCommand):
    help = 'Descarga una sola vez los pesos del modelo visual y verifica su SHA-256. No envía datos propios.'

    def add_arguments(self, parser):
        parser.add_argument('--config', default=str(experiments.DEFAULT_PATH))

    def handle(self, *args, **options):
        experiment = experiments.load(options['config'])
        try:
            path, downloaded = dinov2.download_weights(experiment.model, settings.RECOGNITION_DATA_DIR)
        except (ExternalServiceError, dinov2.WeightsError) as error:
            raise CommandError(str(error)) from error
        state = 'descargados y verificados' if downloaded else 'ya presentes y verificados'
        self.stdout.write(self.style.SUCCESS(f'Pesos {state}: {path} (SHA-256 {experiment.model.weights_sha256[:16]}…, '
                                             f'licencia {experiment.model.license})'))
