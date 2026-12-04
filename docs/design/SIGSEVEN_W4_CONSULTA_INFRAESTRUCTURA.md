# W4 — Consulta geográfica, búsqueda, metadatos y tabla de infraestructura

| Campo | Valor |
|---|---|
| Estado | Implementado y verificado en navegador (Edge headless con WebGL por SwiftShader), en Vite y en el build de producción |
| Fecha | 2026-12-04 |
| Alcance | `web/` solamente. Sin cambios en backend, PostgreSQL, Flutter, OCR, DINOv2, rutas ni estándares |
| Referencias | `SIGSEVEN_WEB_BLUEPRINT.md` (§13 distribución, §18 textos, §19 tabla); `SIGSEVEN_W3_CARTOGRAFIA_TEMATICA.md`; `ARCHITECTURE_STANDARD.md` §4 bis |

El visor temático de W3 pasa a ser un visor de consulta. El usuario selecciona un elemento desde el mapa, el buscador, la tabla o un enlace, y ve el mismo elemento resaltado y encuadrado, con su ficha completa y su fila en la tabla SIG. No hay endpoints nuevos ni dependencias nuevas.

---

## 1. Arquitectura implementada

| Capa | Archivo | Responsabilidad |
|---|---|---|
| domain | `domain/models.ts` | `SpatialElement` suma `areaStatus`, `parent`, `floor`, `capturedAt` y `notes`, leídos de la API |
| domain | `domain/relations.ts` (nuevo) | Unidades y servicios: parseo de páginas DRF y vínculo por `element_id` explícito (`unitsOf`, `servicesOf`) |
| domain | `domain/search.ts` (nuevo) | Normalización de texto (mayúsculas, tildes y espacios), coincidencia por palabras y puntaje |
| domain | `domain/format.ts` (nuevo) | Formato de superficie, hectáreas, coordenadas y fecha; etiquetas de códigos del backend |
| domain | `domain/attribute_table.ts` (nuevo) | Filtros, árbol de categorías con conteo por rama, orden con nulos al final y totales |
| domain | `domain/labels.ts` | `isUnnamed`: registros sin nombre propio (vacío, referencia OSM o «sin nombre») |
| data | `data/campus_api.ts` | `units()` → `GET unidades/`; `services(zone)` → `GET servicios/?zona=` (endpoints existentes) |
| application | `application/useSelection.ts` (nuevo) | Única fuente de verdad de la selección, URL `elemento`, selección pendiente entre predios |
| application | `application/useRelations.ts` (nuevo) | Caché en memoria de unidades (una vez) y servicios (una vez por predio), con estado por sección |
| application | `application/useSearch.ts` (nuevo) | Búsqueda en el campus activo o en todos; descarga única y secuencial de otros catálogos |
| application | `application/useCampusCatalog.ts` | `browserUrlState(param)` admite otro parámetro y `remove()` |
| presentation | `presentation/InfoPanel.vue` (nuevo) | Ficha de siete secciones; sin HTTP propio |
| presentation | `presentation/SearchBox.vue` (nuevo) | Combobox ARIA del encabezado |
| presentation | `presentation/AttributeTable.vue` (nuevo) | Tabla SIG plegable en HTML simple |
| presentation/map | `map/layers.ts` | Fuente y capas de selección; lista de capas seleccionables |
| presentation/map | `map/camera.ts` | `frameElement`: encuadre de un elemento sin tocar el cálculo de límites del campus |
| presentation/map | `map/CampusMap.vue` | Clic, cursor, resaltado y encuadre a pedido |
| raíz | `App.vue`, `main.ts` | Composición y cableado; restauración del enlace después de cargar el predio |

Se respetan las reglas de dependencia de §4 bis: `domain/` no importa Vue ni MapLibre, y `CampusMap.vue` sigue siendo el único que importa `maplibre-gl` en tiempo de ejecución.

## 2. Estado compartido

`main.ts` crea una sola instancia de cada estado y se las pasa a `App`:

- `useCampusCatalog` (W2): predio activo, zonas, sedes y categorías.
- `useSelection`: qué elemento está elegido.
- `useRelations`: unidades y servicios cargados.
- `useSearch`: consulta, alcance y caché de catálogos.

No se usa Pinia. Los filtros de la tabla viven en `App.vue` junto a la visibilidad de capas (`useMapLayers`, W3), porque ficha y tabla los necesitan a la vez.

## 3. Selección

