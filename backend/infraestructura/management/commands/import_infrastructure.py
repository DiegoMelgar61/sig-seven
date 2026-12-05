from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from infraestructura.importers import catalog, uagrm
from infraestructura.importers.gis import GisFileError
from infraestructura.importers.plan import WRITABLE, apply_changes, summarize


class Command(BaseCommand):
    help = ('Importa el catálogo base y los archivos SIG autorizados de la UAGRM. '
            'Por defecto es un dry-run; --apply escribe en una transacción.')

    def add_arguments(self, parser):
        parser.add_argument('--dir', default=str(settings.INFRAESTRUCTURA_GIS_DIR),
                            help='Carpeta con los archivos SIG (no se modifican).')
        parser.add_argument('--catalog', default=str(catalog.DEFAULT_PATH), help='Catálogo base en JSON.')
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true', help='Solo mostrar el plan (predeterminado).')
        mode.add_argument('--apply', action='store_true', help='Escribir en la base de datos.')
        parser.add_argument('--verbose-rows', action='store_true', help='Listar también las filas sin cambios.')

    def handle(self, *args, **options):
        try:
            plan = uagrm.build_plan(options['dir'], catalog.load(options['catalog']))
        except (GisFileError, OSError, ValueError, KeyError) as error:
            raise CommandError(f'Importación detenida; no se escribió nada. {error}') from error

        for change in plan.changes:
            if change.action in WRITABLE or options['verbose_rows'] or change.reason:
                detail = change.reason or ', '.join(change.changed)
                self.stdout.write(f'[{change.action}] {change.group}: {change.label}' + (f' — {detail}' if detail else ''))
        for message in plan.messages:
            self.stdout.write(f'  · {message}')
        self.stdout.write('\nResumen:')
        for group, totals in summarize(plan.changes).items():
            self.stdout.write(f'  {group}: ' + ', '.join(f'{k} {v}' for k, v in sorted(totals.items())))

        if not options['apply']:
            self.stdout.write(self.style.WARNING('DRY-RUN: no se escribió nada. Usar --apply para aplicar.'))
            return
        try:
            apply_changes(plan.changes)
        except Exception as error:
            raise CommandError(f'Falló la aplicación; la transacción se revirtió. {error}') from error
        written = sum(c.action in WRITABLE for c in plan.changes)
        self.stdout.write(self.style.SUCCESS(f'Aplicado: {written} fila(s) escritas en una transacción.'))
