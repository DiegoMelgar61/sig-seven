# UAGRM-4 — Registro geográfico de infraestructura y actualización de datos

| Campo | Valor |
|---|---|
| Estado | Flujo técnico implementado y probado. **Inventario físico pendiente**: la base sigue con 0 elementos y 0 servicios localizados |
| Fecha | 2026-12-04 |
| Capacidad | D — `backend/infraestructura`, `mobile/lib/features/campus` |
| Esquema | Sin migraciones ni tablas nuevas; se reutilizan `ELEMENTO_ESPACIAL`, `UBICACION_UNIDAD`, `ELEMENTO_SERVICIO` y `FUENTE_DATOS` |

## 1. Cómo se registra cada concepto con el modelo existente

| Concepto | Dónde se guarda |
|---|---|
| Lugar físico (edificio, biblioteca, extintor…) | `ELEMENTO_ESPACIAL`, una fila por lugar; no hay tablas por clase |
| Categoría | `CATEGORIA` (catálogo versionado en `data/catalog.json`). Las categorías con `TIPO_GEOMETRIA` exigen punto o polígono (por ejemplo, `EDIFICIO` → polígono, `EXTINTOR` → punto) |
| Punto o polígono | `GEOMETRIA` (Point / Polygon / MultiPolygon, SRID 4326); nula si la ubicación está pendiente |
| Zona | `ZONA_ID`; la geometría debe quedar dentro de la zona o a ≤10 m de ella (`ZONE_TOLERANCE_M`) |
| Nombre y descripción | `NOMBRE`; la descripción va en `OBSERVACIONES` junto con los metadatos de captura |
| Fuente, identificador y fecha | `FUENTE_DATOS_ID` (`CAMPO` para levantamiento propio), `ID_ORIGEN` (= identificador de levantamiento), `FECHA_CAPTURA` |
| Estado de verificación | `ESTADO_VERIFICACION`; `VERIFICADO` exige evidencia en observaciones |
| Unidad organizacional | `UBICACION_UNIDAD` (unidad, elemento y función, por ejemplo `DECANATURA`) |
| Servicio dentro de un lugar | `ELEMENTO_SERVICIO` (por ejemplo, sanitarios en un edificio) |
| Acceso o entrada | Elemento **propio** de categoría `ENTRADA` (punto), con `ELEMENTO_PADRE_ID` = edificio |

**Acceso ≠ edificio.** La entrada es un punto medido en la puerta, distinto del polígono del edificio. Nunca se usa el centroide del polígono como acceso: un edificio sin entrada registrada no tiene acceso conocido.

**Decisión sin migración.** El método de captura, la precisión, el autor y lo que representa el punto no tienen columnas propias: se guardan como texto estructurado en `OBSERVACIONES`. Hoy no hay ninguna consulta que filtre por esos datos. Si se necesitara (por ejemplo, filtrar por precisión), se propondría una migración para aprobación.

## 2. Procedimiento de captura

1. Antes de salir:
   - copiar `backend/infraestructura/data/plantilla_levantamiento.csv`;
   - asignar identificadores `LEV-<zona>-<nnn>`, estables y nunca reutilizados;
   - preparar la lista de incidencias de red (§8).
2. **Punto**:
   - pararse **sobre** el lugar (un extintor, un poste) o **en el umbral** de su acceso;
   - esperar a que el GPS se estabilice y anotar lat y lon en grados decimales WGS84;
   - anotar la precisión **solo si el dispositivo la muestra**.
3. Qué representa la coordenada (`referencia_posicion`):
   - `LUGAR`: el punto es el lugar mismo;
   - `ACCESO`: el punto es la puerta o entrada. Va con la categoría `ENTRADA` y, si es de un edificio, con `elemento_padre`;
   - `OBSERVADOR`: solo indica dónde estaba quien midió, sin poder acercarse. **No se carga como geometría**: la fila se registra como `PENDIENTE`, con la explicación en observaciones.
4. **Polígono**:
   - recorrer el contorno tomando vértices en las esquinas;
   - escribirlo como WKT en orden **lon lat**, cerrado: `POLYGON((lon1 lat1, lon2 lat2, …, lon1 lat1))`.
5. **Pendiente**: si se conoce el lugar pero no su posición, `tipo_geometria = PENDIENTE` sin coordenadas.
6. Coordenadas autorizadas:
   - **No** se aceptan coordenadas copiadas de Google Maps, de imágenes satelitales sin licencia ni de fuentes no autorizadas (R11);
   - los métodos admitidos son `GPS_CELULAR`, `GPS_DEDICADO` y `MEDICION_TERRESTRE`.

## 3. Plantilla (`data/plantilla_levantamiento.csv`, UTF-8)