- La selección es `{zone, id}`. Los atributos se resuelven siempre desde el catálogo vigente (`element` es un `computed`) y nunca se copian.
- Se elige desde el mapa, la búsqueda, la tabla o la URL (`origin`). Cualquier origen actualiza a la vez el resaltado, el encuadre, la ficha, la fila de la tabla y la URL `?campus=MOD&elemento=ID` (`replaceState`).
- `frameToken` aumenta con cada selección explícita y con «Ver en el mapa». El mapa encuadra solo cuando cambia, nunca por su cuenta.
- **Cambio de campus**: se descarta una selección de otro predio. Una selección pendiente de otro campus se aplica solo si llega el catálogo de ese campus; si llega otro antes (respuesta tardía), se descarta.
- **Enlace directo**: primero se carga el predio y después se valida el id contra su catálogo.
  - Un id inexistente, no decimal (`1e1`, `0x2` y `2.0` se rechazan) o de otro predio muestra «El elemento «ID» no existe en <predio>. No se muestra ninguna ficha.», con «Cerrar aviso», y se quita de la URL.
  - Si el predio no pudo cargarse, el id no se evalúa; el aviso del campus ya informa del problema.
- **Cerrar** (✕ o Escape) limpia la selección y la URL sin recargar la página. El foco vuelve al control que abrió la ficha o, si ya no existe, al buscador.
- **Escape**:
  - en el buscador con la lista abierta, cierra solo la lista;
  - dentro de los filtros de la tabla, pertenece al control;
  - en cualquier otro lugar, cierra la ficha.
- **Fallo al cambiar de predio**: si la carga del predio de un resultado de otro campus falla, la selección queda pendiente. «Reintentar» carga ese predio y completa la misma selección. Elegir otro predio la descarta.

## 4. Interacción cartográfica

- El clic usa `queryRenderedFeatures` sobre las capas seleccionables: áreas de suelo, edificaciones, líneas, puntos y etiquetas. Senderos y vías no se seleccionan.
- La prioridad es la del orden de dibujo: gana el elemento visible más alto. Como las capas ocultas no se dibujan, no se pueden elegir por accidente.
- Al pasar sobre un elemento seleccionable, el cursor cambia a mano.
- Un clic en zona vacía no cambia nada; la ficha se cierra solo con ✕ o Escape.
- Seleccionar no recrea el mapa ni recarga las fuentes del catálogo.

## 5. Resaltado

- Usa una fuente propia (`selection`) con cuatro capas, en color `#FF8F00`:
  - `selection-fill`: relleno tenue;
  - `selection-casing`: borde blanco;
  - `selection-line`: contorno;
  - `selection-point`: círculo.
- Cubre todas las partes de un MultiPolygon, las líneas y los puntos.
- Las capas de selección no reciben los filtros de `LayerVisibility`. Por eso, un elemento de categoría oculta elegido desde la búsqueda o un enlace se resalta igual, el filtro se mantiene y la ficha lo avisa: «Su categoría está oculta en el mapa: se muestra solo el resaltado de este elemento».
- Un elemento sin geometría vacía la fuente de selección.

## 6. Encuadre

`frameElement` (en `camera.ts`) encuadra un elemento sin modificar el algoritmo de límites del campus:

- **Polígono y MultiPolygon**: `fitBounds` sobre la extensión de todas las partes, con un margen proporcional al contenedor (hasta 15 % por lado) y zoom máximo 19.
- **Punto**: `easeTo` al punto, con zoom 18,5.
- **Sin geometría**: no hay movimiento de cámara.
- Antes de encuadrar se espera un cuadro y se llama a `resize()`, para que el cálculo use el tamaño del mapa con la ficha ya abierta. Luego se reaplican los límites del campus con la función de W2.
- Con `prefers-reduced-motion` el encuadre es instantáneo.
- «Ver campus completo» (W2) se conserva y no quita la selección.

## 7. Ficha alfanumérica

`InfoPanel.vue` tiene siete secciones con encabezados accesibles:

| # | Sección | Contenido |
|---|---|---|
| 1 | Identificación | Nombre registrado, código, id de registro, tipo |
| 2 | Clasificación | Categoría (nombre y código), categoría padre, grupo temático |
| 3 | Ubicación académica | Campus, sede, elemento contenedor (resuelto por código en el catálogo), piso |
| 4 | Datos geográficos | Geometría (MultiPolygon con número de partes), superficie, estado de la superficie, coordenadas lat/lon separadas para puntos |
| 5 | Relaciones institucionales | Unidades vinculadas, tipo y función |
| 6 | Servicios | Categoría; horario solo si está registrado |
| 7 | Procedencia y verificación | Fuente, atribución, verificación, fecha de captura; en «Datos técnicos» (desplegable): ID y versión de origen, extensión y observaciones |

