from django.core.management.base import BaseCommand, CommandError

from infraestructura.importers import survey
from infraestructura.importers.plan import BLOCKED, PROTECTED, REJECTED, WRITABLE, apply_changes, summarize


class Command(BaseCommand):
    help = ('Incorpora un levantamiento de campo con el formato de data/plantilla_levantamiento.csv. '
            'Por defecto es un dry-run; --apply escribe en una transacción.')

    def add_arguments(self, parser):
        parser.add_argument('archivo', help='CSV en UTF-8 con las columnas de la plantilla.')
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true', help='Solo mostrar el plan (predeterminado).')
        mode.add_argument('--apply', action='store_true', help='Escribir en la base de datos.')

    def handle(self, *args, **options):
        try:
            changes = survey.plan(survey.read_rows(options['archivo']))
        except survey.SurveyFileError as error:
            raise CommandError(f'Importación detenida; no se escribió nada. {error}') from error

        for change in changes:
            detail = change.reason or ', '.join(change.changed)
            self.stdout.write(f'[{change.action}] {change.group}: {change.label}' + (f' — {detail}' if detail else ''))
        self.stdout.write('\nResumen:')
        for group, totals in summarize(changes).items():
            self.stdout.write(f'  {group}: ' + ', '.join(f'{k} {v}' for k, v in sorted(totals.items())))
        problems = sum(c.action in (REJECTED, BLOCKED, PROTECTED) for c in changes)
        if problems:
            self.stdout.write(self.style.WARNING(
                f'{problems} fila(s) rechazadas, bloqueadas o protegidas: no se escriben; corregir el archivo.'))

        if not options['apply']:
            self.stdout.write(self.style.WARNING('DRY-RUN: no se escribió nada. Usar --apply para aplicar.'))
            return
        try:
            apply_changes(changes)
        except Exception as error:
            raise CommandError(f'Falló la aplicación; la transacción se revirtió. {error}') from error
        written = sum(c.action in WRITABLE for c in changes)
        self.stdout.write(self.style.SUCCESS(f'Aplicado: {written} fila(s) escritas en una transacción.'))
