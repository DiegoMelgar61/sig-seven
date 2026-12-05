# SIG-SEVEN WEB + MOBILE — Blueprint arquitectónico y funcional (W0)

| Campo | Valor |
|---|---|
| Estado | Aprobado por el propietario; decisiones D-01 a D-06 resueltas en W1 (§24.2) |
| Fecha | 2026-12-04 |
| Rama / base | `rama_diego`, último commit `d35817d`, con el trabajo de UAGRM-7 a UAGRM-10 sin commitear |
| Alcance | Arquitectura, contratos, UX y plan W1–W7. Sin código, dependencias, migraciones ni cambios de datos |
| Referencias | `docs/ENGINEERING_RULES.md` v1.4, `docs/ARCHITECTURE_STANDARD.md` v1.2, `REORIENTACION_UAGRM.md`, UAGRM-1 a UAGRM-10 |

Todas las cifras de este documento se consultaron en DEV durante W0, por API y SQL de solo lectura, salvo que se indique otra fuente.

---

## 1. Resumen ejecutivo

SIG-SEVEN tendrá dos clientes sobre un único backend Django/GeoDjango y una única fuente PostGIS:

- **SIG-SEVEN WEB:** visor SIG de escritorio para consultar el plano universitario por predio, con capas, leyenda, ficha, tabla de infraestructura, superficies y procedencia. Más adelante, mantenimiento autorizado.
- **SIG-SEVEN MOBILE:** la app Flutter existente, como herramienta del visitante. Incluye apuntar, buscar por foto, rutas y fichas.

Hallazgos del reconocimiento:

1. El backend **ya cubre casi todo lo que la Web necesita leer**:
   - GeoJSON en WGS84 con identidad estable;
   - filtros por zona y por rama de categoría;
   - superficies y longitudes calculadas en EPSG:32720;
   - procedencia y estado de verificación;
   - paginación de hasta 1000 registros.

   W1 es corto y aditivo.
2. El modelo **ya es multipredio**: `SEDE` (1 fila, SCZ) contiene `ZONA` (CAM, MOD, VAL). En la experiencia nueva, **«campus» se corresponde con `ZONA`**. No hace falta ninguna migración.
3. Los datos son modestos, por lo que MapLibre los dibuja sin tiles vectoriales ni GeoServer:
   - MOD pesa 146 KB de elementos y 101 KB de senderos;
   - cada respuesta tarda menos de 0,25 s en DEV.
4. Los riesgos reales de la Web son cartográficos, no de backend:
   - fuentes tipográficas (*glyphs*) para las etiquetas de MapLibre;
   - mapa base y su atribución;
   - máscara del exterior del predio;
   - cambio de cámara entre predios distantes.
5. Dos documentos del estándar deben **ampliarse con aprobación** (R16) antes de W2, porque hoy no contemplan un cliente web. No se modificaron.

---

## 2. Justificación académica

- La consigna «PROYECTO DE SIG 2026» (INF442-SA) pide elaborar un plano geográfico y desarrollar una **aplicación web**. El PDF no está en el repositorio: se usa la matriz de `REORIENTACION_UAGRM.md`, que lo transcribe.
- El docente aclaró verbalmente que se requiere una **aplicación móvil**.
- El propietario aprobó cubrir ambos objetivos con dos clientes especializados.

Esta decisión **reemplaza** la de `REORIENTACION_UAGRM.md` §1 («No se crea un frontend web…»). Ese documento no se modificó en W0; se actualizó en W1 según D-01 (§24).

El producto final de la consigna, un *plano digital universitario con leyenda y tabla de infraestructura*, es exactamente el visor web. La consulta alfanumérica al apuntar (R21) es exclusiva del móvil.

---

## 3. Visión Web + Mobile

```mermaid
flowchart LR
    subgraph Clientes
        W["SIG-SEVEN WEB<br/>Vue 3 + TS + Vite + MapLibre<br/>consulta SIG y mantenimiento (W5)"]
        M["SIG-SEVEN MOBILE<br/>Flutter Android<br/>apuntar, foto, rutas, fichas"]
    end
    subgraph Backend único
        API["Django + DRF + GeoDjango<br/>/api/infraestructura/*"]
        ADM["Django Admin<br/>curaduría con permisos"]
        OCR["OCR Tesseract<br/>(buscar-por-foto)"]
    end
    DB[("PostgreSQL 16 + PostGIS 3.4<br/>fuente geográfica única")]
    W -- "GET GeoJSON / JSON" --> API
    M -- "GET + POST rutas / foto" --> API
    W -. "W5: sesión Django con permisos" .-> ADM
    API --> DB
    ADM --> DB
    OCR --> API
```

| Responsabilidad | Web | Mobile | Backend |
|---|---|---|---|
| Plano por predio, capas, leyenda | **Principal** | Simplificado (W6) | Datos y métricas |
| Tabla de infraestructura y superficies | **Principal** | Existente (listado) | Cálculo en PostGIS |
| Ficha alfanumérica | Sí | Sí | Atributos y relaciones |
| Apuntar con GPS y brújula (R21) | No | **Exclusivo** | — (cálculo local) |
| Búsqueda por foto con OCR | No inicialmente | **Principal** | OCR y resolución |
| Rutas internas (R22) | Opcional; no está en W2–W4 | **Principal** | Dijkstra sobre senderos |
| Digitalización y edición | W5, autorizada | No | Admin, importadores y validación |

---

## 4. Alcance actual

Incluido en W0–W7:

- consulta web por predio;
- mantenimiento autorizado (W5);
- móvil multipredio (W6);
- integración y entrega (W7).

Excluido:

- reconocimiento visual DINOv2 de edificios universitarios;
- realidad aumentada;
- cambios en los motores de OCR, rutas o apuntado fuera de lo que indica cada fase;
- GeoServer, una segunda base de datos, microservicios;
- mapas comerciales;
- un sistema de autenticación paralelo.

---

## 5. Campus incluidos y excluidos

| Código (`ZONA.CODIGO`) | Nombre en DEV | Partes | Superficie | Elementos (puntos / polígonos) | Senderos |
|---|---|---:|---:|---|---:|
| CAM | Campo Universitario | 1 | 119.898 m² | 77 (12 / 65) | 103 |
| MOD | Módulos universitarios | **2** (multipolígono) | 347.430 m² | **166** (28 / 138) | 222 |
| VAL | **Vallecitos** | 1 | 348.628 m² | **22** (1 / 21) | 24 |
| **Total** | — | — | — | **265** (41 / 224) | **349** |

**Diferencias con lo documentado:**

- Los informes de UAGRM-5 citaban MOD = 165 y VAL = 23. La base actual da 166 y 22; el total (265) coincide.
- El nombre registrado de VAL es «Vallecitos», no «El Vallecito».

Ninguna de las dos se corrigió en W0. Según D-06, DEV conserva «Vallecitos» y la base no se actualiza. La interfaz muestra siempre el nombre de la base.

**Excluidos:**

- la Facultad Integral del Chaco y demás facultades regionales;
- un quinto predio.

Las 18 unidades `FACULTAD` existentes se conservan (todas con `SEDE_ID` nulo). No se crean zonas, geometrías ni centroides para ellas.

---

## 6. Estado del sistema heredado

