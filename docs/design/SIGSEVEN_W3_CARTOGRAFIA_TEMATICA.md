# W3 — Cartografía temática, capas, leyenda y etiquetas

| Campo | Valor |
|---|---|
| Estado | Implementado y verificado en navegador (Edge headless con WebGL por SwiftShader) |
| Fecha | 2026-12-04 |
| Alcance | `web/` solamente. Sin cambios en backend, PostgreSQL, Flutter ni estándares |
| Referencias | `SIGSEVEN_WEB_BLUEPRINT.md` (D-03 glyphs locales, D-04 sin mapa base externo); `SIGSEVEN_W2_VISOR_WEB.md`; `ARCHITECTURE_STANDARD.md` §4 bis |

El visor de W2 pasa a ser un mapa temático: cada elemento se dibuja según su categoría raíz real, el usuario muestra u oculta capas desde un panel lateral, la leyenda refleja lo que se ve y los nombres útiles aparecen progresivamente al acercarse.

---

## 1. Componentes y archivos

| Capa | Archivo | Responsabilidad |
|---|---|---|
| domain | `domain/models.ts` | `Category` y `parseCategories`; `areaM2` en `SpatialElement` |
| domain | `domain/catalog.ts` | `records` en el resumen (zona + elementos + senderos) |
| domain | `domain/classification.ts` | Índice jerárquico, grupo por categoría raíz, conteos por campus y por geometría, conteo de senderos por tipo |
| domain | `domain/layer_filters.ts` | Contrato de visibilidad (`LayerVisibility`, `toggle`, `isElementVisible`) y leyenda (`legendFor`) |
| domain | `domain/labels.ts` | Rangos de glyphs, texto apto, nombres informativos, punto interior, niveles por zoom |
| data | `data/campus_api.ts` | `categories()` → `GET /api/infraestructura/categorias/` |
| application | `application/useCampusCatalog.ts` | Carga las categorías una vez al arrancar; expone `index` |
| application | `application/useMapLayers.ts` | Estado reactivo de visibilidad, conservado entre campus |
| presentation | `presentation/LayerPanel.vue` | Panel plegable: grupos, categorías, circulación, «Mostrar todo» y leyenda |
| presentation | `presentation/MapLegend.vue`, `LegendSwatch.vue` | Leyenda dinámica y muestras con los colores de las capas |
| presentation/map | `map/layers.ts` | Simbología por grupo, capas, filtros (`layerFilters`), capas de etiquetas, URL de glyphs |
| presentation/map | `map/CampusMap.vue` | Aplica visibilidad con `setFilter` (sin `setData` ni recrear el mapa) |
| raíz | `App.vue` | Composición: panel + mapa; clasificación y leyenda como `computed` |
| recursos | `public/glyphs/**`, `public/favicon.svg` | Glyphs PBF locales y su licencia; icono propio (evita el 404 de `/favicon.ico`) |
| script | `scripts/fetch_glyphs.mjs` | Descarga reproducible de los glyphs con commit fijado y SHA-256 |

No cambian `bounds.ts`, `mask.ts`, `camera.ts`, `api_client.ts`, la paginación, el descarte de respuestas tardías ni la corrección del worker de MapLibre.

## 2. Fuentes de datos

| Dato | Endpoint | Uso |
|---|---|---|
| Categorías | `GET /api/infraestructura/categorias/` (lista no paginada, 27 en DEV) | Jerarquía `code` → `parent`; se pide una vez al arrancar |
| Elementos | `GET /api/infraestructura/elementos/?zona=…` | `category`, `name`, `area_m2`, geometría, `verification_status` |
| Senderos | `GET /api/infraestructura/senderos/?zona=…` | `path_type` (`PEATONAL`, `VEHICULAR_INTERNO`) |

Si las categorías no cargan, el visor sigue funcionando: todo cae en el grupo «Otras categorías» y se registra un aviso técnico en consola.

## 3. Jerarquía de categorías y grupos

El grupo de un elemento es la **categoría raíz** de su categoría, obtenida subiendo por `parent` desde los datos del servidor. No hay clasificación escrita en el código. Reglas:

- una categoría desconocida o vacía pertenece a `OTROS` («Otras categorías») y sigue visible con estilo genérico; la vacía se lista como «Sin categoría» y se puede filtrar;
- un padre inexistente o un ciclo detienen la subida sin fallar;
- en el panel y en la leyenda solo aparecen grupos y categorías **con registros** en el campus activo.

Raíces actuales en DEV (7): EDIFICACION, DEPORTE, AREA_VERDE, SERVICIO, ALIMENTACION, SEGURIDAD, ACCESO.

Conteos por campus (DEV, 2026-12-04):

