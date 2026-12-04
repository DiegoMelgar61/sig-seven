# W5 — Digitalización, edición de atributos y mantenimiento geográfico autorizado

| Campo | Valor |
|---|---|
| Estado | Implementado y verificado: pruebas automatizadas y recorrido real en Edge headless sobre un entorno aislado |
| Fecha | 2026-12-04 |
| Alcance | Django Admin (configuración del formulario existente), un endpoint de solo lectura (`capacidades/`), visor Web (`web/`). Sin migraciones, sin dependencias nuevas, sin cambios en Flutter ni en la red de senderos |
| Referencias | `SIGSEVEN_WEB_BLUEPRINT.md` (§ mantenimiento W5, decisión W0 «la Web enlaza al Admin»); `SIGSEVEN_W4_CONSULTA_INFRAESTRUCTURA.md`; `ARCHITECTURE_STANDARD.md` §4 bis; `README.md` (contrato de la API) |

W5 demuestra las cuatro operaciones SIG de la consigna (digitalización, edición de atributos, cálculo de superficies y clasificación) con el mantenimiento que ya existía en Django Admin, y conecta ese mantenimiento con el visor Web. No se construyó un editor nuevo: se midió el flujo existente, se corrigieron sus dos brechas concretas y se agregó el acceso autorizado desde la Web.

---

## 1. Estado del mantenimiento anterior a W5

Antes de W5, `backend/infraestructura/admin.py` ya ofrecía:

| Capacidad | Estado previo | Evidencia |
|---|---|---|
| Alta y edición de elementos espaciales (punto o polígono) | Disponible (`SpatialElementAdmin`, `GISModelAdmin`) | `test_admin.py`, `test_gis_operations.py` |
| Validación geográfica única | `SpatialElement.clean()`: tipo de geometría según la categoría, SRID 4326, validez, zona del contenedor, tolerancia de 10 m al predio | `models.py` |
| Procedencia obligatoria | Fuente (FK protegida), `source_ref`, `source_version`, `captured_at`, estado de verificación; fuentes `BLOQUEADA` rechazadas | `models.py` (`provenance_errors`) |
| Protección de OSM | Código, fuente, referencia, versión, fecha y zona de solo lectura; geometría deshabilitada en el formulario | `GeographicCurationForm`, `get_readonly_fields` |
| Verificación con evidencia | `VERIFICADO` exige texto de evidencia, que se agrega a las notas | `GeographicCurationForm.clean()` |
| Senderos | Solo lectura en el Admin (sin alta, cambio ni baja) | `PathAdmin` |
| Auditoría | `LogEntry` estándar del Admin | `django_admin_log` |
| Superficies | Solo en la API (`area_m2`, `area_status`, EPSG:32720) | `services/measure.py` |

Brechas detectadas al medir el flujo (pruebas en rojo antes de implementar):

1. El recuadro de texto de la geometría estaba oculto (`hidden`). La única vía de carga era dibujar sobre el mapa de teselas OSM, y el blueprint (UAGRM-8) no autoriza digitalizar sobre teselas de terceros. No había forma de ingresar coordenadas levantadas en campo.
2. El formulario no mostraba la superficie calculada por PostGIS. Quien editaba no podía comprobar el área sin salir del Admin.
3. El mapa del widget arrancaba en Europa (lon 5, lat 47).
4. La Web no tenía acceso al mantenimiento, y Vite no reenviaba `/static/`, así que el Admin servido por el mismo origen quedaba sin estilos ni scripts.
5. El visor no tenía forma de mostrar cambios guardados sin reiniciarse.

## 2. Decisión Admin frente a editor independiente

**Decisión: Django Admin sigue siendo la única interfaz de mantenimiento.** La Web enlaza a él y no escribe datos.

