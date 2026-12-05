"""Plan de importación sin escrituras y aplicación transaccional del mismo plan."""
from dataclasses import dataclass, field

from django.contrib.gis.geos import GEOSGeometry
from django.db import transaction

from ..models import VerificationStatus

CREATE, UPDATE, UNCHANGED = 'INSERTAR', 'ACTUALIZAR', 'SIN_CAMBIOS'
REJECTED, PROTECTED, BLOCKED = 'RECHAZADO', 'PROTEGIDO', 'BLOQUEADO'
WRITABLE = (CREATE, UPDATE)
# Tolerancia para comparar geometrías (grados): absorbe solo el redondeo de PostGIS
GEOMETRY_TOLERANCE = 1e-9


@dataclass(frozen=True)
class Ref:
    """Referencia por código a una fila que puede crearse en el mismo plan."""
    model: type
    code: str
    field: str = 'code'

    def resolve(self):
        return self.model.objects.filter(**{self.field: self.code}).values_list('pk', flat=True).first()


@dataclass
class Change:
    group: str
    label: str
    action: str
    model: type = None
    lookup: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    changed: list = field(default_factory=list)
    reason: str = ''


def _db_lookup(lookup):
    resolved = {}
    for name, value in lookup.items():
        if isinstance(value, Ref):
            pk = value.resolve()
            if pk is None:
                return None
            resolved[f'{name}_id'] = pk
        else:
            resolved[name] = value
    return resolved


def _same(current, new):
    if isinstance(new, GEOSGeometry):
        return current is not None and current.geom_type == new.geom_type and current.equals_exact(
            new, GEOMETRY_TOLERANCE)
    return current == new


def _current(obj, name, value):
    if isinstance(value, Ref):
        return getattr(obj, f'{name}_id'), value.resolve()
    return getattr(obj, name), value


def plan_row(group, label, model, lookup, values):
    """Compara una fila de origen con la base; no escribe."""
    db_lookup = _db_lookup(lookup)
    obj = model.objects.filter(**db_lookup).first() if db_lookup is not None else None
    if obj is None:
        return Change(group, label, CREATE, model, lookup, values)
    changed = [name for name, value in values.items() if not _same(*_current(obj, name, value))]
    if not changed:
        return Change(group, label, UNCHANGED, model, lookup, values)
    if getattr(obj, 'verification_status', None) == VerificationStatus.VERIFIED:
        # Un dato verificado en campo no se sobrescribe con una importación
        return Change(group, label, PROTECTED, model, lookup, values, changed,
                      'Verificado: no se sobrescribe; revisar manualmente.')
    return Change(group, label, UPDATE, model, lookup, values, changed)


def _assign(obj, values):
    for name, value in values.items():
        if isinstance(value, Ref):
            pk = value.resolve()
            if pk is None:
                raise ValueError(f'No existe {value.model.__name__} con código {value.code!r}.')
            setattr(obj, f'{name}_id', pk)
        else:
            setattr(obj, name, value)


def apply_changes(changes):
    """Escribe todas las altas y modificaciones en una sola transacción: o todo o nada."""
    with transaction.atomic():
        for change in changes:
            if change.action not in WRITABLE:
                continue
            if change.action == CREATE:
                obj = change.model()
                _assign(obj, change.lookup)
            else:
                obj = change.model.objects.get(**_db_lookup(change.lookup))
            _assign(obj, change.values)
            obj.full_clean()
            obj.save()


def summarize(changes):
    totals = {}
    for change in changes:
        group = totals.setdefault(change.group, {})
        group[change.action] = group.get(change.action, 0) + 1
    return totals