| Columna | Obligatoria | Valores / formato |
|---|---|---|
| `id_levantamiento` | Sí | Identificador estable; pasa a ser `CODIGO` e `ID_ORIGEN` |
| `nombre` | Sí | Texto |
| `categoria` | Sí | Código de `CATEGORIA` (por ejemplo `EDIFICIO`, `ENTRADA`, `EXTINTOR`, `BIBLIOTECA`) |
| `zona` | Sí | `CAM`, `MOD`, `VAL` |
| `tipo_geometria` | Sí | `PUNTO`, `POLIGONO`, `PENDIENTE` |
| `lat`, `lon` | Si es punto | Grados decimales WGS84 |
| `geometria_wkt` | Si es polígono | WKT en lon lat |
| `referencia_posicion` | Si es punto | `LUGAR`, `ACCESO` (`OBSERVADOR` se rechaza) |
| `elemento_padre` | No | `id_levantamiento` o código del elemento contenedor |
| `piso` | No | Texto |
| `metodo_captura` | Con geometría | `GPS_CELULAR`, `GPS_DEDICADO`, `MEDICION_TERRESTRE` |
| `fuente` | Sí | Código de `FUENTE_DATOS` (`CAMPO` para el equipo) |
| `autor` | Sí | Persona o equipo que capturó |
| `fecha_captura` | Con geometría | `AAAA-MM-DD` o `AAAA-MM-DDTHH:MM` (hora local de la sede) |
| `precision_m` | No | Metros, positiva; **vacía si el dispositivo no la informa** |
| `estado_verificacion` | No | `IMPORTADO` (por defecto), `VERIFICADO` (con evidencia), `RECHAZADO` |
| `unidad`, `funcion_unidad` | No | Código de unidad y función (`DECANATURA`, `OFICINA`, `AULAS`…) |
| `descripcion`, `observaciones` | No | Texto; las observaciones son la evidencia de verificación |

## 4. Carga de datos

### 4.1 Django Admin (registro individual y curaduría)

El admin existente ya cubre el modelo completo:
- elementos con zona, categoría, contenedor, piso, geometría y procedencia;
- unidades y servicios en línea, con validación del modelo.

Se usa para:
- correcciones;
- relaciones con unidades y servicios;
- registros pendientes;
- marcar `VERIFICADO` o `RECHAZADO` con evidencia.

**Limitación:** el widget del admin toma la geometría con clics sobre un mapa base de OpenStreetMap. Eso no conserva una coordenada medida en campo, y digitalizar sobre la teselas convierte el dato en derivado de OSM. Por eso las coordenadas medidas se cargan con el importador.

### 4.2 `import_survey` (lotes de levantamiento)

Se justifica porque el levantamiento produce lotes de filas con metadatos de captura que deben conservarse sin retipeo.

```bash
docker compose exec web python manage.py import_survey levantamiento.csv           # dry-run
docker compose exec web python manage.py import_survey levantamiento.csv --apply   # una transacción
```

- **Dry-run por defecto**: muestra `INSERTAR`, `ACTUALIZAR`, `SIN_CAMBIOS`, `RECHAZADO` (con motivo), `BLOQUEADO` y `PROTEGIDO`.
- **Idempotente**: el identificador de levantamiento es la clave estable, así que reimportar no duplica.
- **Protección**: un elemento `VERIFICADO` no se sobrescribe.
- **Validación previa**: aplica las reglas de la plantilla y luego `SpatialElement.clean()` (tipo según categoría, validez, zona y fuente no bloqueada), ya en el dry-run.
- **Errores**: las filas rechazadas no se escriben; se informan con su motivo para corregir el archivo.
- Reutiliza `importers/plan.py` (el mismo plan/aplicación de UAGRM-1).

### 4.3 Validaciones

| Regla | Dónde |
|---|---|
| Geometría válida, tipo admitido y coherente con la categoría | Modelo (`clean`) + restricciones `CK_ELEMENTO_*` |
| Geometría dentro de su zona (≤10 m); detecta lat/lon invertidos | Modelo (`clean`), nuevo en UAGRM-4 |
| Contenedor en la misma zona | Modelo |
| Fuente bloqueada no admitida; `VERIFICADO` con evidencia | Modelo |
| Punto con `referencia_posicion`; `ACCESO` ⇔ categoría `ENTRADA`; observador rechazado | Importador |
| Método y fecha obligatorios con geometría; precisión positiva o vacía; `PENDIENTE` sin coordenadas | Importador |
| Códigos de zona, categoría, fuente, unidad y contenedor existentes; ids no repetidos | Importador |

## 5. Procedencia

Cada elemento conserva:
- fuente;
- `ID_ORIGEN` (id de levantamiento);
- fecha de captura;
- estado de verificación;
- en observaciones: descripción, método, qué representa el punto, precisión informada o «precisión no informada», autor e id.

La API publica `source`, `attribution`, `verification_status`, `captured_at` y `notes`, y Flutter los muestra en la ficha.

## 6. Actualización del mapa en Flutter

