# UAGRM-1 — Catálogo geográfico de infraestructura universitaria

| Campo | Valor |
|---|---|
| Estado | Implementado en DEV (sin commit) |
| Fecha | 2026-12-04 |
| Referencia funcional | [`REORIENTACION_UAGRM.md`](REORIENTACION_UAGRM.md) |
| Dominio | app Django `infraestructura` (`backend/infraestructura/`) |

## 1. Modelo físico

| Tabla | Geometría | Relación | Clave estable |
|---|---|---|---|
| `FUENTE_DATOS` | — | Una fila por proveedor: licencia, atribución, `ESTADO_REUTILIZACION` | `CODIGO` |
| `SEDE` | — | 1 sede → N zonas | `CODIGO` |
| `ZONA` | MULTIPOLYGON | N:1 sede | `CODIGO`; `UQ_ZONA_FUENTE_ID_ORIGEN` |
| `CATEGORIA` | — | Jerárquica (`CATEGORIA_PADRE_ID`); `TIPO_GEOMETRIA` opcional (PUNTO / POLIGONO) | `CODIGO` |
| `ELEMENTO_ESPACIAL` | POINT, POLYGON o MULTIPOLYGON; **nula si no está ubicado** | N:1 zona, N:1 categoría, contenedor opcional (`ELEMENTO_PADRE_ID`) | `CODIGO`; `UQ_ELEMENTO_FUENTE_ID_ORIGEN` |
| `UNIDAD_ORGANIZACIONAL` | — (sin geometría propia) | Jerárquica; sede opcional | `CODIGO`; `UQ_UNIDAD_FUENTE_ID_ORIGEN` |
| `UBICACION_UNIDAD` | — | N:M unidad ↔ elemento, con `FUNCION` | `UQ_UBICACION_UNIDAD_ELEMENTO_FUNCION` |
| `ELEMENTO_SERVICIO` | — | N:M elemento ↔ categoría de servicio, con horario | `UQ_ELEMENTO_SERVICIO_CATEGORIA` |
| `SENDERO` | LINESTRING | N:1 zona | `UQ_SENDERO_FUENTE_ID_ORIGEN` |

Decisiones:

- **Sin geometrías duplicadas:** la zona solo vive en `ZONA`, los tramos solo en `SENDERO` y los elementos solo en `ELEMENTO_ESPACIAL`. Unidades y servicios no tienen geometría: se ubican a través de elementos.
- **Sin posiciones ficticias:** un elemento o una unidad pueden existir sin ubicación (`GEOMETRIA` nula, lista de ubicaciones vacía).
- **Procedencia común** (`ZONA`, `ELEMENTO_ESPACIAL`, `UNIDAD_ORGANIZACIONAL`, `SENDERO`): `FUENTE_DATOS_ID`, `ID_ORIGEN`, `VERSION_ORIGEN`, `FECHA_CAPTURA`, `ESTADO_VERIFICACION` (IMPORTADO / VERIFICADO / RECHAZADO) y `OBSERVACIONES`. `FUENTE_DATOS` evita repetir licencia y atribución en cada fila.
- **Restricciones en la base:** `CK_ZONA_GEOMETRIA_VALIDA`, `CK_SENDERO_GEOMETRIA_VALIDA`, `CK_ELEMENTO_GEOMETRIA_VALIDA` (`ST_IsValid`) y `CK_ELEMENTO_TIPO_GEOMETRIA` (`GeometryType` ∈ POINT, POLYGON, MULTIPOLYGON). SRID 4326 por tipo de columna.
- **Validaciones del modelo (`clean`, usadas por el admin y el importador):** fuente bloqueada no admitida; VERIFICADO exige evidencia en observaciones; geometría compatible con la categoría; elemento contenedor en la misma zona.
- `ZONA.ESTADO_COBERTURA` (NO_INICIADA / EN_CURSO / COMPLETA) distingue tener el predio de tener su infraestructura levantada. Las tres zonas quedan en NO_INICIADA.
- `SENDERO` no guarda topología: la red se diagnostica y no se repara.

## 2. Fuentes y licencias

