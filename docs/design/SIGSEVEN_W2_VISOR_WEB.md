# W2 — Fundación del visor Web multicampus

| Campo | Valor |
|---|---|
| Estado | Implementado y verificado en navegador (Edge headless con WebGL por SwiftShader) |
| Fecha | 2026-12-04 |
| Alcance | `web/` nuevo. Sin cambios en backend, Flutter, datos de DEV ni estándares |
| Referencias | `SIGSEVEN_WEB_BLUEPRINT.md` §12–§15 y §23.2; `ARCHITECTURE_STANDARD.md` v1.3 §4 bis |

El visor abre un predio a la vez (CAM, MOD o VAL, desde `/zonas/`), lo encuadra, limita la cámara a su entorno y oculta el exterior con una máscara. Usa solo los datos reales de Django/PostGIS.

---

## 1. Arquitectura implementada

```mermaid
flowchart LR
    App[App.vue] --> Picker[CampusPicker.vue]
    App --> Map[map/CampusMap.vue]
    App --> State[application/useCampusCatalog.ts]
    State --> Api[data/campus_api.ts] --> Client[core/api_client.ts] -->|/api mismo origen| Vite[proxy Vite] --> Django[(Django DEV)]
    Map --> Layers[map/layers.ts] --> Domain[domain/: models, catalog, bounds, mask]
    Map --> Camera[map/camera.ts] --> Domain
```

- **Dependencias hacia adentro:** `presentation → application → data → core`.
- **Dominio puro:** `domain/` no importa Vue, MapLibre ni `data/`.
- **MapLibre en ejecución:** solo lo carga `CampusMap.vue`. `layers.ts` importa únicamente tipos (se borran al compilar). `camera.ts` trabaja con una interfaz mínima, lo que permite probar la secuencia de cámara sin WebGL.
- **Composición:** `main.ts` crea el transporte, la API y el estado, y se los pasa a `App.vue`. No hay Pinia ni vue-router; el predio elegido vive en `?campus=` y se escribe con `history.replaceState`.

## 2. Archivos creados (`web/`)