| Área | Estado real verificado |
|---|---|
| Git | `rama_diego`. Commit `d35817d` (UAGRM hasta apuntado). UAGRM-7 a 10 están sin commitear: 40 archivos modificados y 21 rutas sin versionar, entre ellas `backend/ocr/` y `mobile/lib/features/photo_search/`, que son directorios |
| UAGRM-10 | **Completada** como aceptación técnica en DEV (`UAGRM10_ACEPTACION_INTEGRAL.md`): 160 pruebas Django, 121 Flutter, APK debug compilado, huella de datos intacta, sin P0/P1 reproducibles. Validación física no ejecutada. Es la línea base |
| Backend | Apps `infraestructura`, `poi` (monumentos), `recognition` (DINOv2, imagen `vision`) y `ocr` (Tesseract). API de solo lectura más `POST rutas/calcular/` y `POST buscar-por-foto/`. Escritura solo por Admin |
| Mobile | Features `campus` (mapa, capas, ficha, tabla, filtros, rutas), `pointing` (radar), `photo_search` (OCR), `places` (histórico). Cliente HTTP único `core/api_client.dart` |
| Datos | 3 zonas, 265 elementos (0 sin geometría, 88 «sin nombre en OSM», 1 con elemento padre, 0 con piso), 349 senderos (256 peatonales, 93 vías internas), 18 unidades con 6 ubicaciones, 3 servicios. **Todo `IMPORTADO`; nada `VERIFICADO`** |
| Fuentes | OSM (autorizada, ODbL), CONSIGNA_INF442 (autorizada), CAMPO (autorizada), LEVANTAMIENTO_COMIDA_2026 (**bloqueada**) |
| Estándar | `ARCHITECTURE_STANDARD.md` v1.2 no registra la app `ocr`, la feature `photo_search` ni los archivos nuevos de `pointing`, y no contempla un cliente web. §5.6 sigue pendiente de aprobación (D-02) |

---

## 7. Arquitectura objetivo

- **Backend único:** Django + DRF + GeoDjango en el servicio `web` existente.
- **Fuente geográfica única:** PostGIS. La Web no guarda copias persistentes de datos (solo estado de pantalla).
- **Clientes:**
  - `web/` (nuevo, W2) consume los mismos endpoints que Flutter;
  - `mobile/` sigue igual hasta W6.
- **Escritura:** Django Admin e importadores (vigente). En W5 se evalúa un flujo web autorizado que reutilice la sesión y los permisos de Django.
- **Sin servicios nuevos:** el desarrollo web corre en el host con Node 24 (disponible) y el servidor de Vite.

**Same-origin en desarrollo y en producción** (decisión de W2): el *proxy* de Vite reenvía `/api` y `/admin` a `localhost:8000`, así que no se necesita CORS. En W7 el build estático se sirve desde el mismo origen que la API.

---

## 8. Modelo multicampus

### 8.1 Glosario

| Término de la experiencia | Entidad | Identificador estable | Observaciones |
|---|---|---|---|
| **Sede** (ciudad) | `SEDE` (clase Python `Campus`) | `CODIGO` (SCZ) | Agrupa predios. Hoy hay una sola |
| **Campus / predio** | `ZONA` (clase `Zone`) | `CODIGO` (CAM, MOD, VAL), único global | MultiPolygon WGS84 obligatorio y válido. Es lo que el usuario elige |
| Elemento | `ELEMENTO_ESPACIAL` | `id` numérico (identidad de la Feature) y `CODIGO` | Pertenece a exactamente una zona |
| Unidad | `UNIDAD_ORGANIZACIONAL` | `CODIGO` | Sin geometría; se ubica por `UBICACION_UNIDAD` → elemento → zona |

La clase Python `Campus` designa la **sede**, no el predio. No se renombra: no cambia nada funcional y generaría una migración de estado (R13). La documentación y la interfaz usan el glosario.

### 8.2 Respuestas a las preguntas de diseño

| Pregunta | Respuesta |
|---|---|
| Identificador estable de un campus | `ZONA.CODIGO`, usado en la URL web (`?campus=MOD`) y en los filtros (`?zona=MOD`) |
| ¿Campus es `ZONA` o hay que separarlo de una zona interna? | Es `ZONA`. No existen «zonas internas» en el modelo. Si se necesitan sectores dentro de un predio, se modelarían como elementos o categorías, no como zonas |
| ¿Una sede puede tener varios predios? | Sí (`SEDE 1—N ZONA`). SCZ tiene 3 |
| Campus sin cartografía | No puede existir como `ZONA` (la geometría es obligatoria). Una sede sin zonas, o una unidad con `SEDE_ID` nulo, se muestra como «sin cartografía» y no aparece en el selector de mapa |
| Selección sin códigos fijos | El selector se arma con `GET /zonas/`, agrupado por `campus` (código de sede) y con `GET /sedes/` para el nombre. El cliente no contiene ningún código |
| Evitar mezclar predios | Toda consulta de elementos, senderos y servicios lleva `?zona=`. Un resultado de otra zona (por ejemplo, de la búsqueda) **no** se dibuja en el predio actual: se ofrece «Ver en <predio>», que cambia de campus |
| Selección en ambos clientes | Web: selector en el encabezado y en la URL. Mobile (W6): selector inicial y en el menú. Ambos usan el mismo `/zonas/` |
| Nuevo campus en el futuro | Alta de `ZONA` (y de `SEDE` si corresponde) por el flujo SIG existente, con geometría autorizada. Aparece en ambos clientes sin cambiar su código |

**Limitación estructural:** no se encontró ninguna que exija migración.

---

## 9. Responsabilidades por aplicación

| Aplicación | Hace | No hace |
|---|---|---|
| Backend `infraestructura` | Persistencia, validación (`clean()`), métricas, filtros, rutas, Admin, importadores, contrato GeoJSON | Estilos, encuadres, estado de pantalla |
| Backend `ocr` | Preparar la imagen y extraer el texto | Resolver entidades (lo hace `infraestructura.services.photo_matching`) |
| Web | Visualización por predio, simbología, etiquetas, selección, tabla, ficha y (W5) formularios autorizados | Cálculo de áreas, validación geométrica autoritativa, almacenamiento |
| Mobile | Visitante: mapa, apuntar, foto, rutas, ficha | Edición |

---

## 10. Contratos y APIs reutilizables

Base: `/api/infraestructura/`.

- Las listas sin paginación devuelven un arreglo o una `FeatureCollection` completa.
- Las listas paginadas aceptan `page` y `page_size` (por defecto 200, máximo 1000) y añaden `count`, `next` y `previous`.

