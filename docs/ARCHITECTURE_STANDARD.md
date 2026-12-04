# SIG-SEVEN — Estándar de arquitectura

| Campo | Valor |
|---|---|
| Estado | Vigente — fuente canónica de la **estructura** del repositorio |
| Versión | 1.3 (1.2 + cliente Web, inventario de `ocr`, `photo_search` y `pointing`, y dependencia HTTP real; D-01 y D-02 de W0/W1) |
| Fecha | 2026-12-04 |
| Relación | Obligatorio según `docs/ENGINEERING_RULES.md` (R17). Las reglas de calidad, Git, SIG e IA siguen en ese documento |

Este documento define **dónde va cada cosa**. No repite las reglas de ingeniería: las complementa.

---

## 1. Principio rector

**Monolito modular por dominios funcionales**, con la jerarquía:

> **DOMINIO → RESPONSABILIDAD → ARCHIVO**

1. Cada funcionalidad pertenece a **un** dominio identificable (por ejemplo, el catálogo de lugares).
2. Dentro del dominio, el código se agrupa por **responsabilidad** con nombres fijos (§3 y §4).
3. Cada archivo tiene **una** finalidad que se deduce de su ruta.
4. Un dominio no mezcla lógica de otro; comparte datos solo a través de su interfaz pública (§6).
5. Una integración externa existe **una sola vez** en todo el repositorio.
6. Las excepciones que imponen Django, Flutter o Vue se aceptan y se documentan (§5).

### Principios de diseño

- **Responsabilidad única:** si un archivo necesita "y" para describirse, probablemente son dos.
- **Capas solo con comportamiento real:** no se crean carpetas, clases ni interfaces vacías "para el futuro". Una carpeta aparece cuando tiene su primer archivo.
- **Reutilizar antes de crear:** se busca primero un módulo existente que ya resuelva el problema.
- **Dependencias hacia adentro:** presentación → aplicación → dominio; la infraestructura (integraciones, persistencia) se usa desde la aplicación, nunca al revés.
- **El ORM es la persistencia:** no se envuelve en repositorios genéricos que solo dupliquen `Model.objects`.
- **Evolución sostenible:** se refactoriza cuando una responsabilidad crece, no antes.

---

## 2. Dominios actuales

| Dominio | Backend | Mobile | Web (desde W2) | Capacidad (ENGINEERING_RULES) |
|---|---|---|---|---|
| Catálogo de lugares | app Django `poi` | `features/places/` | — | B (localización y cercanía) |
| Apuntado por sensores | — (solo cliente) | `features/pointing/` | — | C |
| Reconocimiento visual (experimental) | app Django `recognition` (servicio `vision`) | — | — | A |
| Infraestructura universitaria (UAGRM) | app Django `infraestructura` | `features/campus/` | `features/campus/` | D |
| Lectura de carteles (OCR) | app Django `ocr` (sin modelos); endpoint en `infraestructura/api/photo_search.py` | `features/photo_search/` | — | D (búsqueda por texto de una foto) |

La evaluación de evidencias **todavía no existe**; se crea siguiendo §7.

---

## 3. Backend (Django)

### 3.1 Estructura de un dominio

```
backend/<dominio>/
├── apps.py, models.py, admin.py     # convenciones obligatorias de Django (§5)
├── labels.py                        # etiquetas visibles en español (§5.3)
├── api/                             # contrato HTTP: serializers.py, views.py, urls.py
├── services/                        # reglas y cálculos del dominio, sin E/S externa
├── integrations/                    # clientes de servicios externos (HTTP, APIs)
├── importers/                       # incorporación de datos externos al dominio
├── validations/                     # comprobaciones de integridad de solo lectura
├── data/                            # archivos de datos versionados (JSON, listas)
├── management/commands/             # comandos delgados: parsean argumentos y delegan
├── migrations/                      # historial de esquema (nunca se reescribe)
└── tests/                           # un test_<funcionalidad>.py por responsabilidad
```

