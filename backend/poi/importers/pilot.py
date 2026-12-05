"""Carga y validación del archivo de catálogo con identificadores explícitos."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..models import Category, MatchMethod, MatchStatus
from ..integrations.osm import parse_ref

DEFAULT_PATH = Path(__file__).resolve().parent.parent / 'data' / 'pilot_catalog.json'
QID_PATTERN = re.compile(r'^Q\d+$')


@dataclass
class OsmLink:
    ref: str
    match_method: str
    match_status: str
    note: str = ''


@dataclass
class CatalogEntry:
    qid: str
    category: str
    label: str = ''
    osm: list = field(default_factory=list)
    research_lat: float | None = None
    research_lon: float | None = None
    risks: list = field(default_factory=list)


def _entry(raw, index, errors):
    qid = raw.get('wikidata', '')
    where = f'places[{index}] ({qid or "sin QID"})'
    if not QID_PATTERN.match(qid):
        errors.append(f'{where}: QID inválido')
    if raw.get('category') not in Category.values:
        errors.append(f'{where}: categoría desconocida {raw.get("category")!r}')
    links = []
    for link in raw.get('osm', []):
        try:
            parse_ref(link.get('ref'))
        except ValueError as error:
            errors.append(f'{where}: {error}')
        if link.get('match_method') not in MatchMethod.values:
            errors.append(f'{where}: método de asociación inválido {link.get("match_method")!r}')
        if link.get('match_status') not in MatchStatus.values:
            errors.append(f'{where}: estado de asociación inválido {link.get("match_status")!r}')
        links.append(OsmLink(link.get('ref', ''), link.get('match_method', ''),
                             link.get('match_status', ''), link.get('note', '')))
    coords = raw.get('research_coordinates') or {}
    return CatalogEntry(qid=qid, category=raw.get('category', ''), label=raw.get('label', ''), osm=links,
                        research_lat=coords.get('lat'), research_lon=coords.get('lon'),
                        risks=raw.get('risks', []))


def load_catalog(path=DEFAULT_PATH):
    """Devuelve la lista de entradas o lanza ValueError con todos los problemas juntos."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    errors = []
    entries = [_entry(raw, i, errors) for i, raw in enumerate(data.get('places', []))]
    qids = [e.qid for e in entries]
    duplicates = sorted({q for q in qids if qids.count(q) > 1})
    if duplicates:
        errors.append(f'QID repetidos: {", ".join(duplicates)}')
    if errors:
        raise ValueError('Catálogo inválido:\n- ' + '\n- '.join(errors))
    return entries