| Criterio | Django Admin (elegido) | Editor propio en MapLibre |
|---|---|---|
| Autenticación y permisos | Sesión y permisos por modelo de Django, ya probados | Exigiría endpoints de escritura, CSRF, permisos y pruebas nuevas |
| Validación | Reutiliza el `clean()` único del modelo | Riesgo de duplicar reglas en el cliente |
| Auditoría | `LogEntry` incluido | Habría que diseñarla |
| Dibujo | Widget OpenLayers de Django + texto EWKT | Requiere una biblioteca de dibujo nueva (no autorizada) |
| Coste en W5 | Configuración y pruebas | Fase completa |

No se encontró una insuficiencia del Admin que justifique un editor gráfico. Si en el futuro se necesitara, la propuesta mínima sería: endpoints `POST/PATCH` en `/api/infraestructura/elementos/` con `SessionAuthentication` y CSRF, permisos `add/change_spatialelement`, el mismo `full_clean()` del modelo y `LogEntry` explícito. Sus riesgos son la duplicación de validaciones, la superficie de ataque nueva y una dependencia de dibujo con licencia y mantenimiento propios. **No se implementó.**

## 3. Operaciones de digitalización disponibles

| Operación | Cómo se hace | Estado |
|---|---|---|
| Punto nuevo | Admin → «Elementos espaciales» → «Añadir»; categoría de tipo punto (`ENTRADA`, `EXTINTOR`, `PUNTO_ENCUENTRO`) y geometría `SRID=4326;POINT (lon lat)` | Verificado (prueba y navegador) |
| Polígono nuevo | Igual, con categoría de tipo polígono (`EDIFICIO`, `CAMPO_DEPORTIVO`, `JARDIN`, `PARQUEO`) y `SRID=4326;POLYGON ((lon lat, …))` | Verificado (prueba y navegador) |
| Dibujo sobre el mapa | El widget OpenLayers sigue permitiendo dibujar | Disponible, pero **no es el método autorizado**: el fondo son teselas OSM (UAGRM-8). Se usa solo como vista de control |
| Líneas (senderos) | No se editan: `PathAdmin` es de solo lectura | Sin cambios; los 349 senderos de DEV quedan intactos |

Cambios de W5 en el formulario (`CuratedGeometryAdmin.gis_widget_kwargs`):

- `display_raw: True`: el recuadro de texto queda visible. Django lo rotula «Ventana de depuración (valor serializado)»; se agregó un texto de ayuda con el formato correcto.
- Centro inicial en Santa Cruz de la Sierra (`-63.18, -17.78`, zoom 14).

**Formato obligatorio de texto: EWKT con `SRID=4326;`.** El widget interpreta un texto sin SRID (GeoJSON o WKT) en la proyección del mapa, EPSG:3857. Un GeoJSON escrito en grados cae a pocos metros de (0, 0) y la tolerancia de zona lo rechaza: nunca se guarda en un lugar equivocado. La prueba `test_geometry_can_be_entered_as_text_from_field_coordinates` fija los dos comportamientos.

## 4. Edición de atributos

- Nombre, código, piso, contenedor, categoría, notas y procedencia se editan en el mismo formulario.
- En registros OSM, el formulario ignora cualquier cambio de código, fuente, referencia, versión, fecha, zona o geometría, aunque llegue en un POST manipulado. Solo se guardan los atributos editables, como el nombre (prueba `test_manipulated_request_cannot_change_protected_osm_identity_or_geometry`).
- El historial del Admin registra qué campos cambiaron («Modificado Categoría y Nombre.»).

## 5. Clasificación

- Se reutilizan las 27 categorías existentes, sin crear ninguna para la demostración.
- Cada categoría declara `geometry_kind`; `clean()` rechaza un punto en una categoría de polígonos y viceversa.
- La reclasificación (por ejemplo, `CAMPO_DEPORTIVO` → `EDIFICIO`) se refleja en la API (`category`) y en el visor: grupo temático, leyenda, ficha y tabla.