- **«Actualizar datos»**: botón en la barra de búsqueda y entrada en el menú lateral. Vuelve a pedir los seis recursos del catálogo y refresca capas, fichas, búsqueda y listado sin reiniciar la app.
- **Estado de carga**: barra de progreso mientras recarga. Al terminar avisa «Datos actualizados.»; si falla, avisa «… Se mantienen los datos anteriores.» con un botón de reintento.
- **Sin duplicados**: mientras hay una carga en curso, otra llamada se ignora.
- **Selección**: se vuelve a enlazar al registro nuevo con el mismo id; si el registro ya no existe, se descarta.
- **Capas y cámara**: las capas encendidas y el encuadre se conservan.
- **Rutas**: el recorrido se invalida **solo si cambió la red de senderos** (id, tipo, verificación o geometría). Los puntos A/B se conservan para recalcular. Si solo cambian elementos o unidades, la ruta sigue.
- **Ficha de elemento**: además de lo anterior, muestra accesos registrados, fecha de captura y descripción/captura.

## 7. Relación con el motor de rutas

- Destino futuro hacia un edificio: su acceso `ENTRADA` (hijo del edificio) se enviaría como `destination` al endpoint existente. El backend lo ajusta a la red con los mismos límites y estados (`DESTINO_FUERA_DE_RED` si queda a más de `max_snap_m`).
- **No se implementó** «Cómo llegar» hacia un edificio: no hay accesos levantados, y no se navega hacia un polígono ni hacia su centroide.
- `CampusCatalog.entrancesOf` ya resuelve los accesos de un edificio para esa etapa.

## 8. Incidencias de red para verificar en campo

Con `python manage.py check_infrastructure --incidencias <archivo.csv>` (solo lectura; no repara ni mueve senderos) se exportan las incidencias a revisar. El listado actual de DEV está en [`UAGRM4_INCIDENCIAS_RED.csv`](UAGRM4_INCIDENCIAS_RED.csv); sus coordenadas derivan de OpenStreetMap (© colaboradores de OpenStreetMap, ODbL).

| Tipo | Cantidad | Qué verificar |
|---|---|---|
| `CRUCE_SIN_VERTICE` | 1 (senderos 57/59, CAM) | ¿Se pasa de un tramo al otro o hay desnivel? |
| `EXTREMO_CERCANO` | 29 (≤5 m de otro tramo) | ¿El sendero continúa o termina ahí? |
| `COMPONENTE_AISLADA` | 7 (1 CAM, 6 MOD) | ¿Esos tramos se conectan con la red principal? |
| `ESCALERA` | 6 | ¿Hay rampa o recorrido alternativo? |

Siguen pendientes:
- no hay información de accesibilidad (rampas, pendientes, ancho, iluminación) en la fuente;
- la red no conecta CAM, MOD y VAL entre sí.

Las correcciones siguen el procedimiento de UAGRM-3 §15 (fuente, reimportación y verificación), nunca la edición manual de geometrías.

## 9. Pendientes de campo

- **Inventario físico completo**: hoy no hay ningún edificio, entrada, servicio ni extintor geolocalizado. Las 18 facultades siguen «Ubicación pendiente de levantamiento.».
- Accesos de cada edificio (prerrequisito para rutas hacia edificios).
- Verificación de las 43 incidencias de red.
- Prueba en un dispositivo físico: «Actualizar datos» y ficha con datos reales.

## 10. Pruebas

| Suite | Resultado |
|---|---|
| `manage.py test infraestructura poi` | 131 pruebas, OK |
| `manage.py check` / `makemigrations --check --dry-run` | Sin problemas / sin cambios |
| `flutter test` | 63 pruebas, OK |
| `flutter analyze` | 0 errores; los mismos 12 avisos previos (11 deprecaciones de `material.dart` y 1 en `places`) |
| `flutter build apk --debug` | Compila |
| `import_survey` sobre la plantilla vacía en DEV | Dry-run sin filas; no escribe |
| Dispositivo físico | **No ejecutado** |

Nuevas pruebas:
- **Backend** (`tests/test_survey.py`, más una en `test_admin.py`):
  - plantilla;
  - edificio con entrada y unidad, con procedencia;
  - precisión no inventada;
  - registro pendiente;
  - idempotencia y protección de verificados;
  - 11 rechazos con motivo: observador, acceso sin `ENTRADA`, tipo según categoría, lat/lon invertidos, pendiente con coordenadas, método no admitido, verificado sin evidencia, categoría o contenedor desconocidos, precisión negativa, WKT ilegible;
  - ids repetidos; fuente bloqueada;
  - comando dry-run/apply;
  - elemento visible en la API;
  - validación de zona;
  - alta por Django Admin visible en la API con su unidad.
- **Flutter**:
  - recarga con elemento nuevo y selección re-enlazada;
  - selección eliminada;
  - falla que conserva datos;
  - llamadas simultáneas;
  - versión de red;
  - modelo con notas, fecha y accesos;
  - widget: edificio nuevo en mapa y búsqueda, falla con aviso, ruta conservada/invalidada según cambien los senderos.

Todas las filas de prueba son sintéticas y viven solo en la base de pruebas; la base DEV no recibió registros.
