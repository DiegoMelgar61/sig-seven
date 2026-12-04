# W6 — Consolidación operativa multicampus y consulta alfanumérica mediante apuntado

| Campo | Valor |
|---|---|
| Estado | Implementado y verificado: pruebas automatizadas, integración contra DEV y recorrido real en el emulador `SIG_SEVEN_Pixel` (Android 15) |
| Fecha | 2026-12-04 |
| Alcance | Aplicación Flutter (`mobile/`). Sin cambios en Django, en la plataforma Web, en los datos de DEV ni en las dependencias |
| Referencias | `SIGSEVEN_WEB_BLUEPRINT.md` (fases W6 y W7); `ARCHITECTURE_STANDARD.md`; `ENGINEERING_RULES.md` (R08, R09, R12); `README.md` (contrato de la API) |

W6 ordena la aplicación móvil alrededor de un único campus activo (`ZONA`, por código estable) y pone el apuntado con GPS y brújula, junto con la ficha alfanumérica, en el centro de la experiencia. No se escribió un motor nuevo: se reutilizaron el apuntado de UAGRM-6, el OCR de UAGRM-7, las rutas de UAGRM-3 y la navegación de UAGRM-9, acotados al campus activo.

---

## 1. Estado heredado

| Componente | Estado antes de W6 |
|---|---|
| Catálogo | `CampusApi.loadCatalog` carga zonas, elementos, senderos, unidades, servicios y categorías en una sola operación |
| Campus | Cada pantalla filtraba por su cuenta (desplegable de zona en búsqueda, tabla y filtros; `elementZone` en el controlador). El mapa mostraba los tres predios a la vez |
| Apuntado | `campus_pointing.dart` (proyección local, rayo contra aristas, histéresis, ambigüedad, declinación) evaluaba todo el catálogo, sin distinguir campus |
| Rutas | Dijkstra en el backend; el cliente permitía elegir puntos de cualquier predio |
| OCR | Flujo MATCH / AMBIGUOUS / INSUFFICIENT con candidatos de cualquier campus, sin indicar a cuál pertenecían |

## 2. Arquitectura modificada

| Archivo | Cambio |
|---|---|
| `campus/application/campus_controller.dart` | Fuente única del campus activo: `activeZoneCode`, `activeZone`, `view` memoizada, `selectZone`, `zoneVersion` y avisos de recarga (`lostZoneCode`, `lostSelectionNotice`) |
| `campus/domain/catalog.dart` | `forZone(code)`: vista del catálogo acotada a un campus, que conserva todas las zonas para el selector |
| `campus/domain/zone_proximity.dart` (nuevo) | Clasificación dentro / junto / fuera de un polígono de campus, en metros |
| `campus/domain/labels.dart` (nuevo) | Nombre visible: un elemento sin nombre se muestra como «Tipo sin nombre · código», nunca con una etiqueta genérica de OSM como nombre oficial |
| `campus/presentation/*` | Selector de campus, mapa acotado, búsqueda, tabla y filtros sin desplegable propio de zona, ficha con campus y código |
| `pointing/application/campus_pointing_controller.dart` | Recibe elementos y campus como funciones del contexto vivo; fases `noCampus` y `outOfRange`; `catalogChanged()` |
| `pointing/presentation/campus_pointing_screen.dart` | Ficha en hoja modal sobre el apuntado, «Ver en el mapa» y regreso al apuntado |
| `photo_search/*` | Campus de cada candidato y cambio explícito de campus |
| `main.dart` | Inyección de la ficha (`InfoPanel`) en el apuntado y del campus activo en la búsqueda por foto |

La regla de dependencias no cambia: `domain/` es puro y probado, `application/` guarda el estado, `presentation/` solo dibuja y delega.

## 3. Selección multicampus

- Las opciones salen de `GET /api/infraestructura/zonas/`; no hay códigos CAM, MOD ni VAL en el código. Una zona nueva aparece sin cambiar la aplicación.
- Con **una** zona se selecciona sola. Con **varias** y sin selección, el mapa muestra «Elija un campus para comenzar» con un botón por zona. Nunca se toma la primera por defecto.
- El selector del mapa (fichas de opción) es el único punto de cambio. El encabezado muestra «Campus: Nombre (código)».
- Si una recarga elimina el campus activo, se avisa «El campus X ya no existe en el catálogo actualizado. Elija otro campus.» y se vuelve a la elección explícita.

