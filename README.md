# Apunta y Descubre

Aplicación móvil Flutter para localizar, consultar y navegar por la infraestructura y los servicios de la Universidad Autónoma Gabriel René Moreno (UAGRM), utilizando información geográfica. Proyecto de Sistemas de Información Geográfica (INF442).

**Alcance vigente y hoja de ruta:** [`docs/design/REORIENTACION_UAGRM.md`](docs/design/REORIENTACION_UAGRM.md). El catálogo de monumentos y el reconocimiento visual de las fases 1 y 2.A se conservan como capacidad complementaria y experimental.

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

### Infraestructura universitaria (UAGRM-1)

App `infraestructura`: zonas, categorías, elementos espaciales, unidades organizacionales, servicios y senderos, con procedencia por registro (`FUENTE_DATOS`, `ID_ORIGEN`, `ESTADO_VERIFICACION`). Diseño y alcance: [`docs/design/UAGRM1_CATALOGO_INFRAESTRUCTURA.md`](docs/design/UAGRM1_CATALOGO_INFRAESTRUCTURA.md).

Inventario inicial: edificios, accesos, parqueos, canchas y servicios de OpenStreetMap (ODbL, provisionales), ver [`docs/design/UAGRM5_INVENTARIO_CARTOGRAFICO.md`](docs/design/UAGRM5_INVENTARIO_CARTOGRAFICO.md). Infraestructura real (edificios, accesos, servicios): se registra en Django Admin o con la plantilla `backend/infraestructura/data/plantilla_levantamiento.csv` e `import_survey`; ver [`docs/design/UAGRM4_LEVANTAMIENTO_INFRAESTRUCTURA.md`](docs/design/UAGRM4_LEVANTAMIENTO_INFRAESTRUCTURA.md).

Los archivos SIG se leen de `INFRAESTRUCTURA_GIS_DIR` (por defecto `backend/var/gis_uagrm/`, fuera de Git); no se modifican.

```bash
docker compose exec web python manage.py fetch_osm_infrastructure        # descarga infraestructura OSM (Overpass) a INFRAESTRUCTURA_GIS_DIR; no toca la base
docker compose exec web python manage.py import_infrastructure            # dry-run (no escribe)
docker compose exec web python manage.py import_infrastructure --apply    # una transacción, idempotente
docker compose exec web python manage.py check_infrastructure             # conectividad de senderos y contención
docker compose exec web python manage.py check_infrastructure --incidencias /tmp/incidencias.csv  # lista para verificar en campo
docker compose exec web python manage.py import_survey <archivo.csv>        # levantamiento de campo: dry-run
docker compose exec web python manage.py import_survey <archivo.csv> --apply
docker compose exec web python manage.py test infraestructura
```

| Endpoint (solo lectura) | Formato | Filtros |
|---|---|---|
| `GET /api/infraestructura/sedes/` | JSON | — |
| `GET /api/infraestructura/zonas/` | GeoJSON (MultiPolygon, `area_m2`) | — |
| `GET /api/infraestructura/categorias/` | JSON | — |
| `GET /api/infraestructura/elementos/` | GeoJSON paginado; `geometry: null` si no está ubicado; `parent`, `captured_at`, `notes` (descripción y captura) | `zona`, `categoria` (incluye hijas) |
| `GET /api/infraestructura/unidades/` | JSON paginado, sin geometría; `locations` vacío = sin ubicar | `tipo` |
| `GET /api/infraestructura/servicios/` | JSON paginado | `zona`, `categoria` |
| `GET /api/infraestructura/senderos/` | GeoJSON paginado (LineString, `length_m`) | `zona`, `tipo` |
| `POST /api/infraestructura/rutas/calcular/` | Recorrido sobre senderos: `status`, `route` (Feature LineString), `distance_m`, ajustes y avisos; 400 si las coordenadas no son válidas | cuerpo JSON `origin`, `destination` (`lat`, `lon`), `include_internal_roads`, `avoid_steps`, `max_snap_m` |