Reglas de la ficha:

- Nunca se inventa un dato: lo ausente se muestra como «No registrado», «No disponible» o «No aplica (elemento puntual)».
- Un registro `IMPORTADO` nunca se presenta como verificado. Se muestra «Dato importado, sin verificar en campo (fuente: …)» y la etiqueta del backend «Importado (sin verificar)».
- **Registros sin nombre propio**: el título es neutro (por ejemplo, «Edificio sin nombre registrado»). Se avisa «Pendiente de identificación» y el nombre registrado queda visible en la sección 1.
- **Sin geometría**: se avisa «Ubicación pendiente de levantamiento» y el botón «Ver en el mapa» queda deshabilitado.

## 8. Relaciones institucionales

- **Origen**: se reutiliza `GET /api/infraestructura/unidades/`. Son 18 unidades en una sola página, y cada una trae sus `locations` con `element_id`.
- **Vínculo**: solo por `element_id` explícito, nunca por cercanía ni por nombre.
- **Etiquetas**: el tipo de unidad y la función usan las etiquetas de `backend/infraestructura/models.py`.
- **Carga**: se pide una sola vez, la primera vez que se abre una ficha. El resultado queda en memoria.
- **Fallos**: un fallo solo afecta a su sección, que muestra «No se pudieron cargar las unidades vinculadas» y un botón «Reintentar». El mapa, la tabla y las demás secciones siguen funcionando.
- **No se usa** el endpoint de detalle `/elementos/{id}/`, porque el listado ya trae los mismos campos.

## 9. Servicios

- **Origen**: se reutiliza `GET /api/infraestructura/servicios/?zona=`. Se pide una vez por predio y se filtra por zona en el cliente como defensa.
- **Vínculo**: por `element_id`.
- **Horario**: se muestra solo si existe. En DEV ningún servicio tiene horario.
- **Datos en DEV**: CAM tiene 2 sanitarios (elementos 141 y 147), MOD tiene 1 parqueo (elemento 169) y VAL no tiene servicios.

## 10. Búsqueda

`SearchBox.vue` está en el encabezado y funciona como combobox ARIA:

- **Teclado**: las flechas recorren los resultados, Enter elige y Escape cierra primero la lista. Ese Escape no cierra la ficha.
- **Qué busca**: nombre, código, código de categoría, nombre de categoría y nombre de la categoría padre.
- **Normalización**: no distingue mayúsculas ni tildes, y colapsa espacios. «modulo 243» encuentra «Módulo 243».
- **Coincidencia**: deben coincidir todas las palabras.
- **Orden**: primero código exacto, luego nombre exacto, nombre que empieza por la consulta, nombre que la contiene y, por último, el resto. A igual puntaje, nombre en orden natural.
- **Cada resultado muestra**: nombre (o un nombre neutro si no tiene nombre propio), código, categoría y campus, con «Sin ubicación» si no tiene geometría.
- **Límite**: hasta 20 resultados, con aviso si hay más.
- **Sin coincidencias**: «Sin resultados para «…»».

## 11. Consulta entre campus

- **Carga**: al marcar «Buscar en todos los campus» y escribir, se descargan los catálogos de los demás predios con geometría.
  - Se descargan una sola vez (no por tecla), de a uno, y quedan en caché.
  - Se reutiliza `api.catalog`; no hay endpoint nuevo.
- **Cancelación**: desmarcar la opción cancela la carga en curso (`AbortController`) y no publica resultados tardíos.
- **Fallos**: un predio que falla se informa («No se pudieron cargar N campus» y «Reintentar»), y los demás resultados se conservan. El aviso solo aparece con la opción marcada y se descarta al desmarcarla.
- **Caché**: un predio que ya está en caché, por ejemplo porque el usuario cambió de campus durante la carga, no se vuelve a pedir.
- **Etiquetas**: un resultado de otro predio dice «Ver en <predio>».
- **Al elegir uno**:
  1. se cambia de campus con el flujo normal de W2;
  2. se espera su catálogo;
  3. se selecciona, se encuadra y se abre la ficha.