## 4. Contexto compartido

**Decisión:** el catálogo completo se carga una sola vez y el campus activo es un filtro del cliente (`view = catalog.forZone(activeZoneCode)`, memoizada por identidad de catálogo y código).

| Alternativa | Ventaja | Limitación |
|---|---|---|
| Carga única y vista por campus (elegida) | Cambiar de campus no hace peticiones: no hay respuestas tardías de otro campus por construcción. No requiere cambios en Django | Transfiere los tres predios (265 elementos y 349 senderos en DEV) |
| Petición por campus (`?zona=`) | Menos datos por campus | Requiere filtros en el backend, fuera del alcance de W6, y control de respuestas tardías |

Si el catálogo crece, el camino de evolución es `?zona=` en el backend (fase propia, con su control de concurrencia). Los ids del backend se conservan, y las vistas reutilizan las mismas instancias sin copiar atributos.

**Recarga explícita** («Actualizar datos»): se coalescen las peticiones simultáneas, se resuelve de nuevo el campus por código y la selección se reubica por id y código. Si el elemento ya no existe, se avisa «El elemento «X» ya no existe en el catálogo actualizado.». Ante un error se conservan los datos anteriores y se ofrece «Reintentar». No hay WebSockets.

## 5. Mapa operativo

- Al elegir un campus, la cámara encuadra su polígono y `CameraConstraint.containCenter` limita el centro a su entorno (con un margen), para no deambular por la ciudad.
- Los otros predios se dibujan como contorno tenue de referencia, sin marcadores.
- Las vías internas empiezan apagadas (su tránsito peatonal no está confirmado). Edificios, accesos y senderos quedan visibles. El sistema de capas y la leyenda se conservan.
- La posición GPS **no se fuerza** dentro del campus: si está fuera se dibuja donde está y se avisa «Tu ubicación está fuera del campus seleccionado», con la distancia al límite cuando está cerca.

## 6. Integración del apuntado

- Los candidatos salen solo de `view.elements` del campus activo. En DEV, CAM y MOD distan unos 50 m: sin este acotamiento, el apuntado desde el borde de CAM podía proponer edificios de MOD (prueba `dev_pointing_test.dart`).
- La posición se clasifica con `zoneProximity`. **Dentro**: apuntado normal. **Junto** (hasta 150 m del límite): apuntado con el aviso «Estás junto al campus (a N m)». **Fuera**: fase `outOfRange`, sin candidatos. **Desconocida** (sin fix): `waitingLocation`.
- El umbral de «junto al campus» y el alcance del apuntado son la misma constante (`zoneNearThresholdM` = `maxDistanceM` = 150 m), así que no puede haber candidatos más allá del aviso.
- Un cambio de sensor nunca provoca una petición HTTP; la escena se reconstruye en memoria. `catalogChanged()` solo actúa si cambió el catálogo o el campus. Otros avisos del controlador (capas, selección, inicio de una recarga) no reinician la histéresis ni tapan un estado de error.
- «Ver información» abre la ficha en una hoja sobre el apuntado, resuelta en vivo por id y código. Desde ella, «Ver en el mapa» encuadra el elemento en el mismo campus, y el botón «Apuntar» vuelve al modo.

## 7. Algoritmos reutilizados

`pointing/domain/campus_pointing.dart` no se reescribió. Se verificó con referencias independientes (posiciones y rumbos calculados a mano, no con el propio motor):

| Aspecto | Verificación |
|---|---|
| Rumbo y distancia | Norte, este, sur y oeste a distancias conocidas |
| Polígonos | Rayo contra aristas; dentro del polígono el elemento pasa a «Estás dentro o junto a» |
| Intersecciones y oclusión | Un edificio delante oculta otro detrás en la misma línea |
| 359°/0° | La diferencia angular cruza el norte sin salto |
| Declinación | `--dart-define=MAGNETIC_DECLINATION_DEG`; con +10° y brújula en 350° se apunta al norte verdadero |
| Radio de punto, ambigüedad e histéresis | Umbrales originales sin cambios (3 m, 5°, 4°) |