| Grupo | CAM | MOD | VAL |
|---|---:|---:|---:|
| Edificaciones y ambientes | 66 | 115 | 19 |
| Deporte | 1 | 8 | 1 |
| Áreas verdes | — | 1 | — |
| Servicios | 2 | 18 | 1 |
| Alimentación | 1 | 1 | — |
| Seguridad | 1 | — | — |
| Accesos | 6 | 23 | 1 |
| Senderos peatonales | 88 | 166 | 2 |
| Vías internas | 15 | 56 | 22 |

La suma de los grupos coincide con el total de elementos de cada campus (sin duplicados; verificado en la integración DEV).

## 4. Capas, estilos y simbología

Correspondencia de presentación explícita (`GROUP_STYLES` en `map/layers.ts`). Una raíz nueva en la base se dibuja con el estilo de `OTROS` hasta que se le asigne uno.

| Grupo | Relleno | Contorno | Punto |
|---|---|---|---|
| EDIFICACION | `#e6dfd2` | `#8d7b68` | `#6d4c41` |
| DEPORTE | `#a5d6a7` | `#43a047` | `#2e7d32` |
| AREA_VERDE | `#dcedc8` | `#9ccc65` | `#689f38` |
| SERVICIO | `#d5d9de` | `#8a939c` | `#00838f` |
| ALIMENTACION | `#ffe0b2` | `#fb8c00` | `#ef6c00` |
| SEGURIDAD | `#ffcdd2` | `#e53935` | `#c62828` |
| ACCESO | `#bbdefb` | `#1e88e5` | `#1565c0` |
| OTROS | `#e0e0e0` | `#9e9e9e` | `#616161` |

Otros colores: límite del campus `#1565c0` (mismo azul de zonas que la app móvil), vías internas `#a1887f` (anchas, 2→10 px entre z15 y z19), senderos peatonales `#2e7d32` (finos, discontinuos).

Orden de capas (de abajo hacia arriba):

1. fondo, relleno del campus;
2. áreas de suelo (DEPORTE, AREA_VERDE, SERVICIO: canchas, jardines, parqueos), con su contorno. Un polígono de edificio cargado bajo SERVICIO también quedaría debajo de los senderos;
3. vías internas, senderos peatonales;
4. áreas restantes (edificaciones y otras), con su contorno;
5. líneas de elementos, puntos (círculos por grupo);
6. máscara, límite del campus;
7. etiquetas: intermedias, de puntos y generales. Las capas superiores se ubican primero ante colisiones.

Polígonos, líneas y puntos usan capas distintas. Los polígonos no llevan marcador. No se altera ninguna geometría: las etiquetas de áreas usan un punto interior calculado aparte.

## 5. Visibilidad y filtros (contrato para W4)

`LayerVisibility` separa tres conceptos:

| Concepto | Campo | Efecto |
|---|---|---|
| Visibilidad de capa | `hiddenGroups`, `hiddenPaths` | Oculta un grupo temático o un tipo de sendero |
| Filtro por categoría | `hiddenCategories` | Oculta una categoría dentro de un grupo visible |
| Registros del catálogo | — | Nunca cambian; los conteos del panel no dependen de lo oculto |

- Es inmutable: `toggle(visibility, key, code)` devuelve un estado nuevo.
- `layerFilters(visibility)` combina el filtro base de cada capa con la visibilidad. `CampusMap` lo aplica con `map.setFilter`: no hay `setData`, no se recrea el mapa ni se vuelve a pedir el catálogo (verificado: 5 peticiones a la API antes y después de alternar capas).
- Las etiquetas respetan la misma visibilidad que su elemento.
- El estado se conserva al cambiar de campus.

## 6. Leyenda

`legendFor(groups, paths, visibility)` devuelve solo lo que el mapa dibuja ahora:

- grupos visibles con al menos un elemento visible **con geometría**; los elementos sin geometría cuentan en el panel (con la nota «N sin ubicación en el mapa»), pero no en la leyenda;
- una muestra por tipo de geometría presente (área, línea, punto);
- tipos de sendero visibles con registros;
- el límite del campus.

Procedencia: «Todos los registros son provisionales: importados y sin verificación en campo» cuando ningún registro está verificado. Si hay mezcla, «N de M registros son provisionales». Si todo está verificado, se indica. En DEV todo es `IMPORTADO` (CAM 181, MOD 389, VAL 47 registros, zona incluida).

## 7. Glyphs locales y licencias

