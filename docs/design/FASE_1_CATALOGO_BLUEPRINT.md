# Fase 1 — Blueprint del catálogo geográfico y fotográfico

| Campo | Valor |
|---|---|
| Estado | **Aprobado con ajustes (revisión 2, 2026-12-03)** — base de la implementación de la Fase 1 |
| Objetivo de producto | Motor híbrido extensible de geolocalización visual para Santa Cruz de la Sierra (visión + OCR + datos geográficos + GPS/EXIF + incertidumbre). La Fase 1 solo construye el catálogo |
| Fecha | 2026-12-03 |
| Insumos | `docs/research/POI_DATA_SOURCES.md` (con fe de erratas §0), `docs/research/POI_CANDIDATES.csv` |
| Estándar | `docs/ENGINEERING_RULES.md` v1.2 |
| Alcance | Diseño; implementado en la Fase 1 (ver §16). Catálogo externo sin cargar: solo dry-run |

**Etiquetas de certeza:** **[C]** comprobado con consultas o código · **[I]** inferido · **[P]** pendiente de decisión o verificación.

---

## 0. Revisión 2: ajustes aprobados para la implementación

| Ajuste | Cambio respecto de la revisión 1 |
|---|---|
| **A1 · POI genérico** | Un POI es cualquier lugar identificable: patrimonio, aeropuerto, centro comercial, cine, edificio, establecimiento. `ESTADO_PATRIMONIAL` es opcional (por defecto `NO_EVALUADO`) y nunca es requisito para registrar ni reconocer un POI |
| **A2 · Categorías extensibles** | Catálogo controlado con `TextChoices` (§4.1): se amplía agregando un valor, sin tabla nueva ni CHECK en la BD (cambiar un CHECK exigiría una migración por cada categoría). Incluye categorías urbanas (`COMERCIAL`, `TRANSPORTE`, `ENTRETENIMIENTO`, etc.) para que no todo termine en `OTRO` |
| **A3 · Nombres** | Los identificadores externos viven en `POI_FUENTE`. Los alias de Wikidata se conservan en `DATOS_ORIGEN`. Una tabla `POI_NOMBRE` para búsqueda por OCR se diseña en la fase de OCR (§15), no ahora |
| **A4 · Ubicación** | Se distinguen la coordenada **representativa** del POI (`UBICACION` + `FUENTE_UBICACION`), la coordenada de **captura** de una foto (`POI_IMAGEN.UBICACION_CAPTURA`, dónde estaba la cámara), la **precisión** reportada (`PRECISION_UBICACION_M`) y la **evidencia** (`METODO_VERIFICACION_UBICACION` + `EVIDENCIA_UBICACION`). La precisión solo se exige si el método es GPS de campo, y no se fija un umbral universal de 5 m. Los lugares extensos (aeropuertos, parques) podrán requerir polígonos en el futuro |
| **A5 · Fuentes** | Se mantiene `UQ (FUENTE, ID_EXTERNO)`. **Se elimina `UQ (POI_ID, FUENTE)`**: un lugar puede tener varios elementos OSM o documentos. Se agrega `ESTADO_ASOCIACION` (`CONFIRMADA`, `PENDIENTE_REVISION`, `RECHAZADA`) |
| **A6 · Verificación** | Cuatro dimensiones separadas (§7). `verified` en la API = `ESTADO_UBICACION == VERIFICADA`. La app lo usa solo para mostrar "Datos sin verificar" (`mobile/lib/screens/map_screen.dart`), así que la semántica es compatible |
| **A7 · Preparación híbrida** | Documentada en §15 sin implementar módulos |
| D14 | `load_seed` **no se retira** en esta fase (sin aprobación explícita): solo se adapta a las categorías nuevas y se documenta como demostración |

## 1. Objetivo de la Fase 1

Construir un **catálogo trazable** de 8 lugares piloto: coordenadas con procedencia, estados de verificación separados y un registro de fotografías con licencia y finalidad. Ese catálogo es el insumo de la Fase 2 (experimentos de reconocimiento).

**Fuera de alcance:** el reconocimiento visual, los embeddings, el almacenamiento vectorial, los cambios en la app móvil y la descarga masiva de imágenes.

---

## 2. Catálogo piloto

Las coordenadas son **provisionales** (Wikidata P625). Ninguna está verificada en campo y ningún lugar se declara reconocible antes de experimentar.

