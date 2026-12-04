from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from infraestructura.importers.catalog import plan_category_extension
from infraestructura.importers.plan import apply_changes


class Command(BaseCommand):
    help = 'Prepara categorías faltantes sin importar geometrías ni editar registros existentes.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Inserta las categorías nuevas en una transacción.')

    def handle(self, *args, **options):
        try:
            changes = plan_category_extension()
            if options['apply']:
                apply_changes(changes)
        except (IntegrityError, ValidationError, ValueError) as error:
            raise CommandError(str(error)) from error
        for change in changes:
            self.stdout.write(f'[{change.action}] {change.label}')
        if not options['apply']:
            self.stdout.write('DRY-RUN: no se escribió nada.')
