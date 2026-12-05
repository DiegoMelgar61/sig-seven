from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand

from poi.models import Category, Poi

# COORDENADAS PROVISORIAS (aprox.). Quedan en estado PROVISIONAL; verificar en campo antes de cambiarlo.
# No se cargan años ni descripciones históricas hasta contrastarlos con una fuente.
SEED = [
    ('Plaza 24 de Septiembre', Category.SQUARE, -63.18204, -17.78395),
    ('Catedral Metropolitana', Category.RELIGIOUS, -63.18198, -17.78373),
    ('Casa de la Cultura Raúl Otero Reiche', Category.CULTURAL, -63.18142, -17.78360),
    ('Parque El Arenal', Category.PARK, -63.18537, -17.78158),
]


class Command(BaseCommand):
    help = 'Carga los puntos semilla de desarrollo (idempotente). Para el catálogo real usar import_catalog.'

    def handle(self, *args, **options):
        for name, category, lon, lat in SEED:
            # Point(x=lon, y=lat): longitud primero
            _, created = Poi.objects.update_or_create(
                name=name,
                defaults={
                    'category': category,
                    'location': Point(lon, lat, srid=4326),
                },
            )
            self.stdout.write(f"{'creado' if created else 'actualizado'}: {name}")
