# UAGRM-3 — Navegación interna sobre senderos universitarios

| Campo | Valor |
|---|---|
| Estado | Implementado en DEV; verificación de senderos en campo y en dispositivo físico pendientes |
| Fecha | 2026-12-04 |
| Capacidad | D (infraestructura universitaria) — `backend/infraestructura`, `mobile/lib/features/campus` |
| Dependencias nuevas | Ninguna (Python estándar y paquetes Flutter ya instalados) |
| Cambios de esquema | Ninguno; sin migraciones. La red se lee de `SENDERO` sin modificarla |

## 1. Componentes

| Capa | Archivo | Responsabilidad |
|---|---|---|
| Dominio (puro) | `infraestructura/services/graph.py` | Grafo desde tramos: nodos = vértices compartidos, aristas = tramos entre nodos, componentes conexas |
| Dominio (puro) | `infraestructura/services/routing.py` | Ajuste a la red (snapping), nodos virtuales, Dijkstra y estados sin ruta |
| Servicio | `infraestructura/services/route_network.py` | Lectura de `SENDERO`, filtros de tránsito, caché del grafo, contrato de respuesta y avisos |
| Validación | `infraestructura/validations/topology.py` | Diagnóstico topológico de solo lectura (lo imprime `check_infrastructure`) |
| API | `api/serializers.py` (`RouteRequestSerializer`), `api/views.py` (`RouteView`), `api/urls.py` | `POST /api/infraestructura/rutas/calcular/` |
| Mobile | `core/api_client.dart` (`postJson`) | Transporte único; 400 → `ApiException` legible |
| Mobile | `campus/domain/route.dart` | `RouteResult.fromJson`, `formatDistance` |
| Mobile | `campus/data/campus_api.dart` (`route`) | Llamada al endpoint |
| Mobile | `campus/application/route_controller.dart` | Estados, puntos, invalidación y descarte de respuestas viejas |
| Mobile | `campus/presentation/route_panel.dart`, `campus_map_screen.dart`, `map_style.dart`, `layers_sheet.dart` | Panel «Cómo llegar», marcas A/B, trazado y leyenda |

## 2. Modelo de grafo

- **Tramo (`Segment`)**: un registro de `SENDERO` con sus vértices en WGS84 (`lonlat`) y en metros (`xy`, EPSG:32720).
- **Nodo**: coordenada `(lon, lat)` redondeada a 7 decimales (≈1,1 cm). Solo absorbe el redondeo de la fuente.
- **Arista (`Edge`)**: porción de un tramo entre dos nodos consecutivos. Un tramo se corta en sus extremos y en cada vértice interior compartido con otro tramo (unión en T).
- **Longitud**: suma euclídea en EPSG:32720 (metros). Las aristas de longitud cero (vértices repetidos) se descartan.
- **Componentes**: búsqueda en profundidad sobre la adyacencia; cada arista hereda la componente de sus nodos.
- Las geometrías originales nunca se modifican, unen ni persisten: el grafo vive en memoria.

## 3. Reglas de conectividad

1. Dos tramos se conectan **solo si comparten un vértice** (misma clave de nodo).
2. Un cruce sin vértice común **no** se conecta (puede ser un puente, un desnivel o un error de digitalización).
3. Un extremo cercano a otro tramo **no** se une, aunque esté a centímetros: se informa como evidencia para revisión en campo.
4. Filtros de tránsito (`TransitOptions`):
   - por defecto, solo senderos peatonales (`PEATONAL`);
   - `include_internal_roads`: suma las vías internas vehiculares, con aviso de que su tránsito peatonal no está confirmado;
   - `avoid_steps`: excluye tramos `osm_class = steps`. Es la única restricción disponible en la fuente: no hay atributos de puente, nivel ni acceso.
5. Los senderos con verificación `RECHAZADO` se excluyen.

## 4. Proyección

- **Almacenamiento y contrato**: WGS84, SRID 4326, orden `[lon, lat]` en GeoJSON (R09).
- **Cálculo**: EPSG:32720 (UTM 20S), la misma proyección métrica de `services/measure.py`. Distancias, ajustes y costos se expresan en metros.
- El punto ajustado se interpola en lon/lat con la misma fracción del segmento; el error es despreciable a escala de metros.

## 5. Ajuste a la red (snapping)