| Necesidad Web | Endpoint existente | Datos disponibles (verificados) | Brecha | Acción |
|---|---|---|---|---|
| Lista de campus | `GET zonas/` (sin paginar, 5,3 KB) | Feature con `id` y `code`, `name`, `campus` (sede), `coverage_status`, `area_m2`, `area_status`, procedencia y geometría MultiPolygon | Ninguna | Reutilizar (W2) |
| Nombre de sede | `GET sedes/` | `[{id, code, name, zones:[códigos]}]` | Ninguna | Reutilizar (W2) |
| Delimitación y encuadre | `zonas/` (geometría) | MultiPolygon válido (MOD tiene 2 partes) | El cliente calcula bbox y máscara | Lógica pura en Web (W2) |
| Categorías y jerarquía | `GET categorias/` (sin paginar) | `code`, `name`, `parent`, `geometry_kind` | Ninguna | Reutilizar (W3) |
| Elementos del predio | `GET elementos/?zona=X&page_size=1000` | Feature con `id` numérico; `code`, `name`, `zone`, `category`, `category_name`, `parent` (código), `floor`, `area_m2`, `area_status`, `captured_at`, `notes`, `verification_status`, `source`, `attribution`. Geometría Point, Polygon o MultiPolygon; puede ser nula | `source_ref` y `source_version` existen en la BD pero **no se exponen** | W1: añadir ambos campos (aditivo) |
| Filtro por categoría | `elementos/?categoria=C` (incluye la rama) | Combinable con `zona`; código desconocido → 400 | Ninguna | Reutilizar |
| Senderos y vías | `GET senderos/?zona=X&page_size=1000` | `path_type`, `osm_class`, `surface`, `name`, `length_m`, procedencia; filtro `tipo` | Ninguna | Reutilizar (W3) |
| Servicios en elementos | `GET servicios/?zona=X` | `element_id`, `element`, `category`, `category_name`, `schedule` | Ninguna | Reutilizar (W4) |
| Unidades y sus edificios | `GET unidades/` (paginado, 18) | `unit_type`, `parent`, `campus`, `locations[{element_id, element, zone, role, reference}]` | Sin filtro `zona`; con 18 registros se filtra en cliente | Reutilizar; filtro en W1 solo si se demuestra necesario |
| Detalle de un elemento | `GET elementos/{id}/` | Mismo contrato | Ninguna | Reutilizar (enlace directo `?elemento=`) |
| Búsqueda por nombre, código o categoría | — | Catálogo del predio en memoria (≤ 1000) | Sin parámetro `q` | Búsqueda en cliente (W4). No se crea un endpoint |
| Rutas | `POST rutas/calcular/` | Contrato UAGRM-3 | — | Fuera de W2–W4 |
| Escritura | — (POST → 405) | Admin con permisos | — | W5 decide (§20) |

Propiedades del contrato verificadas:

- **SRID 4326** y orden `[lon, lat]`, compatibles con MapLibre sin reproyección.
- La identidad de la Feature es el `id` numérico, apto para `feature-state` de MapLibre.
- `area_m2` es nulo cuando `area_status` vale `UNAVAILABLE` (puntos o geometría nula) o `INVALID_GEOMETRY`.
- Un código de zona desconocido devuelve 400 `{"zona": "Código desconocido: X."}`.
- La escritura en el catálogo devuelve 405.

---

## 11. Brechas reales del backend

| ID | Brecha | Impacto | Corrección | Fase |
|---|---|---|---|---|
| B1 | `source_ref` y `source_version` no se exponen | El panel de procedencia depende del texto libre de `notes` | Añadir ambos campos a `ElementSerializer` y `PathSerializer` (y `ZoneSerializer`); es aditivo, Flutter lo ignora | W1 |
| B2 | No hay pruebas de contrato orientadas al consumo por predio | Una regresión de filtros o paginación rompería ambos clientes | Pruebas de `zona`, `page_size=1000`, geometría nula, `area_status`, 400 y 405 | W1 |
| B3 | Contrato sin documentar como referencia de clientes | La Web repetiría el reconocimiento | Tabla de endpoints en el README, como en R06 | W1 |
| B4 | CORS solo en DEBUG y `ALLOWED_HOSTS` vacío fuera de DEBUG | Despliegue en otro origen | Same-origin (proxy en DEV y servicio único en W7). Si se necesitara otro origen: `CORS_ALLOWED_ORIGINS` por variable de entorno | W7 |
| B5 | Escritura solo por Admin | Mantenimiento web | Ver §20 | W5 |

**No son brechas:**

- búsqueda, conteos por categoría y estado de verificación, que se resuelven en el cliente sobre ≤ 1000 registros por predio;
- un endpoint de *bbox*;
- un endpoint propio para la Web.

---

## 12. Arquitectura modular Web

Esta estructura es una propuesta y **no se crea en W0**. Sigue `ARCHITECTURE_STANDARD.md` §4 por analogía con Flutter: feature → `presentation` / `application` / `domain` / `data`, con un único `core/api_client`. Quedó registrada en `ARCHITECTURE_STANDARD.md` §4 bis durante W1 (D-01).

```
web/
├── index.html
├── package.json, package-lock.json     # versiones acotadas y lockfile (R14)
├── vite.config.ts                      # proxy /api y /admin → localhost:8000
├── tsconfig.json
├── .env.example                        # VITE_API_URL (vacío = mismo origen)
├── public/glyphs/                      # W3: PBF de una fuente con licencia OFL para etiquetas
├── src/
│   ├── main.ts                         # arranque
│   ├── App.vue                         # composición: encabezado, paneles, mapa y tabla
│   ├── core/
│   │   └── api_client.ts               # transporte único: URL base, timeout, JSON, ApiError
│   └── features/
│       └── campus/                     # dominio D: infraestructura por predio
│           ├── domain/                 # TS puro, sin Vue ni MapLibre, con tests
│           │   ├── models.ts           # Zone, Category, SpatialElement, Path, Unit, Service + parseo
│           │   ├── catalog.ts          # índice del predio: por id, por categoría, conteos, relaciones
│           │   ├── bounds.ts           # bbox, límites de desplazamiento y zoom mínimo
│           │   ├── mask.ts             # polígono «mundo menos predio» para ocultar el exterior
│           │   ├── search.ts           # búsqueda por nombre, código y categoría (sin tildes)
│           │   └── format.ts           # m², ha, m y etiquetas de verificación
│           ├── data/
│           │   └── campus_api.ts       # zonas, sedes, categorías, elementos, senderos, servicios, unidades
│           ├── application/
│           │   ├── useCampusCatalog.ts # carga por predio, descarte de respuestas tardías, errores
│           │   └── useSelection.ts     # selección compartida mapa–tabla–ficha y filtros
│           └── presentation/
│               ├── CampusPicker.vue
│               ├── SearchBox.vue
│               ├── LayerPanel.vue       # capas, categorías, conteos y leyenda
│               ├── InfoPanel.vue        # ficha (§18)
│               ├── AttributeTable.vue   # tabla SIG (§19)
│               └── map/
│                   ├── CampusMap.vue    # único componente que usa maplibre-gl
│                   ├── layers.ts        # especificación declarativa de capas y estilos
│                   └── camera.ts        # fitBounds, maxBounds y cambio de predio
└── tests/features/campus/…             # espejo de src/, como en mobile (Vitest)
```

Decisiones de organización:

- **Una feature (`campus`)**: es el mismo dominio que en Flutter. El visor no es otro dominio. Es la presentación de `campus`.
- **Mantenimiento (W5)**: se crea `features/maintenance/` solo si W5 aprueba formularios web. Antes no existe.
- **Sin Pinia ni vue-router:**
  - el estado vive en dos *composables* del dominio;
  - el predio y el elemento seleccionados se reflejan en la query string (`?campus=MOD&elemento=41`) con `history.replaceState`.
  - Se agregan solo si aparece una segunda vista real (por ejemplo, el mantenimiento).
- **Sin librería de tablas:** son ≤ 166 filas por predio; alcanza un `<table>` nativo con orden y filtro calculados.
- **MapLibre aislado:**
  - solo `CampusMap.vue` lo importa;
  - `layers.ts` y `camera.ts` contienen la configuración;
  - la geometría pura (máscara, bounds) vive en `domain/` y se prueba sin WebGL.
- **Sin carpeta `utils/` genérica**: cada utilidad pertenece a su archivo de dominio.

**Componentes compartidos:**

- `core/api_client.ts` es transversal;
- `format.ts` lo usan la ficha y la tabla;
- todo lo demás pertenece a `campus`.

