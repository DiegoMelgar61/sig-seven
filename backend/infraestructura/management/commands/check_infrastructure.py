import csv

from django.core.management.base import BaseCommand

from infraestructura.validations.integrity import check_containment, check_network
from infraestructura.validations.topology import analyze


class Command(BaseCommand):
    help = 'Diagnóstico de solo lectura: conectividad de senderos y contención en zonas.'

    def add_arguments(self, parser):
        parser.add_argument('--incidencias', metavar='ARCHIVO',
                            help='Escribir en un CSV las incidencias a verificar en campo (no toca la base).')

    def handle(self, *args, **options):
        self.stdout.write('Red de senderos (conectividad por vértices compartidos; no se repara nada):')
        for zone, data in check_network().items():
            sizes = data['component_sizes']
            self.stdout.write(f'  {zone}: {sum(sizes)} tramos, {data["components"]} componente(s) {sizes}, '
                              f'{data["dangling_ends"]} extremos sueltos, '
                              f'{len(data["isolated_ids"])} tramos fuera del componente principal')
        # La validación topológica corresponde a la fase de rutas; hasta entonces ninguna red es navegable
        self.stdout.write(self.style.WARNING('Estado: red importada sin validar; no apta todavía para navegación.'))
        for level, message in check_containment():
            self.stdout.write(f'  [{level}] {message}')

        report = analyze()
        self.stdout.write(f'\nTopología ({report["segments"]} tramos, {report["total_length_m"]} m):')
        self.stdout.write(f'  duplicados {len(report["duplicates"])}, superpuestos {len(report["overlaps"])}, '
                          f'cruces sin vértice común {len(report["crossings"])}, '
                          f'extremos sueltos {report["dangling_ends"]}, '
                          f'extremos que tocan otro tramo sin vértice {len(report["touching_without_vertex"])}')
        self.stdout.write('  extremos sueltos a menos de: ' + ', '.join(
            f'{d} m → {n}' for d, n in report['near_miss'].items()) + ' (no se unen; revisar en campo)')
        for label, mode in report['modes'].items():
            zones = '; '.join(f'{z} {v["components"]} comp. {v["sizes"]}' for z, v in mode['zones'].items())
            self.stdout.write(f'  [{label}] {mode["components"]} componente(s) en total — {zones}')
        for a, b in report['crossings']:
            self.stdout.write(f'    cruce sin conexión: senderos {a} y {b}')
        for a, b, length in report['overlaps']:
            self.stdout.write(f'    superposición: senderos {a} y {b} ({length} m)')
        for a, b in report['duplicates']:
            self.stdout.write(f'    duplicado: senderos {a} y {b}')
        if options['incidencias']:
            issues = report['issues']
            with open(options['incidencias'], 'w', encoding='utf-8', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=list(issues[0]) if issues else ['tipo'])
                writer.writeheader()
                writer.writerows(issues)
            self.stdout.write(f'  {len(issues)} incidencia(s) para verificar en campo → {options["incidencias"]}')