- Se proyecta el punto pedido sobre cada arista y se mide la distancia en metros.
- **Distancia máxima configurable**: `max_snap_m`, por defecto 25 m, rango 1–100 m.
- **Candidatos múltiples**: se conserva el mejor ajuste **por componente**, siempre que esté a menos de 10 m más que el más cercano (`CANDIDATE_MARGIN_M`). Así un punto entre dos tramos casi equidistantes no queda condenado a la componente equivocada.
- **Nodos virtuales**: el origen y el destino se insertan como nodos `('virtual', …)` con arcos hacia los extremos de su arista. Solo existen durante la consulta.
- **El tramo de aproximación** (del punto pedido al ajustado) **no se suma** al recorrido ni se dibuja. Se informa en `snapped.snap_distance_m` y genera un aviso si supera 5 m.

## 6. Algoritmo

- **Dijkstra** con `heapq` sobre la adyacencia del grafo. No se usa A*: con ≈750 aristas la búsqueda tarda 3–5 ms y A* no aporta un beneficio medible.
- Si origen y destino caen en la misma arista, se añade el arco directo entre ambos desplazamientos.
- Se prueban todos los pares de candidatos de la misma componente. Se elige el que minimiza recorrido + ajuste de origen + ajuste de destino; la distancia informada es solo el recorrido.
- La geometría se reconstruye concatenando las porciones de arista. Comienza y termina exactamente en los puntos ajustados, y `path_ids` lista los tramos recorridos sin repetidos consecutivos.

### Estados de resultado

| `status` | Significado | HTTP |
|---|---|---|
| `RUTA_ENCONTRADA` | Recorrido calculado | 200 |
| `ORIGEN_FUERA_DE_RED` | Ningún tramo a menos de `max_snap_m` del origen | 200 |
| `DESTINO_FUERA_DE_RED` | Ningún tramo a menos de `max_snap_m` del destino | 200 |
| `COMPONENTES_DESCONECTADAS` | Origen y destino en componentes distintas | 200 |
| `SIN_RECORRIDO` | Misma componente pero sin camino (salvaguarda; no ocurre con grafo no dirigido) | 200 |
| `DATOS_INSUFICIENTES` | No hay tramos con las opciones elegidas | 200 |
| — | Coordenadas o parámetros inválidos | 400 `{campo: mensaje}` |

Cuando no hay ruta en modo peatonal, se prueba la red con vías internas solo para avisar si existiría un recorrido por ellas. Nunca se traza con ellas sin que el usuario lo elija.

## 7. Contrato HTTP

`POST /api/infraestructura/rutas/calcular/` (lectura; no escribe en la base ni registra coordenadas).

```json
{
  "origin": {"lat": -17.776495, "lon": -63.1926044},
  "destination": {"lat": -17.7774183, "lon": -63.1906551},
  "include_internal_roads": false,
  "avoid_steps": false,
  "max_snap_m": 25
}
```

Respuesta (real, DEV, recortada):

```json
{
  "status": "RUTA_ENCONTRADA",
  "message": "Recorrido calculado sobre los senderos disponibles.",
  "route": {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-63.1926044, -17.776495], "… 21 vértices"]},
            "properties": {"distance_m": 318.0}},
  "distance_m": 318.0,
  "origin": {"requested": {"lat": -17.776495, "lon": -63.1926044},
             "snapped": {"lat": -17.776495, "lon": -63.1926044, "snap_distance_m": 0.0, "path_id": 46}},
  "destination": {"requested": {"…": "…"}, "snapped": {"…": "…", "path_id": 10}},
  "component": {"id": 0, "paths": 85},
  "zones": ["CAM"],
  "path_ids": [46, 9, 74, 10],
  "options": {"include_internal_roads": false, "avoid_steps": false, "max_snap_m": 25.0},
  "warnings": ["Senderos importados de OpenStreetMap sin verificación en campo."],
  "timing_ms": {"graph_build": 85.3, "search": 5.1, "graph_cached": false}
}
```

Sin ruta: `route` y `distance_m` son `null`, y `snapped` es `null` en el extremo que quedó fuera de la red. Ejemplo 400: `{"origin": {"lat": ["Asegúrese de que este valor es mayor o igual a -90."]}, "destination": {"lon": ["Este campo es requerido."]}}`.

**Contrato futuro (no implementado):** cuando existan elementos `ACCESO/ENTRADA` levantados, el destino podrá ser un elemento. El backend resolverá su acceso más cercano a la red y se mantendrán los mismos estados.

## 8. Integración Flutter