| Archivo | Responsabilidad |
|---|---|
| `index.html`, `src/main.ts`, `src/App.vue` | Arranque y composición: encabezado, avisos, estados y mapa |
| `src/core/api_client.ts` | Transporte HTTP único. Se describe en §6 |
| `src/features/campus/domain/models.ts` | Tipos (zona, sede, elemento, sendero, procedencia, geometrías) y parseo defensivo del GeoJSON |
| `src/features/campus/domain/catalog.ts` | Catálogo de un predio y su resumen: conteos, atribuciones y registros sin verificar |
| `src/features/campus/domain/bounds.ts` | bbox de todas las partes, margen, zoom de encuadre en Web Mercator, límites de cámara |
| `src/features/campus/domain/mask.ts` | Máscara «exterior − predio» |
| `src/features/campus/data/campus_api.ts` | `zonas/`, `sedes/` y el catálogo por predio: paginación, deduplicación y descarte de otra zona |
| `src/features/campus/application/useCampusCatalog.ts` | Arranque, selección, token y cancelación, último catálogo válido, URL |
| `src/features/campus/presentation/CampusPicker.vue` | Selector dinámico agrupado por sede |
| `src/features/campus/presentation/map/CampusMap.vue` | Mapa, controles, «Ver campus completo», atribución, estado sin WebGL |
| `src/features/campus/presentation/map/layers.ts` | Estilo local, fuentes y capas, reparto del catálogo por tipo de geometría |
| `src/features/campus/presentation/map/camera.ts` | Encuadre y límites del predio |
| `tests/…` | 10 archivos espejo de `src/` y la prueba opcional `tests/dev/dev_catalog.test.ts` |
| `package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `.gitignore` | Configuración (Vitest se configura en `vite.config.ts`) |

No se crearon `search.ts`, `format.ts`, `useSelection.ts`, `LayerPanel`, `InfoPanel` ni `AttributeTable`: corresponden a W3 y W4.

## 3. Dependencias fijadas

| Paquete | Versión | Licencia | Uso |
|---|---|---|---|
| `vue` | 3.5.45 | MIT | Ejecución |
| `maplibre-gl` | 6.19.0 | BSD-3-Clause | Ejecución |
| `vite` | 8.3.8 | MIT | Desarrollo |
| `@vitejs/plugin-vue` | 6.0.11 | MIT | Desarrollo |
| `typescript` | 5.9.3 | Apache-2.0 | Desarrollo |
| `vue-tsc` | 3.3.14 | MIT | Desarrollo |
| `vitest` | 5.1.1 | MIT | Desarrollo |
| `@vue/test-utils` | 2.6.0 | MIT | Desarrollo |
| `jsdom` | 31.0.1 | MIT | Desarrollo |
| `@vue/tsconfig` | 0.9.1 | MIT | Desarrollo (base de `tsconfig.json`) |

Criterios de elección:

- **Antigüedad:** de cada paquete se eligió la última versión publicada hace al menos dos semanas (≤ 2026-11-20), para reducir el riesgo de una versión recién comprometida.
- **TypeScript 5.9.3, no 7.x:** la 7 es el compilador nativo en Go, y `vue-tsc` necesita la API JavaScript del compilador.
- **Lockfile:** `package-lock.json` hace la instalación reproducible con `npm ci`.

Sobre `@vue/tsconfig`: es la configuración base oficial de Vue para TypeScript, cubierta por la autorización de «herramientas necesarias para una configuración TypeScript y Vue válida». No se agregó ningún otro paquete.

## 4. Comandos

```bash
cd web
npm ci                 # instalación reproducible
npm run dev            # http://127.0.0.1:5173 (requiere Django en 127.0.0.1:8000)
npm run test           # Vitest (la integración con DEV se omite si falta SIG_DEV_API)
npm run typecheck      # vue-tsc --noEmit
npm run build          # typecheck + build de producción en web/dist
```

Integración real con DEV (solo lectura):

- PowerShell: `$env:SIG_DEV_API='http://127.0.0.1:8000'; npx vitest run tests/dev`
- bash: `SIG_DEV_API=http://127.0.0.1:8000 npx vitest run tests/dev`

## 5. Proxy y configuración

- **Reenvío:** `vite.config.ts` reenvía `/api` y `/admin` al backend (`SIG_BACKEND_ORIGIN`, por defecto `http://127.0.0.1:8000`). `vite preview` hace lo mismo.
- **Sin `changeOrigin`:** Django recibe el host del frontend y genera `next` en el mismo origen (verificado: `http://127.0.0.1:5173/api/…?page=2…`). El cliente igual descarta el host de `next` (§7).
- **Sin CORS:** la respuesta por el proxy no trae cabeceras `Access-Control-*`, y el backend no se tocó.
- **Variables:**
  - `VITE_API_URL` (vacía = mismo origen) es la única variable que llega al navegador.
  - `SIG_BACKEND_ORIGIN` solo la usa el servidor de Vite.
  - No hay credenciales.

**Pendiente — `web/.env.example`.** No se pudo crear: la configuración de permisos del entorno bloquea cualquier archivo `.env*`, y no se intentó saltar ese bloqueo. Para crearlo a mano:

```
# No guardar credenciales: las variables VITE_ llegan al navegador.
# Origen de la API que usa el navegador. Vacío = mismo origen del frontend (recomendado).
VITE_API_URL=
# Solo para el servidor de desarrollo de Vite: backend al que se reenvían /api y /admin.
SIG_BACKEND_ORIGIN=http://127.0.0.1:8000
```

## 6. Contratos utilizados

Solo endpoints existentes y de lectura:

| Endpoint | Uso |
|---|---|
| `GET /api/infraestructura/zonas/` | Opciones del selector, geometría del predio, procedencia |
| `GET /api/infraestructura/sedes/` | Grupos del selector. Si falla, se agrupa por el código de sede de la zona |
| `GET /api/infraestructura/elementos/?zona=X&page_size=1000` | Infraestructura del predio |
| `GET /api/infraestructura/senderos/?zona=X&page_size=1000` | Senderos y vías internas |

El cliente HTTP (`core/api_client.ts`) cubre:

- GET JSON con timeout de 15 s;
- cancelación por `AbortSignal`;
- errores tipados: `http`, `network`, `timeout`, `invalid-response` y `aborted`;
- recorrido de páginas.

Los componentes no hacen solicitudes.

**Parseo en el límite de entrada (`models.ts`):**

- Formas aceptadas: Point, LineString, Polygon y MultiPolygon, con coordenadas finitas en rango `[lon, lat]`. Los anillos deben estar cerrados y tener al menos 4 posiciones.
- Si un registro trae un id no entero o una geometría malformada, se descarta solo ese registro. Se cuenta y se informa con un aviso técnico en consola y otro visible.
- `geometry: null` es válido: el elemento sigue en el catálogo en memoria (para W4), pero no se dibuja.
- Una zona con geometría inválida se lista igual, y al abrirla aparece el estado «Error de geometría».

## 7. Selección multicampus

**Arranque:**

- Si `?campus=` trae un código válido, se abre ese predio.
- Si trae un código inexistente, se muestra un aviso con el selector y no se elige ningún predio en silencio.
- Sin parámetro y con varias zonas, se muestra la tarjeta «Elija un campus».
- Con una sola zona, se entra directo.

**Cambio de predio:**

- Cada selección cancela la anterior (`AbortController`) y lleva un token.
- Una respuesta cuyo token no es el vigente se ignora, aunque haya llegado completa.
- El URL se actualiza solo cuando el predio se carga bien, así que nunca muestra un predio distinto al dibujado.

**Fallos:**

- Se conserva el último catálogo válido.
- Un aviso dice qué predio falló y cuál se mantiene, y ofrece «Reintentar».
- El selector vuelve al predio activo.
- El nombre y los conteos del encabezado salen del catálogo **cargado**, nunca del pedido.

**Paginación** (`getAllPages` + `merge`):

- Se sigue `next` solo dentro del mismo endpoint; el host se reemplaza por la base propia.
- Se cortan los ciclos (consulta repetida) y se limita a 50 páginas.
- Se deduplica por `id`.
- Se descartan los registros cuya `zone` no es la pedida.

## 8. Geometría y máscara

- **bbox:** se calcula con todas las posiciones de todas las partes y anillos. En MOD cubre las dos partes. Nunca se usa un centroide.
- **Por qué no basta invertir anillos:** MapLibre 6 (geojson-vt) reorienta cada anillo según su **posición** dentro del polígono (el primero es exterior, el resto huecos). Por eso lo que define un hueco es la estructura, no el sentido de giro (riesgo K2).
- **Construcción de la máscara (`buildMask`):**
  - Calcula el anidamiento de todos los anillos del predio.
  - El rectángulo exterior y cada anillo de nivel par (un patio del predio) son polígonos rellenos.
  - Sus hijos directos de nivel impar (las partes del predio, o una isla dentro de un patio) son sus huecos.
  - Así se respetan MultiPolygon, huecos e islas.
  - La salida además respeta RFC 7946: exterior antihorario y huecos horarios.
- **Exterior de la máscara:** el bbox ampliado 10 veces su lado mayor, con un mínimo de 5 km. Supera cualquier vista permitida, también durante el cambio de predio.
- **Validación sobre geometrías reales:** con CAM, MOD y VAL de DEV, en una grilla de 61 × 61 puntos por predio, la máscara cubre exactamente los puntos que **no** están en el predio. Se compara contra una regla par/impar independiente.
- **Datos de DEV:** las tres zonas son MultiPolygon y ninguna tiene huecos. Los huecos y las islas se prueban con casos sintéticos.

