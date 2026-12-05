"""Contratos internos del motor. Las puntuaciones son similitudes coseno, nunca probabilidades."""
from dataclasses import asdict, dataclass, field
from enum import StrEnum

SCORE_KIND = 'similitud_coseno'
SCORE_NOTE = 'Similitud coseno entre embeddings en [-1, 1]. No es una probabilidad ni un porcentaje de certeza.'


@dataclass(frozen=True)
class Reference:
    """Foto de referencia del catálogo, trazable a POI_IMAGEN y al archivo original."""
    image_id: int
    poi_id: int | None
    qid: str
    poi_name: str
    file: str  # relativo a MEDIA_ROOT
    sha256: str
    commons_pageid: int | None = None
    license: str = ''


@dataclass(frozen=True)
class Match:
    reference: Reference
    similarity: float


@dataclass
class Candidate:
    poi_id: int | None
    qid: str
    name: str
    similarity: float  # máxima similitud entre sus referencias (no depende de cuántas tenga)
    references_in_index: int
    supporting: list = field(default_factory=list)  # Match, de mayor a menor


class Outcome(StrEnum):
    IDENTIFIED = 'IDENTIFICADO'
    AMBIGUOUS = 'AMBIGUO'
    INSUFFICIENT = 'EVIDENCIA_INSUFICIENTE'


@dataclass
class Decision:
    outcome: Outcome
    reason: str
    policy: dict  # umbrales usados, marcados como experimentales


@dataclass
class RecognitionResult:
    query: str
    model_id: str
    candidates: list
    decision: Decision
    timings_ms: dict

    def to_dict(self):
        return {
            'experimental': True,
            'query': self.query,
            'model_id': self.model_id,
            'score_kind': SCORE_KIND,
            'score_note': SCORE_NOTE,
            'decision': {'outcome': str(self.decision.outcome), 'reason': self.decision.reason,
                         'policy': self.decision.policy},
            'candidates': [{
                'rank': rank, 'poi_id': c.poi_id, 'qid': c.qid, 'name': c.name,
                'similarity': round(c.similarity, 4), 'references_in_index': c.references_in_index,
                'supporting_references': [{
                    'image_id': m.reference.image_id, 'commons_pageid': m.reference.commons_pageid,
                    'file': m.reference.file, 'similarity': round(m.similarity, 4)} for m in c.supporting],
            } for rank, c in enumerate(self.candidates, start=1)],
            'timings_ms': {k: round(v, 1) for k, v in self.timings_ms.items()},
        }


def reference_to_dict(reference):
    return asdict(reference)


class EvaluationCategory(StrEnum):
    KNOWN = 'CONOCIDO'
    OUT_OF_CATALOG = 'FUERA_CATALOGO'


class EvaluationSplit(StrEnum):
    # VALIDACION sirve para elegir umbrales; PRUEBA solo para el informe final
    VALIDATION = 'VALIDACION'
    TEST = 'PRUEBA'


DIFFICULTY_TAGS = frozenset({'parcialmente_oculto', 'placa', 'edificio_parecido', 'perspectiva_distinta',
                             'escena_compartida', 'iluminacion', 'distancia'})


@dataclass(frozen=True)
class EvaluationPhoto:
    """Foto independiente de evaluación. Nunca es una referencia del índice."""
    photo_id: str
    file: str  # relativo a la carpeta de evaluación
    category: EvaluationCategory
    split: EvaluationSplit
    qid: str = ''  # lugar real si es CONOCIDO
    place_label: str = ''  # descripción libre si es FUERA_CATALOGO (p. ej. "Cine Center")
    tags: tuple = ()
    source: str = ''
    authorization: str = ''
    session: str = ''
    sha256: str = ''
    perceptual_hash: str = ''
    notes: str = ''