- Origen: `openmaptiles/fonts`, rama `gh-pages`, commit `025ff2b2f84cc0fdf11f7b1d74b3a784595fe7a4` (PBF SDF generados con fontnik).
- Fuentes: «Klokantech Noto Sans Regular» y «Klokantech Noto Sans Bold»; sus rangos latinos provienen de Noto Sans.
- Licencia: SIL Open Font License 1.1. Copia en `public/glyphs/OFL.txt`, del commit `d48c5fce2fc58b55c98d353558d807cac45e7262` (`noto-sans/LICENSE`). La OFL permite redistribuir las fuentes junto con el software.
- Rangos publicados: `0-255` (Latín básico y Latin-1: tildes, ñ, ¿, ¡, º) y `8192-8447` (puntuación general: – — “ ” …). Tamaños: 75 579, 29 024, 80 184 y 29 351 bytes.
- Ruta exacta que usa MapLibre: `glyphs: <origen><BASE_URL>glyphs/{fontstack}/{range}.pbf`, armada por concatenación para no codificar las llaves. Se sirve desde el mismo origen del visor, sin servicios de terceros en tiempo de ejecución.
- Reproducción: `node scripts/fetch_glyphs.mjs` (desde `web/`) descarga los cuatro archivos y la licencia y verifica el SHA-256.
- Todos los nombres de DEV usan caracteres dentro de 0-255 (máximo U+00FA). `labelText` garantiza que nunca se pida un rango ausente: quita la tilde solo a la letra sin glyph y, si aun así falta alguno, no rotula.

## 8. Etiquetas

Solo se rotulan nombres informativos. Se descartan:

- nombres vacíos o con «sin nombre» (los 88 «Edificio sin nombre en OSM (way/…)»);
- nombres con referencia OSM `way/…`, `node/…` o `relation/…` («Parqueo (way/…)», «Cancha (way/…)», «Entrada (node/…)»);
- nombres iguales a su categoría («Entrada» en ENTRADA);
- descripciones genéricas de la importación (`GENERIC_NAMES`: «Portón de acceso al predio», que aparece en los tres campus);
- nombres repetidos tres o más veces en el campus.

Nunca se inventa un nombre. El texto se normaliza a NFC y se compactan los espacios.

| Nivel | Contenido | Zoom mínimo | Tipografía |
|---|---|---:|---|
| General | Áreas con nombre y ≥ 1000 m² | 15 | Bold 11,5→14 |
| Intermedio | Resto de áreas con nombre | 17 | Regular 11→13 |
| Cercano | Puntos con nombre (debajo del círculo, color del grupo) | 17,5 | Regular 11→12,5 |

- Halo blanco de 1,5 px, `text-max-width` 7, `text-padding` 4, sin superposición (`text-allow-overlap: false`).
- `symbol-sort-key` = −superficie: dentro de un mismo nivel, ante colisión gana el área mayor; entre niveles manda el orden de las capas (general > puntos > intermedio).
- El nivel general empieza en z15 porque MOD, con dos partes separadas, se encuadra por debajo de z16.
- Etiquetas posibles en DEV: CAM 52 (6 generales, 40 intermedias, 6 puntos), MOD 61 (15/41/5), VAL 4 (2/2/0).
- Punto interior: centroide de la parte mayor si cae dentro; si no, centro del tramo más ancho a su latitud. Se calcula en coordenadas relativas al primer vértice: con valores absolutos (~−63, −17) la cancelación numérica desplazaba el centroide de edificios pequeños fuera del polígono. La integración DEV lo detectó en «Módulo 237» y quedó cubierto por un test.

## 9. Responsive

- **Escritorio:** panel lateral de 300 px. Al plegarlo queda un carril de 44 px y el mapa se ensancha (979 → 1235 px); el `ResizeObserver` de W2 ajusta los límites sin recrear el mapa.
- **≤ 720 px:** el panel arranca cerrado. Al abrirlo se superpone al mapa con sombra y se cierra con su botón; el mapa no cambia de tamaño. Sin desbordamiento horizontal (verificado a 420 px).
- El panel es un `aside` con `aria-label`; los botones de abrir y cerrar tienen `aria-label` y `aria-expanded`, y el foco pasa al botón que reemplaza al pulsado. Las casillas son nativas; la de un grupo con categorías ocultas queda en estado indeterminado.

## 10. Pruebas automatizadas

`npm run test`: 16 archivos, 93 pruebas pasan y 4 se omiten (integración DEV). Con `SIG_DEV_API`, 97 pasan.

