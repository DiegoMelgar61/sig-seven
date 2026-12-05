import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recognition.importers import evaluation as manifests
from recognition.importers.index import index_dir
from recognition.importers.references import read_manifest as read_references
from recognition.integrations import dinov2
from recognition.services import experiment as experiments
from recognition.services import metrics
from recognition.services.evaluation import run, save_run
from recognition.services.index import IndexMismatchError, VisualIndex
from recognition.validations.evaluation import check_evaluation

PENDING = 'Medición de precisión: PENDIENTE (no hay fotos independientes utilizables).'


class Command(BaseCommand):
    help = ('Evalúa el motor visual con fotos independientes (CONOCIDO / FUERA_CATALOGO). '
            'Las métricas de PRUEBA son el informe; VALIDACION sirve para comparar umbrales.')

    def add_arguments(self, parser):
        experiments.add_arguments(parser)
        parser.add_argument('--manifest', default=str(settings.RECOGNITION_EVALUATION_DIR / manifests.MANIFEST_NAME))
        parser.add_argument('--include-flagged', action='store_true',
                            help='Incluir en las métricas las fotos con alerta de contaminación.')
        parser.add_argument('--sweep', action='store_true',
                            help='Comparar umbrales candidatos usando solo VALIDACION (no cambia la política).')

    def handle(self, *args, **options):
        manifest = Path(options['manifest'])
        if not manifest.is_file():
            raise CommandError(f'Evaluación no realizable: no existe {manifest}. {PENDING}')
        try:
            photos = manifests.read_manifest(manifest)
        except manifests.EvaluationManifestError as error:
            raise CommandError(str(error)) from error
        if not photos:
            raise CommandError(f'Evaluación no realizable: el manifiesto está vacío. {PENDING}')
        experiment = experiments.load_with_options(options)
        try:
            index = VisualIndex.load(index_dir(experiment, settings.RECOGNITION_DATA_DIR), experiment.model_id)
            embedder = dinov2.Dinov2Embedder(experiment, settings.RECOGNITION_DATA_DIR)
        except FileNotFoundError as error:
            raise CommandError('No hay índice para esta configuración. Ejecutar build_visual_index.') from error
        except (IndexMismatchError, dinov2.WeightsError) as error:
            raise CommandError(str(error)) from error

        reference_rows = read_references(settings.RECOGNITION_MANIFEST)
        errors, flags = check_evaluation(
            photos, manifest.parent, known_qids={r.qid for r in index.references},
            reference_sha256={r['hash_sha256'] for r in reference_rows},
            reference_phash={r['imagen_id']: r.get('hash_perceptual', '') for r in reference_rows})
        rows = run(photos, manifest.parent, index, embedder, experiment, skip=set(errors))
        for row in rows:
            row['flags'] = flags.get(row['photo_id'], []) + row['flags']
            if row['photo_id'] in errors:
                row['error'] = '; '.join(errors[row['photo_id']])

        include = options['include_flagged']
        summary = {split: metrics.summarize([r for r in rows if r['split'] == split], include)
                   for split in ('VALIDACION', 'PRUEBA')}
        if options['sweep']:
            validation = [r for r in rows if r['split'] == 'VALIDACION']
            summary['sweep_validacion'] = metrics.sweep_thresholds(
                validation, [0.3, 0.4, 0.5, 0.6, 0.7], [0.0, 0.03, 0.05, 0.1], include)
        started = datetime.now(timezone.utc)
        metadata = {
            'started_at': started.isoformat(timespec='seconds'), 'experiment': experiment.name,
            'experiment_sha256': experiment.config_sha256, 'model_id': experiment.model_id,
            'policy': {'min_similarity': experiment.policy.min_similarity, 'min_margin': experiment.policy.min_margin,
                       'experimental': True},
            'evaluation_manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(),
            'index_built_at': index.metadata.get('built_at'),
            'reference_manifest_sha256': index.metadata.get('manifest_sha256'),
            'include_flagged': include, 'score_kind': 'similitud_coseno (no es probabilidad)',
        }
        out = save_run(Path(settings.RECOGNITION_DATA_DIR) / 'evaluations' / experiment.name
                       / started.strftime('%Y%m%dT%H%M%SZ'), rows, summary, metadata)
        self._report(rows, summary)
        self.stdout.write(f'\nResultados: {out}')

    def _report(self, rows, summary):
        for row in rows:
            if row['error'] or row['flags']:
                detail = row['error'] or '; '.join(row['flags'])
                self.stdout.write(self.style.WARNING(f'  {row["photo_id"]}: {detail}'))
        for split in ('VALIDACION', 'PRUEBA'):
            data = summary[split]
            self.stdout.write(f'\n== {split}: {data["photos"]["usable"]} utilizables de {data["photos"]["total"]}')
            if not data['photos']['usable']:
                self.stdout.write('   Sin fotos utilizables: no hay medición.')
                continue
            known, unknown = data['known'], data['out_of_catalog']
            for label, value in (('Top-1 (conocidos)', known['top1']), ('Top-3 (conocidos)', known['top3']),
                                 ('Identificado correcto', known['identified_correct']),
                                 ('Identificado incorrecto', known['identified_wrong']),
                                 ('Ambiguos (conocidos)', known['ambiguous']),
                                 ('Abstenciones (conocidos)', known['abstention']),
                                 ('Falsa identificación (fuera de catálogo)', unknown['false_identification']),
                                 ('Rechazo (fuera de catálogo)', unknown['rejected']),
                                 ('Ambiguos (fuera de catálogo)', unknown['ambiguous'])):
                self.stdout.write(f'   {label}: {_fmt(value)}')
            self.stdout.write(f'   Matriz de confusión (real → predicho): {json.dumps(known["confusion"], ensure_ascii=False)}')
            self.stdout.write(f'   Tiempo por foto: media {data["time_ms"]["mean"]} ms · mediana {data["time_ms"]["median"]} ms')
        if 'sweep_validacion' in summary:
            self.stdout.write('\nBarrido de umbrales (solo VALIDACION; la política activa no cambia):')
            for row in summary['sweep_validacion']:
                self.stdout.write(f'   sim ≥ {row["min_similarity"]:.2f}, margen ≥ {row["min_margin"]:.2f}: '
                                  f'conocidos aceptados {_fmt(row["known_accepted"])} · aciertos entre aceptados '
                                  f'{_fmt(row["known_accepted_correct"])} · fuera de catálogo aceptados '
                                  f'{_fmt(row["out_of_catalog_accepted"])}')
        if not summary['PRUEBA']['photos']['usable']:
            self.stdout.write(self.style.WARNING(f'\n{PENDING} Falta el conjunto de PRUEBA.'))
        self.stdout.write('\nAviso: proporciones con IC95 de Wilson; con pocas fotos el intervalo es amplio y '
                          'no describe toda la ciudad. Las similitudes no son probabilidades.')


def _fmt(value):
    if not value['n']:
        return 'sin datos (0 fotos)'
    low, high = value['ci95']
    return f'{value["k"]}/{value["n"]} ({value["rate"]:.0%}; IC95 {low:.0%}–{high:.0%})'
