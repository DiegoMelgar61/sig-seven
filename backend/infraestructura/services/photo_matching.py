import re
import unicodedata
from dataclasses import dataclass

from ..models import ElementService, OrganizationalUnit, ReuseStatus, SpatialElement, VerificationStatus

MAX_CANDIDATES = 5
MODULE = re.compile(r'\b(?:modulo|mod)\s*(?:(?:numero|nro|no|n)\s+)?([0-9]{1,4})\b')
GENERIC = frozenset({
    'biblioteca', 'facultad', 'edificio', 'oficina', 'laboratorio', 'sanitario',
    'parqueo', 'entrada', 'modulo', 'comedor', 'cafeteria', 'restaurante',
    'quiosco', 'fotocopiadora', 'centro medico', 'servicio', 'aula',
})
DISTINCTIVE = frozenset({'rectorado', 'vicerrectorado', 'utalab', 'inegas'})


def normalize(text):
    stripped = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                       if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[a-z0-9]+', stripped))


def contains_phrase(text, phrase):
    return bool(phrase) and f' {phrase} ' in f' {text} '


def specific_name(name):
    return (name and name not in GENERIC and 'sin nombre' not in name
            and (len(name.split()) >= 2 or name in DISTINCTIVE))


@dataclass(frozen=True)
class Candidate:
    kind: str
    target: object
    evidence_type: str
    evidence: str
    element: SpatialElement | None
    specific: bool = True


def resolve_photo_text(raw_text):
    """Cruza texto con registros consultables; nunca deduce una posición por cercanía."""
    text = normalize(raw_text)
    if not text:
        return 'INSUFFICIENT', []
    numbers = set(MODULE.findall(text))
    elements = SpatialElement.objects.exclude(verification_status=VerificationStatus.REJECTED).exclude(
        source__reuse_status=ReuseStatus.BLOCKED).select_related('source', 'category', 'zone')
    found = {}
    for element in elements:
        name = normalize(element.name)
        codes = set(MODULE.findall(name)) | set(MODULE.findall(normalize(element.code)))
        direct = numbers & codes
        if direct:
            evidence = f'Módulo {min(direct)}'
            found[element.pk] = Candidate('element', element, 'MODULE_CODE', evidence, element)
        elif not codes and specific_name(name) and contains_phrase(text, name):
            found[element.pk] = Candidate('element', element, 'CATALOG_NAME', element.name, element)

    units = OrganizationalUnit.objects.exclude(verification_status=VerificationStatus.REJECTED).exclude(
        source__reuse_status=ReuseStatus.BLOCKED).select_related('source').prefetch_related('placements')
    by_id = {element.pk: element for element in elements}
    unresolved = []
    for unit in units:
        name = normalize(unit.name)
        aliases = [name]
        if name.startswith('facultad '):
            aliases.append(f'fac {name.removeprefix("facultad ")}')
        if not specific_name(name) or not any(contains_phrase(text, alias) for alias in aliases):
            continue
        linked = {p.element_id: by_id[p.element_id] for p in unit.placements.all()
                  if p.element_id in by_id and by_id[p.element_id].geometry is not None}
        if not linked:
            if not any(normalize(c.target.name) == name for c in found.values()):
                unresolved.append(Candidate('unit', unit, 'UNIT_NAME', unit.name, None))
        for key, element in linked.items():
            found.setdefault(key, Candidate('element', element, 'UNIT_LINK', unit.name, element))

    candidates = [*found.values(), *unresolved]
    if not candidates:
        generic = {label for label in GENERIC if label != 'modulo' and contains_phrase(text, label)}
        if generic:
            for element in by_id.values():
                category = normalize(element.category.name)
                if category in generic or normalize(element.name) in generic:
                    candidates.append(Candidate('element', element, 'CATEGORY', element.category.name, element, False))
            for service in ElementService.objects.select_related('category').filter(element_id__in=by_id):
                if normalize(service.category.name) in generic:
                    candidates.append(Candidate('service', service, 'CATEGORY', service.category.name,
                                                by_id[service.element_id], False))
    if not candidates:
        return 'INSUFFICIENT', []
    priority = {'MODULE_CODE': 0, 'CATALOG_NAME': 1, 'UNIT_LINK': 2, 'UNIT_NAME': 2, 'CATEGORY': 3}
    candidates.sort(key=lambda c: (priority[c.evidence_type], c.kind, c.target.pk))
    if len(candidates) > 1 or not candidates[0].specific:
        return 'AMBIGUOUS', candidates[:MAX_CANDIDATES]
    element = candidates[0].element
    return ('MATCH' if element is not None and element.geometry is not None else 'UNLOCATED'), candidates