Se investigó el desplazamiento angular al vértice más cercano cuando el rayo no corta el polígono: el rumbo a lo largo de una arista es monótono, por lo que el vértice da el mínimo correcto. No es un defecto.

## 8. Tratamiento de precisión

- Umbrales vigentes, sin cambios: precisión GPS máxima 20 m, precisión de brújula máxima 30°, dispersión máxima 10° y tolerancia del cono 12°, ensanchada con `atan2(precisión GPS, distancia)`.
- Una precisión peor que el umbral muestra el estado de GPS impreciso o de brújula a calibrar, en vez de afirmar un candidato.
- La interfaz informa «norte magnético, sin corregir» cuando no hay declinación configurada, y el ± de la precisión GPS.
- No se afirma precisión de campo: los umbrales requieren la prueba en un teléfono físico (sección 18).

## 9. Manejo de ambigüedad

- Si hay varios candidatos dentro del margen de ambigüedad, el encabezado dice «Varios candidatos posibles: elija el correcto» y se listan todos, sin elegir uno arbitrariamente.
- Cada candidato muestra el nombre visible, la categoría, el código, la distancia aproximada, la calidad de la coincidencia («En la línea de apuntado» o desviación) y el estado de verificación («Dato importado, sin verificar en campo»).
- «También en esa dirección» lista hasta tres alternativas.

## 10. Fichas alfanuméricas

La ficha (`InfoPanel`) muestra:

- el aviso de dato sin verificar, al inicio;
- el tipo, el nombre y el código;
- «Campus: Nombre (código)»;
- la geometría y la superficie («No aplica» en un punto);
- los accesos registrados, la fecha de captura, la descripción y la fuente con su atribución.

Un elemento sin nombre muestra «Nombre registrado: pendiente». La ficha es la misma desde el mapa, la búsqueda, la tabla, el apuntado y la foto.

## 11. OCR y fotografía

- Se conserva el flujo completo (MATCH, AMBIGUOUS, INSUFFICIENT, error y reintento). No se tocó Tesseract ni el algoritmo del backend.
- Cada candidato indica su campus. Si pertenece a otro, el botón es «Cambiar a X y ver»: el cambio de campus es explícito y no se mezclan predios.
- Un estado desconocido en la respuesta se trata como contrato inválido (`FormatException` envuelta en `ApiException` con un mensaje amable), nunca como un error técnico crudo.

## 12. Rutas internas

- El motor (Dijkstra del backend) no se modificó.
- Al cambiar de campus se limpian el origen, el destino, la geometría, la distancia y el estado.
- Un punto elegido fuera del campus se rechaza («Elija un punto dentro del campus seleccionado.»). «Usar mi ubicación» se rechaza si el GPS está fuera («Tu ubicación está fuera del campus seleccionado. Elija el origen tocando el mapa.»).
- El ajuste al sendero más cercano se informa («El origen se ajustó N m…»), pero no se dibuja como tramo.
- Los componentes desconectados y los puntos lejanos devuelven los códigos del backend, sin línea inventada.
- Si una recarga elimina el campus activo, el panel de ruta se cierra para que ningún toque quede como origen.

## 13. Estados de sensores

| Fase | Situación | Acción ofrecida |
|---|---|---|
| `noCampus` | No hay campus elegido | «Ver mapa» |
| `starting` | Preparando sensores o esperando el permiso | — |
| `permissionDenied` / `permissionBlocked` | Permiso denegado o bloqueado | «Reintentar» / «Ajustes» |
| `locationOff` | Servicio de ubicación apagado | Abrir ajustes |
| `compassUnavailable` | Sin brújula o sin lecturas en el plazo | Reintentar |
| `sensorError` | Error del flujo de sensores (interrumpido) | Reintentar |
| `waitingLocation` / `waitingHeading` | Sin fix o sin rumbo todavía | — |
| `outOfRange` | Fuera del rango útil del campus (más de 150 m) | «Ver mapa», «Reintentar» |
| `active` | Uno, varios o ningún candidato, y GPS o brújula imprecisos | «Ver información» |

Ciclo de vida: una sola suscripción por sensor. Al pasar a segundo plano se liberan GPS y brújula, y al volver se reanudan. Las lecturas tardías tras `dispose` no notifican. Un aviso del catálogo sin sensores activos conserva el estado de error y su acción.