Todas son **convenciones disponibles**: se crean solo cuando el dominio las necesita.

### 3.2 Responsabilidades

| Carpeta / archivo | Contiene | No contiene |
|---|---|---|
| `models.py` | Modelos ORM, `TextChoices`, restricciones y `clean()` | Llamadas HTTP, lógica de importación |
| `admin.py` | Configuración de Django Admin y presentación de la curación | Reglas de negocio nuevas (usa `models.clean()`) |
| `api/serializers.py` | Forma del contrato JSON/GeoJSON | Consultas complejas |
| `api/views.py` | Endpoints delgados: validan parámetros, consultan y serializan | Cálculos de dominio |
| `api/urls.py` | Rutas públicas del dominio | — |
| `services/` | Funciones puras o casi puras (geometría, hashes, reglas) | Acceso a servicios externos |
| `integrations/` | Un módulo por servicio externo; un único cliente HTTP compartido | Escrituras en la base |
| `importers/` | Planificación (sin escribir) y aplicación transaccional de datos externos | Parseo de argumentos de consola |
| `validations/` | Chequeos de integridad que devuelven problemas, sin modificar datos | Correcciones automáticas |
| `management/commands/` | Interfaz de consola: argumentos, dry-run, informe | Lógica que no pueda probarse sin la consola |
| `tests/` | Pruebas por funcionalidad; `support.py` con dobles y bloqueo de red | Llamadas reales a servicios externos |

### 3.3 Base de datos

- Tablas y columnas físicas en **español y MAYÚSCULAS** (`db_table`, `db_column`); restricciones con prefijos `CK_`, `UQ_`, `IX_` (R07).
- Mover o renombrar módulos Python **no** debe generar migraciones. `makemigrations --check` es obligatorio tras cada reorganización.

---

## 4. Mobile (Flutter)

### 4.1 Estructura

```
mobile/lib/
├── main.dart                         # arranque y MaterialApp
├── app/                              # configuración global y navegación (cuando exista más de una ruta)
├── core/                             # utilidades realmente transversales a varias features
└── features/<feature>/
    ├── presentation/                 # pantallas y widgets
    ├── application/                  # estado y casos de uso (cuando exista estado compartido)
    ├── domain/                       # entidades y lógica pura, sin Flutter, con tests
    └── data/                         # clientes HTTP, DTO y parseo
mobile/test/features/<feature>/       # tests espejo de lib/
```

- `app/` **no existe todavía**: la navegación se resuelve con `Navigator` desde la pantalla principal. Se crea con su primer archivo real.
- Un único cliente HTTP por backend (R05): el transporte (URL base, timeout, UTF-8, errores) vive en `core/api_client.dart`; cada feature conserva en `data/` sus operaciones propias.

### 4.2 Correspondencia actual