| Archivo | Cubre |
|---|---|
| `domain/classification.test.ts` | Padre e hijas, categoría desconocida o vacía, ciclos, categorías vacías omitidas, conteos por campus, tipos de geometría, sin categorías, senderos |
| `domain/layer_filters.test.ts` | Alternar inmutable, grupo vs categoría, catálogo intacto, leyenda = capas activas, exclusión de vacíos, simbología por tipo, actualización |
| `domain/labels.test.ts` | Nombres válidos, sin nombre, referencias OSM, nombre = categoría, genéricos, tildes/ñ/signos, NFC, rangos de glyph, niveles y umbrales, prioridad, repetidos, punto interior (cóncavo, MultiPolygon, coordenadas reales) |
| `presentation/map/layers.test.ts` | Glyphs locales, fuentes, capas por geometría, orden, halo y prioridad, simbología y OTROS, propiedades de fuentes, filtros combinados |
| `presentation/LayerPanel.test.ts` | Grupos y conteos, categorías hijas, eventos, estado oculto e indeterminado, registros sin ubicación, «Mostrar todo», leyenda por campus, campus vacío, plegado y foco |
| `presentation/map/CampusMap.test.ts` | Alternar capas solo llama a `setFilter`: sin `setData`, sin nuevo mapa, sin re-encuadre |
| `App.test.ts` | Ocultar no recarga el catálogo; la visibilidad se conserva al cambiar de campus; fallo de categorías |
| `domain/models.test.ts`, `data/campus_api.test.ts` | `parseCategories`, `areaM2`, endpoint de categorías |
| Regresiones W2 (sin cambios) | Geometría de MOD, máscara, cámara, cambio de campus, respuestas tardías, errores de API, atribución |
| `dev/dev_catalog.test.ts` (DEV) | 7 raíces reales, sin OTROS, sumas sin duplicar, EDIFICIO = área y ENTRADA = punto, tipos de sendero, todo provisional, etiquetas sin genéricos, caracteres dentro de los glyphs, punto interior dentro del polígono, 88 sin nombre excluidos |

## 11. Verificación en navegador real

Edge headless (CDP, SwiftShader) contra Vite dev y contra el build de producción (`vite preview`), con datos DEV:

| # | Comprobación | Resultado |
|---|---|---|
| 1 | MOD abre con sus dos partes, panel y leyenda | Correcto |
| 2 | Ocultar y volver a mostrar senderos y vías | La leyenda los quita y los repone; píxeles de sendero 0,01 % → 0 % → 0,01 % |
| 3 | Ocultar «Edificaciones y ambientes» | Píxeles de edificio 1,65 % → 0,04 %; la leyenda lo quita |
| 4 | Filtros sin recarga | 5 peticiones a la API antes y después |
| 5 | Etiquetas al acercar | General en el encuadre de MOD y CAM; intermedias y puntos al acercar |
| 6 | Sin nombres genéricos | Ninguna etiqueta «sin nombre», `way/…` ni «Portón…» |
| 7 | Tildes y ñ | «Laboratorio Hidráulica», «Facultad de Ciencias Exactas y Tecnología», «Módulo 220, 221, 231» |
| 8 | Glyphs | `/glyphs/…Regular/0-255.pbf` y `…Bold/0-255.pbf` con 200 |
| 9 | Errores | Sin 404, sin errores de fuente ni de consola, sin peticiones externas |
| 10 | CAM y VAL | Grupos y conteos propios de cada campus (tabla §3) |
| 11 | Regreso a MOD | Máscara y encuadre idénticos al primer ingreso (mismos píxeles) |
| 12 | Panel plegado en escritorio | El mapa se ensancha de 979 a 1235 px |
| 13 | 420 px | Panel cerrado al inicio, se abre encima y se cierra; sin desborde horizontal |
| 14 | Build de producción | Mismo resultado: glyphs 200, sin fallos ni peticiones externas |

Los avisos «GPU stall due to ReadPixels» provienen de SwiftShader al capturar la pantalla, no de la aplicación.

La huella de la base DEV (`w1_fp.sql`) es idéntica antes y después: W3 no escribe en PostgreSQL.

## 12. Limitaciones

- Los círculos de punto no participan en la detección de colisiones de MapLibre: una etiqueta de área puede quedar sobre un punto cercano.
- Umbrales de zoom fijos (15 / 17 / 17,5), elegidos con los tres campus actuales. Un campus mucho mayor podría requerir umbrales relativos al encuadre.
- La regla «sin nombre» también descartaría un nombre legítimo que contenga esa frase; hoy no hay ninguno en DEV.
- `GENERIC_NAMES` es una lista explícita basada en los datos DEV actuales; una nueva descripción genérica de importación requiere agregarla o corregir el dato en origen.
- Solo los rangos 0-255 y 8192-8447 están publicados; un nombre con letras fuera de ellos pierde la tilde o no se rotula.
- Todo DEV está sin verificar: no hay simbología diferenciada para datos verificados más allá de la nota de la leyenda.
- `web/.env.example` sigue pendiente (bloqueado por la configuración de permisos, ver W2).
- `npm audit` informa avisos moderados en dependencias de desarrollo (`@vue/test-utils` → `js-beautify` → `glob`/`minimatch`), previos a W3 y sin efecto en el build.

## 13. Reservado para W4

Ficha completa de un elemento al seleccionarlo (color de selección `#FF8F00`), tabla de infraestructura, búsqueda, resaltado y encuadre de un elemento, y uso del contrato `LayerVisibility` desde esas vistas. W3 no implementa ninguna de ellas.
