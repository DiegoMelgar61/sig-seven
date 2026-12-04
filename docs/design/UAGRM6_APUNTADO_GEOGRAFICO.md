# UAGRM-6 — Identificación geográfica al apuntar el celular

| Campo | Valor |
|---|---|
| Estado | Implementado y validado técnicamente (pruebas automatizadas y datos reales de DEV); **sin validación física** |
| Fecha | 2026-12-04 |
| Capacidad | C (apuntado por sensores) sobre datos de la capacidad D (infraestructura) |
| Alcance | Solo Flutter. Sin cambios en backend, base de datos, geometrías ni migraciones |

## 1. Objetivo

Consultar edificios y servicios de la UAGRM orientando físicamente el celular hacia ellos. La identificación es **geográfica** (GPS + brújula + geometrías del catálogo), no visual: no usa cámara, OCR ni DINOv2.

## 2. Arquitectura

Todo vive en la feature existente `features/pointing/` (capacidad C, R03), que ya contenía el cálculo de rumbos. Cada capa tiene un archivo con una sola responsabilidad.

| Archivo | Capa | Responsabilidad |
|---|---|---|
| `domain/pointing.dart` | dominio (existente, sin cambios) | `bearingBetween`, `angleDiff`, `smoothHeading`; se reutilizan |
| `domain/sensor_readings.dart` | dominio | `GpsFix`, `CompassReading`, norte magnético o geográfico, oscilación de la brújula |
| `domain/campus_pointing.dart` | dominio | Umbrales, escena local de candidatos y selección geográfica |
| `data/device_sensors.dart` | datos | Único acceso a `geolocator` y `flutter_compass`, con permisos; reemplazable en pruebas |
| `application/campus_pointing_controller.dart` | aplicación | Estados del modo, suscripciones, histéresis y ciclo de vida |
| `presentation/campus_pointing_screen.dart` | presentación | Pantalla «Apuntar»: estados, radar, candidatos y acceso a la ficha |

Integración con `campus`:

- `CampusMapScreen` agrega el botón «Apuntar» y una entrada en el menú lateral. Están habilitados solo con el catálogo cargado.
- La pantalla recibe `catalog.elements`, que ya están en memoria. **No hace peticiones HTTP**.
- Al elegir «Ver ficha», la pantalla devuelve el elemento con `pop` y el mapa lo muestra con su `_show` habitual (ficha y encuadre). No se duplica la ficha.

Dependencias: `pointing` importa el `domain/` público de `campus` (`models.dart`, `geometry.dart`, `formatDistance`), igual que ya importaba `places/domain/poi.dart` (§6 del estándar de arquitectura). No se agregaron paquetes.

## 3. Algoritmo de selección

### 3.1 Escena local (al cambiar el GPS)

`PointingScene.build(fix, elementos)` proyecta los elementos a metros alrededor del usuario: x = este, y = norte, proyección equirectangular local, que basta para menos de 150 m. Cada elemento queda en uno de estos casos:

| Geometría | Tratamiento |
|---|---|
| Polígono que contiene al usuario (regla par-impar, huecos incluidos) | Lista `inside`: «Estás dentro o junto a». No se apunta |
| Punto a ≤ `pointRadiusM` | Lista `inside`. Parado sobre él no hay dirección hacia él |
| Polígono o punto con su borde a ≤ `maxDistanceM` | Candidato |
| Sendero o elemento sin geometría | Se ignora |

### 3.2 Evaluación (cada lectura de brújula)

`scene.evaluate(rumbo)` no hace red ni reproyección. Para cada candidato se calcula:

- **Polígonos:**
  - Si el rayo de la orientación cruza un borde, el candidato es **directo**: desvío 0 y distancia al primer cruce.
  - Si no lo cruza, el desvío es el ángulo al vértice angularmente más cercano y la distancia es la del borde más cercano.
  - Así se respetan las **dimensiones** del edificio: uno ancho se identifica apuntando a cualquier parte de su fachada, no solo a su centroide.
- **Puntos:** se tratan como un objeto de radio `pointRadiusM`. El desvío es la diferencia angular menos `asin(radio / distancia)`.
- **Aceptación:**
  - Se acepta si `desvío ≤ toleranceDeg + atan(precisión GPS / distancia)`.
  - El término del GPS ensancha el cono para elementos cercanos cuando la posición es incierta.
- **Orden:**
  1. Primero los directos, del más cercano al más lejano: el primero tapa a los que están detrás.
  2. Luego los no directos, por desvío.
- **Histéresis:**
  - Si el principal anterior sigue aceptado con desvío ≤ `hysteresisDeg`, se conserva.
  - Junto con el suavizado circular existente (`smoothHeading`) y el filtro de 1°, esto evita saltos por oscilaciones leves.
