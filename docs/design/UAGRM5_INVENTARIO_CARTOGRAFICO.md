# UAGRM-5 — Inventario cartográfico inicial de la UAGRM

| Campo | Valor |
|---|---|
| Estado | Inventario OSM incorporado en DEV (provisional, `IMPORTADO`); verificación en campo pendiente |
| Fecha | 2026-12-04 (base OSM `2026-12-04T05:20:21Z`) |
| Capacidad | D — `backend/infraestructura` |
| Esquema | Sin migraciones ni tablas nuevas; Flutter sin cambios |
| Respaldo previo | `backend/var/backups/dev_pre_uagrm5_20261204.dump` (fuera de Git) |

## 1. Fuentes consultadas

| Fuente | Uso | Reutilización |
|---|---|---|
| OpenStreetMap vía Overpass API | Geometrías, etiquetas, id, versión y fecha de edición | **Autorizada**: ODbL 1.0, con atribución «© colaboradores de OpenStreetMap». Ya registrada como `FUENTE_DATOS = OSM` |
| Sitio institucional `uagrm.edu.bo` | Se buscó un plano oficial de módulos y facultades | No se encontró un plano publicado reutilizable; nada se copió |
| Prensa (eju.tv, edificio de parqueo) | Solo corrobora la existencia del parqueo de varios pisos (`way/576077708`) | Publicado, no reutilizable como dato geográfico; no se copió nada |
| Google Maps / imágenes satelitales | No se usaron | Bloqueadas (R11) |

## 2. Componentes (dominio `infraestructura`, sin sistema paralelo)

| Archivo | Responsabilidad |
|---|---|
| `integrations/overpass.py` | Consulta por extensión de cada parte de zona, descarga con el cliente HTTP compartido (`poi.integrations.http`, solo `overpass-api.de`) y conversión a GeoJSON. Arma multipolígonos y descarta anillos abiertos sin inventar |
| `management/commands/fetch_osm_infrastructure.py` | Guarda `infraestructura_osm.geojson` en `INFRAESTRUCTURA_GIS_DIR` con licencia, base OSM, fecha y consulta. No toca la base |
| `importers/osm_elements.py` | Recorte por polígono de zona, clasificación, identidad, accesos, duplicados y conflictos. Reutiliza `plan_row`/`apply_changes` |
| `importers/uagrm.py`, `data/catalog.json` | El archivo nuevo es un `gis_files` más (`kind: elements`, fuente OSM). Si falta, el resto de la importación sigue igual |
| `validations/integrity.py` | `covers` en lugar de `contains`: un portón sobre el muro perimetral ya no se informa como «fuera de la zona» |

Flujo:

```bash
python manage.py fetch_osm_infrastructure     # descarga (archivo)
python manage.py import_infrastructure        # dry-run de todo el catálogo
python manage.py import_infrastructure --apply
```

## 3. Reglas de incorporación

- **Categoría solo por etiquetas OSM**, nunca por el nombre:

| Etiquetas OSM | Categoría |
|---|---|
| `building=*` (polígono) | `EDIFICIO` |
| `amenity=parking` | `PARQUEO` |
| `leisure=pitch` | `CAMPO_DEPORTIVO` |
| `leisure=park` | `AREA_VERDE` |
| `entrance=*` / `barrier=gate` | `ENTRADA` |
| `amenity=library` | `BIBLIOTECA` |
| `amenity=doctors` | `CENTRO_MEDICO` |
| `amenity=food_court` | `COMEDOR` |
| `amenity=restaurant` | `RESTAURANTE` |
| `shop=kiosk` | `QUIOSCO` |
| `shop=copyshop` | `FOTOCOPIADORA` |
| `office=*` (punto) | `OFICINA` |

- **Nombres**: se usa el `name` de OSM. Sin nombre, la etiqueta es descriptiva («Edificio sin nombre en OSM (way/…)», «Portón de acceso al predio»), nunca académica.
- **Facultad ↔ edificio**: solo si el `name` OSM del edificio coincide **exactamente** con el nombre oficial (sin tildes ni mayúsculas). Se registra con función `OTRO` y la referencia «sin verificar». Nunca por cercanía.
- **Acceso ↔ edificio**: solo si el nodo de entrada es vértice del contorno del edificio en OSM. Los portones quedan como accesos al predio, sin edificio. Nunca se usan centroides.
- **Servicios**: solo los declarados en el mismo objeto OSM que el edificio (`amenity=toilets` → `SANITARIO`, `amenity=parking` → `PARQUEO`).
- **Zona**:
  - un polígono entra si interseca su zona, y se asigna a la de mayor superficie compartida;
  - un punto entra si está dentro de la zona o sobre el límite (≤0,5 m, redondeo de proyección);
  - los puntos a entre 0,5 y 10 m del límite se listan para verificar en campo y **no se importan**;
  - los polígonos que no tocan la zona nunca entran.
