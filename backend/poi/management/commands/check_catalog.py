from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from poi.validations import integrity
from poi.models import Poi, PoiImage, PoiSource


class Command(BaseCommand):
    help = 'Verifica la integridad del catálogo (solo lectura). Termina con error si hay problemas graves.'

    def handle(self, *args, **options):
        try:
            self.stdout.write(f'PostGIS: {integrity.check_postgis()}')
        except DatabaseError as error:
            raise CommandError(f'Sin conexión con PostGIS: {error}') from error
        self.stdout.write(f'POI {Poi.objects.count()}, fuentes {PoiSource.objects.count()}, '
                          f'imágenes {PoiImage.objects.count()}')
        problems = integrity.run_all()
        for level, message in problems:
            style = self.style.ERROR if level == integrity.ERROR else self.style.WARNING
            self.stdout.write(style(f'[{level}] {message}'))
        errors = sum(level == integrity.ERROR for level, _ in problems)
        if errors:
            raise CommandError(f'{errors} problema(s) grave(s).')
        self.stdout.write(self.style.SUCCESS(f'Sin errores graves ({len(problems)} aviso(s)).'))
