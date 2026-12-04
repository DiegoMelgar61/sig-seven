# PIV-01 — Reorientación hacia la infraestructura de la UAGRM

| Campo | Valor |
|---|---|
| Estado | Vigente — referencia del alcance funcional |
| Fecha | 2026-12-04 |
| Fuente documental | `PROYECTO DE SIG 2026.pdf` (INF442-SA), "Mapa de infraestructura de la UAGRM de Santa Cruz de la Sierra" |
| Datos analizados | `predios_osm.geojson`, `senderos_osm.geojson`, `establecimientos.geojson`, `superficies_establecimientos.geojson`, `superficies_establecimientos.csv`, `superficies_zonas.csv` (fuera del repositorio; no cargados en la base) |
| Documentos históricos | `FASE_1_CATALOGO_BLUEPRINT.md`, `FASE_1B_PLAN_INCORPORACION.md`, `FASE_2A_MOTOR_VISUAL.md`, `FASE_2A1_EVALUACION_VISUAL.md` (se conservan sin cambios) |

Convención de origen de cada afirmación:

- **[DOC]** requisito escrito en el PDF de la consigna.
- **[PROF]** aclaración verbal del docente, transmitida por el propietario.
- **[DEC]** decisión de implementación propuesta en este documento (requiere aprobación cuando es estructural, R13).

---

## 1. Interpretación y decisión de plataforma

**Objetivo principal:** SIG-SEVEN comprende un visor SIG Web y una aplicación móvil operativa, ambos sobre un backend geográfico compartido, para localizar, consultar y navegar por la infraestructura y los servicios de la Universidad Autónoma Gabriel René Moreno (UAGRM), utilizando información geográfica.

- [DOC] El PDF plantea "elaborar un plano geográfico y desarrollar una aplicación web".
- [PROF] El docente aclaró que el entregable es una **aplicación móvil en Flutter**. Esta aclaración prevalece sobre el texto del PDF.
- [DEC, sustituida en W0/W1 por D-01] ~~No se crea un frontend web ni se usa Flutter Web.~~ Se conserva el backend Django/GeoDjango/PostGIS como fuente de datos y servicios geográficos, y la app Flutter existente como cliente.
- [DEC] D-01 (W0/W1): **SIG-SEVEN comprende un visor SIG Web y una aplicación móvil operativa, ambos sobre un backend geográfico compartido.** El visor Web (Vue 3, TypeScript, Vite y MapLibre GL JS) es un cliente de primer nivel que se construye desde W2; no usa Flutter Web. La aplicación Flutter sigue siendo el entregable móvil aclarado por el docente. Ver `SIGSEVEN_WEB_BLUEPRINT.md`.
- [DOC] Problema: docentes, estudiantes y visitantes necesitan localizar ambientes y servicios universitarios.
- [DOC] Producto final: plano digital universitario con leyenda y tabla de infraestructura.

El trabajo anterior (catálogo de 8 monumentos, reconocimiento visual DINOv2, banco de evaluación) se conserva como capacidad **complementaria y experimental** (sección 9).

---

## 2. Matriz de requisitos

Prioridad propuesta (a validar por el propietario): **A** = imprescindible para la demo, **M** = necesaria para la entrega completa, **B** = deseable. Un requisito no se considera cumplido por existir una pantalla de mapa: el criterio de aceptación exige datos ubicados y consultables.

"Datos disponibles" se refiere a los seis archivos analizados. "Sin datos" significa que no existe ninguna ubicación ni atributo para ese tipo de elemento.

### 2.1 Puntos de interés de la consigna (R01–R22)