## 6. Validaciones geográficas

Todas viven en el modelo (`SpatialElement.clean()` y restricciones `CK_ELEMENTO_*`) y se probaron desde el Admin:

| Caso | Resultado |
|---|---|
| Polígono autointersectado («moño») | Rechazado: «Geometría inválida: Self-intersection…». **No se corrige en silencio** |
| Punto fuera del predio (más de 10 m) | Rechazado |
| Tipo de geometría distinto al de la categoría | Rechazado |
| Fuente `BLOQUEADA` | Rechazado |
| Código duplicado | Rechazado |
| GeoJSON en grados sin SRID | Rechazado por la tolerancia de zona (ver §3) |

## 7. Cálculo de superficies

- La superficie la calcula siempre PostGIS en EPSG:32720 (`services/measure.with_area`). Las fórmulas no cambiaron.
- **Nuevo en W5:** campo de solo lectura «Superficie (PostGIS, EPSG:32720)» en el formulario, con la misma función que usa la API. Muestra `600,02 m²` con dos decimales, «No aplica» para puntos y «Se calcula al guardar» en el alta.
- La Web muestra el `area_m2` de la API (`600,0 m²` en la ficha) y nunca recalcula superficies.
- El rectángulo de 30 × 20 m de la prueba da 600,00 m² ± 0,01 con coordenadas de precisión completa. El del navegador da 600,016 m² porque sus coordenadas se redondearon a 8 decimales para escribirlas a mano.

## 8. Procedencia

- La fuente es obligatoria y de una lista controlada. Las bloqueadas no se aceptan.
- Los registros nuevos quedan `IMPORTADO`. Pasar a `VERIFICADO` exige evidencia escrita; **ningún registro sintético se marcó como verificado**.
- La ficha y la tabla del visor muestran la fuente y el aviso «Dato importado, sin verificar en campo».
- Para la demostración se usó una fuente que existe **solo en la base aislada**: `SINTETICO_W5`, «Datos sintéticos de demostración W5». Así no se atribuyen datos artificiales al levantamiento de campo del proyecto.

## 9. Autenticación y permisos

- **No hay autenticación nueva.** Se usa la sesión de Django del mismo origen, sin tokens, JWT, OAuth ni segundo inicio de sesión.
- El Admin exige `is_staff` y los permisos por modelo. Se probó:

| Usuario | Admin | Alta | Cambio | Baja | Enlace en la Web |
|---|---|---|---|---|---|
| Anónimo | Redirige al login | — | — | — | No |
| Staff sin permisos | 403 | 403 | 403 | 403 | No |
| Solo `view_spatialelement` | Lista | 403 | 403 (POST) | 403 | No |
| No staff con permisos | Sin acceso | — | — | — | No |
| Editor (`view`, `add`, `change`) | Sí | Sí | Sí | 403 sin `delete` | Sí |

- **Endpoint `GET /api/infraestructura/capacidades/`** (`api/capabilities.py`). Resuelve una brecha concreta: la Web no tenía cómo saber, sin inspeccionar cookies, si debía mostrar el enlace.
  - Solo lectura: POST, PUT, PATCH y DELETE responden 403 o 405.
  - Solo `SessionAuthentication`, para no abrir diálogos de credenciales Basic.
  - `Cache-Control: no-store` y `Vary: Cookie`.
  - Devuelve únicamente `authenticated` y `maintenance {available, admin_url, can_add_element, can_change_element}`, sin nombre de usuario ni otros datos.
  - `available` = activo, staff y con permiso de alta o cambio de elementos.
- **No sustituye a la autorización del Admin.** La Web solo decide si muestra un enlace. Además, solo acepta rutas `/admin/…` del mismo origen (`domain/maintenance.ts`); cualquier otra respuesta deja el mantenimiento cerrado.

## 10. Auditoría