## 14. Navegación móvil

La barra inferior prioriza **Apuntar**, **Ruta**, **Capas**, **Tabla** y **Ubicación**. La búsqueda y la búsqueda por foto están en la barra superior. La tabla queda como consulta secundaria. No se rediseñó la aplicación.

## 15. Pruebas automatizadas

| Validación | Resultado |
|---|---|
| `flutter pub get --enforce-lockfile` | Ejecutado y pasó |
| `flutter test` | Ejecutado y pasó: 195 pruebas, 2 omitidas (las de DEV sin `CAMPUS_DEV_API`) |
| `flutter test` con `--dart-define=CAMPUS_DEV_API=http://127.0.0.1:8000` (`dev_catalog_test.dart`, `dev_pointing_test.dart`) | Ejecutado y pasó: 2 pruebas |
| `flutter analyze` | 20 avisos `info`, todos heredados (`package:flutter/material.dart` deprecado en Flutter 3.50). Sin errores ni advertencias nuevas |
| `flutter build apk --debug --dart-define=API_URL=http://10.0.2.2:8000` | Ejecutado y pasó |

Cobertura nueva:

- **Selector:** 1, 3 y 4 zonas; código desconocido; cambio; respuesta tardía; error y recuperación.
- **Cambio de campus durante una operación:** durante una búsqueda, una ruta o el apuntado.
- **Recarga:** conserva la selección y avisa si el elemento desapareció o si se perdió el campus (con la ruta cerrada).
- **Proximidad:** dentro, junto o fuera, con anillos interiores.
- **Nombres visibles.**
- **Apuntado:** acotado al campus, umbral compartido, declinación y histéresis entre lecturas; un aviso del catálogo no pisa un estado de error ni reinicia la escena.
- **Regresiones de OCR y rutas.**

Las pruebas de DEV no dependen de conteos fijos.

## 16. Pruebas en emulador

APK de depuración sobre `SIG_SEVEN_Pixel` (Android 15, sensores virtuales), con `API_URL=http://10.0.2.2:8000`. Las capturas quedaron en el directorio temporal de la sesión; no se versionan.

| Recorrido | Resultado observado |
|---|---|
| Arranque | Tarjeta «Elija un campus para comenzar» con CAM, MOD y VAL; ninguno preseleccionado |
| CAM → MOD → VAL → CAM | El mapa encuadra cada predio; los demás quedan como contorno tenue |
| Ficha | Biblioteca de Humanidades: aviso de dato importado, código OSM, «Campus: Campo Universitario (CAM)», «Superficie: No aplica» |
| Apuntar sin campus | «Seleccione un campus en el mapa para usar Apuntar.» y «Ver mapa» |
| Permiso denegado dos veces | Estado bloqueado: «Ajustes» y «Reintentar»; «Reintentar» lo mantiene coherente |
| Permiso concedido, GPS dentro de CAM | «Estás dentro o junto a: Parqueo sin nombre · OSM-W310183796»; rumbo 360°, GPS ±5 m; principal: Coliseo (OSM-W310183801) a unos 21 m, más dos alternativas en la misma línea |
| «Ver información» → «Ver en el mapa» → «Apuntar» | Ficha del Coliseo (1537.1 m²) sobre el apuntado, encuadre en el mapa con CAM conservado y regreso al apuntado |
| Cambio a MOD con el apuntado | «Estás fuera del rango útil del campus seleccionado (a 234 m)», sin candidatos de CAM |
| Ruta en CAM con «Usar mi ubicación» | 122 m; aviso de ajuste del origen de 17 m |
| Cambio a MOD con la ruta calculada | Origen, destino y recorrido limpiados; «Usar mi ubicación» rechazado con aviso |
| Ruta manual en MOD | Punto en el borde: «El origen está demasiado lejos de los senderos cartografiados.» (sin línea). Puntos centrales: 227 m |
| Foto «Módulo 243» desde CAM | «Posible coincidencia»: Módulo 243 · Módulos universitarios, con «Cambiar a Módulos universitarios y ver». Al aceptar, el campus pasa a MOD y se abre su ficha (OSM-W250729567, 991.9 m²) |
| Excepciones visibles | Ninguna. El registro del proceso no muestra errores de Flutter |