| ID | Descripción [DOC] | Prio. | Evidencia necesaria | Datos disponibles | Reutilizable | Pendiente | Criterio de aceptación |
|---|---|---|---|---|---|---|---|
| R01 | Oficinas administrativas del Rectorado (1) | A | Edificio/oficina ubicada, nombre, piso | Sin datos | Mapa, marcadores, API GeoJSON | Levantamiento, modelo universitario | Aparece en mapa y búsqueda con ficha de atributos |
| R02 | Oficinas del Rectorado (2) | A | Ídem | Sin datos | Ídem | Ídem | Ídem |
| R03 | Oficinas del Rectorado (3) | A | Ídem | Sin datos | Ídem | Ídem | Ídem |
| R04 | Vicerrectorado (1) | M | Ídem | Sin datos | Ídem | Ídem | Ídem |
| R05 | Vicerrectorado (2) | M | Ídem | Sin datos | Ídem | Ídem | Ídem |
| R06 | Órganos especiales (Corte Electoral, Defensoría, Guardería, Canal 11, etc.) | B | Lista de órganos y su ubicación | Sin datos | Ídem | Lista oficial y levantamiento | Cada órgano listado tiene ubicación o figura como "sin ubicar" |
| R07 | Federación de Profesores y asociaciones docentes | B | Ubicación de sedes gremiales | Sin datos | Ídem | Levantamiento | Ídem R01 |
| R08 | Escuelas de Postgrado | M | Ubicación por facultad | Sin datos | Ídem | Levantamiento, relación con facultad | Ídem R01, vinculada a su facultad |
| R09 | Facultades: decanatura y vicedecanaturas | A | Edificio(s) de cada facultad y ubicación de decanatura | Solo nombres de 18 facultades (PDF, pág. 2) | Ídem | Relación facultad–edificios (muchos a muchos) | Buscar una facultad muestra todos sus edificios y su decanatura |
| R10 | Direcciones de carrera | A | Carrera → facultad → ubicación | Sin datos | Ídem | Catálogo de carreras y ubicación | Ídem R09 a nivel carrera |
| R11 | Oficinas de acreditación | B | Ubicación | Sin datos | Ídem | Levantamiento | Ídem R01 |
| R12 | Extensión e investigación (facultades y UAGRM) | B | Ubicación | Sin datos | Ídem | Levantamiento | Ídem R01 |
| R13 | DTIC y CPD facultativos | M | Ubicación | Sin datos | Ídem | Levantamiento | Ídem R01 |
| R14 | Laboratorios | A | Ubicación, facultad, tipo | Sin datos | Ídem | Levantamiento | Filtrables por facultad en mapa y búsqueda |
| R15 | Bibliotecas | A | Ubicación, horario | Sin datos | Ídem | Levantamiento | Ídem R01 con horario si se conoce |
| R16 | Centros internos | M | Ubicación | Sin datos | Ídem | Definir qué es "centro interno" y levantar | Ídem R01 |
| R17 | Quioscos y fotocopiadoras | M | Punto | Sin datos | Ídem | Levantamiento | Capa de puntos con leyenda propia |
| R18 | Campos deportivos | M | Polígono de cancha | Sin datos (no hay polígonos de canchas) | Ídem | Digitalización sobre imagen satelital | Polígono con superficie calculada |
| R19 | Lugares de comida, comedores | A | Punto + huella | **13 establecimientos** (11 MOD, 2 VAL) con 13 huellas; validación "pendiente" | Ídem | Validación en campo, precisión GPS | Capa visible y buscable; estado de validación mostrado |
| R20 | Parqueos y sanitarios | A | Polígono (parqueo) y punto (sanitario) | Sin datos | Ídem | Levantamiento y digitalización | Ídem R01 por capa |
| R21 | Información alfanumérica al apuntar el celular | A | Elemento apuntado y su ficha | Depende de R01–R20 | `pointing.dart` (rumbo, tolerancia, selección), GPS, brújula | Adaptar a elementos universitarios y polígonos | Con GPS y brújula en campo, apuntar a un edificio muestra su ficha; sin candidato, lo informa |
| R22 | Camino desde un punto de inicio a un destino, mostrando extintores, centros médicos, etc. | A | Red de senderos conectada + puntos de seguridad | 349 senderos con topología imperfecta; sin extintores ni centros médicos | Mapa, polilíneas de flutter_map | Grafo, cálculo de ruta, capa de seguridad | Ruta trazada sobre senderos, con distancia; si no hay conexión, lo informa sin inventar el tramo |

### 2.2 Datos vectoriales y operaciones SIG

