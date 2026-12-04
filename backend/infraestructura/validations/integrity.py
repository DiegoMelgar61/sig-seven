"""Diagnóstico de solo lectura del catálogo universitario; informa, no corrige."""
from ..models import Path, SpatialElement, Zone
from ..services.network import diagnose

WARNING = 'AVISO'


def check_network():
    """Conectividad por zona: la red importada no se declara navegable mientras tenga cortes."""
    report = {}
    for zone in Zone.objects.all():
        lines = [(p.source_ref or p.pk, p.geometry.coords) for p in Path.objects.filter(zone=zone)]
        if lines:
            report[zone.code] = diagnose(lines)
    return report


def check_containment():
    problems = []
    for element in SpatialElement.objects.filter(geometry__isnull=False).select_related('zone'):
        # covers: un portón sobre el muro perimetral (vértice del límite) está en la zona
        if not element.zone.geometry.covers(element.geometry):
            problems.append((WARNING, f'Elemento {element.code}: fuera de la zona {element.zone.code}.'))
    for path in Path.objects.select_related('zone'):
        if not path.zone.geometry.contains(path.geometry):
            problems.append((WARNING, f'Sendero {path.source_ref or path.pk}: parcialmente fuera de {path.zone.code}.'))
    return problems