| # | Lugar | Wikidata | OSM (método, distancia a WD) | Coordenada provisional (lat, lon) | Fotos Commons [C] | Riesgos visuales [I] | Pendiente |
|---|---|---|---|---|---|---|---|
| 1 | Catedral Basílica de San Lorenzo | Q5758383 | `way/302935722` (etiqueta `wikidata`, 9 m) | -17.78416667, -63.18166667 | 187 (121 ≥ 1600 px, 45 uploaders) | Escena compartida con la Plaza y Warnes; mezcla de interiores | Curar exterior/interior; coordenada de campo |
| 2 | Libertador Simón Bolívar (ecuestre) | Q42837590 | `node/3996040457` (nombre, 3 m) | -17.791858, -63.177777 | 21 (20 / 8) | Par similar con Mercado | Revisar el match OSM; campo |
| 3 | Mujer Cívica Cruceña | Q42837801 | `way/426615182` (nombre, 3 m) ⚠ es la **rotonda** | -17.774874, -63.182229 | 18 (15 / 11) | Contexto vial cambiante | Decidir el elemento OSM correcto; campo |
| 4 | Cristo Redentor | Q20014293 | `node/2923720179` (etiqueta `wikidata`, 12 m) | -17.7705, -63.1826 | 15 (8 / 13) | Silueta pequeña en fotos lejanas | Campo |
| 5 | Casa de la Cultura Raúl Otero Reiche | Q42838756 | `node/14324378217` (nombre, 1 m) | -17.78329, -63.18279 | 14 (8 / 8) | Galerías coloniales repetidas en el casco viejo | Revisar match; negativos de otras casonas |
| 6 | Coronel José Manuel Mercado (ecuestre) | Q42837293 | `node/4083151075` (nombre, 3 m) | -17.798013, -63.186196 | 14 (13 / 6; uploader dominante 43 %) | Par similar con Bolívar | Revisar match; campo |
| 7 | Coronel Ignacio Warnes | Q42837224 | `node/1773713892` (nombre, 4 m) | -17.783297, -63.182121 | 13 (9 / 9) | Dentro de la plaza, junto a la Catedral | Revisar match; campo |
| 8 | Monumento Madre India — **condicionado** | Q42837688 | `node/598264040` (nombre, 3 m) | -17.798064, -63.175165 | 9 (5 / 7) | Pocas fotos | **Completar fotos de referencia** antes de la Fase 2 |

**Estado de validación de los 8:** identidad y ubicación PROVISIONAL · patrimonio solo con FUENTE_SECUNDARIA (WLM) en 7 de ellos · fotos sin curar.

---

## 3. Decisiones del modelo de datos