- **Entrada**: botón «Cómo llegar» (abre el panel en modo «elegir origen») o pulsación larga en el mapa (fija el origen y, si ya existe, el destino).
- **Origen desde la ubicación actual**: lectura GPS **única** (`getCurrentPosition`), con el mismo manejo de permisos que «Mi ubicación». No hay seguimiento continuo.
- **Elección en el mapa**: mientras se elige, las capas no capturan el toque y el punto va a `MapOptions.onTap`.
- **Estados (`RouteStatus`)**: `idle`, `pickingOrigin`, `pickingDestination`, `calculating`, `found`, `unavailable` (estado sin ruta del backend), `error` (red o servidor, con «Reintentar»). «Limpiar» vuelve al inicio y «Cerrar» además oculta el panel.
- **Sin llamadas duplicadas**: «Calcular» se deshabilita mientras calcula. Cada pedido lleva un número, y cambiar un punto u opción invalida el resultado y descarta la respuesta en curso.
- **Representación**:
  - recorrido en violeta `#6A1B9A`, 6 px, con borde blanco, distinto de senderos, vías y selección;
  - marcas A/B en los puntos elegidos;
  - distancia («Recorrido a pie: 318 m»), mensaje y avisos del backend.
- **Sin recta de aproximación**: solo se dibuja la geometría devuelta. Las capas existentes y la ficha de selección se conservan; la ficha se oculta mientras el panel está abierto.

## 9. Restricciones respetadas

- No se modifican geometrías, migraciones ni datos. No se inventan uniones.
- No hay líneas rectas como sustituto.
- No hay navegación por voz ni seguimiento GPS continuo.
- No se registran coordenadas: el endpoint no escribe en la base (lo verifica un test) ni las registra en logs.
- No hay OCR ni reconocimiento visual.
- No se tocan `poi` ni `recognition`.
- No se agregan dependencias.

## 10. Diagnóstico topológico (DEV, 349 tramos, 25 919,8 m)

Generado con `python manage.py check_infrastructure` (≈3,4 s, solo lectura).

| Indicador | Valor |
|---|---|
| Duplicados / superposiciones | 0 / 0 |
| Cruces sin vértice común | 1 — senderos 57 (escalera, `way/612362655/1`) y 59 (`way/1196122816/1`), CAM |
| Extremo que toca otro tramo sin vértice | 1 — sendero 16 (`way/315893204/1`), CAM |
| Extremos sueltos | 110 |
| Extremos sueltos cerca de otro tramo | ≤0,5 m: 4 · ≤1 m: 4 · ≤2 m: 8 · ≤5 m: 29 (no se unen) |

| Modo | Componentes | CAM | MOD | VAL |
|---|---|---|---|---|
| Todas las vías | 10 | 2 [102, 1] | 7 [204, 10, 2, 2, 2, 1, 1] | 1 [24] |
| Solo peatonal | 11 | 3 [85, 2, 1] | 6 [154, 7, 2, 1, 1, 1] | 2 [1, 1] |
| Peatonal sin escalones | 10 | 2 [85, 2] | 6 [150, 7, 1, 1, 1, 1] | 2 [1, 1] |

Las zonas no están conectadas entre sí por la red cargada.

## 11. Escenarios con datos reales (DEV)

| # | Escenario | Resultado |
|---|---|---|
| 1 | CAM, componente principal (peatonal) | `RUTA_ENCONTRADA` 379,8 m, 10 tramos |
| 2 | MOD, componente principal (peatonal) | `RUTA_ENCONTRADA` 609,9 m, 9 tramos |
| 3 | VAL, misma componente (todas las vías) | `RUTA_ENCONTRADA` 854,4 m, 6 tramos, aviso de vías internas |
| 3b | VAL, solo peatonal | `ORIGEN_FUERA_DE_RED` (VAL tiene 2 tramos peatonales) + aviso de que existiría recorrido por vías internas |
| 4 | MOD, componentes distintas | `COMPONENTES_DESCONECTADAS` |
| 4b | CAM → MOD | `COMPONENTES_DESCONECTADAS` |
| 5 | Punto a ~200 m de la red | `ORIGEN_FUERA_DE_RED` |
| 6 | Mismo segmento (sendero 46) | `RUTA_ENCONTRADA` 92,2 m, 1 tramo; ajustes 14,2/5,7 m con avisos |
| 7 | Segmentos conectados (35 → 36) | `RUTA_ENCONTRADA` 39,1 m, 2 tramos |
| 8 | Coordenadas inválidas | HTTP 400 con detalle por campo (curl) |
| 9 | Punto junto al cruce 57/59 (cerca de dos tramos) | `RUTA_ENCONTRADA` 323,5 m; se usó un tramo alternativo a 2,1 m porque el más cercano no conectaba |
| 10 | Cruce sin conectividad demostrada (57/59) | **No demostrable con datos reales**: 57 y 59 miden menos de 1 m y además comparten extremos con la red, de modo que el cruce no cambia ningún recorrido. Se demuestra con fixture sintética (`test_crossing_is_not_a_shortcut` → `COMPONENTES_DESCONECTADAS`) |

