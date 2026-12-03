from django.core.management.base import BaseCommand, CommandError

from poi.importers import pilot, places
from poi.integrations import http


class Command(BaseCommand):
    help = ('Importa los lugares del catálogo desde Wikidata y OpenStreetMap. '
            'Por defecto solo muestra el plan (dry-run); --apply escribe.')

    def add_arguments(self, parser):
        parser.add_argument('--catalog', default=str(pilot.DEFAULT_PATH), help='Archivo JSON con QID explícitos.')
        parser.add_argument('--qid', action='append', help='Limitar a uno o más QID del catálogo.')
        parser.add_argument('--threshold-m', type=float, default=places.DEFAULT_THRESHOLD_M,
                            help='Distancia Wikidata–OSM que se considera discrepancia (heurística).')
        parser.add_argument('--apply', action='store_true', help='Escribir en la base de datos.')

    def handle(self, *args, **options):
        try:
            entries = pilot.load_catalog(options['catalog'])
        except (OSError, ValueError) as error:
            raise CommandError(str(error)) from error
        if options['qid']:
            entries = [e for e in entries if e.qid in options['qid']]
            if not entries:
                raise CommandError('Ningún QID indicado está en el catálogo.')
        try:
            plans = places.build_plan(entries, threshold_m=options['threshold_m'])
        except http.ExternalServiceError as error:
            raise CommandError(f'No se pudo leer Wikidata; no se escribió nada. {error}') from error

        self._report(plans)
        if not options['apply']:
            self.stdout.write(self.style.WARNING('DRY-RUN: no se escribió nada. Usar --apply para aplicar.'))
            return
        places.apply_plan(plans)
        written = sum(plan.writable for plan in plans)
        self.stdout.write(self.style.SUCCESS(f'Aplicado: {written} lugar(es) escritos en una transacción.'))

    def _report(self, plans):
        for plan in plans:
            wd = plan.wikidata
            title = f'{plan.entry.qid} «{wd.name if wd else plan.entry.label}»'
            self.stdout.write(f'\n[{plan.action}] {title}')
            if wd:
                self.stdout.write(f'  Wikidata rev {wd.revision}: lat {wd.lat}, lon {wd.lon}; '
                                  f'Commons «{wd.commons_category or "-"}»; patrimonio WLM: '
                                  f'{"sí" if wd.heritage_designations else "no"}')
            for check in plan.osm:
                if check.place:
                    self.stdout.write(f'  OSM {check.link.ref} v{check.place.version} «{check.place.name}» '
                                      f'a {check.distance_m} m ({check.link.match_status})')
            for change in plan.changes:
                self.stdout.write(f'  + {change}')
            for message in plan.messages:
                self.stdout.write(f'  ! {message}')
        totals = {}
        for plan in plans:
            totals[plan.action] = totals.get(plan.action, 0) + 1
        self.stdout.write('\nResumen: ' + ', '.join(f'{k} {v}' for k, v in sorted(totals.items())))