| Archivo | Feature | Responsabilidad |
|---|---|---|
| `core/api_client.dart` | — | Transporte HTTP único (`--dart-define=API_URL`) y `ApiException` |
| `features/places/data/places_api.dart` | places | Operaciones del catálogo histórico (usa `core/api_client.dart`) |
| `features/places/domain/poi.dart` | places | Entidad `Poi` y parseo GeoJSON |
| `features/places/presentation/map_screen.dart` | places | Mapa, GPS y brújula (usa `pointing`) |
| `features/pointing/domain/pointing.dart` | pointing | Cálculo puro del punto apuntado |
| `features/pointing/domain/sensor_readings.dart` | pointing | Lecturas de GPS y brújula como valores puros |
| `features/pointing/domain/campus_pointing.dart` | pointing | Candidatos del predio en la dirección apuntada (usa `campus/domain/`) |
| `features/pointing/data/device_sensors.dart` | pointing | Fuente única de GPS, brújula y permisos del dispositivo |
| `features/pointing/application/campus_pointing_controller.dart` | pointing | Estado de «Apuntar»: suscripciones, ciclo de vida y resultado |
| `features/pointing/presentation/campus_pointing_screen.dart` | pointing | Pantalla de apuntado y radar |
| `features/campus/domain/` | campus | Geometrías GeoJSON, modelos, catálogo, búsqueda y ruta (sin Flutter) |
| `features/campus/data/campus_api.dart` | campus | Lectura paginada de `/api/infraestructura/` y consulta de rutas |
| `features/campus/application/campus_controller.dart` | campus | Estado de carga, capas visibles y selección |
| `features/campus/application/route_controller.dart` | campus | Estado de «Cómo llegar»: puntos, cálculo y resultado |
| `features/campus/presentation/` | campus | Mapa principal, acciones, capas y leyenda, ficha, búsqueda, tabla con filtros, estado del catálogo y panel de ruta |
| `features/photo_search/domain/photo_result.dart` | photo_search | Candidatos devueltos por la búsqueda por foto |
| `features/photo_search/data/photo_api.dart` | photo_search | Envío de la foto a `buscar-por-foto/` (usa `core/api_client.dart`) |
| `features/photo_search/data/photo_source.dart` | photo_search | Selección de la imagen desde la galería |
| `features/photo_search/application/photo_search_controller.dart` | photo_search | Estado de procesamiento, reintento y descarte de respuestas previas |
| `features/photo_search/presentation/photo_search_screen.dart` | photo_search | Vista previa, análisis y confirmación del candidato |

`main.dart` compone las features (inyecta `ApiClient` y abre las pantallas); entre features solo se importa el `domain/` público.

---

## 4 bis. Web (Vue, desde W2)

Cliente Web de primer nivel (D-01). Reutiliza el backend Django y sus contratos de `/api/infraestructura/` (`README.md`, «Contrato de la API»); **no** tiene backend propio ni duplica reglas del servidor. La estructura se crea en W2 con su primer archivo real; ninguna carpeta se adelanta.

### 4 bis.1 Estructura

```
web/
├── index.html, package.json, package-lock.json   # versiones acotadas y lockfile (R14)
├── vite.config.ts                                 # proxy /api y /admin al backend en desarrollo
├── tsconfig.json
├── .env.example                                   # VITE_API_URL (vacío = mismo origen)
├── src/
│   ├── main.ts, App.vue                           # arranque y composición
│   ├── core/api_client.ts                         # transporte HTTP único: URL base, timeout, JSON, ApiError
│   └── features/campus/
│       ├── domain/                                # TypeScript puro, sin Vue ni MapLibre, con tests
│       ├── data/                                  # operaciones de /api/infraestructura/ (usa core/api_client.ts)
│       ├── application/                           # composables: carga por predio, selección y filtros
│       └── presentation/                          # componentes .vue (selector, capas, ficha, tabla)
│           └── map/                               # CampusMap.vue y su configuración de capas y cámara
└── tests/features/campus/                         # tests espejo de src/ (Vitest)
```

### 4 bis.2 Responsabilidades

| Carpeta / archivo | Contiene | No contiene |
|---|---|---|
| `core/api_client.ts` | Único transporte HTTP (R05) | Rutas o parseo de un dominio |
| `domain/` | Modelos, parseo GeoJSON, catálogo, búsqueda, máscara, límites y formato | Vue, MapLibre, `fetch` |
| `data/` | Una función por endpoint y paginación | Estado de pantalla |
| `application/` | Estado reactivo, descarte de respuestas tardías y errores | Llamadas a MapLibre |
| `presentation/` | Componentes y estados de carga, error, vacío y éxito | Reglas de dominio |
| `presentation/map/` | `CampusMap.vue`, **único** módulo que importa `maplibre-gl`; capas y cámara declarativas | Cálculos geométricos (van en `domain/`) |

### 4 bis.3 Dependencias permitidas

