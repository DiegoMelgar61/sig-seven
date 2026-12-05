# Apunta y Descubre

Plataforma para localizar, consultar y navegar por la infraestructura y los servicios de la Universidad Autónoma Gabriel René Moreno (UAGRM), utilizando información geográfica. Comprende un visor SIG Web (en desarrollo, fases W2–W5) y una aplicación móvil Flutter operativa, ambos sobre un backend geográfico compartido. Proyecto de Sistemas de Información Geográfica (INF442).

**Alcance vigente y hoja de ruta:** [`docs/design/REORIENTACION_UAGRM.md`](docs/design/REORIENTACION_UAGRM.md) y, para la evolución Web + Mobile, [`docs/design/SIGSEVEN_WEB_BLUEPRINT.md`](docs/design/SIGSEVEN_WEB_BLUEPRINT.md). El catálogo de monumentos y el reconocimiento visual de las fases 1 y 2.A se conservan como capacidad complementaria y experimental.

Stack: Flutter + flutter_map (Mobile) · Vue 3 + TypeScript + Vite + MapLibre GL JS (Web, desde W2) · Django/DRF/GeoDjango · PostgreSQL/PostGIS · Docker.

**Buscar por foto (UAGRM-7):** reconstruir el servicio web con
`docker compose up -d --build --no-deps web` para instalar Tesseract y sus
idiomas español e inglés. La API recibe una fotografía en el campo multipart
`photo` de **POST /api/infraestructura/buscar-por-foto/**. Para fotografías reales
se requiere HTTPS; usar solo imágenes de prueba no sensibles con HTTP en DEV.
Ver [contrato y guía de la fase](docs/design/UAGRM7_BUSQUEDA_POR_FOTO.md).

**Operaciones SIG (UAGRM-8):** las capas universitarias exponen área en
`area_m2` con `area_status` (zonas y elementos) y longitud en `length_m`
(senderos). `GET /api/infraestructura/elementos/` combina `zona` y
`categoria`; los grupos incluyen sus categorías descendientes.
Ver [demostración, curaduría y matriz académica](docs/design/UAGRM8_OPERACIONES_SIG.md).

## Requisitos

| Herramienta | Versión |
|---|---|
| Docker + Docker Compose | Docker Desktop en ejecución |
| Flutter (stable) | **≥ 3.47** (Dart ≥ 3.13, lo exige `pubspec.lock`); verificado con 3.50.1 |
| JDK | 17 o superior (verificado con 21) |
| Android SDK | Platform 36; Build-Tools 36 y NDK los descarga Gradle en el primer build |
| Gradle / AGP | Los fija el proyecto: wrapper 9.5.0, AGP 9.3.1 |
| Node.js + npm (Web) | Node ≥ 22.12 (verificado con 24.16.0 y npm 11.13.0); navegador con WebGL 2 |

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

#### Contrato de la API (Web y Mobile, W1)

Un solo backend atiende a los dos clientes. **`ZONA` es el predio seleccionable** (CAM, MOD, VAL; su `code` es el identificador estable) y **`SEDE` agrupa predios** (la clase Python `Campus` representa la sede, no el predio). No hay modelos adicionales: los clientes arman el selector con `zonas/` y filtran con `?zona=`. Diseño: [`docs/design/SIGSEVEN_WEB_BLUEPRINT.md`](docs/design/SIGSEVEN_WEB_BLUEPRINT.md).

| Endpoint (`/api/infraestructura/`) | Método | Parámetros | Paginación | Identificador | Geometría | Procedencia | Errores | Consumidores |
|---|---|---|---|---|---|---|---|---|
| `sedes/` | GET | — | No (arreglo) | `id`, `code`; `zones` = códigos de sus predios | — | — | — | Web (selector), Mobile (W6) |
| `zonas/` | GET | — | No (FeatureCollection) | Feature `id`; `code` estable | MultiPolygon (`area_m2`, `area_status`) | `source`, `attribution`, `verification_status`, `source_ref`, `source_version` | — | Web, Mobile |
| `categorias/` | GET | — | No (arreglo) | `code`; `parent` = código padre | — (`geometry_kind` esperado) | — | — | Web, Mobile |
| `elementos/` | GET | `zona`, `categoria` (incluye la rama), `page`, `page_size` | Sí (GeoJSON con `count`, `next`, `previous`) | Feature `id`; `code` | Point, Polygon o MultiPolygon; `null` si no está ubicado; `area_m2` y `area_status` (`AVAILABLE`, `UNAVAILABLE`, `INVALID_GEOMETRY`) | ídem zonas, más `captured_at` y `notes` | 400 código desconocido, 404 detalle | Web, Mobile |
| `elementos/{id}/` | GET | — | — | `id` | ídem | ídem | 404 | Web (enlace directo), Mobile |
| `senderos/` | GET | `zona`, `tipo` (`PEATONAL`, `VEHICULAR_INTERNO`), `page`, `page_size` | Sí (GeoJSON) | Feature `id` | LineString (`length_m`) | ídem zonas | 400 | Web, Mobile (rutas) |
| `servicios/` | GET | `zona`, `categoria`, `page`, `page_size` | Sí (`results`) | `id`; `element_id` | — (la del elemento) | — | 400 | Web, Mobile |
| `unidades/` | GET | `tipo`, `page`, `page_size` | Sí (`results`) | `id`, `code`; `locations[].element_id` | — (`locations` vacío = sin ubicar) | `source`, `attribution`, `verification_status` | 400 | Web, Mobile |
| `rutas/calcular/` | POST | JSON `origin`, `destination` (`lat`, `lon`), `include_internal_roads`, `avoid_steps`, `max_snap_m` | — | — | Feature LineString o `null` con `status` | — | 400 | Mobile |
| `buscar-por-foto/` | POST | multipart `photo` | — | `id` del candidato | GeoJSON del elemento o `null` | ídem elementos | 400, 413, 429, 503 | Mobile |
| `capacidades/` | GET | — (sesión de Django del mismo origen) | No (objeto) | — | — | — | 405 en escritura | Web (enlace «Mantenimiento SIG», W5) |

- Paginación: `page` y `page_size` (200 por defecto, máximo 1000). Con `page_size=1000` un predio llega en una página; los clientes siguen `next` si no es nulo.
- Coordenadas WGS84 (SRID 4326) en orden `[lon, lat]`. Superficies y longitudes en metros, calculadas en EPSG:32720.
- `source_ref` y `source_version` son el identificador y la versión en la fuente (por ejemplo `way/250729567` y `4` en OSM). Quedan vacíos si la fuente no los informa; no se inventan.
- `capacidades/` devuelve `{authenticated, maintenance: {available, admin_url, can_add_element, can_change_element}}` sin caché (`no-store`). Solo decide qué enlaces muestra la Web; el Admin vuelve a exigir sesión y permisos. Diseño: [`docs/design/SIGSEVEN_W5_MANTENIMIENTO_SIG.md`](docs/design/SIGSEVEN_W5_MANTENIMIENTO_SIG.md).
- El catálogo es de solo lectura: cualquier escritura responde 405; la curaduría se hace en Django Admin. Parámetros inválidos → HTTP 400 `{campo: mensaje}`.
- Los datos de OpenStreetMap se distribuyen bajo ODbL 1.0: mostrar «© colaboradores de OpenStreetMap» (campo `attribution`). La red de senderos se importa sin reparar y **no está validada para navegación**.
- Pruebas del contrato: `infraestructura/tests/test_api.py` y `test_multicampus_contract.py`.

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

Demostración técnica en el emulador Android (sensores virtuales; no sustituye la prueba física del apuntado): `flutter build apk --debug --dart-define=API_URL=http://10.0.2.2:8000`. La dirección `10.0.2.2` solo existe dentro del emulador; para un teléfono físico se compila con la IP de la PC en la red local. La APK es de depuración, no una distribución firmada. Guion y configuración de entrega: [`docs/design/SIGSEVEN_W7_ACEPTACION_FINAL.md`](docs/design/SIGSEVEN_W7_ACEPTACION_FINAL.md).

## Web

Visor SIG por predio (Vue 3 + MapLibre GL JS). Usa el backend Django en marcha: Vite reenvía `/api` y `/admin` a `http://127.0.0.1:8000`, así que el navegador llama al mismo origen y no hace falta CORS.

```bash
cd web
npm ci
npm run dev        # http://127.0.0.1:5173 (también ?campus=MOD)
```

Tests: `npm run test` · Tipos: `npm run typecheck` · Build: `npm run build` · Build servido localmente: `npx vite preview` (http://127.0.0.1:4173, mismo reenvío a Django; no es un despliegue público). Detalle: [`docs/design/SIGSEVEN_W2_VISOR_WEB.md`](docs/design/SIGSEVEN_W2_VISOR_WEB.md).

## Datos

Las coordenadas de `load_seed` e `import_catalog` son **provisorias** (`ESTADO_UBICACION = PROVISIONAL`). Para verificarlas, registrar en el admin el método, la fecha y la evidencia (y la precisión si es GPS de campo); `verified` se calcula a partir de ese estado. Los datos históricos se cargan solo tras contrastarlos con una fuente.

## Convenciones

- PostGIS usa orden **longitud, latitud**.
- La `GEMINI_API_KEY` vive solo en el backend (`.env`), nunca en el repo ni en Flutter.
- Estructura de carpetas y reglas de dependencia: [`docs/ARCHITECTURE_STANDARD.md`](docs/ARCHITECTURE_STANDARD.md) (backend por responsabilidad dentro de `poi/`; mobile por features en `mobile/lib/features/`).
