import csv

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recognition.importers.index import index_dir
from recognition.importers.references import read_manifest
from recognition.services import experiment as experiments
from recognition.services.index import VisualIndex
from recognition.services.reference_quality import analyze


class Command(BaseCommand):
    help = ('EXPLORATORIO. Señala referencias candidatas a revisión humana (aisladas, confundibles, '
            'casi-duplicadas). No cambia estados ni excluye nada.')

    def add_arguments(self, parser):
        experiments.add_arguments(parser)
        parser.add_argument('--csv', help='Ruta opcional para guardar el detalle por referencia.')

    def handle(self, *args, **options):
        experiment = experiments.load_with_options(options)
        try:
            index = VisualIndex.load(index_dir(experiment, settings.RECOGNITION_DATA_DIR), experiment.model_id)
        except FileNotFoundError as error:
            raise CommandError('No hay índice para esta configuración. Ejecutar build_visual_index.') from error
        hashes = {r['imagen_id']: r.get('hash_perceptual', '') for r in read_manifest(settings.RECOGNITION_MANIFEST)}
        rows, places = analyze(index, hashes)
        self.stdout.write('AVISO: análisis exploratorio con umbrales orientativos; no es una mejora verificada.\n')
        for place in places:
            notes = ', '.join(place['notes']) or '-'
            self.stdout.write(f'{place["place"]}: {place["references"]} refs · similitud media '
                              f'{place["mean_similarity"]:.3f} · pares > 0,9: {place["near_duplicate_pairs"]} · {notes}')
        flagged = [r for r in rows if r['review_reasons']]
        self.stdout.write(f'\nCandidatas a revisión humana: {len(flagged)} de {len(rows)}')
        for row in flagged:
            self.stdout.write(f'  #{row["image_id"]} ({row["place"]}): {"; ".join(row["review_reasons"])} · '
                              f'propio {row["own_best"]:.3f} · ajeno {row["other_best"]:.3f} ({row["other_place"]})'
                              + (f' · casi-duplicada de {row["near_duplicates"]}' if row['near_duplicates'] else ''))
        if options['csv']:
            with open(options['csv'], 'w', newline='', encoding='utf-8') as handle:
                writer = csv.DictWriter(handle, list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            self.stdout.write(f'\nDetalle: {options["csv"]}')