---

## 13. Diseño de interfaz

### 13.1 Distribución de escritorio

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ SIG-SEVEN │ Campus: [Módulos universitarios ▾] │ [Buscar nombre, código…] │ ● Datos 12:40 · 166 elementos │
├───────────────┬──────────────────────────────────────────────┬───────────────┤
│ CAPAS         │                                              │ FICHA         │
│ ☑ Límite      │                                              │ Módulo 243    │
│ ☑ Edificios 113│           MAPA (MapLibre)                    │ Edificio · MOD│
│ ☑ Canchas  …  │   exterior neutro · predio · selección       │ 991,9 m²      │
│ ☑ Parqueos …  │                                              │ Procedencia   │
│ ☑ Entradas …  │                                              │ OSM way/…     │
│ ☑ Senderos 222│                                 [+][−][⌂]    │ ⚠ Sin verificar│
│ LEYENDA       │                                © OSM (ODbL)  │ Unidades…     │
├───────────────┴──────────────────────────────────────────────┴───────────────┤
│ TABLA (expandible ▴)  [filtro texto] [categoría ▾] [estado ▾]   166 filas      │
│ Código │ Nombre │ Categoría │ Geometría │ Superficie m² │ Verificación │ Fuente │
└──────────────────────────────────────────────────────────────────────────────┘
```

| Región | Contenido | Comportamiento |
|---|---|---|
| A. Encabezado | Identidad, selector de campus (desde `/zonas/`), búsqueda, estado de datos (carga, error, hora de la última carga y «Actualizar») | Siempre visible |
| B. Panel izquierdo | Capas por categoría con conteo **del predio**, filtros (categoría y estado de verificación), leyenda de las capas visibles | Plegable |
| C. Mapa | Límite, máscara exterior, capas, etiquetas, selección resaltada, controles de zoom y «encuadrar predio» | Ocupa el espacio restante |
| D. Panel derecho | Ficha del elemento seleccionado (§18) | Aparece con una selección y se cierra con Esc o con la ✕ |
| E. Tabla inferior | Infraestructura del predio vinculada al mapa | Contraída por defecto (una franja) y expandible hasta el 40 % de la altura |

**Pantallas estrechas** (menos de 1024 px):

- los paneles laterales pasan a cajones superpuestos;
- la tabla queda en una pestaña.

No se diseña una versión móvil de la Web: ese uso lo cubre la app.

### 13.2 Inventario de componentes

| Componente | Entradas | Emite | Fase |
|---|---|---|---|
| `CampusPicker` | zonas y sedes | `campus` (código) | W2 |
| `CampusMap` | zona, elementos, senderos, capas visibles, selección | `select(id)` | W2 (límite y elementos) y W3 (estilos y etiquetas) |
| `LayerPanel` | categorías, conteos, visibilidad | `toggle(capa)` y filtros | W3 |
| `SearchBox` | índice de búsqueda | `select(id)` o `goTo(campus, id)` | W4 |
| `InfoPanel` | elemento, relaciones | `focus(id)` y `close` | W4 |
| `AttributeTable` | filas filtradas, selección | `select(id)` | W4 |

---

## 14. Navegación por campus

```mermaid
sequenceDiagram
    participant U as Usuario
    participant P as CampusPicker
    participant C as useCampusCatalog
    participant A as API
    participant M as CampusMap
    U->>P: elige VAL
    P->>C: setCampus('VAL') (+ URL ?campus=VAL)
    C->>C: limpia la selección y descarta las respuestas del predio anterior (token)
    C->>A: GET elementos/?zona=VAL&page_size=1000, senderos/?zona=VAL&page_size=1000, servicios/?zona=VAL
    A-->>C: FeatureCollections
    C-->>M: zona + capas
    M->>M: quita maxBounds → fitBounds(zona) → fija maxBounds y minZoom del nuevo predio