- Cada alta y cambio desde el Admin genera un `LogEntry` con usuario, fecha, objeto y campos modificados. Las pruebas verifican `ADDITION` y `CHANGE`.
- En el navegador, el historial del polígono mostró: «w5_editor · Añadido» y «w5_editor · Modificado Categoría y Nombre.».
- Los intentos rechazados (por validación o permisos) no generan `LogEntry`.

## 11. Integración con SIG-SEVEN Web

| Pieza | Ubicación |
|---|---|
| Lectura de capacidades | `features/campus/data/campus_api.ts` (`maintenance()`) |
| Interpretación segura | `features/campus/domain/maintenance.ts` (`parseMaintenance`, `changeUrl`) |
| Estado | `features/campus/application/useMaintenance.ts` (falla cerrado) |
| Enlace «Mantenimiento SIG» | Encabezado (`App.vue`), visible solo con `available`; abre el Admin en otra pestaña (`target="_blank"`, `rel="noopener"`) |
| «Editar en mantenimiento» | Ficha (`InfoPanel.vue`), solo con `can_change_element`; enlaza a `/admin/infraestructura/spatialelement/{id}/change/` |
| Mismo origen | `vite.config.ts` reenvía `/api`, `/admin` y `/static` al backend en desarrollo y en `preview` |

El código quedó dentro de `features/campus`, porque su capa `data/` agrupa las operaciones de `/api/infraestructura/`. Crear una feature nueva habría exigido modificar `ARCHITECTURE_STANDARD.md` (R16).

## 12. Flujo de actualización

Botón **«Actualizar datos»** en el encabezado. No usa WebSockets ni consultas periódicas, y no recarga la página:

1. Invalida la caché de búsqueda de los otros predios (`useSearch.invalidate`) y la de unidades y servicios (`useRelations.invalidate`).
2. Vuelve a consultar las capacidades: al cerrar la sesión, el enlace desaparece.
3. Vuelve a pedir el predio activo (`useCampusCatalog.refresh`). Mientras llega, se sigue mostrando el catálogo anterior; si falla, se conserva el anterior y aparece el aviso con «Reintentar».
4. La selección se conserva por `{zona, id}`: la ficha, la fila y el resaltado muestran los atributos nuevos. Si el elemento ya no existe, se cierra la ficha y aparece el aviso «El elemento … no existe».
5. La cámara no se mueve al recargar el mismo predio (`CampusMap.vue`); sí se encuadra al cambiar de predio, como en W4.

Las reglas de búsqueda, selección, tabla y Escape de W4 no cambiaron.

## 13. Pruebas aisladas

Todas las escrituras de prueba usan bases aisladas. **Ninguna escribió en DEV.**

**Backend** (`backend/infraestructura/tests/test_maintenance.py`, 19 pruebas, base de pruebas de Django):

| Clase | Qué cubre |
|---|---|
| `AuthorizationTests` | Anónimo, staff sin permisos, solo consulta, editor sin `delete` |
| `DigitizingTests` | Punto y polígono con `LogEntry` y API; área 600 m² en API y Admin; moño; fuera del predio; tipo incorrecto; fuente bloqueada; código duplicado; texto EWKT frente a GeoJSON en grados |
| `AttributeEditingTests` | Reclasificación y renombre con `LogEntry`; protección OSM ante un POST manipulado |
| `CapabilitiesTests` | Anónimo, solo consulta, no staff, editor (contrato exacto y sin datos personales), métodos de escritura rechazados, `no-store` |

**Web** (Vitest, 16 pruebas nuevas y una ampliada):

- `maintenance.test.ts`: acceso abierto o cerrado; rechazo de URL externas, `//host` y `javascript:`; enlace de edición solo con permiso de cambio.
- `campus_api.test.ts`: lectura de `capacidades/`.
- Composables:
  - `refresh` (`useCampusCatalog.test.ts`);
  - `invalidate` (`useSearch.test.ts`, `useRelations.test.ts`), incluida una respuesta anterior que no pisa el estado nuevo;
  - `useMaintenance.test.ts`: solo publica la consulta más reciente y falla cerrado.