Casos cubiertos solo con fixtures sintéticas: cruce sin vértice usado como atajo, unión en T en vértice interior, extremo a 0,5 m no unido, `DATOS_INSUFICIENTES` y `DESTINO_FUERA_DE_RED` por evitar escalones.

## 12. Pruebas

| Suite | Resultado |
|---|---|
| `manage.py test infraestructura poi` (web, PostGIS) | 118 pruebas, OK, incluidas 20 nuevas en `tests/test_routing.py` |
| `manage.py check` / `makemigrations --check --dry-run` | Sin problemas / sin cambios |
| `flutter test` | 54 pruebas, OK (12 nuevas: `route_test`, `route_controller_test`, flujo «Cómo llegar» y `postJson`) |
| `flutter analyze` | 0 errores; 11 avisos de deprecación de `material.dart` (migrarlos exigiría el paquete nuevo `material_ui`) y 1 aviso previo en `places/presentation/map_screen.dart` |
| `flutter build apk --debug` | Compila |
| Dispositivo físico | **No ejecutado** (sin dispositivo disponible) |

Cobertura backend:
- grafo: vértice compartido, cruce, unión en T, casi-contacto, longitud cero, metros;
- ajuste: distancia, desplazamiento, máximo, candidatos por componente;
- Dijkstra: mismo tramo, tramos conectados, alternativa más corta;
- estados sin ruta;
- geometría que inicia y termina en los puntos ajustados;
- opciones de escalones y vías internas;
- caché: reutilización e invalidación al editar un sendero;
- API: 200, 400 y 405, sin escrituras en la base.

## 13. Rendimiento (DEV, runserver)

| Medida | Valor |
|---|---|
| Construcción del grafo, todas las vías (755 aristas) | 115–155 ms |
| Construcción del grafo, peatonal (522 aristas) | 77–85 ms |
| Búsqueda (ajuste + Dijkstra, todos los pares de candidatos) | 3–5 ms |
| Petición HTTP completa con grafo en caché | ≈55 ms |

- La caché guarda un grafo por combinación de opciones, protegido con un `threading.Lock`.
- Se valida en cada consulta con una huella SHA-256 de los senderos (id, tipo, clase, zona y WKB), así que editar un sendero desde el admin reconstruye el grafo sin reiniciar.
- Límite conocido: calcular esa huella relee los 349 senderos en cada petición. Si la red crece en órdenes de magnitud, conviene reemplazarla por una marca de versión (por ejemplo, la fecha máxima de modificación).
- El ajuste recorre todas las aristas, O(n). Si la red crece, se puede usar un índice espacial (STRtree o una consulta PostGIS con `<->`).

## 14. Limitaciones cartográficas

- Los senderos provienen de OpenStreetMap sin verificación en campo; cada respuesta con ruta lo advierte.
- No hay atributos de puente, nivel, acceso, horario ni accesibilidad. Solo se pueden evitar escalones.
- 110 extremos sueltos y 29 casi-contactos a ≤5 m pueden ser uniones reales no digitalizadas: el sistema puede decir «desconectado» donde en el terreno se pasa.
- No hay red que una CAM, MOD y VAL entre sí.
- VAL casi no tiene red peatonal.
- Las 18 facultades y los elementos no tienen ubicación levantada, por lo que todavía no se puede rutear «hasta un edificio», solo entre puntos del mapa.
- La distancia es planimétrica: no considera pendientes ni escalones como costo extra.

## 15. Procedimiento de verificación en campo

1. Ejecutar `python manage.py check_infrastructure` y anotar los cruces, los contactos sin vértice y los casi-contactos a ≤5 m (ids y `source_ref`).
2. Recorrer cada punto con el celular y registrar:
   - si existe paso;
   - el tipo (rampa, escalera, puente o desnivel);
   - una foto, solo de la infraestructura y sin personas.
3. Para cada ruta de prueba de la sección 11, comprobar en el terreno que el recorrido sea transitable y medir la diferencia de longitud.
4. Registrar las correcciones en la fuente: editar en OpenStreetMap con la atribución correspondiente o hacer un levantamiento propio con `FUENTE_DATOS`, y volver a importar con `import_infrastructure --dry-run` y luego `--apply`. No se editan geometrías a mano en la base.
5. Marcar `VERIFICADO` o `RECHAZADO` solo con evidencia de campo. Los tramos rechazados dejan de usarse para rutas automáticamente.
6. Validar la app en un dispositivo físico:
   - permisos de ubicación;
   - origen por GPS;
   - pulsación larga;
   - recálculo;
   - funcionamiento sin red.
