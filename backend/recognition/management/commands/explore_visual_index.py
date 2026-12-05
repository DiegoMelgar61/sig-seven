from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recognition.importers.index import index_dir
from recognition.services import experiment as experiments
from recognition.services.exploration import leave_one_out
from recognition.services.index import VisualIndex


class Command(BaseCommand):
    help = ('EXPLORATORIO. Consulta cada referencia contra las demás (dejar una fuera). '
            'No mide precisión: las referencias no son un conjunto de evaluación independiente.')

    def add_arguments(self, parser):
        experiments.add_arguments(parser)

    def handle(self, *args, **options):
        experiment = experiments.load_with_options(options)
        try:
            index = VisualIndex.load(index_dir(experiment, settings.RECOGNITION_DATA_DIR), experiment.model_id)
        except FileNotFoundError as error:
            raise CommandError('No hay índice para este modelo. Ejecutar build_visual_index.') from error
        rows = leave_one_out(index)
        by_place = defaultdict(list)
        for row in rows:
            by_place[(row['qid'], row['name'])].append(row)
        self.stdout.write('AVISO: comparación exploratoria entre referencias; no es exactitud generalizable.\n')
        for (qid, name), group in sorted(by_place.items(), key=lambda item: item[0][1]):
            agree = sum(r['top1_qid'] == qid for r in group)
            self.stdout.write(f'{name} ({qid}): primer lugar propio en {agree} de {len(group)} consultas')
            for row in group:
                if row['top1_qid'] != qid:
                    self.stdout.write(f'    #{row["image_id"]} → {row["top1_name"]} ({row["top1_similarity"]:.3f}); '
                                      f'propio {row["own_similarity"]:.3f}')
        own = sorted(r['own_similarity'] for r in rows if r['own_similarity'] is not None)
        other = sorted(r['top1_similarity'] for r in rows if r['top1_qid'] != r['qid'])
        self.stdout.write(f'\nSimilitud con el propio lugar: mín {own[0]:.3f} · mediana {own[len(own) // 2]:.3f} · '
                          f'máx {own[-1]:.3f}')
        if other:
            self.stdout.write(f'Primer lugar ajeno cuando ganó otro: mín {other[0]:.3f} · máx {other[-1]:.3f}')
