# Apunta y Descubre

App móvil que muestra la información de un lugar patrimonial de Santa Cruz de la Sierra al apuntar el celular hacia él. Proyecto de Sistemas de Información Geográfica.

Stack: Flutter + flutter_map · Django/DRF/GeoDjango · PostgreSQL/PostGIS · Docker.

## Requisitos

| Herramienta | Versión |
|---|---|
| Docker + Docker Compose | Docker Desktop en ejecución |
| Flutter (stable) | **≥ 3.47** (Dart ≥ 3.13, lo exige `pubspec.lock`); verificado con 3.50.1 |
| JDK | 17 o superior (verificado con 21) |
| Android SDK | Platform 36; Build-Tools 36 y NDK los descarga Gradle en el primer build |
| Gradle / AGP | Los fija el proyecto: wrapper 9.5.0, AGP 9.3.1 |

## Backend

```bash
cp .env.example .env        # completar valores; si el puerto 5432 está ocupado, definir POSTGRES_HOST_PORT (p. ej. 5433)
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py load_seed
docker compose exec web python manage.py createsuperuser
```

- Admin: http://localhost:8000/admin/
- API: http://localhost:8000/api/poi/

| Endpoint | Descripción |
|---|---|
| `GET /api/poi/` | Lista en GeoJSON |
| `GET /api/poi/{id}/` | Ficha completa |
| `GET /api/poi/nearby/?lat=&lon=&radius=` | Cercanos con `distance_m` y `bearing` |

Tests: `docker compose exec web python manage.py test poi`

### Catálogo (Fase 1)

Los lugares se definen con identificadores explícitos en `backend/poi/data/pilot_catalog.json`. Todos los comandos son **dry-run por defecto**; solo `--apply` escribe.

| Comando | Qué hace |
|---|---|
| `import_catalog [--qid Q…] [--threshold-m 50] [--apply]` | Lee Wikidata y OSM, detecta discrepancias y crea o actualiza POI con su procedencia (`POI_FUENTE`). Nunca marca nada como verificado |
| `register_commons_images [--qid Q…] [--limit N] [--inventory CSV] [--apply]` | Registra metadatos de Commons en `POI_IMAGEN` como `REFERENCIA` y `PENDIENTE`. No descarga ni aprueba. `--inventory` exporta el detalle por archivo |
| `download_images [--poi ID] [--limit N] [--pause S] [--apply]` | Descarga solo imágenes `APROBADA` con licencia permitida (lote máx. 50) a `backend/media/catalog/` (ignorado por Git) |
| `check_catalog` | Verifica PostGIS, coordenadas, licencias y separación referencia/evaluación |
| `export_manifest RUTA.jsonl` | Exporta las fotos aprobadas y descargadas, verificando su SHA-256 (ver `docs/dataset/README.md`) |

La API agrega los campos opcionales `category_code`, `location_status` y `heritage_status`; `category` sigue siendo texto legible y `verified` un booleano.

## Mobile

Requiere un celular Android físico (GPS y brújula no funcionan en emulador) en la misma red que la PC.

```bash
cd mobile
flutter run --dart-define=API_URL=http://<IP-de-tu-PC>:8000
```

Tests: `flutter test`

## Datos

Las coordenadas de `load_seed` e `import_catalog` son **provisorias** (`ESTADO_UBICACION = PROVISIONAL`). Para verificarlas, registrar en el admin el método, la fecha y la evidencia (y la precisión si es GPS de campo); `verified` se calcula a partir de ese estado. Los datos históricos se cargan solo tras contrastarlos con una fuente.

## Convenciones

- PostGIS usa orden **longitud, latitud**.
- La `GEMINI_API_KEY` vive solo en el backend (`.env`), nunca en el repo ni en Flutter.
- Estructura de carpetas y reglas de dependencia: [`docs/ARCHITECTURE_STANDARD.md`](docs/ARCHITECTURE_STANDARD.md) (backend por responsabilidad dentro de `poi/`; mobile por features en `mobile/lib/features/`).