- **Sin mezcla**: los catálogos ajenos nunca se dibujan; el mapa solo muestra el predio activo.

## 12. Tabla SIG

`AttributeTable.vue` es una franja inferior plegada por defecto que muestra «N de M elementos». Al expandirse ocupa el 40 % de la altura (45 % en pantallas angostas). Está hecha en HTML simple, sin biblioteca.

- **Columnas por defecto**: Código, Nombre, Categoría, Geometría, Superficie m², Verificación y Fuente.
- **Columnas opcionales** (menú «Columnas»): Categoría padre, Contenedor, Piso, Fecha de captura e ID de origen.
- **Encabezados**: son botones de orden con `aria-sort` y encabezado fijo.
- **Cuerpo**: solo existe con la tabla expandida. Plegada no genera filas, y cada celda se formatea una sola vez por cambio de filas, orden o columnas.
- **Filas**: hay un solo punto de tabulación (la fila seleccionada o la primera). Las flechas arriba y abajo recorren las demás, y la fila se selecciona con clic, Enter o Espacio. Una celda vacía dice «Sin dato».
- **Sincronización bidireccional sin bucles**:
  - la fila solo emite el id;
  - la tabla nunca modifica la selección por su cuenta;
  - si la tabla está abierta, desplaza la fila seleccionada a la vista;
  - si está plegada, no se abre sola.

## 13. Filtros y ordenamiento

**Filtros**:

| Filtro | Comportamiento |
|---|---|
| Texto | Misma normalización que el buscador |
| Categoría | Árbol completo del backend, con conteo por rama en el predio; elegir una categoría incluye sus subcategorías. Incluye «Otras categorías» si hay códigos desconocidos |
| Verificación | Todas, verificados o sin verificar |
| Geometría | Todas, con ubicación o sin ubicación |
| Capas | Se reutiliza `LayerVisibility` (W3): lo oculto en el mapa no se lista |

- Se informa «N elementos de capas ocultas en el mapa no se listan» junto con «Mostrar todas las capas».
- Si el elemento seleccionado queda fuera por los filtros, lo avisan tanto la tabla como la ficha.
- **Estados vacíos**:
  - «Ningún elemento cumple los filtros», con «Limpiar filtros»;
  - «Categoría definida, sin registros en <predio>», cuando la categoría elegida no tiene elementos en ese predio.
- Los filtros de la tabla se conservan al cambiar de campus.

**Ordenamiento**:

- Los números se ordenan como números.
- Los vacíos y nulos van siempre al final, en ambos sentidos.
- Los empates se resuelven por id, para que el orden sea estable.

## 14. Superficies

- La superficie proviene solo de la API: `area_m2` cuando `area_status = AVAILABLE`. No se recalcula y un nulo no se convierte en 0.
- Un punto no tiene superficie («No aplica»).
- La ficha agrega hectáreas desde 1 000 m².
- **Totales de la tabla** (solo filas filtradas):
  - elementos del predio;
  - filas filtradas;
  - filas con superficie y cuántas quedan fuera de la suma;
  - «Suma de superficies de elementos filtrados», que puede incluir superposiciones y no es el área del predio. Si ninguna fila tiene superficie, dice «Sin superficies registradas», nunca «0 m²».
- El área del campus del encabezado sigue saliendo de la geometría de la zona (W2).
- **Valores en DEV con todo visible**:

| Predio | Con superficie | Sin superficie | Suma |
|---|---|---|---|
| MOD | 138 | 28 | 104.653,3 m² |
| CAM | 65 | 12 | 42.075,1 m² |
| VAL | 21 | 1 | 24.562,0 m² |

## 15. Responsive

| Ancho | Distribución |
|---|---|
| ≥ 1200 px | Encabezado (marca, selector, búsqueda, estado). Capas a la izquierda, mapa al centro, ficha de 340 px a la derecha y tabla abajo |
| < 1200 px | La ficha pasa debajo del mapa como cajón desplazable de hasta 45 % de la altura |
| ≤ 720 px | El panel de capas es un cajón (W3); la tabla expandida ocupa 45 % de la altura y se desplaza en horizontal |

- El corte de la ficha está en 1200 px y no en 1024 px. A 1024 px, una ficha lateral dejaba el mapa en 383 px de ancho; apilada, el mapa conserva 723 px.
- Validado a 1280 × 800, 1024 × 768 y 420 × 820, sin desplazamiento horizontal de la página.