```

- **Arranque:** `?campus=` válido → ese predio. Si no hay, se muestra el selector. Con una sola zona, se entra directo. El cliente no guarda códigos.
- **Predio inexistente en la URL:** aviso y selector. No se elige uno por defecto en silencio.
- **Cambio de predio:**
  - se cancelan o descartan las respuestas tardías (token de solicitud, como `route_controller` en mobile);
  - se limpia la selección si es de otra zona;
  - se conservan los filtros de categoría compatibles.
- **Error de red:** se mantiene el predio anterior cargado y se muestra un banner con «Reintentar». Nunca queda un mapa en blanco (R08).
- **Datos:** zonas, sedes y categorías se cargan una vez; elementos, senderos y servicios, por predio. Las unidades (18) se cargan una vez.

---

## 15. Mapa exclusivo del predio

| # | Tema | Especificación |
|---|---|---|
| 1 | `fitBounds` | Sobre el bbox de **todas las partes** del MultiPolygon, con *padding* que respete los paneles abiertos. Se usa el bbox real, nunca un centroide |
| 2 | Restricción de desplazamiento | `maxBounds` = bbox del predio ampliado un 50 % de su mayor lado (como mínimo 250 m) para poder ver el borde sin salir del contexto |
| 3 | Zoom | `minZoom` = zoom del `fitBounds` − 1; `maxZoom` = 20. Con mapa base raster OSM, sobre z19 se sobreamplía la tesela |
| 4 | Máscara exterior | Capa `fill` con un polígono «mundo − predio»: un anillo exterior que cubre el `maxBounds` más un margen, y como huecos los anillos exteriores de cada parte del predio. Los huecos propios del predio se vuelven polígonos rellenos. **Hay que invertir el sentido de giro de los anillos**: MapLibre clasifica los anillos por orientación (riesgo K2, prueba obligatoria en `mask.ts`). Color neutro y opaco por defecto |
| 5 | Multipolígonos | MOD tiene 2 partes: el bbox, la máscara y el contorno usan todas. La selección de un elemento MultiPolygon resalta todas sus partes |
| 6 | Predios distantes | VAL está a unos 10 km de MOD. Al cambiar, primero se quita `maxBounds`, después `fitBounds` sin animación larga y por último se fija el nuevo `maxBounds` en `moveend`. Si no, la restricción del predio anterior bloquea el movimiento |
| 7 | Encuadre de selección | Polígono: `fitBounds` de su bbox con `maxZoom` 19. Punto: `easeTo` a z19. Sin geometría: no se mueve la cámara y la ficha dice «Ubicación pendiente de levantamiento» |
| 8 | Geometrías inválidas o ausentes | Las zonas son siempre válidas (restricción `CK_ZONA_GEOMETRIA_VALIDA`). Elementos: geometría nula → solo tabla y ficha. Respuesta con geometría malformada → se descarta esa Feature y se cuenta en un aviso de datos, sin romper la capa |
| 9 | Atribución | Datos: atribución de `source.attribution` de los registros visibles («© colaboradores de OpenStreetMap», ODbL). Mapa base: la propia del proveedor de teselas cuando está activo |
| 10 | Datos OSM y teselas | Son dos cosas distintas. Los **vectores** salen de PostGIS (importados de OSM, con procedencia por registro). Las **teselas** son una imagen de contexto de un tercero, que **no** es dato del sistema ni se usa para digitalizar sin autorización (UAGRM-8) |

**Contexto exterior** (opcional, secundario):

- Un conmutador «Mostrar entorno» vuelve semitransparente la máscara (por ejemplo, al 85 %) y activa la capa raster OSM.
- Por defecto está **apagado**: el visor arranca sin depender de teselas externas.

Uso de teselas OSM (D-04):

- La política de teselas de la OSMF admite uso liviano con atribución, pero no un servicio de producción intensivo.
- Para la demostración académica alcanza, y es el mismo origen que ya usa Flutter.
- Para un despliegue público se reevalúa en W7.

**El recorte es solo visual**: ni la máscara ni `maxBounds` modifican geometrías de PostGIS.

---

## 16. Capas y estilos

Simbología base (W3). Los colores definitivos se toman de `mobile/.../map_style.dart` para que ambos clientes sean coherentes.

| Capa | Fuente | Geometría | Tipo MapLibre | Estilo |
|---|---|---|---|---|
| Máscara exterior | derivada de la zona | Polygon | `fill` | Neutro opaco |
| Límite del predio | `zonas/` | MultiPolygon | `line` | Trazo de 2 px, oscuro |
| Edificios (`EDIFICIO`) | elementos | (Multi)Polygon | `fill` + `line` | Relleno claro y contorno |
| Canchas (`CAMPO_DEPORTIVO`) | elementos | Polygon | `fill` + `line` | Verde medio |
| Áreas verdes y jardines (`AREA_VERDE`, `JARDIN`) | elementos | Polygon | `fill` | Verde claro |
| Parqueos (`PARQUEO`) | elementos | Polygon | `fill` + `line` | Gris |
| Otros polígonos (biblioteca, comedor, etc.) | elementos | Polygon | `fill` + `line` | Color de su grupo de categoría padre |
| Senderos peatonales | `senderos/?tipo=PEATONAL` | LineString | `line` | 1,5–3 px, interpolado por zoom |
| Vías internas | `senderos/?tipo=VEHICULAR_INTERNO` | LineString | `line` | Más ancho, gris |
| Entradas (`ENTRADA`) | elementos | Point | `circle` | Pequeño, con borde |
| Servicios y seguridad puntuales | elementos | Point | `circle` (+ `symbol` en W3 si hay glyphs/iconos) | Color del grupo padre |
| Selección | todas | Cualquiera | `feature-state` `selected` | Contorno grueso de alto contraste y relleno más intenso |

Reglas:

- **No hay marcador sobre los edificios**: el polígono ya es el símbolo. Los marcadores (`circle`) son solo para geometrías `Point`.
- El color se asigna por **categoría padre** (Edificaciones, Servicios, Deporte, Seguridad, Accesos, Áreas verdes, Alimentación), con la tonalidad de la categoría hija si existe.
- **Datos provisionales:** sin estilo distinto en el mapa, porque hoy el 100 % es provisional y no aportaría información. Se distinguen en la ficha, la tabla y el filtro de estado. Cuando existan registros `VERIFICADO`, W3 o W4 agregan un contorno sólido para verificado y uno discontinuo para importado.
- **Leyenda:** se genera con las capas visibles **que tienen registros en el predio**. Las categorías definidas sin registros aparecen en el panel como «0 registros» y no en la leyenda (§9 de la consigna: no se confunde categoría con dato).

---

## 17. Etiquetas y niveles de zoom

Las etiquetas de MapLibre necesitan *glyphs*: no se usa un servicio de fuentes de terceros sin aprobación. Se sirven PBF de una fuente libre (OFL) desde `web/public/glyphs/`, con los rangos latinos 0–255 que incluyen las tildes (D-03, W3).

| Nivel (zoom aproximado sobre el predio) | Se dibuja | Etiquetas |
|---|---|---|
| General (fitBounds, ≈ z15–16) | Máscara, límite, edificios, canchas, parqueos y vías internas | Nombre del predio. Edificios **con nombre** y superficie grande (`symbol-sort-key` por área) |
| Intermedio (≈ z17) | Más senderos peatonales | Edificios con nombre y canchas con nombre |
| Cercano (≥ z18) | Más entradas y servicios puntuales | Todos los elementos con nombre. Puntos con texto |

- Detección de colisiones de MapLibre activa (`text-allow-overlap: false`). Las prioridades se fijan con `symbol-sort-key`: seleccionado > con nombre > resto.
- **Los elementos «sin nombre en OSM» no se etiquetan**; aparecen en la ficha y en la tabla. Son 88: etiquetarlos saturaría el mapa sin informar nada.
- Halo de texto para contraste (WCAG AA sobre el fondo neutro).
- **Agrupación de puntos:** no en W3. Con 28 puntos en MOD alcanza con la visibilidad por zoom. Se reconsidera si una capa supera unos 200 puntos (por ejemplo, extintores levantados).

---

## 18. Selección y metadatos

### 18.1 Recorrido

```mermaid
flowchart LR
    Campus --> Sel{Origen de la selección}
    Sel -- clic en mapa --> F[Feature id]
    Sel -- fila de tabla --> F
    Sel -- búsqueda --> R{¿Misma zona?}
    R -- sí --> F
    R -- no --> CZ[Cambiar de campus y luego seleccionar] --> F
    F --> Z[Zoom a la geometría] --> H[feature-state seleccionado] --> P[Ficha] --> T[Fila resaltada y desplazada a la vista]