- Ejecución: `vue`, `maplibre-gl`.
- Desarrollo: `vite`, `@vitejs/plugin-vue`, `typescript`, `vue-tsc`, `vitest`, `@vue/test-utils`, `jsdom`.
- Pinia, vue-router, librerías de tablas o de componentes visuales se incorporan solo con una necesidad real y justificada (R14).
- Configuración por `VITE_API_URL`; en desarrollo, el proxy de Vite sirve la API en el mismo origen, por lo que no se amplía CORS. Ninguna clave de servicio vive en `web/` (R11).

---

## 5. Excepciones justificadas

### 5.1 La app Django `poi`

- El dominio funcional es el **catálogo de lugares**, pero el paquete se llama `poi` y se conserva: `AppConfig.name = 'poi'`, `app_label = 'poi'`, migraciones `poi.0001`/`poi.0002`, ContentTypes y permisos dependen de ese nombre.
- Renombrarlo exigiría reescribir el historial de migraciones o tablas de Django. **No se renombra.** Los dominios nuevos sí usan nombres funcionales.

### 5.2 Archivos de convención de Django

`apps.py`, `models.py`, `admin.py`, `migrations/` y `management/commands/` permanecen en la raíz del dominio porque Django los descubre por convención. Si un dominio crece, `models.py` y `admin.py` pueden convertirse en paquetes (`models/__init__.py`) sin cambiar su ubicación lógica.

### 5.3 Etiquetas visibles del admin

Las etiquetas en español (`verbose_name`) viven en `labels.py` y se aplican en `AppConfig.ready()`. Declararlas en los campos de `models.py` generaría migraciones de solo estado; aplicarlas en tiempo de ejecución no las genera, porque el autodetector de migraciones usa los argumentos originales del modelo. Los identificadores, las claves JSON y las columnas no cambian.

### 5.4 Dominio `recognition` (Fase 2.A, aprobadas por el propietario en la Fase 2.A.1)

- **Imagen separada:** sus dependencias (PyTorch, timm, numpy) se instalan solo en `Dockerfile.vision`; sus tests se omiten en la imagen `web` (`recognition/tests/__init__.py`).
- **Cliente HTTP compartido:** `recognition.integrations.dinov2` usa `poi.integrations.http` para descargar los pesos, en lugar de duplicar el cliente (§7.4), y el comando `fetch_visual_model` importa de ese módulo `ExternalServiceError`. Con las de §5.6, son las únicas importaciones entre dominios fuera de `models`/`services/`.
- **Comandos → `services/`:** `recognize_photo` y `explore_visual_index` llaman a operaciones de `services/` (dependencia hacia adentro); la tabla de §6 no lista `services/` para los comandos.
- **Modelo inyectado:** `services/recognition.py` recibe el extractor como parámetro y no importa `integrations/`.

### 5.5 Nombre del dominio `infraestructura` (UAGRM-1, aprobado por el propietario)

- §7 pide nombres funcionales en inglés; el propietario aprobó `infraestructura` como nombre de la app. Los identificadores Python internos siguen en inglés y las tablas en español y MAYÚSCULAS (R07).

### 5.6 Cliente HTTP compartido en `infraestructura` (UAGRM-5; excepción temporal aceptada en D-02, W1)

- `infraestructura.integrations.overpass` descarga de Overpass API con `poi.integrations.http` (`fetch_json`), por el mismo motivo que §5.4: un único cliente HTTP (R05) en lugar de duplicarlo. El comando `fetch_osm_infrastructure` importa de ese módulo `ExternalServiceError`.
- Se acepta como **excepción temporal**: el cliente sigue en `poi` y no se extrae en W1. Moverlo a un paquete compartido requiere una fase propia que actualice §5.4 y este apartado.

### 5.7 App `ocr` sin modelos (UAGRM-7/8)

- `ocr` no tiene `models.py`, `api/` ni migraciones: solo `services/images.py` (validación y preparación de la foto) e `integrations/tesseract.py` (extracción de texto). El endpoint vive en `infraestructura/api/photo_search.py` porque los candidatos son elementos del catálogo D.
- `infraestructura/api/` importa `ocr.services.images` (permitido: `services/` público). `config/urls.py` importa `ocr.integrations.tesseract` e inyecta el extractor en la vista, de modo que `api/` no importa `integrations/` (§6).