Una captura temprana mostró «Preparando los sensores…» tras denegar el permiso; corresponde a la transición del diálogo del sistema, y el estado final fue el bloqueado.

Al terminar se restauraron `mock_location` (shell) y los proveedores de prueba, se eliminó la imagen de prueba y se apagó el emulador.

## 17. Evidencia de datos DEV

Consultas de solo lectura sobre PostgreSQL/PostGIS:

| Recurso | Cantidad |
|---|---|
| Sedes / zonas | 1 / 3 (CAM 77, MOD 166, VAL 22 elementos) |
| Elementos espaciales | 265, todos `IMPORTADO` (ninguno marcado `VERIFICADO`) |
| Senderos | 349 |
| Unidades organizacionales | 18 |
| Servicios por elemento | 3 |
| Categorías | 27 |
| Fuentes de datos | 4 |

Huella (md5 por tabla de las 10 tablas del dominio, conteo por zona y última migración 21): **idéntica** antes y después de W6. No hubo migraciones, `--apply`, datos sintéticos ni cambios de verificación.

## 18. Limitaciones físicas

El emulador no equivale a un teléfono con GPS y brújula físicos:

- `adb emu geo fix` solo aplicó la primera posición tras el arranque. La ubicación fusionada de Play Services entregó a la aplicación una posición distinta de la enviada, unos 880 m al sur, hasta que más tarde llegó una posición dentro de CAM. La aplicación fue coherente con lo que recibió (marcador y distancia coincidían).
- La brújula virtual reporta un rumbo fijo (360°); no se forzó una orientación exitosa.

**Pendiente para W7, en un teléfono físico:**

- precisión real del GPS en los tres predios;
- calibración y deriva de la brújula;
- declinación local;
- comportamiento junto a edificios (multitrayecto);
- validez de los umbrales (cono de 12°, ambigüedad de 5°, histéresis de 4°);
- la latencia percibida al girar.

## 19. Evaluación de cámara contextual

Solo se evaluó; **no se implementó**.

| Aspecto | Observación |
|---|---|
| Propuesta | Vista de cámara con los candidatos del apuntado superpuestos según su rumbo relativo, sin reconocimiento visual de fachadas |
| Dependencias | Requiere un paquete de cámara (por ejemplo, `camera`), que no está instalado. Su incorporación sigue R14 y necesita aprobación |
| Permisos | Cámara además de ubicación; la vía de recuperación de R08 se duplica |
| Geometría | Campo de visión horizontal del dispositivo para ubicar etiquetas; varía por modelo y requiere calibración |
| Latencia | Superponer etiquetas exige rumbo estable; con la dispersión actual (hasta 10°) las etiquetas oscilarían |
| Riesgo | Sugerir precisión que el GPS y la brújula no tienen; mezclar las capacidades A (visual) y C (sensores) |

**Recomendación:** mantener el apuntado geográfico actual como fuente de verdad. Considerar la cámara contextual en una fase posterior, una vez medida en W7 la precisión real en teléfonos físicos, y como capa visual sobre el mismo resultado de `campus_pointing.dart`, nunca como motor alternativo.

## 20. Preparación para W7

- Prueba de campo en un teléfono físico con el protocolo de la sección 18. Registrar la posición de referencia, el rumbo esperado y el candidato obtenido.
- Ajustar los umbrales solo con datos de campo, documentando el antes y el después.
- Verificar en campo los elementos usados en las pruebas y pasarlos a `VERIFICADO` con evidencia (flujo de W5), nunca de forma artificial.
- Si el catálogo crece, evaluar `?zona=` en el backend (sección 4).
- Riesgos conocidos:
  - **Elemento que cambia de campus entre recargas:** si un elemento seleccionado pasa de un campus a otro entre dos recargas, la selección se suelta sin aviso. No desapareció, así que el aviso actual no aplica; es un caso raro que necesita un mensaje propio.
  - **Tratamiento mixto en la interfaz:** la interfaz mezcla tuteo rioplatense heredado («Tocá», «Podés») con el tratamiento de usted de los textos nuevos («Elija»). Unificarlo es una decisión de producto pendiente.