- **Duplicados**: un polígono de la misma categoría que se superpone >90 % con otro ya aceptado se rechaza.
- **Procedencia**: fuente OSM, `ID_ORIGEN` `way/…`, versión OSM, fecha de descarga, y en observaciones la fecha de edición y todas las etiquetas.
- **Estado**: todo queda `IMPORTADO`, y `VERIFICADO` no se pisa.
- **Idempotencia**: el código estable es `OSM-W<id>`, `OSM-N<id>` o `OSM-R<id>`.

## 4. Cobertura obtenida

- Overpass devolvió 505 objetos en la extensión de las zonas.
- **306** tocan los polígonos de zona:
  - **265 incorporados**;
  - **41 excluidos** con motivo.
- Además, 2 puntos cercanos al límite se informaron sin importarlos.

### Incorporados por zona y categoría

| Categoría | CAM | MOD | VAL | Total |
|---|---|---|---|---|
| EDIFICIO (con nombre OSM) | 62 (46) | 113 (56) | 19 (4) | 194 (106) |
| ENTRADA (portones + 1 entrada de edificio) | 6 | 23 | 1 | 30 |
| PARQUEO | 2 | 16 | 1 | 19 |
| CAMPO_DEPORTIVO | 1 | 8 | 1 | 10 |
| BIBLIOTECA | 2 | 2 | — | 4 |
| OFICINA | 2 | — | — | 2 |
| CENTRO_MEDICO / RESTAURANTE | 1 / 1 | — | — | 2 |
| COMEDOR / FOTOCOPIADORA / QUIOSCO / AREA_VERDE | — | 1 / 1 / 1 / 1 | — | 4 |
| **Total** | **77** | **165** | **23** | **265** |

Geometrías: 224 polígonos y 41 puntos, todos válidos y en SRID 4326. Ninguno quedó con menos del 50 % dentro de su zona ni duplicado.

Relaciones creadas:
- 6 ubicaciones de facultad (5 facultades);
- 3 servicios: 2 sanitarios y 1 parqueo en el edificio de parqueo;
- 1 acceso vinculado a su edificio: `node/3220197825` → Módulo 243.

### Excluidos (41)

| Motivo | Cant. |
|---|---|
| `landuse=grass`/`farmland` (uso de suelo, no infraestructura) | 24 |
| `amenity=university` (áreas de campus o de facultad: Ciudadela, Campus, El Vallecito, predio de Hábitat) | 5 |
| Edificio solo como punto («Informaciones», «PSA») | 2 |
| `amenity=theatre` (Aula/Auditorio), `leisure=stadium`, `fitness_centre`, `amenity=veterinary`, `studio` (Canal 11), `childcare` | 7 |
| Parqueo de motos/bicicletas como punto | 2 |
| `building=roof` (cubierta) | 1 |

Las categorías sin equivalente (auditorio, estadio, gimnasio, guardería, hospital veterinario, estudio de TV) podrían agregarse a `data/catalog.json` con aprobación del propietario. No se forzaron en categorías ajenas.

## 5. Identidad verificada o pendiente

**Facultades asociadas por nombre exacto en OSM** (provisional, sin verificación en campo):

| Facultad | Edificio(s) |
|---|---|
| Ciencias Agrícolas | `way/459195873`, `way/459195874` |
| Ciencias Exactas y Tecnología | `way/576077699` |
| Ingeniería en Ciencias de la Computación y Telecomunicaciones | `way/307614597` |
| Humanidades | `way/250729557` |
| Ciencias de la Salud Humana | `way/314806597` |

**Candidatos sin coincidencia exacta, que quedan pendientes:**

| Facultad | Candidato en OSM |
|---|---|
| Jurídicas | «Facultad Ciencias Jurídicas, Políticas y Sociales» (2 edificios) |
| Contables | «Facultad de Contaduría» |
| Veterinarias | «Facultad de Veterinaria» |
| Económicas | «Facultad Tecnología / Facultad Económicas», nombre compartido |
| Hábitat | Solo un área `amenity=university`, no un edificio |
| Politécnica | Solo un auditorio |
| Farmacéuticas | Sin candidato |

Las 6 facultades integrales regionales están fuera del territorio cargado.

**Edificios**: 106 tienen nombre en OSM (módulos numerados, Rectorado, Bienestar Social, Biblioteca, Coliseo, UTALAB, INEGAS…), pero todos sin verificar. 88 están sin identificar.

## 6. Conflictos

- **Regla de 10 m**: no bloqueó ninguna geometría legítima. Los 13 avisos de `check_infrastructure` eran portones exactamente sobre el muro perimetral (distancia 0 m); se corrigió el diagnóstico para usar `covers`, sin relajar la regla del modelo.
- **Puntos cerca del límite, no importados**: `node/5307860047` (portón, 1,9 m afuera de MOD) y `node/4751706823` (4,9 m).
- **Errores encontrados y corregidos durante las pruebas**:
  - un way cerrado repite su primer nodo, así que una entrada en ese vértice se habría tomado como «compartida» por dos edificios;
  - el primer intento de tolerancia de límite incorporaba edificios vecinos fuera del predio (por ejemplo, una farmacia privada); se restringió a puntos ≤0,5 m. Estos edificios nunca llegaron a la base: solo aparecieron en un dry-run.