## 9. Restricciones de cámara

| Parámetro | Valor |
|---|---|
| Encuadre | `fitBounds` del bbox, sin animación, con *padding* `{top 64, right 56, bottom 48, left 24}` para el botón, el zoom y la atribución |
| Zoom | `minZoom` = zoom de encuadre − 1; `maxZoom` = 20 |
| `maxBounds` | bbox + 50 % del lado mayor (≥ 250 m), unido con el área que cubre la vista al zoom mínimo |

Esa unión en `maxBounds` es necesaria. Sin ella, un predio alto en una pantalla ancha haría que MapLibre forzara un zoom mayor y recortara el predio. Es un caso probado.

**Secuencia de cambio (`frameCampus`):**

1. `setMaxBounds(null)` y `setMinZoom(0)`.
2. `fitBounds` sin animación.
3. Nuevo `setMinZoom` y nuevo `setMaxBounds`.

No depende de `moveend` ni de animaciones.

**Tamaño del contenedor:**

- El encuadre se aplica solo cuando el contenedor tiene tamaño real.
- Un `ResizeObserver` (con `requestAnimationFrame`) recalcula los límites, o completa un encuadre que había quedado pendiente.

## 10. Representación inicial

Simbología provisional, sin teselas, glyphs ni imágenes externas (D-04). Capas, de abajo hacia arriba:

| Capa | Representación |
|---|---|
| `background` | Fondo neutro |
| `campus-fill` | Interior del predio claro |
| Vías internas | Gris, más anchas |
| Senderos peatonales | Gris oscuro, discontinuos y finos |
| Polígonos | Relleno y contorno discretos |
| Líneas de elementos | Contorno fino |
| Puntos | Círculos pequeños naranja con borde blanco |
| `mask` | Cubre el exterior |
| `campus-boundary` | Límite del predio, por encima de la máscara |

Otros detalles:

- **Fuentes por tipo de geometría:** áreas, líneas y puntos van en fuentes separadas, preparadas para la clasificación de W3.
- **Rotación:** está deshabilitada.
- **Atribución y provisionalidad:** la atribución sale de los registros cargados. El aviso «Datos provisionales: N registros sin verificación en campo» incluye la zona, los elementos y los senderos.

## 11. Pruebas

Vitest, ejecutado: **52 aprobadas y 3 omitidas** (las de DEV, que necesitan `SIG_DEV_API`). `vue-tsc --noEmit` pasa sin errores.

| Archivo | Cubre |
|---|---|
| `core/api_client.test.ts` | Parámetros, errores tipados, timeout, cancelación, paginación con host de Django, ciclos, enlace a otro recurso |
| `domain/models.test.ts` | Point, LineString, Polygon, MultiPolygon, null, formas inválidas, procedencia, registros aislados inválidos, respuestas inesperadas, orden `[lon, lat]` |
| `domain/bounds.test.ts` | bbox de polígono, multipolígono y MOD; margen; zoom en Web Mercator; tamaño 0; minZoom = encuadre − 1; maxBounds para un predio alto en pantalla ancha |
| `domain/mask.test.ts` | Polígono, MOD de dos partes, hueco con isla, independencia del giro recibido, orientación RFC 7946, geometría vacía o degenerada |
| `data/campus_api.test.ts` | Endpoints, `page_size=1000`, páginas, deduplicación, exclusión de otra zona, formato inesperado |
| `application/useCampusCatalog.test.ts` | Arranque con 1 y varias zonas, URL válida o inexistente, error de arranque, respuestas tardías MOD → CAM → VAL, fallo con conservación y reintento, geometría inválida, actualización de URL, `dispose` |
| `presentation/CampusPicker.test.ts` | 4 zonas simuladas en 2 sedes, una zona sin sedes, emisión y valor controlado |
| `presentation/map/camera.test.ts` | Secuencia CAM → VAL → MOD → CAM; espera de tamaño; reparto de fuentes y máscara de MOD |
| `presentation/map/CampusMap.test.ts` | Adaptador MapLibre simulado: sin WebGL 2, carga, controles, atribución, cambio de predio, encuadre, contexto perdido, `remove` al desmontar |
| `App.test.ts` | Carga inicial, error con reintento sin texto técnico, predio seleccionado, predio vacío, fallo de cambio, código inexistente |