| # | Decisión | Justificación |
|---|---|---|
| D1 | **Tres tablas: `POI`, `POI_FUENTE`, `POI_IMAGEN`**. `FUENTE_DATO` **no** se crea en la primera implementación | Las fuentes son pocas y fijas (Wikidata, OSM, Commons, campo, oficial). Un `TextChoices` alcanza. Se promueve a tabla solo si alguna fuente necesita metadatos editables (R03: sin abstracciones sin uso) |
| D2 | **Evolucionar el modelo `Poi` existente**, no crear uno nuevo | No se duplican entidades. La base DEV tiene 0 POIs [C, Fase 01.D], así que la migración es de bajo riesgo |
| D3 | **Atributos Python en inglés; nombres físicos en español y mayúsculas** (`db_table`, `db_column`) | Mantiene el contrato API (`name`, `category`, `verified`…) y la app móvil sin cambios, y cumple la convención SQL |
| D4 | **Identificadores externos en `POI_FUENTE`** con unicidad `(FUENTE, ID_EXTERNO)`, no como columnas en `POI` | Una sola regla de deduplicación para QID, OSM y futuras fuentes. Guarda también la instantánea y la fecha de consulta |
| D5 | **`verified` se reemplaza por dos estados independientes** en `POI`: ubicación/identidad y patrimonio | Son verificaciones distintas con fuentes distintas. WLM ≠ registro oficial |
| D6 | **La API sigue exponiendo `verified`**, calculado como "ubicación verificada en campo" | Contrato estable para mobile (R03, R05) [P: confirmar semántica] |
| D7 | **Una tabla de imágenes para referencia, evaluación y fuera de catálogo**, con `POI_ID` nulo solo en fuera de catálogo (CHECK) | Las imágenes fuera de catálogo se registran sin un POI falso |
| D8 | **Un mismo archivo existe una sola vez** (`HASH_SHA256` único). Por diseño, eso impide que esté en dos finalidades | La separación entre referencia y evaluación no depende de la disciplina humana |
| D9 | **Los resultados de reconocimiento no van en `POI_IMAGEN`**. Se modelan en la Fase 2 (tabla propia) | Separación pedida: curación ≠ resultado de un modelo |
| D10 | **Sin almacenamiento vectorial en la Fase 1** | Todavía no hay modelo elegido. Con unas ~120 imágenes de referencia, un archivo numpy alcanza en la Fase 2. pgvector exigiría cambiar la imagen de la BD sin evidencia de necesidad |
| D11 | **Hash perceptual (dHash de 64 bits) implementado con Pillow**, que ya es dependencia | Detecta casi-duplicados sin agregar `imagehash` (R14) |
| D12 | **El campo `image` actual se conserva** solo como foto de presentación de la app | Cambiarlo rompería mobile. Su unificación con `POI_IMAGEN` queda como deuda [P] |
| D13 | **`ai_story` se conserva sin cambios funcionales** (solo `db_column`) | Fuera de alcance (#5) |
| D14 | **`load_seed` se retira** y lo reemplaza el importador | Sus coordenadas están desplazadas 59–679 m [C] [P: aprobación] |

---

## 4. Esquema conceptual

```
                    ┌──────────────────────────────┐
                    │ POI                          │
                    │  PK ID                       │
                    │  NOMBRE, CATEGORIA, ANIO, …  │
                    │  UBICACION  Point SRID 4326  │
                    │  ESTADO_UBICACION            │
                    │  ESTADO_PATRIMONIAL          │
                    └───────┬──────────────┬───────┘
                       1    │              │ 1
                       N    │              │ N (o ninguno)
┌───────────────────────────▼──┐   ┌───────▼──────────────────────────────┐
│ POI_FUENTE                   │   │ POI_IMAGEN                           │
│  FK POI_ID (no nulo)         │   │  FK POI_ID (nulo ⇔ FUERA_CATALOGO)   │
│  FUENTE + ID_EXTERNO (único) │   │  FINALIDAD, ESTADO_CURACION          │
│  DATOS_ORIGEN (jsonb)        │   │  licencia, autor, hashes, archivo    │
└──────────────────────────────┘   └──────────────────────────────────────┘
```

### 4.1 `POI` (evoluciona la tabla actual `poi_poi`)

| Columna | Tipo | Nulo | Atributo Python | Notas |
|---|---|---|---|---|
| `ID` | bigint PK | no | `id` | Se conserva |
| `NOMBRE` | varchar(200) | no | `name` | |
| `CATEGORIA` | varchar(30), choices | no | `category` | Revisión 2: `RELIGIOSO`, `MONUMENTO`, `EDIFICIO`, `CULTURAL`, `MUSEO`, `PLAZA`, `PARQUE`, `COMERCIAL`, `TRANSPORTE`, `EDUCATIVO`, `SALUD`, `GUBERNAMENTAL`, `DEPORTIVO`, `ENTRETENIMIENTO`, `OTRO`. La API sigue devolviendo la etiqueta legible en `category` y el código en `category_code` |
| `FUENTE_UBICACION` | varchar(20) | no (vacío) | `location_source` | De qué fuente sale la coordenada representativa (`WIKIDATA`, `OSM`, `CAMPO`, `OFICIAL`, vacío = manual o heredada) |
| `METODO_VERIFICACION_UBICACION` | varchar(30) | no (vacío) | `location_verification_method` | `GPS_CAMPO`, `REVISION_CARTOGRAFICA`, `FUENTE_OFICIAL` |
| `EVIDENCIA_UBICACION` | text | no (vacío) | `location_evidence` | Descripción de la evidencia de la verificación |
| `ANIO` | int ≥ 0 | sí | `year` | Solo con fuente |
| `DESCRIPCION` | text | no (vacío) | `description` | |
| `IMAGEN_PRESENTACION` | varchar (ImageField) | sí | `image` | D12 |
| `UBICACION` | geometry(Point, 4326) | no | `location` | **(lon, lat)** |
| `HISTORIA_IA` | text | no (vacío) | `ai_story` | D13 |
| `ESTADO_UBICACION` | varchar(20) | no | `location_status` | `PROVISIONAL` (por defecto), `VERIFICADA`, `RECHAZADA` |
| `PRECISION_UBICACION_M` | numeric(6,1) | sí | `location_accuracy_m` | Precisión del GPS de campo |
| `FECHA_VERIFICACION_UBICACION` | timestamptz | sí | `location_verified_at` | |
| `ESTADO_PATRIMONIAL` | varchar(20) | no | `heritage_status` | `NO_EVALUADO` (por defecto), `FUENTE_SECUNDARIA`, `CONFIRMADO_OFICIAL`, `NO_PATRIMONIAL` |
| `REFERENCIA_PATRIMONIAL` | text | no (vacío) | `heritage_reference` | Cita de la ley u ordenanza |
| `FECHA_CREACION` / `FECHA_ACTUALIZACION` | timestamptz | no | `created_at` / `updated_at` | |

**Restricciones:**
- `CK_POI_UBICACION_VERIFICADA` (revisión 2): si `ESTADO_UBICACION='VERIFICADA'`, entonces `METODO_VERIFICACION_UBICACION <> ''` y `FECHA_VERIFICACION_UBICACION` no es nulo.
- `CK_POI_GPS_CON_PRECISION`: si el método es `GPS_CAMPO`, entonces `PRECISION_UBICACION_M` no es nulo.
- `CK_POI_PRECISION_POSITIVA`: la precisión, si existe, es > 0.
- `CK_POI_PATRIMONIO_OFICIAL`: si `ESTADO_PATRIMONIAL='CONFIRMADO_OFICIAL'`, entonces `REFERENCIA_PATRIMONIAL <> ''`.

### 4.2 `POI_FUENTE`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `ID` | bigint PK | no | |
| `POI_ID` | FK → `POI.ID` | no | `on_delete=CASCADE` |
| `FUENTE` | varchar(20) | no | `WIKIDATA`, `OSM`, `CAMPO`, `OFICIAL` |
| `ID_EXTERNO` | varchar(64) | no | `Q5758383`, `node/598264040`, código interno de campo |
| `METODO_ASOCIACION` | varchar(20) | no | `ETIQUETA_WIKIDATA`, `NOMBRE_REVISADO`, `MANUAL` |
| `URL_ORIGEN` | varchar(500) | no | |
| `REVISION_ORIGEN` | varchar(40) | no (vacío) | `lastrevid` de Wikidata / `version` de OSM |
| `FECHA_CONSULTA` | timestamptz | no | |
| `DATOS_ORIGEN` | jsonb | no | Instantánea normalizada de lo leído |
| `LICENCIA_DATOS` | varchar(40) | no | `CC0-1.0`, `ODbL-1.0`, … |

| `ESTADO_ASOCIACION` | varchar(20) | no | Revisión 2: `CONFIRMADA`, `PENDIENTE_REVISION`, `RECHAZADA`. Una asociación pendiente se guarda, pero no aporta coordenada |

- `UQ_POI_FUENTE_FUENTE_ID_EXTERNO` `(FUENTE, ID_EXTERNO)`: deduplicación.
- ~~`UQ (POI_ID, FUENTE)`~~ **eliminada en la revisión 2** (A5).

### 4.3 `POI_IMAGEN`

| Columna | Tipo | Nulo | Notas |
|---|---|---|---|
| `ID` | bigint PK | no | |
| `POI_ID` | FK → `POI.ID` | **sí** | `on_delete=PROTECT` |
| `FINALIDAD` | varchar(20) | no | `REFERENCIA`, `EVALUACION`, `FUERA_CATALOGO` |
| `ORIGEN` | varchar(20) | no | `COMMONS`, `CAMPO` |
| `COMMONS_PAGEID` | bigint | sí | Identificador estable en Commons |
| `TITULO_ORIGEN` | varchar(300) | no (vacío) | `File:…` |
| `URL_ORIGEN` | varchar(500) | no (vacío) | Página del archivo |
| `AUTOR` | varchar(200) | no | Texto de autoría |
| `CARGADOR` | varchar(200) | no (vacío) | Uploader de Commons; sirve para dividir por independencia |
| `ATRIBUCION` | text | no | Texto listo para mostrar |
| `LICENCIA` | varchar(40) | no | Identificador SPDX: `CC-BY-SA-4.0`, `CC-BY-4.0`, `CC0-1.0`, `PD` |
| `URL_LICENCIA` | varchar(300) | no (vacío) | |
| `FECHA_CAPTURA` | timestamptz | sí | EXIF/metadatos |
| `UBICACION_CAPTURA` | geometry(Point, 4326) | sí | Revisión 2 (A4): **dónde estaba la cámara**, según los metadatos públicos de Commons. Nunca reemplaza a `POI.UBICACION`. Es evidencia potencial para el motor híbrido |
| `URL_ARCHIVO` | varchar(500) | no (vacío) | URL directa del archivo original (para la descarga controlada) |
| `ANCHO_PX` / `ALTO_PX` | int | sí | |
| `HASH_SHA1_ORIGEN` | char(40) | no (vacío) | SHA-1 que publica Commons; deduplica antes de descargar |
| `HASH_SHA256` | char(64) | sí | Del archivo descargado |
| `HASH_PERCEPTUAL` | char(16) | sí | dHash de 64 bits en hexadecimal |
| `ARCHIVO` | varchar (FileField) | sí | Bajo `MEDIA_ROOT`, que no se versiona |
| `ESTADO_CURACION` | varchar(20) | no | `PENDIENTE` (por defecto), `APROBADA`, `RECHAZADA` |
| `MOTIVO_RECHAZO` | varchar(30) | no (vacío) | `INTERIOR`, `PERSONAS`, `DUPLICADO`, `BAJA_RESOLUCION`, `NO_REPRESENTA`, `LICENCIA`, `OTRO` |
| `NOTAS_CURACION` | text | no (vacío) | |
| `FECHA_CREACION` | timestamptz | no | |

**Restricciones:**
- `CK_POI_IMAGEN_FINALIDAD_POI`: `(FINALIDAD='FUERA_CATALOGO') = (POI_ID IS NULL)`.
- `CK_POI_IMAGEN_RECHAZO`: si `ESTADO_CURACION='RECHAZADA'`, entonces `MOTIVO_RECHAZO <> ''`.
- `CK_POI_IMAGEN_ORIGEN_COMMONS`: si `ORIGEN='COMMONS'`, entonces `COMMONS_PAGEID` no es nulo.
- `UQ_POI_IMAGEN_COMMONS_PAGEID` (único y condicional, donde no es nulo).
- `UQ_POI_IMAGEN_HASH_SHA256` (único y condicional, donde no es nulo): D8.
- `IX_POI_IMAGEN_POI_FINALIDAD` `(POI_ID, FINALIDAD, ESTADO_CURACION)`.

### 4.4 Qué no va en estas tablas

| Concepto | Dónde vive |
|---|---|
| Resultados de reconocimiento, embeddings, umbrales | Fase 2, tabla propia (por ejemplo `RESULTADO_RECONOCIMIENTO`) [P] |
| Licencia fija de cada fuente | Constante en el código y documentada |
| Coordenada de la cámara (EXIF GPS) | No se almacena (R10, R11) |

---

## 5. Convenciones SQL

1. **Tablas y columnas** en español y MAYÚSCULAS, mediante `Meta.db_table` y `db_column`. Las migraciones las genera Django.
2. **Atributos y clases Python** idiomáticos, en inglés, como el código existente (`Poi`, `PoiSource`, `PoiImage`, `location_status`). El contrato JSON no cambia.
3. **Prefijos de restricción:** `UQ_` (única), `CK_` (check), `IX_` (índice), con el patrón `<PREFIJO>_<TABLA>_<COLUMNAS>`. Django limita los nombres de `Index` a 30 caracteres, así que se abrevia cuando haga falta.
4. **Limitación aceptada [C, comportamiento de Django/PostgreSQL]:** Django genera solo los nombres de PK, FK e índice espacial (`POI_pkey`, `…_fk_…`). Renombrarlos exige `RunSQL` y no aporta valor: se documentan y no se fuerzan.
5. **Impacto operativo:** en PostgreSQL, los identificadores en mayúsculas **deben ir entre comillas** en SQL manual (`SELECT "NOMBRE" FROM "POI"`). Django las agrega solo. Los scripts y consultas de agentes deben usarlas.
6. **Coordenadas:** `geometry(Point, 4326)`, en orden (lon, lat). Las distancias se calculan con `geography` o con `Distance` de GeoDjango, en metros (R09).

### Evolución de la migración actual

`0001_initial` no se toca (R07). Una nueva `0002` hace lo siguiente:

1. `AlterModelTable` `poi_poi` → `POI` y `AlterField` con `db_column` por columna. Renombra sin perder datos.
2. `CATEGORIA` pasa a usar choices, con una migración de datos que mapea los valores actuales (`Plaza` → `PLAZA`, etc.). Hoy hay 0 filas [C].
3. Se agregan los campos de estado. Una migración de datos convierte `verified=True` en `ESTADO_UBICACION='VERIFICADA'`. La conversión no puede inventar la precisión, así que si hubiera filas verificadas, el CHECK obliga a resolverlas antes. Hoy hay 0 filas.
4. Se elimina `verified` y se crean `POI_FUENTE` y `POI_IMAGEN` con sus restricciones.
5. La migración debe aplicarse y revertirse en una base vacía de prueba antes de tocar la DEV.

---

## 6. Manifiesto fotográfico

**Formato:** JSON Lines, una fotografía por línea. Es el formato de intercambio y revisión fuera de la BD. Se importa y exporta 1:1 contra `POI_IMAGEN`. Las imágenes **no** se versionan en Git (licencias y tamaño). El manifiesto sí puede versionarse, porque solo contiene metadatos públicos.

```json
{"poi_wikidata": "Q42837224", "finalidad": "REFERENCIA", "origen": "COMMONS",
 "commons_pageid": 123456, "titulo_origen": "File:Ejemplo.jpg",
 "url_origen": "https://commons.wikimedia.org/wiki/File:Ejemplo.jpg",
 "autor": "Nombre del autor", "cargador": "UsuarioCommons", "atribucion": "Nombre del autor, CC BY-SA 4.0, via Wikimedia Commons",
 "licencia": "CC-BY-SA-4.0", "url_licencia": "https://creativecommons.org/licenses/by-sa/4.0/",
 "fecha_captura": "2018-09-14T10:22:00-04:00", "ancho_px": 4000, "alto_px": 3000,
 "hash_sha1_origen": "…", "hash_sha256": null, "hash_perceptual": null,
 "estado_curacion": "PENDIENTE", "motivo_rechazo": "", "notas_curacion": ""}
```

El ejemplo es ilustrativo: los valores son ficticios, no son datos reales.

**Reglas:**
- Los POI se referencian por **QID**, no por el `ID` interno, para que el manifiesto sea portable. En fuera de catálogo va `"poi_wikidata": null` con `"finalidad": "FUERA_CATALOGO"`.
- `hash_sha256` y `hash_perceptual` se completan **al descargar**. Antes son `null`.
- Para las fotos de campo, `origen` es `CAMPO`, `commons_pageid` es `null` y la licencia y la autoría los define el equipo [P].

**Separación entre referencia y evaluación**, verificada por el comando de integridad (§9):
1. El mismo archivo no puede repetirse: SHA-1 de origen y SHA-256 son únicos.
2. **Casi-duplicados:** la distancia de Hamming del dHash entre una imagen de REFERENCIA y una de EVALUACION del mismo POI debe ser > 10 bits [I: umbral inicial, a calibrar].
3. **Independencia:** una imagen de EVALUACION que venga de Commons no puede compartir `CARGADOR` con las de REFERENCIA del mismo POI.
4. La evaluación formal de la Fase 2 usa **fotos propias de campo**. Las de Commons, en evaluación, son solo complementarias.

---

## 7. Estados de verificación

| Dimensión | Campo | Estados | Quién lo cambia | Evidencia exigida |
|---|---|---|---|---|
| Identidad y ubicación | `POI.ESTADO_UBICACION` | `PROVISIONAL` → `VERIFICADA` / `RECHAZADA` | Solo una persona en el admin | Método + fecha + evidencia. Con `GPS_CAMPO` también se exige precisión. El umbral aceptable depende del tipo de lugar (revisión 2, A4) |
| Patrimonio | `POI.ESTADO_PATRIMONIAL` | `NO_EVALUADO` → `FUENTE_SECUNDARIA` → `CONFIRMADO_OFICIAL` / `NO_PATRIMONIAL` | El importador puede poner como máximo `FUENTE_SECUNDARIA` (WLM). `CONFIRMADO_OFICIAL` solo lo pone una persona | Cita de una ley u ordenanza en `REFERENCIA_PATRIMONIAL` |
| Curación de fotos | `POI_IMAGEN.ESTADO_CURACION` | `PENDIENTE` → `APROBADA` / `RECHAZADA` | Solo una persona en el admin | Exterior, sin personas identificables, licencia válida, no duplicada |
| Reconocimiento | — | — | Fase 2 | Tabla propia |

**El importador nunca asigna `VERIFICADA`, `CONFIRMADO_OFICIAL` ni `APROBADA`** (regla del prompt, R10, issue #8).

---

## 8. Estrategia de importación

### 8.1 Comandos propuestos (no implementados)

| Comando | Responsabilidad | Escribe por defecto |
|---|---|---|
| `import_catalog` | Wikidata + OSM → `POI` + `POI_FUENTE` | **No** (dry-run). Escribe solo con `--apply` |
| `register_commons_images` | Metadatos de Commons → `POI_IMAGEN` en `PENDIENTE`, sin descargar | No (dry-run). Escribe con `--apply` |
| `download_images` | Descarga los archivos ya registrados, calcula SHA-256 y dHash | Solo con `--apply`; se limita a `--poi` o `--limit` |
| `check_catalog` | Validación de integridad (§9) | Nunca escribe |

### 8.2 Entrada reproducible

- **Lista explícita y versionada** (`backend/poi/data/pilot_catalog.json` [P: ubicación]): QID, elemento OSM revisado por una persona, categoría normalizada y método de asociación.
- **No se usan consultas por radio en la importación:** sus resultados cambian con el tiempo. Se consultan identificadores exactos:
  - Wikidata: `wbgetentities` por QID.
  - OSM: API 0.6 por id (`/node/{id}`, `/way/{id}` con nodos para el centroide). Así se evita depender de Overpass, que falló con 502/504 en la Fase 0.E [C].

### 8.3 Flujo

1. **Leer** la lista y validar el formato. Un QID o un id OSM inválido produce un error, nunca un salto silencioso.
2. **Consultar** las fuentes con un cliente HTTP propio y pequeño (urllib o `requests`, si ya estuviera): User-Agent del proyecto, timeout, respeto de `Retry-After` y backoff ante 429/5xx. **Después de N reintentos, falla explícitamente** (lección de la Fase 0.E).
3. **Normalizar:** coordenadas WGS84 (lon, lat), categoría del catálogo cerrado, `FUENTE_SECUNDARIA` si existe P1435 con referencia WLM, nombre en español.
4. **Contrastar:** distancia entre Wikidata y OSM. Si supera **50 m** [I: umbral inicial], se marca un conflicto en el informe y no se aplica.
5. **Planificar** sin escribir: altas, actualizaciones, conflictos y omitidos.
6. **Aplicar** (solo con `--apply`) dentro de `transaction.atomic()` para todo el lote: o se aplica todo, o nada.
7. **Informar** con resumen por POI y código de salida distinto de cero si hubo conflictos o errores.

### 8.4 Idempotencia y preservación de la revisión manual

- La búsqueda es por `POI_FUENTE (FUENTE='WIKIDATA', ID_EXTERNO=QID)`. Si existe, se actualiza; si no, se crea. Reejecutar no duplica.
- **Campos protegidos:** si `ESTADO_UBICACION='VERIFICADA'`, el importador **no toca** `UBICACION`. Si el estado patrimonial es `CONFIRMADO_OFICIAL` o `NO_PATRIMONIAL`, no lo baja.
- `NOMBRE`, `CATEGORIA`, `DESCRIPCION` y `ANIO` se asignan **solo al crear**. Luego, las diferencias se reportan como conflicto y no se sobrescriben.
- `POI_FUENTE.DATOS_ORIGEN`, `REVISION_ORIGEN` y `FECHA_CONSULTA` sí se actualizan en cada ejecución: son trazabilidad, no datos revisados.

### 8.5 Registro de Commons

- Se toman los archivos de la categoría P373 y los que tienen la declaración P180 = QID (el mismo método re-medido en la Fase 0.E).
- Se excluyen los que no son JPEG/PNG y las licencias fuera de la lista permitida (`CC0`, `PD`, `CC BY *`, `CC BY-SA *`).
- Todo se registra como `REFERENCIA` + `PENDIENTE`. La finalidad definitiva la confirma una persona al curar.
- Se respeta el límite de tasa: pausa entre lotes y fallo explícito ante 429 persistente.

---

## 9. Pruebas

Todas las pruebas usan **respuestas simuladas** (fixtures JSON con la forma real de las APIs en `backend/poi/tests/fixtures/`) y no hacen llamadas de red (R12).

| Área | Casos mínimos |
|---|---|
| Esquema | Se crean las tablas y columnas con nombres en MAYÚSCULAS; los CHECK rechazan `FUERA_CATALOGO` con POI, `VERIFICADA` sin precisión y `RECHAZADA` sin motivo; las restricciones únicas funcionan |
| Migración | `0002` se aplica y se revierte sobre una BD de prueba |
| Importador | El dry-run no escribe; `--apply` crea POI + 2 fuentes; la segunda ejecución no duplica; nunca se asigna `VERIFICADA` ni `CONFIRMADO_OFICIAL`; la ubicación verificada se preserva; Wikidata y OSM a > 50 m producen conflicto sin escribir; 429 → reintentos → error explícito sin escrituras parciales; el orden lon/lat es correcto |
| Commons | Se descartan licencias no permitidas y archivos no JPEG/PNG; el mismo `pageid` no se duplica |
| Descarga y hash | SHA-256 correcto; dHash estable para la misma imagen y distinto para imágenes distintas (con imágenes sintéticas generadas con Pillow en el test) |
| `check_catalog` | Detecta casi-duplicados entre referencia y evaluación, un uploader compartido, falta de atribución y POIs sin fuente |
| API | Los endpoints actuales mantienen su forma (GeoJSON, `verified`, `distance_m`, `bearing`) y los tests existentes siguen pasando |

---

## 10. Orden de implementación

| Paso | Entrega | Depende de |
|---|---|---|
| 1 | Modelos + `0002` + admin (filtros de estado, inline de imágenes) + tests de esquema | Aprobación de D1–D14 |
| 2 | Serializador compatible (`verified` calculado) + tests de contrato | 1 |
| 3 | `check_catalog` + tests | 1 |
| 4 | Cliente HTTP con backoff + `import_catalog` (dry-run y apply) + fixtures + tests | 1 |
| 5 | Lista `pilot_catalog.json` con los 8 lugares y sus matches OSM **revisados por una persona** | Revisión humana de los 6 matches por nombre |
| 6 | `register_commons_images` + tests | 1, 4 |
| 7 | `download_images` + hashes + tests (descarga limitada al piloto) | 6 |
| 8 | Curación en el admin (trabajo humano) | 7 |
| 9 | Retiro de `load_seed` + actualización del README | 4 |

---

## 11. Criterios de aceptación de la Fase 1

| Área | Criterio verificable |
|---|---|
| 1. Esquema | `0002` aplicada en DEV; tablas `POI`, `POI_FUENTE` y `POI_IMAGEN` con columnas en mayúsculas; restricciones `UQ_`/`CK_` presentes; `makemigrations --check` sin cambios; todos los tests pasan |
| 2. Importación | `import_catalog --apply` crea exactamente 8 POI y 16 `POI_FUENTE` (Wikidata + OSM); la segunda ejecución reporta 0 altas; todos en `PROVISIONAL`; 0 conflictos sin resolver |
| 3. Curación | Por POI: imágenes registradas con licencia, autor y URL al 100 %. Para pasar a la Fase 2: **≥ 8 imágenes `REFERENCIA` `APROBADA`** por POI. Madre India queda exceptuada como condicionada hasta completarlo |
| 4. Verificación | Un registro solo pasa a `VERIFICADA` con precisión y fecha (lo garantiza el CHECK). **No se exige campo completo para cerrar el desarrollo de la Fase 1** |
| 5. API | `/api/poi/`, `/{id}/` y `nearby` responden con el contrato actual más campos nuevos opcionales; la app móvil funciona sin cambios |
| 6. Integridad | `check_catalog` termina con 0 errores: sin POI sin fuente, sin coordenadas fuera del área de Santa Cruz, sin imagen aprobada sin atribución, sin casi-duplicados entre referencia y evaluación |
| 7. Preparación para la Fase 2 | Manifiesto JSONL exportable del conjunto `REFERENCIA` `APROBADA`, con hashes calculados. **Las fotos propias de evaluación son requisito de la *evaluación formal* de la Fase 2, no del inicio de la Fase 1** |

---

## 12. Riesgos pendientes

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Identificadores en mayúsculas exigen comillas en SQL manual | Errores en consultas de agentes y personas | Documentarlo en el README y en `check_catalog`; preferir el ORM |
| 6 de 8 matches OSM son por nombre (y uno es la rotonda) | Asociaciones incorrectas | Revisión humana en el paso 5; método `NOMBRE_REVISADO` |
| Límite de tasa de Commons (429) | Subconteos silenciosos (ya ocurrió) | Fallo explícito, backoff y pausas |
| WLM no es una fuente oficial | Falsa sensación de patrimonio confirmado | Tope en `FUENTE_SECUNDARIA` |
| Fotos CC BY-SA mostradas en la app sin atribución | Incumplimiento de licencia | `IMAGEN_PRESENTACION` solo con fotos propias hasta resolver D12 |
| Libertad de panorama de Bolivia y esculturas modernas; embeddings como obra derivada | Incertidumbre legal | Uso académico interno; consultar antes de publicar |
| Personas identificables en fotos | Privacidad (R11) | Motivo de rechazo `PERSONAS` |
| Alcance de la Fase 1 (> 400 líneas) | Revisión difícil | Commits por unidad de trabajo (§10) |
| Soporte de Django 5.1 y versión de Flutter del equipo | Heredado de la Fase 01.C | Fuera de alcance; decisión aparte |

---

## 13. Decisiones pendientes del propietario

1. Aprobar **D1–D14**, en especial D5/D6 (la semántica de `verified` en la API) y D14 (retirar `load_seed`).
2. **Licencia y autoría de las fotos propias de campo**: ¿CC BY-SA 4.0 o uso interno? ¿Se publica el nombre de cada integrante?
3. Ubicación de la lista `pilot_catalog.json` y del manifiesto JSONL en el repo.
4. Contacto para el User-Agent hacia Wikimedia: la URL del repositorio, no un correo personal.
5. Umbrales iniciales: 50 m de discrepancia entre Wikidata y OSM, 10 bits de dHash.

---

## 14. Propuesta de alcance: un prompt principal de implementación

> **SIG-SEVEN — FASE 1: Catálogo trazable (implementación)**
> Leer `docs/ENGINEERING_RULES.md` y este blueprint. Implementar los **pasos 1 a 7 de §10** sobre `backend/poi`: modelos `Poi` (evolucionado), `PoiSource` y `PoiImage` con nombres físicos en español y MAYÚSCULAS; la migración `0002`; el admin; el serializador compatible; y los comandos `check_catalog`, `import_catalog`, `register_commons_images` y `download_images`, todos con dry-run por defecto y tests con fixtures simuladas.
> Ejecutar la importación real **solo en dry-run** y presentar el informe. Aplicar con `--apply` únicamente tras la aprobación explícita del propietario y con los matches OSM revisados.
> **No** modificar mobile, **no** implementar reconocimiento ni embeddings, **no** asignar estados verificados, **no** descargar más que el piloto, **no** hacer commit ni push. Entregar el reporte R15 con los resultados de los tests y el estado Git.

Si se prefiere reducir el riesgo de revisión, conviene dividirlo en dos prompts: **A** con los pasos 1–5 (esquema e importador) y **B** con los pasos 6–7 (fotografías).

---

## 15. Preparación del motor híbrido (A7, sin implementar)

| Capacidad futura | Qué aporta el catálogo de la Fase 1 | Qué faltará |
|---|---|---|
| Búsqueda visual | `POI_IMAGEN` `REFERENCIA` `APROBADA` con archivo, hashes y licencia; conjunto `EVALUACION` y `FUERA_CATALOGO` separados | Tabla de embeddings (Fase 2, según los experimentos) |
| Búsqueda por nombre detectado con OCR | `POI.NOMBRE` + alias de Wikidata en `POI_FUENTE.DATOS_ORIGEN` | `POI_NOMBRE` (nombre, idioma, tipo: oficial, alias, rótulo) con índice de trigramas (`pg_trgm`) para la coincidencia aproximada |
| Consulta geográfica de candidatos | `UBICACION` en SRID 4326 con índice espacial; el endpoint `nearby` existente | Radio adaptado a la incertidumbre de la evidencia |
| Lugares sin fotos de referencia | Un POI es válido sin imágenes; el OCR y la geografía pueden proponerlo igual | Reglas de combinación de evidencias |
| Evaluación de coincidencias ambiguas | Fuera de catálogo + pares difíciles (Bolívar/Mercado) | Tabla `RESULTADO_RECONOCIMIENTO` con candidatos, puntajes y decisión (preciso / aproximado / insuficiente) |
| GPS/EXIF | `UBICACION_CAPTURA` de las referencias. Las fotos de usuarios **no se guardan por defecto** | Política de retención de las fotos de usuarios |

**Fotos de usuarios ≠ `POI_IMAGEN`.** Las fotos que un usuario envíe para reconocimiento son temporales y no se registran en esta tabla.

---

## 16. Estado de implementación (Fase 1)

| Elemento | Ubicación |
|---|---|
| Modelos `Poi`, `PoiSource`, `PoiImage` | `backend/poi/models.py` (tablas `POI`, `POI_FUENTE`, `POI_IMAGEN`) |
| Migración | `backend/poi/migrations/0002_catalog.py` (escrita a mano, reversible; aborta si existe `verified=True` o una categoría sin equivalencia) |
| Lectores externos | `backend/poi/integrations/{http,wikidata,osm,commons}.py` |
| Importación y plan | `backend/poi/importers/places.py` (umbral de discrepancia de 50 m, configurable) |
| Imágenes | `backend/poi/importers/images.py` y `backend/poi/services/image_hash.py` (registro PENDIENTE, descarga solo de APROBADAS, SHA-1/SHA-256/dHash) |
| Integridad | `backend/poi/validations/integrity.py`, comando `check_catalog` |
| Catálogo piloto | `backend/poi/data/pilot_catalog.json` |
| Tests | `backend/poi/tests/` (un módulo por responsabilidad; red bloqueada; respuestas simuladas) |

Diferencias respecto del diseño:

- Los nombres de PK, FK e índices espaciales los genera Django; solo las restricciones e índices declarados tienen nombre en español.
- La coordenada de vías OSM es el promedio de sus nodos (heurística; suficiente para detectar discrepancias, no para geometría real).
- El catálogo externo y las fotos **no se cargaron**: solo se ejecutaron dry-runs. Cargar requiere una autorización específica.