- `CampusMap.test.ts`: recargar el mismo predio no reencuadra la cámara; cambiar de predio sí.
- `App.test.ts`: sin permisos no hay enlaces; con permisos, enlace al Admin y edición en la ficha; solo alta, sin enlace de edición; un fallo de capacidades no afecta al visor; actualizar conserva la selección y no reencuadra; un fallo al actualizar conserva catálogo y ficha con «Reintentar»; un elemento borrado se avisa.
- DEV (solo lectura, `SIG_DEV_API`): capacidades sin sesión cerradas, con `no-store`, y POST rechazado sin tocar datos.

**Resultados** (ejecutados y aprobados):

| Comando | Resultado |
|---|---|
| `manage.py test` | 191 pruebas, OK (1 omitida previa) |
| `manage.py test infraestructura` | 138 pruebas, OK |
| `manage.py check` | Sin problemas |
| `makemigrations --check --dry-run` | No changes detected |
| `npm run typecheck` | Sin errores |
| `npm run test` | 180 aprobadas, 9 omitidas (DEV) |
| DEV con `SIG_DEV_API` | 9 de 9 |
| `npm run build` | Correcto (aviso de tamaño de chunk ya conocido) |

Una revisión independiente de contexto fresco no encontró defectos críticos. Se corrigieron sus hallazgos válidos: carreras en `invalidate` y en las capacidades, unidades y servicios vacíos durante la actualización, y pruebas débiles. Una prueba de mutación confirmó que cada prueba nueva falla si se elimina la lógica que protege.

## 14. Validación en navegador

Entorno aislado, creado y eliminado durante la validación:

- Base temporal `sigseven_w5_aislado` en el mismo servidor PostGIS, migrada desde cero.
- Datos copiados de DEV por lectura (`dumpdata`): sede, 3 zonas, 27 categorías, 4 fuentes y los 265 elementos públicos. No se copiaron usuarios, sesiones, senderos, unidades ni servicios.
- Fuente `SINTETICO_W5` y usuarios temporales `w5_editor` y `w5_consulta`, con contraseñas aleatorias que no se reutilizaron ni se registraron.
- Backend temporal en el puerto 8001 y Vite en 5173 con `SIG_BACKEND_ORIGIN`.

Recorrido en Edge headless vía CDP, con inicio de sesión real en el formulario del Admin (sin saltar la autenticación):

| # | Paso | Resultado observado |
|---|---|---|
| 1 | Visor anónimo | Sin enlace; `capacidades` cerrado |
| 2–3 | Login `w5_consulta`; alta de elemento | Índice del Admin visible; alta → **403** |
| 4 | Visor con sesión de consulta | `authenticated: true`, sin enlace |
| 5 | Login `w5_editor`; visor | Enlace «Mantenimiento SIG» → `/admin/infraestructura/spatialelement/`; búsqueda «W5 DEMO» sin resultados |
| 6 | Alta de punto (categoría Entrada, fuente `SINTETICO_W5`, EWKT escrito en el recuadro visible) | Guardado (id 266); superficie «No aplica» |
| 7 | Alta de polígono 30 × 20 m (Campo deportivo) | Guardado (id 267); «Superficie (PostGIS, EPSG:32720): 600,02 m²» |
| 8 | Reclasificación a Edificio y cambio de nombre | Guardado; área igual |
| 9 | Polígono autointersectado | «Geometría inválida: Self-intersection…»; no se guardó |
| 10 | Elemento OSM 264 | 7 campos de solo lectura; geometría protegida (ver §15) |
| 11 | Historial del polígono | Añadido + Modificado «Categoría y Nombre» por `w5_editor` |
| 12 | Visor (abierto desde el paso 5) → «Actualizar datos» → buscar «W5 DEMO» | 2 resultados. Ficha: «Bloque sintético reclasificado», Edificio, **600,0 m²**, fuente `SINTETICO_W5`, «sin verificar», enlace de edición. **Sin recarga de página** |
| 13 | Tabla | Fila 267 seleccionada: Edificio · Polígono · 600 · Importado · `SINTETICO_W5` |
| 14 | Logout → «Actualizar datos» | El enlace desaparece |