- **Ambigüedad:**
  - Hay otro candidato con desvío ≤ desvío principal + `ambiguityMarginDeg`.
  - Se excluyen los tapados: si el principal es directo, no cuenta lo que está más lejos que él más la precisión del GPS.

La transición 359° → 0° se resuelve con `angleDiff` y un desvío con signo en (−180, 180].

### 3.3 Rumbo magnético y geográfico

`flutter_compass` en Android calcula el azimut con `TYPE_ROTATION_VECTOR`, que mide respecto del **norte magnético** y no aplica declinación. Su precisión informada es fija: 15°, 30° o 45° según el estado del sensor, y desconocida (null) si no es confiable.

- La declinación se configura con `--dart-define=MAGNETIC_DECLINATION_DEG` (positiva al este). Con ella, el rumbo pasa a geográfico y la pantalla lo indica.
- Sin ese valor, el rumbo se usa como **magnético** y la pantalla dice «norte magnético, sin corregir».
- No se fijó un valor por defecto porque no se obtuvo una cifra con fuente verificable (calculadora WMM de NOAA). Se debe cargar el valor del WMM para el campus antes de validar en campo.

### 3.4 Umbrales experimentales

Todos se configuran en `PointingThresholds` y **deben validarse en un teléfono real**.

| Umbral | Valor | Motivo inicial |
|---|---|---|
| `maxDistanceM` | 150 m | Distancia visual razonable entre módulos |
| `toleranceDeg` | 12° | Error típico de brújula de celular calibrada (10–15°) |
| `pointRadiusM` | 3 m | Tamaño físico aproximado de un acceso o quiosco |
| `ambiguityMarginDeg` | 5° | Diferencia angular por debajo de la cual no se distingue con brújula |
| `maxGpsAccuracyM` | 20 m | Sobre esto no se presenta identificación definitiva |
| `maxHeadingAccuracyDeg` | 30° | Precisión «baja» de Android (45°) = no confiable |
| `maxHeadingSpreadDeg` | 10° | Oscilación en las últimas 12 lecturas |
| `hysteresisDeg` | 4° | Mantiene el candidato ante temblores de la mano |
| `maxAlternatives` | 3 | Alternativas mostradas |

## 4. Incertidumbre

| Situación | Comportamiento |
|---|---|
| GPS desactivado | Mensaje y botones «Abrir ajustes de ubicación» y «Reintentar»; al volver a la app se reintenta |
| Permiso denegado | Mensaje y botón «Dar permiso» |
| Permiso bloqueado | Mensaje y botón «Ajustes»; al volver se reintenta |
| Brújula no disponible | Sin stream o sin lecturas en 5 s: se informa y se liberan los sensores |
| Orientación inválida (sin rumbo) | Sin candidatos y pedido de calibración (movimiento en 8) |
| Orientación inestable | Advertencia; el resultado deja de ser definitivo |
| Ubicación imprecisa o sin precisión | Advertencia con el ±m; los candidatos se muestran como «Posiblemente (sin confirmar)» |
| Ningún elemento | «No hay infraestructura cartografiada en esa dirección», aclarando que puede faltar cartografía |
| Varios candidatos | «Hay varios elementos en esa dirección» con la lista |
| Dato provisional | Cada candidato no verificado muestra «Dato importado, sin verificar en campo» |
| Error del sensor durante el uso | Se liberan las suscripciones y se ofrece reintentar |

- Solo una lectura con un único candidato, GPS ≤ 20 m y brújula estable se titula «Estás apuntando a».
- Nunca se muestra un porcentaje: el desvío angular no es una probabilidad (R10).

**Privacidad:**

- La posición solo se usa en memoria y no se envía ni se registra (R11).
- El GPS continuo existe solo mientras la pantalla está abierta y en primer plano.

## 5. Datos

- Se usan los 265 elementos de `infraestructura`. Los monumentos del casco viejo (`places`) no participan.
- Los edificios sin nombre aparecen con su etiqueta neutra del catálogo («Edificio sin nombre en OSM (way/…)»). No se inventan nombres.
- La pantalla muestra la atribución de los datos («Datos © colaboradores de OpenStreetMap (ODbL)») y el estado de verificación de cada candidato.

## 6. Rendimiento

Medido con los datos reales de DEV (265 elementos) sobre vértices de senderos en las tres zonas:

| Zona | Posiciones | Candidatos por escena | Construir escena | Evaluar un rumbo |
|---|---|---|---|---|
| MOD | 74 | 32 | 0,29 ms | 41 µs |
| CAM | 35 | 36 | 0,13 ms | 24 µs |
| VAL | 8 | 11 | 0,12 ms | 10 µs |

Medición en PC con `flutter test`; en un teléfono será más lenta, pero sigue lejos de ser un problema.