| ID | Descripción [DOC] | Prio. | Evidencia necesaria | Datos disponibles | Reutilizable | Pendiente | Criterio de aceptación |
|---|---|---|---|---|---|---|---|
| G01 | Puntos: entradas, extintores, servicios | A | Capa de puntos por categoría | 13 establecimientos; sin entradas ni extintores | PostGIS, GeoJSON | Levantamiento | Capas de puntos diferenciadas en leyenda |
| G02 | Líneas: senderos y vías internas | A | Capa de líneas tipificada | 349 tramos (256 peatonales, 93 vehiculares) | PostGIS | Modelo e importación | Capa visible, con tipo y longitud |
| G03 | Polígonos: edificios, canchas, jardines | A | Capa de polígonos por categoría | 3 predios y 13 huellas de establecimientos; sin edificios, canchas ni jardines | PostGIS | Digitalización | Polígonos con categoría y superficie |
| G04 | Digitalización | A | Proceso documentado | Huellas digitalizadas en QGIS sobre Esri World Imagery | — | Procedimiento para edificios, canchas y jardines | Procedimiento escrito y capas producidas con fuente registrada |
| G05 | Edición de atributos | M | Edición trazable | — | Admin de Django (hoy solo para `poi`) | Admin del nuevo modelo | Un usuario autenticado edita atributos y queda registrado |
| G06 | Cálculo de superficies | M | Áreas en m² | Áreas de zonas y huellas coinciden con los CSV | ORM de GeoDjango | Cálculo en EPSG:32720 o geografía | Tabla con superficie por elemento y por zona |
| G07 | Clasificación de ambientes | A | Catálogo de categorías | Categorías de comida (cafetería, restaurante, comedor) | `poi/labels.py` como patrón | Catálogo jerárquico universitario | Cada elemento tiene categoría; la leyenda la refleja |
| G08 | Plano digital con leyenda y tabla de infraestructura | A | Mapa con leyenda + tabla | — | Mapa Flutter | Leyenda, tabla, exportación | Pantalla de mapa con leyenda y tabla consultable desde la app |

---

## 3. Auditoría del proyecto existente