```

Un único estado de selección (`useSelection`, por `id`) alimenta el mapa, la tabla y la ficha. Hay una sola fuente de verdad: no hay copias de atributos.

| Caso | Tratamiento |
|---|---|
| Sin geometría | Fila en la tabla y ficha, sin zoom ni coordenadas inventadas |
| Sin nombre | Muestra la etiqueta neutra del registro y el aviso «pendiente de identificación». No se inventa un nombre |
| Provisional | Aviso «Dato importado, sin verificar en campo», con la fuente |
| Multipolígono | Zoom y resaltado de todas sus partes |
| Parcialmente fuera de su zona | Se muestra tal cual (tolerancia de 10 m del modelo). La máscara puede ocultar la parte exterior; la ficha muestra la superficie completa |
| Resultado de otro predio | No se dibuja en el predio actual; se ofrece «Ver en <predio>» |
| Respuesta tardía | Se descarta por token de solicitud: el cambio de predio invalida lo pendiente |
| Error de red | Se conservan el catálogo y la selección, con un banner y «Reintentar» |
| Capa oculta | Si se selecciona desde la tabla o la búsqueda, se muestra la selección aunque su capa esté oculta (capa de resaltado independiente) y la ficha lo indica. No se reactiva la capa sin avisar |

### 18.2 Contenido de la ficha

| Sección | Campos | Disponibilidad |
|---|---|---|
| 1. Identificación | Nombre, código | API |
| 2. Clasificación | Categoría y categoría padre | API (`category`, más `categorias/`) |
| 3. Ubicación académica | Predio y sede, elemento contenedor (`parent`), piso | API (`floor` vacío en los 265 registros: se muestra «sin dato») |
| 4. Datos geográficos | Tipo de geometría, superficie en m² y ha (`area_m2`, `area_status`), bbox | API. Perímetro: no existe y no se agrega sin necesidad |
| 5. Relaciones institucionales | Unidades y función (`unidades/` → `locations`) | API (6 vínculos en DEV) |
| 6. Servicios | `servicios/?zona=` del elemento, con horario | API (3 servicios; horarios vacíos) |
| 7. Procedencia y validación | Fuente, atribución, estado, fecha de captura, observaciones; **ID y versión de origen** | API, salvo `source_ref` y `source_version` (B1, W1) |

**Pendientes de levantamiento** (no se muestran como si existieran): piso, accesos verificados, horarios, responsables, aulas y laboratorios interiores, extintores.

---

## 19. Tabla SIG

| Aspecto | Especificación |
|---|---|
| Alcance | Elementos del **predio seleccionado** con todos los filtros activos (los mismos que el mapa) |
| Columnas por defecto | Código, Nombre, Categoría, Geometría (Punto/Polígono/Sin ubicación), Superficie m², Verificación, Fuente |
| Columnas opcionales | Categoría padre, Contenedor, Piso, Fecha de captura, ID de origen |
| Orden | Por cualquier columna. Superficie numérica, con los nulos al final |
| Búsqueda | Texto sin tildes sobre nombre, código y categoría (la misma función que `SearchBox`) |
| Filtros | Categoría (con rama), estado de verificación, «con o sin geometría» |
| Selección | Clic en una fila → selección compartida (zoom, ficha). La selección desde el mapa desplaza la tabla a la fila |
| Totales | Filas y suma de superficie de las filas filtradas con `AVAILABLE` (se informa cuántas se excluyen) |
| Estado vacío | «Ningún elemento cumple los filtros», con «Limpiar filtros». Para una categoría sin registros: «Categoría definida, sin registros en <predio>» |
| Exportación | No en W4 (YAGNI). Si la defensa la exige, CSV desde el cliente en W7 |

---

## 20. Digitalización y mantenimiento

| Modo | Usuarios | Funciones | Implementación |
|---|---|---|---|
| Consulta | Público | Todo lo de §13–§19 | W2–W4, solo GET |
| Mantenimiento | Personal con permisos de Django | Alta de puntos y polígonos, edición de atributos, procedencia, validación, trazabilidad | **Hoy:** Django Admin (UAGRM-4 y 8), con `GISModelAdmin`, `clean()`, geometría OSM protegida, senderos solo lectura e historial del Admin. **W5:** evaluación |

Requisitos funcionales del mantenimiento (contrato para W5):

1. **Autenticación y autorización:**
   - sesión de Django y permisos por modelo (`add`, `change`) — no se crea otro sistema;
   - escritura web solo con CSRF y en el mismo origen.
2. **Validación única:**
   - toda escritura pasa por `SpatialElement.clean()`: tipo, SRID, validez y distancia de 10 m a la zona;
   - también se aplican la procedencia y la fuente no bloqueada;
   - la Web no tiene validación autoritativa propia.
3. **Procedencia obligatoria:** fuente, `source_ref`, método y fecha. Para pasar a «Verificado» hace falta evidencia en las observaciones.
4. **Senderos:** sin edición web. Siguen el flujo SIG controlado (dry-run, `check_infrastructure` antes y después) por su impacto en las rutas.
5. **Trazabilidad:** el historial `LogEntry` del Admin. No se crea otro.
6. **Pruebas de escritura:** solo en la base de pruebas aislada. Nunca escrituras de demostración en DEV.

**Decisión W0:** la Web enlaza al Admin («Mantenimiento» visible solo para usuarios autenticados con permisos). En W5 se decide, con evidencia, si alcanza con el Admin o si hace falta un formulario web de digitalización sobre MapLibre (dibujo de punto o polígono). En ese caso, W5 debe justificar:

- un endpoint de escritura autenticado que reutilice el modelo y su `clean()`;
- la dependencia de dibujo, que requiere aprobación (R14).

No se promete edición web integral antes de W5.

---

## 21. Riesgos

| ID | Riesgo | Prob. | Impacto | Mitigación | Fase |
|---|---|---|---|---|---|
| K1 | Etiquetas sin glyphs (MapLibre no dibuja texto) | Alta si se ignora | Alto (leyenda y plano ilegibles) | PBF propios con licencia OFL en `public/glyphs` | W3 |
| K2 | Máscara con anillos de giro incorrecto (rellena el predio en vez del exterior) | Media | Alto | `mask.ts` corrige la orientación; prueba con MOD (2 partes) y con huecos | W2 |
| K3 | `maxBounds` bloquea el cambio a un predio distante | Media | Medio | Secuencia de §15.6 y prueba manual CAM↔VAL | W2 |
| K4 | Política de teselas OSM en un despliegue público | Media | Medio | Mapa base apagado por defecto; reevaluar el proveedor en W7 (D-04) | W7 |
| K5 | WebGL no disponible en el equipo de la defensa | Baja | Alto | Mensaje claro y tabla operativa sin mapa; verificar el equipo antes | W7 |
| K6 | La interfaz presenta las categorías vacías como cobertura | Media | Alto (académico) | Conteos por predio, leyenda solo con datos y matriz §22 | W3–W4 |
| K7 | Divergencia de contrato entre Web y Flutter | Baja | Medio | Pruebas de contrato en W1 y cambios solo aditivos | W1 |
| K8 | El estándar no contempla la Web y W2 crea una estructura no aprobada | Alta | Medio | D-01 antes de W2 (aplicada en W1: estándar v1.3, §4 bis) | W1/W2 |
| K9 | Exposición del Admin en un despliegue | Media | Alto | HTTPS, `DEBUG=0`, `ALLOWED_HOSTS` explícito y cuentas mínimas | W7 |
| K10 | Datos 100 % provisionales en la defensa | Cierta | Medio | Aviso visible y matriz con «validación física pendiente» | Todas |

---

## 22. Criterios de aceptación y matriz de trazabilidad

### 22.1 Matriz

Estados:

| Clave | Significado |
|---|---|
| **IT** | Implementación técnica existente |
| **PW** | Pendiente de desarrollo web |
| **PD** | Parcial por falta de datos |
| **VF** | Validación física pendiente |

Los conteos son de DEV.

| Req. de la consigna | Funcionalidad | Web / Mobile | Datos DEV | API | Fase | Estado |
|---|---|---|---|---|---|---|
| R01–R03 Oficinas del Rectorado | Capa, búsqueda y ficha de unidad | W + M | 2 `OFICINA` sin asociación acreditada; 0 unidades de Rectorado | `elementos/`, `unidades/` | W4 / W6 | IT (M), PW, **PD** |
| R04–R05 Vicerrectorado | Ídem | W + M | 0 | Ídem | W4 / W6 | IT (M), PW, **PD** |
| R06 Órganos especiales | Ídem | W + M | 0 | Ídem | W4 | PW, **PD** |
| R07 Federación y asociaciones | Ídem | W + M | 0 | Ídem | W4 | PW, **PD** |
| R08 Postgrado | Unidad ↔ facultad ↔ elemento | W + M | 0 | `unidades/` | W4 | PW, **PD** |
| R09 Facultades y decanaturas | Ficha con unidades vinculadas | W + M | 18 facultades, 6 vínculos provisionales | `unidades/` | W4 / W6 | IT (M), PW, **PD**, VF |
| R10 Direcciones de carrera | Ídem | W + M | 0 | `unidades/` | W4 | PW, **PD** |
| R11 Acreditación | Ídem | W + M | 0 acreditadas | `elementos/` | W4 | PW, **PD** |
| R12 Extensión e investigación | Ídem | W + M | 0 | Ídem | W4 | PW, **PD** |
| R13 DTIC y CPD | Categoría `CPD` | W + M | Categoría definida, 0 registros | `categorias/`, `elementos/` | W3 / W4 | PW, **PD** |
| R14 Laboratorios | Categoría `LABORATORIO` | W + M | Categoría definida, 0 registros | Ídem | W3 / W4 | PW, **PD** |
| R15 Bibliotecas | Capa y ficha | W + M | 4 (OSM) | `elementos/?categoria=BIBLIOTECA` | W3 / W4 | IT (M), PW, **PD**, VF |
| R16 Centros internos | Categoría `CENTRO_INTERNO` | W + M | 0 | Ídem | W3 | PW, **PD** |
| R17 Quioscos y fotocopiadoras | Capa de puntos | W + M | 1 + 1 | Ídem | W3 | IT (M), PW, **PD**, VF |
| R18 Campos deportivos | Polígonos con superficie | W + M | 10 | Ídem, `area_m2` | W3 / W4 | IT (M), PW, VF |
| R19 Lugares de comida | Capa | W + M | 1 comedor + 1 restaurante (fuente de 13 locales bloqueada) | Ídem | W3 | IT (M), PW, **PD** |
| R20 Parqueos y sanitarios | Polígonos y servicios | W + M | 19 parqueos; sanitarios: 2 servicios en edificios, 0 puntos | `elementos/`, `servicios/` | W3 / W4 | IT (M), PW, **PD**, VF |
| R21 Información al apuntar | Radar y ficha | **Solo M** | 265 elementos | Catálogo en memoria | W6 | IT, VF |
| R22 Camino y elementos de seguridad | Rutas y capa de seguridad | M (Web opcional) | 349 senderos; 1 centro médico; 0 extintores | `rutas/calcular/` | W6 | IT, **PD**, VF |
| G01 Puntos | Capa `circle` | W + M | 41 (30 entradas) | `elementos/` | W3 | IT (M), PW, **PD** (sin extintores) |
| G02 Líneas | Senderos y vías | W + M | 349 (256 + 93) | `senderos/` | W3 | IT (M), PW, VF |
| G03 Polígonos | Edificios, canchas, jardines | W + M | 194 edificios, 10 canchas, 1 área verde, 0 `JARDIN` | `elementos/` | W3 | IT (M), PW, **PD** (jardines) |
| G04 Digitalización | Admin (y W5) | Admin / W | Probado en base aislada | Admin | W5 | IT (Admin), PW |
| G05 Edición de atributos | Admin (y W5) | Admin / W | Ídem | Admin | W5 | IT (Admin), PW |
| G06 Superficies | Ficha y tabla | W + M | Áreas en EPSG:32720 | `area_m2`, `length_m` | W4 | IT, PW |
| G07 Clasificación | Categorías jerárquicas y filtros | W + M | 27 categorías, 12 con registros | `categorias/`, `?categoria=` | W3 / W4 | IT, PW |
| G08 Plano con leyenda y tabla | Visor web | **W** (M existente) | Todo lo anterior | Todas | W3 / W4 | IT (M), PW |

Ningún requisito se marca como cumplido por la mera existencia de su categoría o pantalla.

### 22.2 Criterios de aceptación por fase

| Fase | Se acepta cuando |
|---|---|
| W1 | B1 a B3 resueltos; las pruebas de contrato pasan; Flutter (`flutter test`) sin cambios ni fallos; sin migraciones (`makemigrations --check`); huella de datos DEV idéntica |
| W2 | Estructura de §12 creada según D-01. El selector se arma desde `/zonas/`. Los 3 predios encuadran sus bbox reales (incluidas las 2 partes de MOD), con máscara, límites de zoom y desplazamiento. Se dibujan los elementos y el límite reales. Cambio CAM↔VAL sin bloqueo. Pruebas de `bounds`, `mask` y parseo. Build y typecheck sin errores |
| W3 | Capas de §16 con leyenda limitada a lo visible y con datos. Etiquetas con glyphs propios y colisiones. Visibilidad por zoom de §17. Conteos por predio. Ningún marcador sobre polígonos |
| W4 | Recorrido bidireccional de §18 con todos los casos de la tabla. Ficha con las 7 secciones. Tabla de §19. Búsqueda que cambia de predio. Superficie y procedencia (con B1) |
| W5 | Decisión documentada entre Admin y formulario web. Toda escritura autenticada, validada por el modelo y probada en base aislada. Sin edición web de senderos |
| W6 | Selector de predio en Flutter con `/zonas/`; mapa acotado al predio; apuntar, foto, ficha y rutas por predio sin regresiones; evaluación de la cámara documentada |
| W7 | Ambos clientes contra el mismo backend; seguridad del despliegue (HTTPS, DEBUG=0, hosts y Admin); APK; matriz final; guion de defensa |

---

## 23. Roadmap W0–W7

```mermaid
flowchart LR
    W0[W0 Blueprint] --> W1[W1 Backend multicampus]
    W1 --> W2[W2 Fundación Web]
    W2 --> W3[W3 Capas y etiquetas]
    W3 --> W4[W4 Fichas, búsqueda y tabla]
    W4 --> W5[W5 Mantenimiento]
    W5 --> W6[W6 Mobile multicampus]
    W6 --> W7[W7 Integración y entrega]