- La escena se reconstruye en cada posición GPS (filtro de 1 m).
- Las lecturas de brújula solo evalúan ángulos.
- La pantalla se redibuja solo cuando el rumbo suavizado cambia 1° o más.

## 7. Funcionamiento con datos reales (simulado, sin teléfono)

Barrido de 72 rumbos cada 5°, con GPS ±5 m y brújula ±15°:

| Zona | Un candidato | Ambiguo | Ninguno |
|---|---|---|---|
| MOD | 61 % | 31 % | 9 % |
| CAM | 63 % | 32 % | 5 % |
| VAL | 61 % | 16 % | 23 % |

Ejemplo junto al acceso de Módulo 243:

- «Estás dentro o junto a» lista la entrada y el Módulo 243.
- 45° → Módulo 242 a 34 m (definitivo).
- 180° → Módulo 254 a 31 m.
- 270° → Módulo de Servicio a 9 m.
- 0° → ambiguo entre Módulo 251 (74 m) y Módulo 242, que está a 25 m y desviado 3°.
- Con GPS ±35 m, la misma lectura pasa a ambigua y deja de ser definitiva.

La alta proporción de ambigüedad refleja la densidad real de módulos. La validación física debe confirmar si el margen de 5° es adecuado.

**Error detectado con datos reales y corregido:** parado sobre el punto de una entrada (0 m), ese punto se aceptaba en todas las direcciones. Ahora se informa como «junto a» y no como objetivo. Hay una prueba que lo cubre.

## 8. Cámara y realidad aumentada

- El proyecto no incluye ningún paquete de cámara. El reconocimiento visual vive en el backend y no tiene captura en Flutter.
- Una superposición sobre la vista de cámara requeriría:
  - el paquete `camera`;
  - el permiso `CAMERA`;
  - el uso de `headingForCameraMode`, con el celular vertical.
- **No se implementó** para no introducir dependencias sin aprobación (R13, R14). El modo funciona solo con sensores y una vista de radar con la orientación hacia arriba.
- **No es realidad aumentada.** Queda como alternativa para evaluar.

## 9. Pruebas

| Archivo | Cobertura |
|---|---|
| `test/features/pointing/domain/campus_pointing_test.dart` | 360°↔0°, oscilación, declinación, rumbo frente a `bearingBetween`, distancia, puntos y polígonos, dimensión de edificios, posición dentro, parado sobre un punto, oclusión, ambigüedad, histéresis, sin nombre, GPS impreciso o ausente, orientación inválida o inestable |
| `test/features/pointing/application/campus_pointing_controller_test.dart` | Permisos (apagado, denegado, bloqueado, fallo), sin brújula, plazo de brújula, flujo de lecturas, declinación, error de sensor, `stop`/`start`, salida durante el permiso, umbrales |
| `test/features/pointing/presentation/campus_pointing_screen_test.dart` | Identificación y «Ver ficha», ambigüedad, sin resultados, GPS impreciso, permisos, sin brújula, segundo plano y regreso |
| `test/features/campus/presentation/campus_map_screen_test.dart` | El botón «Apuntar» abre el modo |
| `test/features/pointing/fixtures.dart` | Geometría en metros y sensores simulados |

## 10. Limitaciones y validación pendiente

- **Validación física:**
  - No se probó en un teléfono real.
  - Falta medir en campo:
    - el error real de la brújula cerca de estructuras metálicas;
    - el GPS entre módulos;
    - los umbrales de §3.4;
    - la proporción de ambigüedad.
- **Declinación:** se debe configurar el valor WMM del campus.
- **Ángulo vertical:** se usa el rumbo de la parte superior del celular, con el teléfono horizontal o levemente inclinado. No se considera la altura de los edificios ni la inclinación vertical.
- **Oclusión:** se calcula solo entre candidatos cartografiados. Un edificio que no está en OSM no tapa a los de atrás.
- **Calidad de datos:**
  - Todos los elementos son importados y ninguno está verificado.
  - Faltan edificios y 88 no tienen nombre.
  - La identificación es tan buena como la cartografía.

## 11. Cumplimiento

- R03: lógica de decisión en la capacidad C (`pointing`), datos de la D (`campus`). No se mezcla con A (visual) ni con B (`places`).
- R05: un solo acceso a sensores (`data/device_sensors.dart`). Sin HTTP nuevo, configuración por `--dart-define`.
- R08: permisos explícitos con recuperación, suscripciones canceladas en `dispose` y en segundo plano, comprobación de `mounted`, todos los estados cubiertos, sin errores técnicos crudos.
- R09: WGS84, (lon, lat) en GeoJSON, metros y grados 0–360 desde el norte en sentido horario.
- R10: sin probabilidad ni porcentaje; se informa la ambigüedad.
- R11: posición solo en memoria.
- R17: estructura §4.1 sin excepciones.
