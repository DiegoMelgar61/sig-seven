import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from infraestructura.integrations import overpass
from infraestructura.models import Zone
from poi.integrations.http import ExternalServiceError

OUT_FILE = 'infraestructura_osm.geojson'
# Margen de la extensión de cada parte de zona (≈50 m) para no perder objetos sobre el límite
MARGIN_DEG = 0.0005


class Command(BaseCommand):
    help = ('Descarga de OpenStreetMap (Overpass) la infraestructura dentro de la extensión de las zonas y la '
            'guarda como GeoJSON en INFRAESTRUCTURA_GIS_DIR. No escribe en la base: luego usar import_infrastructure.')

    def add_arguments(self, parser):
        parser.add_argument('--out', default=str(Path(settings.INFRAESTRUCTURA_GIS_DIR) / OUT_FILE))

    def handle(self, *args, **options):
        bboxes = []
        for zone in Zone.objects.all():
            for part in zone.geometry:
                west, south, east, north = part.extent
                bboxes.append((south - MARGIN_DEG, west - MARGIN_DEG, north + MARGIN_DEG, east + MARGIN_DEG))
        if not bboxes:
            raise CommandError('No hay zonas cargadas: primero import_infrastructure --apply.')
        downloaded_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        try:
            data = overpass.download(bboxes)
        except ExternalServiceError as error:
            raise CommandError(f'Overpass no respondió; no se escribió nada. {error}') from error
        features, errors = overpass.to_features(data, downloaded_at)
        collection = {
            'type': 'FeatureCollection',
            'metadata': {
                'fuente': 'OpenStreetMap vía Overpass API', 'licencia': overpass.LICENSE,
                'osm_base': data.get('osm3s', {}).get('timestamp_osm_base'), 'fecha_descarga': downloaded_at,
                'consulta': overpass.build_query(bboxes),
            },
            'features': features,
        }
        out = Path(options['out'])
        out.write_text(json.dumps(collection, ensure_ascii=False), encoding='utf-8')
        self.stdout.write(f'{len(features)} objetos OSM → {out} (base OSM {collection["metadata"]["osm_base"]}).')
        for error in errors:
            self.stdout.write(self.style.WARNING(f'  sin geometría utilizable: {error}'))