Paginación: `page` y `page_size` (200 por defecto, máximo 1000). Parámetros inválidos → HTTP 400 `{campo: mensaje}`. Los datos de OpenStreetMap se distribuyen bajo ODbL 1.0: mostrar «© colaboradores de OpenStreetMap» (campo `attribution`). La red de senderos se importa sin reparar y **no está validada para navegación**.

### Reconocimiento visual (Fase 2.A, experimental)

Motor de recuperación visual con DINOv2 ViT-S/14 (CPU) sobre las 71 referencias aprobadas. Corre en el servicio `vision` (perfil de compose), que no se levanta con `up` y no modifica la imagen `web`. Devuelve **similitudes, no probabilidades**, y no tiene endpoint HTTP. Detalle, límites y mediciones: [`docs/design/FASE_2A_MOTOR_VISUAL.md`](docs/design/FASE_2A_MOTOR_VISUAL.md).

```bash
docker compose --profile vision build vision
docker compose --profile vision run --rm vision python manage.py fetch_visual_model      # pesos verificados por SHA-256
docker compose --profile vision run --rm vision python manage.py build_visual_index      # índice con caché
docker compose --profile vision run --rm vision python manage.py recognize_photo /app/media/catalog/poi_1/120123512.jpg --top-k 3
docker compose --profile vision run --rm vision python manage.py test recognition
```

Evaluación con fotos independientes (Fase 2.A.1): `prepare_evaluation_manifest`, `evaluate_visual_engine [--sweep] [--exclusions JSON]` y `report_reference_quality`. Protocolo, formato del manifiesto y control de contaminación en [`docs/design/FASE_2A1_EVALUACION_VISUAL.md`](docs/design/FASE_2A1_EVALUACION_VISUAL.md). Hoy la medición de precisión está **pendiente**: no hay fotos de evaluación.

## Mobile

Requiere un celular Android físico (GPS y brújula no funcionan en emulador) en la misma red que la PC.

```bash
cd mobile
flutter run --dart-define=API_URL=http://<IP-de-tu-PC>:8000
```

La pantalla principal es el mapa universitario (zonas, senderos e infraestructura de `/api/infraestructura/`), con capas y leyenda, búsqueda, fichas, listado y «Cómo llegar» (recorrido calculado sobre los senderos; ver [`docs/design/UAGRM3_NAVEGACION_INTERNA.md`](docs/design/UAGRM3_NAVEGACION_INTERNA.md)). El catálogo histórico de lugares patrimoniales se abre desde el menú lateral. Detalle: [`docs/design/UAGRM2_FLUTTER_MAPA.md`](docs/design/UAGRM2_FLUTTER_MAPA.md).

«Apuntar» identifica edificios y servicios al orientar el celular, con GPS y brújula sobre los elementos ya cargados; la posición no se envía al servidor. La brújula de Android mide respecto del norte magnético: para corregirlo al norte geográfico, agregar `--dart-define=MAGNETIC_DECLINATION_DEG=<grados, positivo al este>` con el valor del modelo WMM para el campus. Sin ese valor, el rumbo se usa y se informa como magnético. Detalle: [`docs/design/UAGRM6_APUNTADO_GEOGRAFICO.md`](docs/design/UAGRM6_APUNTADO_GEOGRAFICO.md).

Tests: `flutter test` · Análisis: `flutter analyze` · APK: `flutter build apk --debug`

## Datos

Las coordenadas de `load_seed` e `import_catalog` son **provisorias** (`ESTADO_UBICACION = PROVISIONAL`). Para verificarlas, registrar en el admin el método, la fecha y la evidencia (y la precisión si es GPS de campo); `verified` se calcula a partir de ese estado. Los datos históricos se cargan solo tras contrastarlos con una fuente.

## Convenciones

- PostGIS usa orden **longitud, latitud**.
- La `GEMINI_API_KEY` vive solo en el backend (`.env`), nunca en el repo ni en Flutter.
- Estructura de carpetas y reglas de dependencia: [`docs/ARCHITECTURE_STANDARD.md`](docs/ARCHITECTURE_STANDARD.md) (backend por responsabilidad dentro de `poi/`; mobile por features en `mobile/lib/features/`).