- La API del entorno aislado confirmó `EDIFICIO`, `area_m2` 600,016 y `AVAILABLE` para el id 267, y `UNAVAILABLE` para el punto.
- `django_admin_log` del entorno aislado registró 3 entradas: 2 altas y 1 cambio.
- `vite preview` (build de producción) sirvió `/`, `capacidades/`, `/admin/login/` y `/static/…` con 200, comprobado con solicitudes HTTP, no con navegador.
- Las capturas y `results.json` quedaron en el scratchpad de la sesión; no se versionan.

**Limpieza:** se eliminaron solo la base `sigseven_w5_aislado`, el contenedor temporal, las credenciales y los procesos iniciados para la prueba. La huella de DEV (20 consultas de W1) es idéntica antes y después: 3 zonas, 265 elementos, 349 senderos, unidades y servicios, procedencia y verificación sin cambios, 1 usuario y 0 `LogEntry`.

## 15. Limitaciones

- **Proyección del texto.** Las coordenadas nuevas deben escribirse en EWKT con `SRID=4326;`. Las geometrías existentes se muestran en el recuadro como GeoJSON en EPSG:3857, que es poco legible. Un widget que muestre grados exigiría cambiar el JavaScript del widget de Django; no se hizo.
- **Recuadro editable en OSM.** En elementos OSM el recuadro sigue siendo editable porque la plantilla de Django no propaga `disabled`. El servidor ignora el cambio (probado) y el texto de ayuda lo advierte.
- **Dependencias externas del Admin.** El widget carga OpenLayers desde `cdn.jsdelivr.net` y teselas OSM. Sin Internet, el mapa no se dibuja, pero la carga por texto funciona.
- **Brechas del modelo, documentadas y sin cambios** (requieren decisión y, en algunos casos, migración):
  - un usuario con `delete_spatialelement` puede borrar elementos OSM;
  - un alta nueva puede declarar la fuente OSM y digitalizar su geometría;
  - `VERIFICADO` se acepta con evidencia solo textual.
- **Actualización manual.**
  - «Actualizar datos» no recarga zonas ni categorías; los cambios de esos catálogos requieren recargar la página.
  - Tras iniciar sesión en el Admin, el enlace «Mantenimiento SIG» aparece al pulsar «Actualizar datos» o al recargar.
- **Alcance del widget.** `display_raw` y el centro inicial se aplican a todos los formularios geográficos curados (`CuratedGeometryAdmin`), incluido el de zonas; el de senderos sigue siendo de solo lectura.
- **Sin validación física.** Ningún dato de infraestructura está verificado en campo. Los registros de la demostración fueron sintéticos y solo existieron en la base aislada.
- **Pendientes heredados:**
  - `web/.env.example` sigue bloqueado por permisos de archivos `.env*`;
  - `npm audit` informa avisos moderados (no se ejecutó `audit fix --force`);
  - `web/scripts/` está pendiente de regularización documental en `ARCHITECTURE_STANDARD.md` (requiere autorización según R16);
  - falta la validación física de la infraestructura universitaria.

## 16. Matriz de cumplimiento académico