## 12. Integración con DEV

**Ejecutado contra el backend DEV**, sin escrituras:

| Predio | Elementos | Senderos | Partes |
|---|---:|---:|---:|
| CAM | 77 | 103 | 1 |
| MOD | 166 | 222 | 2 |
| VAL | 22 | 24 | 1 |

Además:

- **Integridad:** 0 descartes y 0 registros de otro predio.
- **Procedencia:** todos los elementos son OSM con `source_ref`.
- **Nombre:** VAL se llama «Vallecitos» (D-06).
- **Sin datos simulados en ejecución:** `src/` no importa fixtures, y la captura del navegador muestra los conteos reales que entrega la API.

**Verificación en navegador** (Edge headless por CDP, script fuera del repositorio, WebGL por SwiftShader):

| Comprobación | Resultado |
|---|---|
| Arranque | Selector y tarjeta «Elija un campus» |
| Secuencia CAM → VAL → MOD → CAM | Cada predio se dibuja, la URL y el encabezado coinciden, y no queda bloqueado por el anterior |
| MOD | Las dos partes visibles y con límite, el exterior neutro y nada del interior tapado |
| Arrastre de 3600 px | Queda acotado |
| Alejar | Se detiene en `minZoom` (el botón «−» se deshabilita) |
| Acercar | Llega a z20 |
| «Ver campus completo» | Restituye el encuadre |
| `?campus=MOD` | Arranque directo |
| `?campus=XYZ` | Aviso |
| Ancho de 420 px | Se ve correcto |
| Consola | Sin errores |
| Red | Ninguna petición fuera del origen del frontend |
| Build de producción (`vite preview`) | MOD se dibuja igual |

Las cifras de píxeles fueron, por ejemplo, 7 % de interior del predio en MOD y 85,9 % de exterior neutro.

**Defecto encontrado y corregido.** En la primera corrida, MapLibre 6 no cargaba su *worker*: lo busca junto a su propio módulo, y Vite lo reempaqueta. Por eso las capas no se dibujaban. Ningún test con jsdom podía detectarlo. Se corrigió publicando el worker con `?url` y llamando a `setWorkerUrl`; la solución funciona en dev y en build.

## 13. Limitaciones pendientes

- **Validación manual:** el navegador fue headless con WebGL por software. Queda una revisión manual en un navegador Windows con GPU, que incluya fluidez y legibilidad a distintos zooms.
- **Estados sin ejecutar en navegador:**
  - el fallo de red real con reintento no se provocó (habría que detener Django);
  - WebGL no disponible y contexto perdido solo están cubiertos con tests simulados.
- **Tamaño:** el bundle JS pesa 1,15 MB (325 kB gzip), además de un worker de 551 kB, casi todo MapLibre. Vite emite la advertencia de tamaño de chunk. La división de código queda para W7.
- **`.env.example`:** pendiente, por el bloqueo de permisos (§5).
- **Simbología:** es provisional. Los puntos no distinguen categorías y no hay etiquetas (no hay glyphs).
- **Tamaño máximo de colección:** el recorrido de páginas está probado con datos simulados; DEV cabe en una sola página.

## 14. Trabajo previsto para W3

- Clasificación cromática por categoría y leyenda, con el panel de capas y sus conteos por predio.
- Glyphs locales con licencia OFL (D-03) y etiquetas con visibilidad por zoom.
- Estilos finales de senderos, vías, entradas y estados de verificación.
- Mantener la máscara y la cámara de W2, y sumar el resaltado de selección (W4).
