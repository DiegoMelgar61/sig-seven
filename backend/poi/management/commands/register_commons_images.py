import csv
import re

from django.core.management.base import BaseCommand, CommandError

from poi.importers import images, pilot
from poi.integrations import http, wikidata
from poi.models import PoiSource, SourceKind

MIN_LONG_SIDE_PX = 1600
# Pistas por título para la revisión visual; no deciden nada por sí solas
INTERIOR_HINT = re.compile(r'interior|inside|altar|nave|órgano|organ|retablo|p[uú]lpito|capilla|chapel|'
                           r'vitral|stained|techo|ceiling|coro\b|choir|museo|museum', re.IGNORECASE)
UNKNOWN_AUTHOR = re.compile(r'unknown|desconocido|anonymous|anónimo', re.IGNORECASE)
INVENTORY_COLUMNS = ('qid', 'lugar', 'pageid', 'titulo', 'accion', 'motivo', 'licencia', 'autor', 'cargador',
                     'ancho_px', 'alto_px', 'mime', 'sha1', 'fecha_captura', 'con_gps', 'restricciones',
                     'pistas_revision', 'url_descripcion')


def review_hints(image):
    hints = []
    if INTERIOR_HINT.search(image.title):
        hints.append('posible_interior')
    if max(image.width, image.height) < MIN_LONG_SIDE_PX:
        hints.append('menor_1600px')
    if image.restrictions:
        hints.append('restricciones')
    if UNKNOWN_AUTHOR.search(image.author):
        hints.append('autor_dudoso')
    return hints


class Command(BaseCommand):
    help = ('Registra metadatos de fotos de Commons como REFERENCIA en estado PENDIENTE. '
            'No descarga archivos ni aprueba nada. Por defecto dry-run; --apply escribe.')

    def add_arguments(self, parser):
        parser.add_argument('--catalog', default=str(pilot.DEFAULT_PATH))
        parser.add_argument('--qid', action='append', help='Limitar a uno o más QID del catálogo.')
        parser.add_argument('--limit', type=int, help='Máximo de imágenes nuevas a registrar por lugar.')
        parser.add_argument('--inventory', help='Ruta de un CSV con el inventario de cada archivo evaluado.')
        parser.add_argument('--apply', action='store_true', help='Escribir en la base de datos.')

    def handle(self, *args, **options):
        try:
            entries = pilot.load_catalog(options['catalog'])
        except (OSError, ValueError) as error:
            raise CommandError(str(error)) from error
        if options['qid']:
            # Se respeta el orden indicado: una foto compartida queda en el primer lugar procesado
            by_qid = {e.qid: e for e in entries}
            unknown = [q for q in options['qid'] if q not in by_qid]
            if unknown:
                raise CommandError(f'QID fuera del catálogo: {", ".join(unknown)}')
            entries = [by_qid[q] for q in dict.fromkeys(options['qid'])]
        sources = {s.external_id: s for s in PoiSource.objects.select_related('poi').filter(
            source=SourceKind.WIKIDATA, external_id__in=[e.qid for e in entries])}
        missing = [e.qid for e in entries if e.qid not in sources]
        try:
            # Sin POI importado todavía, la categoría de Commons se lee de Wikidata solo para el informe
            live = {qid: wikidata.normalize(raw) for qid, raw in wikidata.fetch_entities(missing).items()}
        except (http.ExternalServiceError, ValueError) as error:
            raise CommandError(f'No se pudo leer Wikidata. {error}') from error

        total, rows = 0, []
        claimed = {'pageids': set(), 'sha1': set()}
        for entry in entries:
            source = sources.get(entry.qid)
            category = source.source_data.get('commons_category', '') if source else (
                live[entry.qid].commons_category if entry.qid in live else '')
            try:
                decisions = images.plan_registration(entry.qid, category, claimed=claimed)
            except http.ExternalServiceError as error:
                self.stdout.write(self.style.ERROR(f'\n{entry.qid}: Commons no respondió; se omite. {error}'))
                continue
            self._limit(decisions, options['limit'])
            images.claim(claimed, decisions)
            self._report(entry, category, decisions)
            rows += [self._row(entry, d) for d in decisions]
            if not options['apply']:
                continue
            if source is None:
                self.stdout.write(self.style.WARNING('  POI sin importar: ejecutar import_catalog --apply antes.'))
                continue
            total += images.apply_registration(source.poi, decisions)
        if options['inventory']:
            with open(options['inventory'], 'w', newline='', encoding='utf-8') as handle:
                writer = csv.DictWriter(handle, INVENTORY_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            self.stdout.write(f'\nInventario: {len(rows)} fila(s) en {options["inventory"]}')
        if options['apply']:
            self.stdout.write(self.style.SUCCESS(f'\nRegistradas {total} imagen(es) en estado PENDIENTE.'))
        else:
            self.stdout.write(self.style.WARNING('\nDRY-RUN: no se escribió nada. Usar --apply para registrar.'))

    @staticmethod
    def _limit(decisions, limit):
        if limit is None:
            return
        pending = [d for d in decisions if d.action == images.REGISTER]
        for decision in pending[limit:]:
            decision.action, decision.reason = images.SKIPPED, 'fuera del límite --limit'

    @staticmethod
    def _row(entry, decision):
        image = decision.image
        return {
            'qid': entry.qid, 'lugar': entry.label, 'pageid': image.pageid, 'titulo': image.title,
            'accion': decision.action, 'motivo': decision.reason, 'licencia': image.license,
            'autor': image.author, 'cargador': image.uploader, 'ancho_px': image.width, 'alto_px': image.height,
            'mime': image.mime, 'sha1': image.sha1,
            'fecha_captura': image.captured_at.date().isoformat() if image.captured_at else '',
            'con_gps': 'si' if image.lat is not None and image.lon is not None else 'no',
            'restricciones': image.restrictions, 'pistas_revision': ' '.join(review_hints(image)),
            'url_descripcion': image.description_url,
        }

    def _report(self, entry, category, decisions):
        counts = {}
        for decision in decisions:
            counts[decision.action] = counts.get(decision.action, 0) + 1
        large = sum(1 for d in decisions
                    if d.action == images.REGISTER and max(d.image.width, d.image.height) >= MIN_LONG_SIDE_PX)
        self.stdout.write(f'\n{entry.qid} «{entry.label}» — categoría Commons «{category or "-"}»')
        self.stdout.write('  ' + ', '.join(f'{k} {v}' for k, v in sorted(counts.items())) +
                          f'; registrables ≥ {MIN_LONG_SIDE_PX} px: {large}')
        reasons = {}
        for decision in decisions:
            if decision.action != images.REGISTER and decision.reason:
                reasons[decision.reason] = reasons.get(decision.reason, 0) + 1
        for reason, count in sorted(reasons.items()):
            self.stdout.write(f'  ! {reason}: {count}')