| Operación de la consigna | Cómo se cumple | Evidencia | Estado |
|---|---|---|---|
| Digitalización de puntos | Admin, EWKT `POINT` con validación de categoría y zona | `test_point_is_digitized_with_provenance_audit_and_reaches_the_api`; navegador, paso 6 | Cumplido (técnico, aislado) |
| Digitalización de polígonos | Admin, EWKT `POLYGON`; geometría inválida rechazada | Pruebas de polígono y moño; navegador, pasos 7 y 9 | Cumplido (técnico, aislado) |
| Edición de atributos | Formulario del Admin; campos OSM protegidos; `LogEntry` | `AttributeEditingTests`; navegador, pasos 8, 10 y 11 | Cumplido |
| Cálculo de superficies | PostGIS, EPSG:32720; mismo valor en Admin, API y Web | Pruebas de 600 m² y 120 m²; navegador, pasos 7 y 12 | Cumplido |
| Clasificación | Categorías existentes con `geometry_kind`; reclasificación visible en el visor | Pruebas de reclasificación; navegador, pasos 8 y 12–13 | Cumplido |
| Integración con el visor | Enlace autorizado, «Actualizar datos», búsqueda, ficha y tabla | `App.test.ts` W5; navegador, pasos 5 y 12–14 | Cumplido |
| Datos reales verificados en campo | — | — | **Pendiente** (no existen todavía) |

## 17. Preparación para W6

- El contrato de lectura que consume Mobile no cambió: solo se agregó `capacidades/`, que Mobile no necesita.
- Flutter no se modificó.
- El mantenimiento sigue centralizado en el Admin. Cualquier dato curado allí llega a Web y Mobile por la misma API.
- Para W6 queda disponible la misma regla de actualización explícita: volver a pedir el catálogo y conservar la selección por id.
- No se comenzó W6.

---

## Guion de demostración

### A. Demostración técnica (entorno aislado)

1. Crear una base temporal, migrarla y cargar la referencia pública de DEV por lectura. Pasos de ejemplo, sin credenciales:
   - `createdb … sigseven_demo` y `CREATE EXTENSION postgis`;
   - `docker compose run --rm -e POSTGRES_DB=sigseven_demo web python manage.py migrate`;
   - `docker compose exec web python manage.py dumpdata infraestructura.Campus infraestructura.Zone infraestructura.Category infraestructura.DataSource infraestructura.SpatialElement > referencia.json` (lectura de DEV);
   - `loaddata` sobre la base temporal.
2. Crear en la base temporal una fuente «datos sintéticos» y dos usuarios staff: editor (`view/add/change_spatialelement` y `view_category/zone/datasource`) y consulta (`view_spatialelement`).
3. Levantar el backend temporal: `docker compose run --rm -p 127.0.0.1:8001:8000 -e POSTGRES_DB=sigseven_demo web python manage.py runserver 0.0.0.0:8000`.
4. En `web/`, ejecutar `SIG_BACKEND_ORIGIN=http://127.0.0.1:8001 npm run dev` y abrir `http://127.0.0.1:5173/?campus=MOD`.
5. Iniciar sesión en `/admin/` como editor y comprobar que aparece «Mantenimiento SIG».
6. Añadir un punto (Entrada) y un polígono (Campo deportivo) escribiendo `SRID=4326;…` en el recuadro, y mostrar la superficie PostGIS.
7. Reclasificar el polígono, probar un moño inválido y abrir el historial.
8. En el visor ya abierto: «Actualizar datos», buscar, seleccionar, y revisar la ficha y la tabla (superficie, categoría y procedencia).
9. Cerrar la sesión, pulsar «Actualizar datos» y comprobar que el enlace desaparece.
10. Eliminar solo la base y el contenedor temporales, y comparar la huella de DEV.

### B. Datos reales provisionales (DEV)

- Consulta en el visor de los 265 elementos importados (OSM y consigna), con superficie, categoría y la advertencia «sin verificar».
- No se hacen escrituras de demostración en DEV.

### C. Datos verificados en campo

- **No existen todavía.** Cuando existan, se cargarán por el Admin con la fuente `CAMPO`, coordenadas EWKT medidas y evidencia para `VERIFICADO`.