## 16. Pruebas automatizadas

Vitest, con 25 archivos y 172 pruebas: 164 corren siempre y 8 son de integración DEV que requieren `SIG_DEV_API`. Con DEV disponible pasan las 172. Las pruebas de W2 y W3 se conservan y siguen pasando.

| Ámbito | Archivo | Qué cubre |
|---|---|---|
| Selección | `application/useSelection.test.ts` | Mapa, tabla y búsqueda; re-encuadre; limpiar; id inexistente; URL válida, inválida y de otro predio; URL sin predio; cambio de campus; selección pendiente entre predios; respuesta tardía |
| Relaciones | `application/useRelations.test.ts` | Carga única; servicios por predio; error y reintento por sección |
| Búsqueda | `application/useSearch.test.ts`, `domain/search.test.ts` | Tildes, mayúsculas, espacios, código, categoría y categoría padre; sin resultados; otros campus una sola vez; cancelación; fallo, reintento y descarte del aviso |
| Tabla | `domain/attribute_table.test.ts`, `presentation/AttributeTable.test.ts` | Filtros por rama, verificación, geometría y texto; `LayerVisibility`; orden numérico con nulos al final; totales y suma sin superficies; árbol de categorías; sin filas mientras está plegada; columnas; `aria-sort`; tabindex único y flechas; estados vacíos |
| Ficha | `presentation/InfoPanel.test.ts` | Siete secciones; Módulo 243; punto; sin nombre; datos ausentes; unidades y servicios; errores secundarios; avisos |
| Mapa | `presentation/map/CampusMap.test.ts` | Clic con prioridad y capas seleccionables; cursor; resaltado sin recargar ni recrear el mapa; categoría oculta; Polygon, MultiPolygon y Point; sin geometría; sin re-encuadre forzado; límites del campus conservados |
| Integración | `App.test.ts` | Flujo completo con estados reales: mapa → ficha, fila y URL; ✕ y Escape (también desde el buscador); Escape en un filtro de la tabla; devolución del foco; enlaces y aviso descartable; búsqueda por teclado; tabla → ficha; categoría oculta; fallo de unidades; cambio de campus; resultado de otro predio; desplazamiento de la fila |
| Formato | `domain/format.test.ts`, `domain/relations.test.ts`, `domain/labels.test.ts` | Unidades, fechas en hora de Bolivia, etiquetas del backend, vínculos explícitos, registros sin nombre |
| DEV | `dev/dev_catalog.test.ts` | Ver el detalle a continuación |

Detalle de las pruebas DEV:

- CAM 77, MOD 166 y VAL 22 elementos.
- Módulo 243 se encuentra con «modulo 243»: id 41 y 991,85 m².
- El elemento 187 no tiene nombre propio y mide 248,165 m².
- Los puntos no tienen superficie y los totales no convierten nulos en 0.
- Hay categorías definidas sin registros.
- Unidades (18) y servicios por predio, sin mezclar predios.

Validaciones técnicas, todas ejecutadas y aprobadas:

- `npm ci`
- `npm run typecheck`
- `npm run test`
- `npm run build`
- el conjunto DEV con `SIG_DEV_API`

No se agregaron dependencias.

## 17. Validación en navegador

Antes del commit, una revisión con contexto fresco (solo lectura) no encontró bloqueos. Se corrigieron sus hallazgos de los puntos 12, 13 y 14 y del Escape descritos arriba. No se aplicaron tres sugerencias:

- **No re-encuadrar al hacer clic en el mapa**: la especificación pide encuadrar desde cualquier origen.
- **Limitar `queryRenderedFeatures` al mover el puntero**: no hay un problema de rendimiento medido.
- **Descartar la selección pendiente tras un fallo**: el comportamiento actual es intencional (ver §3).

El recorrido se repitió completo después de las correcciones.

Se usó Edge headless con WebGL (SwiftShader), sin dependencias, mediante CDP. El recorrido se ejecutó contra Vite (`:5173`) y contra el build de producción (`vite preview`, `:4173`), con los mismos resultados.