- **Operador no universitario**: «Cancha Municipal» (`way/310141580`, operador gobierno) está dentro de la zona y se incorporó con sus etiquetas. Su pertenencia está por verificar.
- No se modificó ninguna geometría de zona ni de sendero.

## 7. API y Flutter (comprobado con datos reales)

- **API (`/api/infraestructura/elementos/`)**: 265 elementos, con `source=OSM`, la atribución ODbL y `verification_status=IMPORTADO`.
- **Cliente Flutter contra la API real de DEV** (HTTP real, `CampusController`):
  - 265 elementos ubicados: 224 polígonos y 41 puntos;
  - 5 facultades localizadas y 3 servicios;
  - búsqueda: «exactas», «biblioteca», «computacion»;
  - `entrancesOf(Módulo 243) = 1`;
  - recarga correcta, con la selección re-enlazada y sin cambio de red.
- **Widget con la instantánea real de DEV** (respuestas reales servidas por transporte simulado):
  - el mapa dibuja 224 polígonos de infraestructura y 41 marcadores;
  - buscar «modulo 212» abre la ficha con «Dato importado, sin verificar en campo» y la atribución;
  - «Ver en el mapa» selecciona el elemento;
  - «Actualizar datos» repite los 6 pedidos y avisa «Datos actualizados.».
- **Rutas**: no se habilitó «Cómo llegar» a edificios. Solo 1 edificio tiene un acceso cartografiado.
- **Dispositivo físico**: no disponible, **no ejecutado**.

## 8. Faltantes de campo

| Archivo | Contenido |
|---|---|
| [`UAGRM5_LEVANTAMIENTO_PENDIENTE.csv`](UAGRM5_LEVANTAMIENTO_PENDIENTE.csv) | Formato de la plantilla de UAGRM-4, más la columna `prioridad`, que el importador ignora. 193 filas `ENTRADA`/`PENDIENTE`, una por edificio sin acceso, con su `elemento_padre`. Prioridad 1 a los edificios de facultad y a los edificios con nombre de MOD/CAM. Al completar coordenadas, autor y método, se cargan con `import_survey` |
| [`UAGRM5_VERIFICACION_CAMPO.csv`](UAGRM5_VERIFICACION_CAMPO.csv) | 119 tareas sobre registros existentes, detalladas abajo |
| [`UAGRM4_INCIDENCIAS_RED.csv`](UAGRM4_INCIDENCIAS_RED.csv) | Incidencias de la red de senderos (sigue vigente) |

Tareas del archivo de verificación:

| Tarea | Cant. | Prioridad |
|---|---|---|
| `UBICAR_FACULTAD` (facultades urbanas sin edificio, con su candidato OSM) | 7 | 1 |
| `RELEVAR_SERVICIOS` (servicios interiores de los 6 edificios de facultad) | 6 | 1 |
| `IDENTIFICAR_EDIFICIO` en MOD/CAM | 73 | 2 |
| `IDENTIFICAR_EDIFICIO` en VAL | 15 | 4 |
| `CONECTAR_ACCESO` (accesos sin sendero a ≤25 m o solo con senderos aislados) | 10 | 2 |
| `VERIFICAR_LIMITE` | 2 | 2 |
| `FUERA_DE_TERRITORIO` (facultades integrales) | 6 | 4 |

**Ausentes del inventario OSM**, que requieren levantamiento propio:
- extintores;
- puntos de encuentro;
- sanitarios fuera de los 2 edificios;
- cafeterías;
- laboratorios y aulas interiores;
- DTIC (solo hay un nodo de oficina);
- accesibilidad de rampas y escaleras.

Las listas se generaron con una consulta de solo lectura (script de la sesión) sobre DEV. Si se repite el inventario, conviene regenerarlas.

## 9. Validación

| Comprobación | Resultado |
|---|---|
| `manage.py test infraestructura poi` | 139 pruebas, OK (8 nuevas en `tests/test_osm_elements.py`) |
| `manage.py check` / `makemigrations --check --dry-run` | Sin problemas / sin cambios |
| Idempotencia (dry-run tras `--apply`) | Elementos `SIN_CAMBIOS 265`, ubicaciones 6, servicios 3; zonas 3 y senderos 349 `SIN_CAMBIOS` |
| Datos históricos (huella POI, fotos, migraciones) | Idéntica a la de UAGRM-1 |
| `flutter analyze` / `flutter test` | Los mismos 12 avisos previos / 63 pruebas, OK (Flutter sin cambios) |
| Registros ficticios | Ninguno en DEV; los objetos sintéticos viven solo en la base de pruebas |
