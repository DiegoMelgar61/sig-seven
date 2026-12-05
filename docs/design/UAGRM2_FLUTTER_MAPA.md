# UAGRM-2 — Mapa universitario y consulta de infraestructura en Flutter

| Campo | Valor |
|---|---|
| Estado | Implementado; validado con pruebas automáticas y contra el backend DEV. **Sin validación en dispositivo físico** |
| Fecha | 2026-12-04 |
| Referencias | [`REORIENTACION_UAGRM.md`](REORIENTACION_UAGRM.md), [`UAGRM1_CATALOGO_INFRAESTRUCTURA.md`](UAGRM1_CATALOGO_INFRAESTRUCTURA.md) |
| Dependencias nuevas | Ninguna (`flutter_map`, `latlong2`, `geolocator`, `http` ya estaban) |

## 1. Arquitectura

```
mobile/lib/
├── main.dart                          # MaterialApp «Mapa UAGRM»; inicio = CampusMapScreen
├── core/api_client.dart               # transporte HTTP único: API_URL, timeout, UTF-8, ApiException
└── features/
    ├── campus/                        # infraestructura universitaria (capacidad D)
    │   ├── domain/geometry.dart       # GeoJSON → Point / LineString / (Multi)Polygon; null = sin ubicación
    │   ├── domain/models.dart         # Zone, Category, CampusPath, SpatialElement, OrgUnit, Service, Provenance
    │   ├── domain/catalog.dart        # agregado del catálogo; focusPoints() vacío si no hay ubicación real
    │   ├── domain/search.dart         # búsqueda sin tildes, tipos de resultado, filtro del listado
    │   ├── data/campus_api.dart       # lectura paginada de /api/infraestructura/
    │   ├── application/campus_controller.dart  # carga/error/reintento, capas visibles, selección
    │   └── presentation/              # mapa, estilo único, capas+leyenda, ficha, búsqueda, listado
    ├── places/                        # catálogo histórico de monumentos (sin cambios funcionales)
    └── pointing/                      # apuntado por sensores (sin cambios)
```

- `places_api.dart` conserva sus operaciones (`all`, `nearby`) y solo delega el transporte en `core/api_client.dart`. Su contrato con `/api/poi/` no cambió.
- `domain/` no importa Flutter (solo `latlong2`, que es Dart puro).
- El estado se maneja con `ChangeNotifier` + `ListenableBuilder` (SDK), sin paquetes de estado.

## 2. Pantallas y componentes

| Componente | Función |
|---|---|
| `CampusMapScreen` | Pantalla principal: mapa, barra de búsqueda, chips de zonas, botones de capas / listado / ubicación, ficha inferior, menú lateral |
| `LayersSheet` | Panel inferior con interruptores de capa; cada uno muestra el símbolo de la leyenda |
| `InfoPanel` / `showInfoSheet` | Ficha común para zona, sendero, elemento, unidad y servicio; omite campos vacíos |
| `SearchScreen` | Búsqueda con filtros por tipo; devuelve al mapa solo registros localizados |
| `InfrastructureListScreen` | Listado de elementos con búsqueda y filtro por categoría |
| `CatalogStatusView` | Estados de carga y error con «Reintentar», compartidos por búsqueda y listado |

Vista inicial: centro entre Módulos y Campo Universitario; al cargar las zonas se encuadran MOD y CAM. El mapa no tiene límites de cámara: El Vallecito y futuras sedes se alcanzan con los chips de zona o desplazando el mapa.

El catálogo histórico (`MapScreen`) se abre desde el menú lateral, en una ruta propia: no se mezcla con el mapa universitario.

## 3. Contratos consumidos

Todos de solo lectura. La app pide `page_size=500` y sigue `next` hasta el final.

| Endpoint | Forma | Uso |
|---|---|---|
| `zonas/` | GeoJSON sin paginar (MultiPolygon) | Capa de zonas, chips, búsqueda |
| `categorias/` | Lista JSON | Filtro del listado, nombres |
| `senderos/` | GeoJSON paginado (LineString) | Capas de senderos peatonales y vías internas |
| `elementos/` | GeoJSON paginado; `geometry` puede ser `null` | Capa de infraestructura, búsqueda, listado |
| `unidades/` | JSON paginado (`results`), sin geometría | Búsqueda de facultades y unidades |
| `servicios/` | JSON paginado (`results`) | Búsqueda y fichas |

- El cliente acepta lista simple, objeto paginado (`results`) y GeoJSON (`features`).
- Los enlaces `next` llevan el host que vio el servidor; la app conserva ruta y consulta y usa siempre `API_URL`.
- Ids repetidos entre páginas se descartan; un ciclo de `next` se corta a las 100 páginas con un error.
- La carga es una sola vez por sesión (las seis consultas en paralelo); búsqueda, listado y mapa comparten los datos.

## 4. Capas y leyenda

Definidas una sola vez en `presentation/map_style.dart` (`layerStyles`); el mapa y la leyenda leen la misma configuración.