| # | Paso | Resultado |
|---|---|---|
| 1–2 | Abrir y elegir MOD | 166 elementos, tabla plegada, sin ficha |
| 3–7 | Buscar «modulo 243», flecha y Enter | Ficha de Módulo 243 (991,9 m², importado), resaltado naranja visible, encuadre al edificio, URL `?campus=MOD&elemento=41` |
| — | «Ver campus completo» y «Ver en el mapa» | La selección se conserva; el segundo vuelve a encuadrar |
| — | ✕ y clic en el mapa | El cursor es una mano sobre el edificio y el clic lo vuelve a seleccionar (origen mapa) |
| 8–9 | Expandir la tabla | Fila 41 marcada y visible |
| 10–11 | Ordenar por superficie y elegir la primera fila | Ficha, resaltado, encuadre, fila y URL cambian a la vez (elemento 27, sin nombre propio) |
| — | Filtrar por Deporte | 8 filas y totales recalculados |
| 12–14 | Ocultar Edificación y buscar Módulo 243 | Filtro conservado, resaltado independiente visible y avisos en ficha y tabla |
| 15–16 | Cambiar a CAM | No queda la ficha de MOD |
| 17–18 | Buscar en todos los campus y elegir un resultado de VAL | Cambia de predio y abre la ficha del elemento de VAL |
| — | Escape (foco en el buscador, con la lista cerrada) | Cierra la ficha y limpia la URL |
| 19–20 | Enlace `?campus=MOD&elemento=41` | La página se reconstruye con predio, ficha, resaltado y encuadre |
| — | Enlaces `elemento=99999` y `?campus=CAM&elemento=41` | Aviso sin ficha y sin datos cruzados |
| — | 1024 px y 420 px, con ficha y tabla | Ficha apilada; tabla con desplazamiento horizontal (952/338 px); sin desbordes |
| — | Sin geometría (respuesta interceptada) | Ficha con «Ubicación pendiente de levantamiento», «Ver en el mapa» deshabilitado y cámara sin moverse |
| — | Error recuperable (unidades interceptadas) | Solo la sección muestra el error; «Reintentar» carga la unidad |

- **Consola**: sin errores propios. La única entrada de error es el `ERR_CONNECTION_REFUSED` provocado a propósito al interceptar las unidades.
- **Red**: sin solicitudes externas y sin respuestas HTTP con error.
- **Glifos locales de W3**: 13 respuestas, todas 200.
- **Intercepción**: los casos sin geometría y de error recuperable se simularon con CDP `Fetch`, sin tocar la base de datos.

## 18. Limitaciones

- **Elementos sin geometría**: DEV no tiene ninguno, por eso ese caso se validó interceptando la respuesta.
- **Campos sin uso en DEV**: piso y horario de servicios están vacíos en todos los registros. La ficha muestra «No registrado» y la tabla, «Sin dato».
- **Datos sin verificar**: todos los elementos son `IMPORTADO`; el filtro «Verificados» devuelve hoy 0 filas.
- **Elemento contenedor**: se resuelve solo dentro del predio activo, por código del padre.
- **Clic en zona vacía**: no cierra la ficha (decisión explícita, para evitar cierres accidentales al desplazar el mapa).
- **Selección por mapa**: solo cubre lo dibujado; un elemento de categoría oculta se elige desde la búsqueda, la tabla (tras mostrar sus capas) o un enlace.
- **Tamaño del paquete**: el aviso de fragmento mayor de 500 kB (MapLibre) se hereda de W2. No se optimizó, por estar fuera de alcance.

### Pendientes heredados

- `web/.env.example` sigue bloqueado por permisos de archivos `.env*`. No se intentó evadir la restricción.
- `npm ci` informa 5 avisos moderados en dependencias de desarrollo; no se aplicó `npm audit fix --force`.
- `web/scripts/` (descarga de glifos, W3) todavía no figura en el inventario de `ARCHITECTURE_STANDARD.md`. Incorporarlo es un cambio de estándar (R16) que requiere autorización del propietario.

## 19. Preparación para W5

W4 deja listos, sin implementarlos, los puntos de apoyo para la siguiente fase:

- `useSelection` ofrece una referencia estable `{zone, id}`, `origin` y `frameToken`. Una futura herramienta puede seleccionar y encuadrar sin conocer el mapa.
- La fuente `selection` y `frameElement` sirven para resaltar y encuadrar cualquier geometría.
- `attribute_table.ts` concentra filtros, orden y totales en funciones puras, reutilizables para una exportación futura (fuera de alcance en W4, según el blueprint §19).
- Las relaciones se vinculan por id explícito, el criterio que deberá conservar cualquier edición futura.

No se creó ninguna herramienta de digitalización ni de edición, y no se modificaron permisos ni autenticación.
