"""Configuración versionada del experimento: modelo, preprocesamiento, exclusiones y política provisional."""
import dataclasses
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / 'data' / 'experiment.json'


@dataclass(frozen=True)
class ModelSpec:
    name: str
    timm_name: str
    revision: str
    weights_url: str
    weights_sha256: str
    weights_bytes: int
    license: str
    embedding_dim: int
    pooling: str


@dataclass(frozen=True)
class Preprocessing:
    version: int
    resize: int
    crop: int
    mean: tuple
    std: tuple


@dataclass(frozen=True)
class ExperimentalPolicy:
    """Umbrales provisionales; no salen de un conjunto de evaluación independiente."""
    min_similarity: float
    min_margin: float
    note: str


@dataclass(frozen=True)
class Experiment:
    model: ModelSpec
    preprocessing: Preprocessing
    exclusions: dict  # imagen_id -> motivo
    policy: ExperimentalPolicy
    config_sha256: str
    name: str = 'base'  # 'base' o el nombre de un archivo de exclusiones temporales

    @property
    def model_id(self):
        # Cambia si cambia el peso, la entrada o el pooling: invalida caché e índice
        return (f'{self.model.timm_name}@{self.model.revision[:8]}'
                f'/{self.preprocessing.crop}px/{self.model.pooling}/pre{self.preprocessing.version}')

    @property
    def model_key(self):
        return self.model_id.replace('/', '_').replace('@', '-')


def load(path=DEFAULT_PATH):
    raw_bytes = Path(path).read_bytes()
    raw = json.loads(raw_bytes)
    pre = raw['preprocessing']
    exclusions = {int(e['image_id']): e['reason'] for e in raw.get('exclusions', [])}
    return Experiment(
        model=ModelSpec(**raw['model']),
        preprocessing=Preprocessing(pre['version'], pre['resize'], pre['crop'], tuple(pre['mean']), tuple(pre['std'])),
        exclusions=exclusions,
        policy=ExperimentalPolicy(**raw['experimental_policy']),
        config_sha256=hashlib.sha256(raw_bytes).hexdigest(),
    )


def with_exclusions(experiment, path):
    """Superpone exclusiones temporales de un archivo aparte; su índice queda separado del base."""
    raw_bytes = Path(path).read_bytes()
    raw = json.loads(raw_bytes)
    name = raw.get('name', '')
    if not re.fullmatch(r'[a-z0-9_]+', name) or name == 'base':
        raise ValueError('El archivo de exclusiones necesita un "name" en minúsculas distinto de "base".')
    extra = {int(e['image_id']): e['reason'] for e in raw.get('exclusions', [])}
    combined = hashlib.sha256(experiment.config_sha256.encode() + raw_bytes).hexdigest()
    return dataclasses.replace(experiment, exclusions=experiment.exclusions | extra, name=name, config_sha256=combined)


def load_with_options(options):
    """Carga --config y, si se indica, --exclusions (opciones comunes de los comandos)."""
    experiment = load(options['config'])
    return with_exclusions(experiment, options['exclusions']) if options.get('exclusions') else experiment


def add_arguments(parser):
    parser.add_argument('--config', default=str(DEFAULT_PATH))
    parser.add_argument('--exclusions', help='JSON de exclusiones temporales; usa un índice aislado del base.')