| Capa | Símbolo | Color |
|---|---|---|
| Zonas universitarias | Área con borde | Azul `#1565C0` |
| Senderos peatonales | Línea 2,5 px | Verde `#2E7D32` |
| Vías internas | Línea 4 px | Marrón `#795548` |
| Infraestructura localizada | Marcador / área | Rojo `#C62828` |
| Selección actual | — | Ámbar `#FF8F00` (no coincide con ninguna capa) |
| Tu ubicación | Ícono | Azul `#1E88E5` |

Las capas se seleccionan al tocarlas (detección de impacto de `flutter_map`): zona → código, sede, superficie, estado de levantamiento y fuente; sendero → tipo, zona, longitud, superficie del piso y fuente.

## 5. Búsqueda, fichas y datos sin ubicación

- Busca por nombre, código y categoría o tipo, sin distinguir tildes ni mayúsculas. Filtros: zonas, facultades, otras unidades, infraestructura, servicios.
- Un resultado está **localizado** solo si tiene geometría propia (zona, elemento) o si alguna de sus ubicaciones apunta a un elemento con geometría (unidad, servicio).
- Registros sin ubicación (hoy, las 18 facultades) muestran **«Ubicación pendiente de levantamiento.»**, con un ícono de ubicación tachada; su ficha no ofrece «Ver en el mapa» y no se dibuja ningún marcador.
- La posición del usuario nunca se usa para ubicar una unidad.
- Las fichas muestran «Dato importado, sin verificar en campo» cuando `verification_status` no es VERIFICADO, y la fuente con su atribución.

## 6. Configuración

```bash
cd mobile
flutter run --dart-define=API_URL=http://<IP-de-tu-PC>:8000
```

Sin `API_URL`, la app usa `http://10.0.2.2:8000` (emulador). La ubicación del usuario se pide solo al tocar «Mi ubicación»; sin permiso el mapa funciona igual.

## 7. Pruebas

| Prueba | Archivo |
|---|---|
| Transporte: host de `next`, errores HTTP, de red y de formato | `test/core/api_client_test.dart` |
| Geometrías GeoJSON, nulas y no soportadas | `test/features/campus/domain/geometry_test.dart` |
| Modelos, procedencia, foco de elementos y unidades sin ubicación | `test/features/campus/domain/models_test.dart` |
| Búsqueda, filtros, texto obligatorio, listado | `test/features/campus/domain/search_test.dart` |
| Paginación, deduplicación, formatos de respuesta, recurso caído, ciclo de `next` | `test/features/campus/data/campus_api_test.dart` |
| Estados de carga, error y reintento; capas; selección | `test/features/campus/application/campus_controller_test.dart` |
| Mapa: zonas y senderos dibujados, capas, selección de zona, búsqueda de facultad, listado vacío, error y reintento | `test/features/campus/presentation/campus_map_screen_test.dart` |

Resultados (2026-12-04): `flutter test` 42/42; `flutter analyze` sin errores ni avisos nuevos (ver §8); `flutter build apk --debug` correcto.

Verificación contra DEV con el mismo `CampusApi` de la app: 3 zonas (CAM 119.897,7 m²; MOD 347.429,7 m² en 2 partes; VAL 348.628,1 m²), 349 senderos con ids únicos (CAM 103, MOD 222, VAL 24; 256 peatonales y 93 vías internas), 18 facultades sin ubicación (las 18 con el texto obligatorio), 27 categorías, 0 elementos, 0 servicios, atribución «© colaboradores de OpenStreetMap». `/api/poi/` responde 200.

## 8. Limitaciones

- **No se probó en un dispositivo Android físico**: no había ninguno conectado. GPS, permisos, rendimiento con 349 líneas y legibilidad en pantalla real quedan pendientes.
- Hoy no hay elementos ni servicios en el catálogo: la capa de infraestructura y el listado muestran su estado vacío.
- La red de senderos se dibuja tal como fue importada; tramos desconectados o fuera de zona son datos, no errores de visualización. No hay rutas.
- Las teselas base vienen de `tile.openstreetmap.org` (igual que la pantalla histórica); requieren conexión y respetar su política de uso.
- `flutter analyze` informa la deprecación de `package:flutter/material.dart` en favor de `material_ui` en todos los archivos de UI (también en los existentes). Migrar exige una dependencia nueva; queda fuera de esta fase.
- El catálogo se carga una vez por sesión; para ver datos nuevos hay que reabrir la app.

## 9. Requisitos para incorporar el levantamiento de campo

- Cargar cada edificio, oficina, laboratorio o servicio en `ELEMENTO_ESPACIAL` con su categoría y su geometría real (punto o polígono), fuente `CAMPO` y, si se verificó, evidencia en observaciones.
- Vincular unidades a elementos con `UBICACION_UNIDAD` (por ejemplo, decanatura de una facultad) y servicios con `ELEMENTO_SERVICIO`.
- No hace falta cambiar la app: los elementos aparecen en la capa de infraestructura, el listado y la búsqueda, y las facultades vinculadas a un elemento con geometría pasan a ser localizables.
- Si se agrega un tipo de geometría distinto de Point, LineString, Polygon o MultiPolygon, hay que ampliar `domain/geometry.dart`.