```

| Fase | Incluye | No incluye | Requiere aprobación previa |
|---|---|---|---|
| **W1** | B1 (campos de procedencia), B2 (pruebas de contrato), B3 (documentación del contrato), verificación de compatibilidad con Flutter | Nuevos endpoints o campus, migraciones, cambios de datos | — |
| **W2** | Proyecto `web/` (Vue 3, TS, Vite, MapLibre, Vitest), `core/api_client.ts`, selector, carga por predio, límite y elementos sin estilizar, máscara, cámara | Estilos finales, etiquetas, ficha, tabla | **D-01** (estándar) y dependencias (R14) |
| **W3** | Capas y estilos de §16, leyenda, glyphs, visibilidad por zoom, conteos | Ficha y tabla | **D-03** (fuente de glyphs) |
| **W4** | Selección compartida, ficha, búsqueda, tabla, superficies y procedencia | Escritura | — |
| **W5** | Decisión Admin o formulario; si corresponde, escritura autenticada | Edición de senderos | Dependencia de dibujo, si hiciera falta |
| **W6** | Selector y encuadre por predio en Flutter, consultas por `?zona=`, evaluación de la cámara | Realidad aumentada o identificación de fachadas | Dependencia de cámara, si se propone |
| **W7** | Integración, despliegue de demostración, seguridad, APK, matriz, defensa | Nuevas funciones | **D-04** (teselas en el despliegue) |

Por D-05, las fases se ejecutan en secuencia: W6 (mobile) comienza después de W5. Técnicamente W6 solo depende de W1.

Cada fase se ejecuta con un prompt principal y, como máximo, una corrección por bloqueo real.

### 23.1 Especificación de W1 (lista para ejecutar)

- **Entidades:** `Zone`, `SpatialElement`, `Path` (serializadores). Sin cambios en el modelo.
- **Cambio:** añadir `source_ref` y `source_version`, de solo lectura, a los serializadores de procedencia (zonas, elementos, senderos). Es aditivo: los `fromJson` de Flutter acceden por clave e ignoran las claves nuevas.
- **Pruebas (`tests/test_api.py` o el archivo de contrato existente):**
  - `elementos/?zona=MOD&page_size=1000` devuelve una sola página con `count` igual al total de la zona;
  - zona desconocida → 400;
  - geometría nula → `geometry: null` y `area_status: UNAVAILABLE`;
  - MultiPolygon → área de todas sus partes;
  - `?categoria=` incluye la rama;
  - POST → 405;
  - los campos nuevos están presentes;
  - `senderos/?zona=&tipo=` combinados.
- **Documentación:** tabla de endpoints y parámetros en el README.
- **Verificaciones:**
  - `manage.py test infraestructura poi`;
  - `check`;
  - `makemigrations --check`;
  - `flutter test`;
  - huella de datos DEV antes y después.

### 23.2 Especificación de W2 (lista para ejecutar, tras D-01)

- **Dependencias:**
  - `vue`, `maplibre-gl`;
  - desarrollo: `vite`, `@vitejs/plugin-vue`, `typescript`, `vue-tsc`, `vitest`, `@vue/test-utils`, `jsdom`;
  - todas con versiones exactas y `package-lock.json`;
  - sin Pinia, vue-router ni bibliotecas de tablas.
- **Tipos:** `Zone`, `SpatialElement`, `CampusPath` con `id` numérico y `code` como identidad, geometría GeoJSON tipada (`Point | Polygon | MultiPolygon | null`) y procedencia.
- **Endpoints:** `zonas/`, `sedes/`, `elementos/?zona=&page_size=1000` y `senderos/?zona=&page_size=1000`. Si `next` no es nulo, seguir las páginas, sin suponer una sola.
- **Estados:** `loading`, `ready`, `error` (con datos previos conservados) y `empty`. Token de solicitud por predio.
- **Pruebas:**
  - parseo con geometría nula y MultiPolygon;
  - bbox de MOD con sus 2 partes;
  - orientación de los anillos de la máscara;
  - `maxBounds` y `minZoom` calculados;
  - descarte de respuestas tardías al cambiar de predio;
  - selector sin códigos fijos (datos simulados con 1 y con 4 zonas).
- **Sin mapa base** por defecto. Atribución de datos desde la API.

---

## 24. Decisiones

### 24.1 Registradas (aprobadas por el propietario o confirmadas en W0)

| ID | Decisión | Justificación |
|---|---|---|
| A-01 | Vue 3 + TypeScript + Vite + MapLibre GL JS para la Web | No se encontraron impedimentos. MapLibre consume GeoJSON en 4326 tal como lo entrega la API, admite `feature-state` con los `id` numéricos y maneja el volumen actual (como máximo unos 250 KB por predio). Licencias MIT y BSD-3. Requisitos: WebGL y glyphs (K1, K5) |
| A-02 | Django/DRF como backend único | Los endpoints actuales cubren la consulta; W1 solo añade campos |
| A-03 | PostGIS como fuente geográfica única | Métricas calculadas en EPSG:32720; el cliente no persiste datos |
| A-04 | Tres predios iniciales (CAM, MOD, VAL) | Son las únicas `ZONA` con geometría autorizada |
| A-05 | Selección dinámica por `ZONA.CODIGO` desde `/zonas/` | Sin códigos fijos; un predio nuevo aparece sin cambiar código |
| A-06 | Visor delimitado (fitBounds, maxBounds, minZoom, máscara) | Recorte solo visual; PostGIS no se modifica |
| A-07 | Flutter operativo para el visitante | R21 exige sensores; la Web no los reemplaza |
| A-08 | Edición protegida: Admin hoy, W5 decide sobre la Web | Ya existe validación, permisos y trazabilidad |
| A-09 | Sin GeoServer, segunda base de datos, microservicios ni autenticación paralela | El volumen de datos y los contratos no lo justifican |
| A-10 | Same-origin (proxy de Vite en DEV, servicio único en W7) | Evita CORS y simplifica la sesión de Django en W5 |

### 24.2 Resueltas por el propietario (W1)

Opciones y recomendaciones de W0 abreviadas; la columna «Resolución» es la vigente.

| ID | Decisión | Opciones planteadas en W0 | Resolución | Estado |
|---|---|---|---|---|
| D-01 | Registrar el cliente web en el estándar (R16/R17) y actualizar `REORIENTACION_UAGRM.md` §1 y el «Contexto del proyecto» de `ENGINEERING_RULES.md` | a) §4bis «Web» de primer nivel; b) Web como excepción en §5 | **a**. Aplicada en W1: `ARCHITECTURE_STANDARD.md` v1.3 (§4 bis, inventario de `ocr`, `photo_search` y `pointing`), `ENGINEERING_RULES.md` v1.5 (contexto y Vitest) y `REORIENTACION_UAGRM.md` §1 | Aprobada y aplicada |
| D-02 | Cliente HTTP compartido (`poi.integrations.http`) usado por `infraestructura` y `recognition` | Aprobar o mover el cliente a un paquete compartido | Se conserva en `poi` como **excepción temporal** documentada (§5.4 y §5.6 del estándar, incluidos los comandos que importan `ExternalServiceError`). Sin extracción en W1 | Aprobada y documentada |
| D-03 | Origen de los glyphs | a) PBF propios (OFL) en `public/glyphs`; b) servicio público de terceros | **a**: glyphs locales con licencia OFL, incorporados en W3. Nada se descarga en W1 | Aprobada conceptualmente; se aplica en W3 |
| D-04 | Mapa base en el despliegue | a) Sin mapa base (máscara neutra); b) teselas OSM; c) otro proveedor | **a** por defecto; contexto externo opcional, con su política de uso. Sin teselas en W1 | Aprobada conceptualmente; se aplica en W2–W7 |
| D-05 | Prioridad de W6 | Secuencial (después de W5) o en paralelo después de W1 | **Secuencial**: W6 después de W5 (§23) | Aprobada |
| D-06 | Nombre de VAL («Vallecitos» en la base y «El Vallecito» en la consigna) | Corregir por Admin o conservarlo | Se conserva «Vallecitos» en DEV; la base no se actualiza y la Web muestra el nombre de la base | Aprobada |

---

## Anexo — Evidencia consultada en W0 (solo lectura)

- **SQL:**
  - `SEDE` (1: SCZ → CAM, MOD, VAL);
  - `ZONA` (partes, superficie, envolvente);
  - conteos por zona, tipo de geometría y categoría;
  - verificación, geometría nula, padre, piso, «sin nombre»;
  - senderos por zona y tipo;
  - `FUENTE_DATOS`.
- **HTTP local:**

  | Endpoint | Tamaño | Tiempo |
  |---|---:|---:|
  | `zonas/` | 5,3 KB | 0,23 s |
  | `sedes/` | 84 B | — |
  | `categorias/` | 2,5 KB | — |
  | `elementos/?zona=MOD&page_size=1000` | 146 KB | 0,12 s |
  | `elementos/?zona=CAM&page_size=1000` | 63 KB | — |
  | `elementos/?zona=VAL&page_size=1000` | 19 KB | — |
  | `senderos/?zona=MOD&page_size=1000` | 101 KB | — |
  | `unidades/` | 5,2 KB | — |

  También se comprobó que `?zona=XXX` devuelve 400 y que `POST elementos/` devuelve 405.
- **Código:**
  - `infraestructura/models.py`, `api/urls.py`, `api/views.py`, `api/serializers.py`;
  - `services/measure.py`, `services/classification.py`;
  - `admin.py` (estructura);
  - `config/settings.py` (DEBUG, CORS, hosts) y `config/urls.py`;
  - `docker-compose.yml`;
  - `campus_controller.dart` (filtro por zona en cliente).
- **Documentos:**
  - `REORIENTACION_UAGRM.md` §1, §2, §6 y §7;
  - UAGRM-6 a UAGRM-10;
  - `ARCHITECTURE_STANDARD.md`;
  - `ENGINEERING_RULES.md`.
- **Entorno:** Node v24.16.0 y npm 11.13.0 instalados en el host (no se instaló nada).
