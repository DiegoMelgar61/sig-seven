"""Catálogo base versionado en data/catalog.json: fuentes, sedes, categorías y unidades de la consigna."""
import json
from pathlib import Path

from ..models import Campus, Category, DataSource, OrganizationalUnit, UnitType
from .plan import UPDATE, Ref, plan_row

DEFAULT_PATH = Path(__file__).resolve().parent.parent / 'data' / 'catalog.json'
CATEGORY_EXTENSION_PATH = DEFAULT_PATH.with_name('category_extension.json')
SYLLABUS_SOURCE = 'CONSIGNA_INF442'


def load(path=DEFAULT_PATH):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def plan(catalog):
    changes = []
    for row in catalog['sources']:
        values = {k: row[k] for k in ('name', 'license', 'attribution', 'url', 'reuse_status', 'notes')}
        changes.append(plan_row('fuentes', row['code'], DataSource, {'code': row['code']}, values))
    for row in catalog['campuses']:
        changes.append(plan_row('sedes', row['code'], Campus, {'code': row['code']}, {'name': row['name']}))
    # Las categorías madre van antes que sus hijas para resolver la referencia al aplicar
    for row in sorted(catalog['categories'], key=lambda r: r['parent'] is not None):
        parent = Ref(Category, row['parent']) if row['parent'] else None
        values = {'name': row['name'], 'parent': parent, 'geometry_kind': row['geometry_kind']}
        changes.append(plan_row('categorías', row['code'], Category, {'code': row['code']}, values))
    for row in catalog['units']:
        # Solo nombre y tipo: la consigna no da sede ni ubicación, y no se infieren
        values = {'name': row['name'], 'unit_type': UnitType.FACULTY, 'source': Ref(DataSource, SYLLABUS_SOURCE),
                  'source_ref': row['ref'], 'notes': f'Texto en la consigna: «{row["text"]}».'}
        changes.append(plan_row('unidades', row['code'], OrganizationalUnit, {'code': row['code']}, values))
    return changes


def plan_category_extension():
    """Amplía solo el vocabulario; no reclasifica registros ni importa geometrías."""
    changes = []
    for row in load(CATEGORY_EXTENSION_PATH):
        code, name = row['code'], row['name']
        if Category.objects.filter(name__iexact=name).exclude(code=code).exists():
            raise ValueError(f'Ya existe una categoría equivalente a {name}.')
        parent = Ref(Category, row['parent'])
        if parent.resolve() is None:
            raise ValueError(f'Falta la categoría madre {row["parent"]}.')
        change = plan_row('categorías', code, Category, {'code': code},
                          {'name': name, 'parent': parent, 'geometry_kind': row['geometry_kind']})
        if change.action == UPDATE:
            raise ValueError(f'La categoría {code} ya existe con atributos distintos; requiere revisión.')
        changes.append(change)
    return changes