| Componente | Estado actual | Clasificación |
|---|---|---|
| Backend Django/DRF/GeoDjango | Operativo en Docker; estructura por responsabilidad (`ARCHITECTURE_STANDARD.md`) | **Reutilizar** |
| App `poi` | Modelos `Poi`, `PoiSource`, `PoiImage` (tablas `POI`, `POI_FUENTE`, `POI_IMAGEN`) orientados a monumentos; solo geometría `Point` | **Reutilizar como patrón**; no sirve como modelo universitario (no admite polígonos, líneas ni relaciones unidad–ubicación) |
| `recognition` | Motor DINOv2 experimental con índice y banco de evaluación | **Reutilizar** sin cambios (complementario) |
| PostGIS 3.4 / SRID 4326 | Operativo | **Reutilizar** |
| API GeoJSON | `/api/poi/`, `/api/poi/<id>/`, `/api/poi/nearby/` | **Adaptar**: mismo formato (`rest_framework_gis`) para zonas, elementos y senderos |
| Mapa Flutter (`map_screen.dart`) | Marcadores de POI cercanos, posición del usuario, ficha inferior | **Adaptar**: faltan polígonos, líneas, capas, leyenda y selección por capa |
| GPS y brújula | `geolocator`, `flutter_compass`, suavizado de rumbo | **Reutilizar** |
| Apuntado (`pointing.dart`) | Rumbo, diferencia angular, selección del punto apuntado con tolerancia de 15° | **Reutilizar**; **adaptar** para polígonos (rumbo al punto más cercano del contorno o al centroide) |
| Navegación | No existe | **Falta** |
| Búsqueda | No existe | **Falta** |
| Leyenda y tabla de infraestructura | No existen | **Falta** |
| Permisos Android | `INTERNET`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION` | **Reutilizar**; cámara solo si se aprueba la vista de cámara (sección 8.5) |
| Tests | Backend 53 (web) y 94 (vision); mobile `pointing_test.dart` | **Reutilizar**; faltan tests del modelo universitario y del cálculo de rutas |
| Modelo multisede | No existe | **Falta** |
| Edición de atributos | Admin de Django para `poi` | **Adaptar** al nuevo modelo |

---

## 4. Brechas principales

1. **Datos de infraestructura:** R01–R18 y R20 no tienen ninguna ubicación. Es la brecha dominante y no se resuelve con código: requiere levantamiento y digitalización.
2. **Modelo universitario:** el modelo `poi` solo admite puntos de monumentos. Falta un modelo con zonas, polígonos, líneas, unidades organizacionales y relaciones muchos a muchos.
3. **Red de senderos:** existe, pero con componentes desconectados y extremos sueltos. Falta validación topológica y grafo.
4. **Cliente Flutter:** faltan capas de polígonos y líneas, leyenda, búsqueda, tabla y navegación.
5. **Puntos de seguridad:** no hay extintores, centros médicos ni entradas.

---

## 5. Inventario y calidad de los archivos SIG

Análisis de solo lectura con GEOS/GDAL en el contenedor `web`. Áreas y longitudes medidas en EPSG:32720 (UTM 20S). Los archivos **no se cargaron** en la base.

### 5.1 Resumen

| Archivo | Geometría | Registros | CRS | Calidad |
|---|---|---|---|---|
| `predios_osm.geojson` | MultiPolygon | 3 | WGS84 implícito (RFC 7946) | Válidos; sin intersecciones; licencia ODbL 1.0; estado "preliminar"; descarga 2026-12-02 |
| `senderos_osm.geojson` | LineString | 349 | WGS84 implícito | Válidos; sin duplicados; `longitud_m` coherente; 157 sin superficie; 10 con nombre; 4 parcialmente fuera de su zona |
| `establecimientos.geojson` | Point | 13 | WGS84 implícito | Sin duplicados; todos dentro de su zona; validación "pendiente"; `precision_gps_m` y `metodo_medicion` vacíos; 3 sin nombre; fuente Google Maps con corrección en QGIS |
| `superficies_establecimientos.geojson` | MultiPolygon | 13 | WGS84 implícito | Válidos; 1:1 con los puntos por `codigo`; sin solapes; confianza alta (11) y media (2) |
| `superficies_establecimientos.csv` | Tabla | 13 | — | Coincide con las áreas calculadas |
| `superficies_zonas.csv` | Tabla | 3 | — | Coincide con las áreas calculadas |

### 5.2 Zonas (predios)

| Código | Zona | Partes | Superficie | Origen OSM |
|---|---|---|---|---|
| CAM | Campo Universitario | 1 | 119.898 m² | way 165843591 |
| MOD | Módulos (Ciudadela Universitaria) | 2 | 347.430 m² | way 326801503 + parte de Facultad de Ciencias del Hábitat (12.139 m²) |
| VAL | El Vallecito | 1 | 348.628 m² | way 352339564 |

Distancia entre centroides: CAM–MOD 0,5 km; CAM–VAL 10,1 km; MOD–VAL 10,13 km.

### 5.3 Senderos

| Zona | Tramos | Longitud total | Componentes conexos | Componente principal | Extremos sueltos |
|---|---|---|---|---|---|
| CAM | 103 | 5.852 m | 2 | 100 % de la longitud | 133 (88 no vehiculares) |
| MOD | 222 | 15.264 m | 7 | 96 % de la longitud | 240 |
| VAL | 24 | 4.804 m | 1 | 100 % | 29 (solo 2 tramos peatonales) |

Por tipo: peatonal 256, vehicular interno 93. Por `highway`: footway 237, service 93, pedestrian 8, steps 6, path 5.

Conectividad calculada solo por vértices compartidos (7 decimales). **No se afirma que las rutas funcionen:** los extremos sueltos pueden ser fondos de saco reales o errores de digitalización (cruces sin nodo común), y debe revisarse antes del cálculo de rutas.

### 5.4 Establecimientos de comida

13 puntos: cafetería 6, restaurante 4, comedor 3. Sectores: MOD-NE 5, MOD-SE 1, MOD-NO 1, MOD-SO 2, MOD-HAB 2, VAL-O 2. Los puntos MOD-003, MOD-004 y MOD-005 quedan entre 0,3 y 0,9 m fuera de su huella (tolerable, a corregir en la validación).

### 5.5 Archivos faltantes

No existe ningún archivo con: edificios, aulas, oficinas, facultades ubicadas, laboratorios, bibliotecas, canchas, jardines, parqueos, sanitarios, entradas, extintores ni centros médicos. Su contenido no se infiere ni se inventa.

---

## 6. Modelo geográfico universitario (conceptual)

Modelo conceptual, sin migraciones. Tablas y columnas en español y MAYÚSCULAS (R07). Una sola tabla de elementos espaciales clasificada por categoría, en lugar de una tabla por tipo de infraestructura.

### 6.1 Entidades

| Tabla | Propósito | Geometría | Campos principales |
|---|---|---|---|
| `SEDE` | Ciudad o sede regional (Santa Cruz, sedes de facultades integrales) | Ninguna | `CODIGO`, `NOMBRE` |
| `ZONA` | Predio o campus dentro de una sede (CAM, MOD, VAL) | MULTIPOLYGON | `SEDE_ID`, `CODIGO`, `NOMBRE`, `FUENTE`, `LICENCIA` |
| `CATEGORIA` | Clasificación jerárquica de ambientes y servicios | Ninguna | `CODIGO`, `NOMBRE`, `CATEGORIA_PADRE_ID`, `TIPO_GEOMETRIA` esperado |
| `ELEMENTO_ESPACIAL` | Todo lo que se ubica: edificio, cancha, jardín, parqueo, quiosco, entrada, extintor, aula, oficina | POINT, POLYGON o MULTIPOLYGON | `ZONA_ID`, `CATEGORIA_ID`, `CODIGO`, `NOMBRE`, `ELEMENTO_PADRE_ID`, `PISO`, `GEOMETRIA`, `ESTADO_VALIDACION`, `FUENTE`, `PRECISION_M`, `FECHA_LEVANTAMIENTO` |
| `UNIDAD_ORGANIZACIONAL` | Rectorado, vicerrectorado, órganos, facultad, carrera, postgrado, dirección, DTIC | Ninguna | `SEDE_ID`, `CODIGO`, `NOMBRE`, `TIPO`, `UNIDAD_PADRE_ID` |
| `UBICACION_UNIDAD` | Muchos a muchos entre unidad y elemento (una facultad en varios edificios; un edificio con varias unidades) | Ninguna | `UNIDAD_ID`, `ELEMENTO_ID`, `FUNCION` (decanatura, dirección de carrera…), `REFERENCIA` |
| `ELEMENTO_SERVICIO` | Servicios ofrecidos dentro de un elemento sin ubicación propia (sanitarios, fotocopias dentro de un edificio) | Ninguna | `ELEMENTO_ID`, `CATEGORIA_ID`, `HORARIO`, `OBSERVACION` |
| `SENDERO` | Tramo de la red de circulación | LINESTRING | `ZONA_ID`, `TIPO` (peatonal, vehicular interno), `SUPERFICIE`, `ACCESIBLE`, `FUENTE`, `ID_ORIGEN` |

Restricciones propuestas: `UQ_ZONA_CODIGO`, `UQ_ELEMENTO_CODIGO`, `UQ_UBICACION_UNIDAD` (`UNIDAD_ID`, `ELEMENTO_ID`, `FUNCION`), `CK_ELEMENTO_GEOMETRIA` (tipo de geometría permitido), índices espaciales `IX_ELEMENTO_GEOMETRIA`, `IX_SENDERO_GEOMETRIA`, `IX_ZONA_GEOMETRIA`.

### 6.2 Cuándo usar cada geometría

| Geometría | Uso | Ejemplos |
|---|---|---|
| POINT | Elemento pequeño o ubicación de referencia | Entrada, extintor, centro médico, quiosco, fotocopiadora, sanitario, oficina dentro de un edificio |
| POLYGON / MULTIPOLYGON | Elemento con superficie relevante | Zona, edificio, cancha, jardín, parqueo, huella de comedor |
| LINESTRING | Circulación | Sendero peatonal, vía interna |

- Una oficina o aula se modela como `ELEMENTO_ESPACIAL` hijo del edificio (`ELEMENTO_PADRE_ID`), con punto opcional y `PISO`. Si no tiene punto propio, hereda la ubicación del edificio.
- Los puntos de seguridad (extintor, centro médico, punto de encuentro) son elementos con categorías `SEGURIDAD/*`, no una tabla aparte.
- Las entradas son elementos `ACCESO/ENTRADA` y, en la fase de rutas, nodos de conexión con la red.
- La superficie se calcula con el ORM (geografía o EPSG:32720), no se almacena como dato editable.
- La topología de la red (nodos y aristas) se deriva de `SENDERO` en la fase de rutas; no se diseña ahora.

### 6.3 Relación con el modelo existente

- [DEC] `POI` (monumentos) no se modifica ni se mezcla con la infraestructura universitaria: son dominios distintos (R03).
- [DEC] Se propone una app Django nueva para este dominio, siguiendo `ARCHITECTURE_STANDARD.md`. Su nombre y estructura se deciden en el primer incremento (requiere aprobación, R13 y R17).

---

## 7. Alcance territorial

| Zona | Distancia a MOD | Datos actuales | Propuesta |
|---|---|---|---|
| MOD — Módulos / Ciudadela | — | Predio, 222 senderos, 11 establecimientos con huella | **Territorio inicial** |
| CAM — Campo Universitario | 0,5 km | Predio, 103 senderos | **Territorio inicial** (contiguo, verificable en la misma visita) |
| VAL — El Vallecito | 10,1 km | Predio, 24 senderos, 2 establecimientos | Segunda etapa |
| Facultades integrales (provincias) | Fuera de la ciudad | Solo nombres | Catálogo de unidades, sin mapa |

El modelo admite varias sedes y zonas desde el inicio; el alcance inicial solo limita qué datos se levantan primero.

### 7.1 Estado de los datos

| Estado | Contenido |
|---|---|
| Confirmado | Geometría de las 3 zonas (OSM, válidas, áreas consistentes); 13 huellas digitalizadas sobre imagen satelital |
| Aproximado | 13 puntos de comida (Google Maps + corrección en QGIS, sin precisión GPS); 349 senderos OSM (topología sin revisar) |
| Pendiente de levantamiento | Edificios, unidades organizacionales y su ubicación, laboratorios, bibliotecas, canchas, jardines, parqueos, sanitarios, entradas, extintores, centros médicos |
| No disponible | Plano oficial de la UAGRM, nombres oficiales de edificios, distribución interna por piso |

---

## 8. Capacidades Flutter (plan, sin pantallas)

Se reutilizan `flutter_map`, `latlong2`, `geolocator`, `flutter_compass` y `http`. No se agregan dependencias sin aprobación.

### 8.1 Mapa

- Capas: zonas (polígono), elementos poligonales (edificios, canchas, jardines, parqueos), elementos puntuales y senderos (líneas).
- Simbología por categoría, leyenda con las capas visibles y conmutador de capas.
- Selección: tocar un punto o polígono abre su ficha.

### 8.2 Búsqueda

- Por nombre de elemento, unidad organizacional o categoría.
- Un resultado de unidad (por ejemplo, una facultad) muestra todos los elementos vinculados.
- Filtro inicial por zona.

### 8.3 Ficha de información

- Nombre, categoría, zona, unidades vinculadas, servicios, piso, superficie (si es polígono) y estado de validación.
- Tabla de infraestructura: listado filtrable con categoría, zona y superficie (G08).

### 8.4 Navegación

- Punto de inicio: posición GPS actual o un elemento elegido; destino: un elemento.
- Cálculo de ruta en el backend sobre el grafo de `SENDERO`; el inicio y el destino se conectan al nodo más cercano.
- La app dibuja la polilínea, la distancia total y una lista de indicaciones simples.
- Puntos de seguridad (extintores, centros médicos) cercanos a la ruta como capa superpuesta (R22).
- Si inicio y destino quedan en componentes distintos, se informa "sin ruta conectada" y no se traza un tramo inventado.

### 8.5 Apuntado (R21)

- Reutiliza `pointing.dart`: rumbo desde la posición GPS a cada candidato y tolerancia angular.
- Candidatos: elementos de la zona actual dentro de un radio; para polígonos, rumbo al centroide o al punto más cercano del contorno.
- La vista de cámara es opcional y requiere permiso `CAMERA` y una dependencia nueva: se decide aparte. No usa DINOv2.
- Límites a documentar en la app y en la demo:
  - GPS: error típico de 3 a 10 m en el celular, peor junto a edificios.
  - Brújula: error de 10 a 20° o más cerca de estructuras metálicas o redes eléctricas; requiere calibración.
  - Consecuencia: con elementos cercanos entre sí, el resultado puede ser ambiguo y debe mostrarse como candidato, no como certeza.

### 8.6 Operaciones SIG para la demo

- Mostrar capas por tipo de geometría (punto, línea, polígono).
- Tabla con superficies calculadas por elemento y por zona.
- Clasificación visible en la leyenda.
- La digitalización y la edición de atributos se demuestran en QGIS y en el admin de Django (backend), no en la app.

---

## 9. Preservación del reconocimiento visual

Estado verificado el 2026-12-04, sin cambios en esta fase:

| Elemento | Estado |
|---|---|
| Catálogo de monumentos | 8 POI, 16 fuentes, 290 imágenes en PostgreSQL |
| Fotografías | 71 archivos de referencia en `backend/media/catalog/` |
| Motor DINOv2 | Módulo `backend/recognition/` intacto; servicio `vision` disponible |
| Índices y cachés | Volumen `recognition_data`: `models/`, `cache/`, `index/base/` e `index/sin_candidatas_revision/` (84,7 MB) |
| Banco de evaluación | Comandos y protocolo de `FASE_2A1_EVALUACION_VISUAL.md` vigentes |

- Clasificación: capacidad **complementaria y experimental**. No forma parte del alcance obligatorio de la consigna.
- No se ejecutaron nuevas mediciones de precisión.
- Reutilización futura con fotos de edificios universitarios:
  - manifiesto de referencias y experimento separados (por ejemplo, un índice con nombre propio);
  - las fotos de edificios universitarios no se mezclan con las de monumentos;
  - el banco de evaluación se aplica con su propio conjunto de prueba, incluidas fotos fuera del catálogo (R10);
  - el reconocimiento no reemplaza el apuntado por sensores (R21) ni se restringe automáticamente con el GPS actual.

---

## 10. Hoja de ruta

Cada fase tiene un único prompt principal y produce funcionalidad verificable.

| Orden | Fase | Entregable | Depende de |
|---|---|---|---|
| 1 | UAGRM-1 Catálogo geográfico universitario | **Implementado** (app `infraestructura`; ver [`UAGRM1_CATALOGO_INFRAESTRUCTURA.md`](UAGRM1_CATALOGO_INFRAESTRUCTURA.md)). Los establecimientos de comida quedaron bloqueados por fuente no acreditada | — |
| 2 | UAGRM-2 Visualización y búsqueda en Flutter | **Implementado** (feature `campus`; ver [`UAGRM2_FLUTTER_MAPA.md`](UAGRM2_FLUTTER_MAPA.md)). Validación en dispositivo físico pendiente | 1 |
| 3 | UAGRM-3 Rutas internas | **Implementado** (grafo y Dijkstra en `infraestructura`, `POST /api/infraestructura/rutas/calcular/`, «Cómo llegar» en `campus`; ver [`UAGRM3_NAVEGACION_INTERNA.md`](UAGRM3_NAVEGACION_INTERNA.md)). Verificación de senderos en campo pendiente | 1, 2 |
| 4 | UAGRM-4 Levantamiento | Flujo técnico implementado; [inventario físico pendiente](UAGRM4_LEVANTAMIENTO_INFRAESTRUCTURA.md) | 1, 2 |
| 5 | UAGRM-5 Inventario cartográfico | [265 elementos OSM importados](UAGRM5_INVENTARIO_CARTOGRAFICO.md), con verificación en campo pendiente | 1, 4 |
| 6 | UAGRM-6 Apuntado geográfico | [Apuntado por sensores implementado](UAGRM6_APUNTADO_GEOGRAFICO.md), con validación física pendiente | 2, 5 |
| 7 | UAGRM-7 Búsqueda por fotografía | [OCR local, candidatos y mapa](UAGRM7_BUSQUEDA_POR_FOTO.md); validación física y fotos independientes pendientes | 2, 5 |
| 8 | UAGRM-8 Operaciones SIG | [Métricas, tabla cartográfica, curaduría y matriz académica](UAGRM8_OPERACIONES_SIG.md); inventario físico pendiente | 1–7 |
| 9 | UAGRM-9 Integración UX móvil | [Mapa, navegación, ficha compartida y recorridos verificados](UAGRM9_INTEGRACION_UX.md); validación física pendiente | 2–8 |

Tarea paralela continua: **levantamiento de datos** en MOD y CAM (edificios, unidades, servicios, seguridad, entradas). El inventario OSM inicial no sustituye la verificación en campo.

---

## 11. Riesgos y decisiones pendientes

### 11.1 Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Falta de datos de R01–R18 y R20 | Alto: la app no cubre la consigna | Levantamiento en paralelo desde la fase 1; marcar elementos "sin ubicar" |
| Topología de senderos | Rutas incorrectas o inexistentes | Validación topológica antes de rutas; informar desconexión |
| Precisión de GPS y brújula | Apuntado ambiguo | Mostrar candidatos y límites; validar en campo |
| Puntos de comida derivados de Google Maps | Restricciones de uso de datos de terceros | Verificar en campo y registrar la fuente propia |
| Datos OSM con licencia ODbL | Obligación de atribución | Atribución visible en la app y en el README |
| Documento del PDF menciona aplicación web | Malentendido en la evaluación | Este documento registra la aclaración del docente [PROF]; desde D-01 la plataforma incluye además el visor SIG Web |

### 11.2 Decisiones pendientes del propietario

1. Aprobar el modelo conceptual de la sección 6 y el nombre de la nueva app Django.
2. Confirmar el territorio inicial MOD + CAM.
3. Cálculo de rutas: Python sin dependencias nuevas (recomendado para el volumen actual) frente a la extensión pgRouting (nueva dependencia de base de datos).
4. Vista de cámara en el apuntado (nuevo permiso y dependencia) o apuntado solo con sensores.
5. Actualizar el contexto de `docs/ENGINEERING_RULES.md` (cobertura "casco viejo" y capacidades A/B/C centradas en monumentos) mediante el procedimiento de R16. No se modificó en esta fase.

---

## 12. Primer incremento funcional propuesto (UAGRM-1)

**Objetivo:** que la base y la API contengan la infraestructura universitaria disponible, consultable en GeoJSON.

Incluye:

- App Django nueva con las tablas de la sección 6 y su migración.
- Comando de importación idempotente de los seis archivos, con validación (geometría válida, SRID 4326, códigos únicos, elemento dentro de su zona) y reporte de rechazos.
- Carga de las zonas CAM, MOD y VAL; senderos de las tres zonas; 13 establecimientos con su huella y estado "pendiente".
- Catálogo inicial de categorías y de unidades organizacionales (18 facultades del PDF), sin ubicaciones inventadas.
- Endpoints GeoJSON de solo lectura: zonas, elementos (filtro por zona y categoría) y senderos.
- Admin de Django para editar atributos.
- Tests de modelo, importador y contrato de API.

No incluye: cambios en Flutter, rutas, apuntado, cambios en `poi` o `recognition`.

Criterio de aceptación: la API devuelve 3 zonas, 349 senderos y 13 elementos de comida con geometría y superficie; las 18 facultades aparecen como unidades sin ubicación; los tests pasan.
