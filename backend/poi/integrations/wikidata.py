"""Lectura y normalización de entidades de Wikidata por QID explícito."""
from dataclasses import dataclass, field

from . import http

API_URL = 'https://www.wikidata.org/w/api.php'
DATA_LICENSE = 'CC0-1.0'
BATCH_SIZE = 50


@dataclass
class WikidataPlace:
    qid: str
    name: str
    lat: float
    lon: float
    revision: str
    aliases: list = field(default_factory=list)
    description: str = ''
    commons_category: str = ''
    wlm_id: str = ''
    heritage_designations: list = field(default_factory=list)
    inception: str = ''
    eswiki_title: str = ''

    @property
    def url(self):
        return f'https://www.wikidata.org/wiki/{self.qid}'


def fetch_entities(qids, fetch_json=http.fetch_json):
    """Devuelve {qid: entidad cruda}; las entidades inexistentes quedan fuera."""
    entities = {}
    qids = list(dict.fromkeys(qids))
    for start in range(0, len(qids), BATCH_SIZE):
        batch = qids[start:start + BATCH_SIZE]
        data = fetch_json(API_URL, {
            'action': 'wbgetentities', 'ids': '|'.join(batch), 'format': 'json',
            'props': 'labels|aliases|descriptions|claims|sitelinks|info',
            'languages': 'es|en', 'sitefilter': 'eswiki',
        })
        if 'error' in data:
            raise http.ExternalServiceError(f"Wikidata: {data['error'].get('info', data['error'])}")
        for qid, entity in data.get('entities', {}).items():
            if 'missing' not in entity:
                entities[qid] = entity
    return entities


def _claim_values(entity, prop):
    values = []
    for claim in entity.get('claims', {}).get(prop, []):
        value = claim.get('mainsnak', {}).get('datavalue', {}).get('value')
        if value is not None:
            values.append(value)
    return values


def _first(entity, prop):
    values = _claim_values(entity, prop)
    return values[0] if values else None


def _text(entity, key):
    texts = entity.get(key, {})
    return (texts.get('es') or texts.get('en') or {}).get('value', '')


def normalize(entity):
    """Convierte una entidad cruda; lanza ValueError si faltan datos esenciales."""
    qid = entity['id']
    name = _text(entity, 'labels')
    coordinate = _first(entity, 'P625')
    if not name:
        raise ValueError(f'{qid}: sin etiqueta en español ni inglés')
    if not coordinate:
        raise ValueError(f'{qid}: sin coordenada (P625)')
    inception = _first(entity, 'P571')
    return WikidataPlace(
        qid=qid,
        name=name,
        lat=float(coordinate['latitude']),
        lon=float(coordinate['longitude']),
        revision=str(entity.get('lastrevid', '')),
        aliases=[alias['value'] for alias in entity.get('aliases', {}).get('es', [])],
        description=_text(entity, 'descriptions'),
        commons_category=_first(entity, 'P373') or '',
        wlm_id=_first(entity, 'P2186') or '',
        # P1435 proviene de la base WLM: es una fuente secundaria, no oficial
        heritage_designations=[value['id'] for value in _claim_values(entity, 'P1435')],
        inception=inception['time'] if inception else '',
        eswiki_title=entity.get('sitelinks', {}).get('eswiki', {}).get('title', ''),
    )
