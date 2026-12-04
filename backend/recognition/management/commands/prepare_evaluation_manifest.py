from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recognition.importers import evaluation


class Command(BaseCommand):
    help = ('Convierte el borrador evaluation.csv en evaluation.jsonl calculando SHA-256 y dHash. '
            'No copia ni modifica fotos; si alguna fila falla, no escribe nada.')

    def add_arguments(self, parser):
        parser.add_argument('--dir', default=str(settings.RECOGNITION_EVALUATION_DIR))

    def handle(self, *args, **options):
        directory = Path(options["dir"])
        draft = directory / evaluation.DRAFT_NAME
        if not draft.is_file():
            raise CommandError(f'No existe el borrador {draft}. Ver docs/design/FASE_2A1_EVALUACION_VISUAL.md.')
        try:
            photos, errors = evaluation.prepare_manifest(draft, directory)
        except evaluation.EvaluationManifestError as error:
            raise CommandError(str(error)) from error
        if errors:
            for error in errors:
                self.stdout.write(self.style.ERROR(f'  {error}'))
            raise CommandError(f'{len(errors)} fila(s) con error; no se escribió el manifiesto.')
        evaluation.write_manifest(photos, directory / evaluation.MANIFEST_NAME)
        self.stdout.write(self.style.SUCCESS(f'{len(photos)} foto(s) en {directory / evaluation.MANIFEST_NAME}'))