| Fuente | Licencia | Estado | Uso |
|---|---|---|---|
| `OSM` | ODbL 1.0, «© colaboradores de OpenStreetMap» | AUTORIZADA | Zonas y senderos. La API expone la atribución. Una base derivada distribuida públicamente queda sujeta a ODbL |
| `CONSIGNA_INF442` | Documento académico | AUTORIZADA | Nombres de las 18 facultades (pág. 2), sin sede ni ubicación |
| `LEVANTAMIENTO_COMIDA_2026` | No acreditada (Google Maps, Esri World Imagery) | **BLOQUEADA** | No se importa |
| `CAMPO` | Datos propios | AUTORIZADA | Para cargas manuales futuras desde el admin |

## 3. Importación

Comando `import_infrastructure` (dry-run por defecto, `--apply` explícito). Lee `INFRAESTRUCTURA_GIS_DIR` y `data/catalog.json`.

- Valida acceso, CRS (sin `crs` = WGS84 por RFC 7946; otro CRS se rechaza), tipo, validez y rango de cada geometría, identificador de origen, duplicados y zona.
- Identidad: zona por `CODIGO`; sendero por `OSM` + `way/<id>/<parte>`; categorías y unidades por `CODIGO`. Nunca por nombre.
- Acciones: INSERTAR, ACTUALIZAR, SIN_CAMBIOS, RECHAZADO, PROTEGIDO (fila VERIFICADO que cambió en origen: no se pisa), BLOQUEADO (fuente no autorizada).
- Todo se escribe en una transacción; un archivo obligatorio ausente o ilegible detiene la importación sin escribir.
- Contrasta el área de cada zona con `superficies_zonas.csv` (ignora las filas `total`).

Resultado en DEV (2026-12-04):

| Grupo | Primera ejecución | Segunda ejecución |
|---|---|---|
| Fuentes | 4 insertadas | 4 sin cambios |
| Sedes | 1 | 1 sin cambios |
| Categorías | 27 | 27 sin cambios |
| Unidades (facultades) | 18 | 18 sin cambios |
| Zonas | 3 (CAM 119.897,7 m²; MOD 347.429,7 m²; VAL 348.628,1 m², coinciden con el CSV) | 3 sin cambios |
| Senderos | 349 (CAM 103, MOD 222, VAL 24) | 349 sin cambios |
| Establecimientos y sus superficies | 13 + 13 bloqueados | Ídem |
| Rechazados | 0 | 0 |

## 4. Diagnóstico de la red (`check_infrastructure`)

| Zona | Tramos | Componentes | Extremos sueltos | Fuera del componente principal |
|---|---|---|---|---|
| CAM | 103 | 2 (102, 1) | 39 | 1 |
| MOD | 222 | 7 (204, 10, 2, 2, 2, 1, 1) | 61 | 18 |
| VAL | 24 | 1 | 10 | 0 |

- Conexión = vértice compartido (7 decimales). Un extremo suelto es un final de tramo que no toca ningún otro vértice. El conteo de PIV-01 usaba otro criterio (solo extremos entre sí), por eso sus cifras eran mayores; los componentes coinciden.
- 4 tramos quedan parcialmente fuera de su zona (3 en MOD, 1 en VAL); se conservan como en el origen.
- **La red no está validada para navegación.** La validación topológica corresponde a la fase de rutas.

## 5. Migración y respaldo

- Respaldo previo: `backend/var/backups/dev_pre_uagrm1_20261204.dump` (formato custom, SHA-256 `afe21542…4278`, fuera de Git).
- Rollback verificado en una base temporal restaurada desde ese respaldo: `migrate infraestructura` y `migrate infraestructura zero` dejaron la huella de tablas y datos idéntica a DEV; la base temporal se eliminó.
- `infraestructura.0001_initial` solo crea las 9 tablas nuevas con sus índices y restricciones; no altera tablas existentes.

## 6. Pendiente (fuera de UAGRM-1)

- Levantamiento de edificios, unidades, servicios, seguridad y entradas.
- Acreditar o reemplazar la fuente de los establecimientos de comida.
- Validación topológica y rutas (UAGRM-3).
- Cliente Flutter (UAGRM-2).