---

## 6. Reglas de dependencias

| Desde | Puede importar | No puede importar |
|---|---|---|
| `api/` | `models`, `services/` | `integrations/`, `importers/` |
| `admin.py` | `models`, `services/`, `integrations/` (solo utilidades puras, p. ej. URL de miniaturas), `data/` | `importers/` |
| `services/` | `models` (constantes y tipos) | `api/`, `admin.py`, `integrations/`, `importers/` |
| `integrations/` | otras `integrations/`, constantes de `models` | `api/`, `importers/`, `validations/` |
| `importers/` | `models`, `services/`, `integrations/`, `data/` | `api/`, `admin.py` |
| `validations/` | `models`, `services/` | `integrations/`, `importers/` |
| `management/commands/` | `importers/`, `validations/`, `integrations/`, `models` | lógica propia más allá de argumentos e informe |
| `models.py` | Django y librerías | cualquier módulo del dominio |

- **Entre dominios:** solo a través de modelos y `services/` públicos; nunca módulos privados (`_funcion`) ni `importers/` ajenos.
- **Sin ciclos:** `models` es la hoja; el resto depende de él.
- **Mobile:** `presentation → domain/data`; `domain` no importa Flutter; una feature puede usar el `domain/` público de otra (`pointing` usa `places/domain/poi.dart` y `campus/domain/`), nunca su `presentation/`.
- **Web:** `presentation → application → domain/data`; `data → core/api_client.ts`; `domain/` no importa Vue, MapLibre ni `data/`; solo `presentation/map/CampusMap.vue` importa `maplibre-gl`. Web y mobile no comparten código: comparten el contrato HTTP.

---

## 7. Crecimiento: cómo incorporar una funcionalidad nueva

1. **Identificar el dominio.** ¿Amplía uno existente (por ejemplo, un nuevo tipo de lugar = catálogo) o es una capacidad nueva (reconocimiento visual, OCR, geolocalización, evaluación de evidencias)?
2. **Si es nueva:** crear una app Django con nombre funcional en inglés (por ejemplo, `recognition`, `ocr`, `evidence`) y, en mobile, `features/<feature>/`. Debatir antes la decisión si cambia la arquitectura (R13).
3. **Ubicar cada archivo** según §3.2 o §4.1; crear solo las carpetas que reciben código.
4. **Reutilizar:** clientes HTTP, cálculo geográfico (`poi.services.geo`) y hashes de imagen (`poi.services.image_hash`) no se duplican.
5. **Definir el contrato** (API, tablas en español y MAYÚSCULAS) y documentarlo en `README.md`.
6. **Probar** en `tests/test_<funcionalidad>.py` (backend) o `test/features/<feature>/` (mobile), con servicios externos simulados.
7. **Verificar** con los criterios de §8.

---

## 8. Criterios de cumplimiento

Una implementación cumple el estándar si:

- [ ] Cada archivo nuevo está en la carpeta de su responsabilidad y su ruta explica qué hace.
- [ ] No hay carpetas vacías, clases sin comportamiento ni repositorios que dupliquen el ORM.
- [ ] Las importaciones respetan §6 (sin ciclos; `python -c "import <modulo>"` funciona para cada módulo nuevo).
- [ ] No se duplicó una integración, un cliente HTTP ni un cálculo existente.
- [ ] `manage.py check` y `makemigrations --check` pasan sin cambios.
- [ ] Los tests backend (`manage.py test <app>`), mobile (`flutter analyze`, `flutter test`) y web (`vue-tsc --noEmit`, Vitest, cuando exista `web/`) pasan.
- [ ] Los contratos HTTP existentes no cambiaron (o el cambio está aprobado y documentado).
- [ ] Las excepciones al estándar están registradas en §5.
