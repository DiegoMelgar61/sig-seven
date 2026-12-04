# W7 — Aceptación integral Web + Mobile, estabilización, seguridad y entrega académica

| Campo | Valor |
|---|---|
| Estado | Aceptado técnicamente con validación física pendiente (dictamen B, sección 21) |
| Fecha | 2026-12-04 |
| Alcance | Estabilización de Flutter, protecciones de Django Admin, validación Web, backend, Android e integración, documentación de entrega. Sin migraciones, sin dependencias nuevas, sin cambios de DEV ni del visor Web |
| Referencias | `SIGSEVEN_WEB_BLUEPRINT.md`; `SIGSEVEN_W2_VISOR_WEB.md` a `SIGSEVEN_W6_MOBILE_OPERATIVO.md`; `UAGRM3_NAVEGACION_INTERNA.md`; `UAGRM6_APUNTADO_GEOGRAFICO.md`; `UAGRM7_*` (OCR); `ENGINEERING_RULES.md`; `ARCHITECTURE_STANDARD.md` |

---

## 1. Resumen ejecutivo

W7 cierra la hoja de ruta W0–W7. Se validó la APK final en el emulador y se corrigieron cuatro defectos reales: el aviso por un registro trasladado de campus, el uso de posiciones GPS en caché, la mezcla de tratamientos en la interfaz y tres brechas de procedencia en Django Admin. Se repitieron todas las pruebas de backend, Web y Flutter y se verificó la integración con DEV sin alterarla.

El apuntado está **aceptado técnicamente**. Su **precisión física sigue pendiente**: no hubo un teléfono Android físico disponible.

## 2. Estado heredado

| Fase | Estado recibido |
|---|---|
| W5 | 191 pruebas backend, 180 Web y 9 de integración DEV. Operaciones SIG demostradas en una base aislada. Riesgos de borrado y procedencia OSM abiertos |
| W6 | 195 pruebas Flutter más 2 de DEV. APK de depuración compilada pero **no reinstalada** tras las últimas correcciones. Dos pendientes: un elemento trasladado se perdía sin aviso y la interfaz mezclaba voseo y usted |
| Datos | 3 zonas, 265 elementos (CAM 77, MOD 166, VAL 22), 349 senderos (103, 222, 24), 18 unidades, 3 servicios y 27 categorías, todos en `IMPORTADO` |

## 3. Alcance W7

| Se hizo | No se hizo (por regla) |
|---|---|
| Correcciones vinculadas a defectos reproducidos o a riesgos de seguridad | Rediseños, nuevos motores (mapas, rutas, OCR, localización) |
| Pruebas nuevas de regresión | Cámara contextual o realidad aumentada |
| Validación en emulador, navegador, API y DEV de solo lectura | Migraciones, cambios de DEV, despliegue público |
| Documentación de entrega y defensa | Cambios en los estándares (R16/R17), `npm audit fix --force` |

## 4. Arquitectura final

Sin cambios estructurales:

- **Backend:** Django, DRF y GeoDjango sobre PostgreSQL/PostGIS, Dijkstra para las rutas, Tesseract para el OCR y Django Admin para el mantenimiento.
- **Web:** Vue 3, TypeScript, Vite y MapLibre GL JS.
- **Mobile:** Flutter Android con GPS, brújula, OCR y rutas.

Ambos clientes consumen el mismo catálogo (`/api/infraestructura/`); no hay una segunda base de infraestructura. Los cambios de W7 quedan dentro de módulos existentes:

| Archivo | Cambio |
|---|---|
| `backend/infraestructura/admin.py` | El Admin no borra registros OSM, no atribuye registros manuales a OSM y no renombra ni borra la fuente OSM |
| `mobile/lib/features/campus/application/campus_controller.dart` | Distingue un registro trasladado de campus de uno eliminado |
| `mobile/lib/features/campus/presentation/campus_map_screen.dart` | Aviso del traslado con la acción explícita «Ver en CÓDIGO» |
| `mobile/lib/features/pointing/domain/sensor_readings.dart` | `GpsFix.time` y `agedFix` (posiciones en caché previas a la sesión) |
| `mobile/lib/features/pointing/data/device_sensors.dart` | Traslada la marca temporal del proveedor |
| `mobile/lib/features/pointing/application/campus_pointing_controller.dart` | Aplica `agedFix` desde el inicio de cada sesión |
| Textos de `campus`, `pointing` y `core` | Tuteo neutro |

## 5. Resultado de la APK final

| Campo | Valor |
|---|---|
| Archivo | `mobile/build/app/outputs/flutter-apk/app-debug.apk` (no versionado) |
| Configuración | `flutter build apk --debug --dart-define=API_URL=http://10.0.2.2:8000` (solo emulador) |
| Compilación | Correcta, 2026-12-04 19:12:57 (-04:00) |
| Tamaño | 198 428 814 bytes (≈ 189 MiB; depuración, sin reducción) |
| SHA-256 | `1ad150fbeb202f8e82b550bdd59a715e0a274e7baeeefe70386951d05c572638` |
| Instalación | `adb install -r`: correcta. El SHA-256 de `base.apk` instalado en el dispositivo coincide |
| Arranque | `am start -W`: estado ok; 6,0 s en frío (depuración) |
| Tipo | APK de **depuración**: no está firmada para distribución ni equivale a una publicación en tienda |

Trazabilidad de las APK instaladas durante W7. Cada una se verificó por hash antes de probarla:

| Momento | SHA-256 (prefijo) | Contenido |
|---|---|---|
| Inicio de W7 | `dbf60086…` | Código del commit `2854e20` (cierra la brecha de W6: instalada y arrancada) |
| Tras las correcciones móviles | `ff0900da…` | Traslado, antigüedad del GPS y textos |
| Tras corregir «frente a vos» | `8f94758e…` | Texto omitido en el primer barrido |
| **Final** | `1ad150fb…` | Aviso de una unidad trasladada (hallazgo de la revisión independiente) |

Para un teléfono físico se compila con la IP de la PC en la red local (sección 14). Nunca se usa `10.0.2.2`.

## 6. Pruebas Android

Emulador `SIG_SEVEN_Pixel` (Android 15, sensores virtuales). Backend en el host.

| Flujo | Resultado observado |
|---|---|
| Arranque | «Elige un campus para comenzar» con CAM, MOD y VAL; ninguno preseleccionado |
| CAM → MOD → VAL → CAM | Encuadre por predio. MOD muestra su multipolígono. Los otros predios aparecen solo como contorno, sin marcadores |
| Consulta | Coliseo: Edificio, `OSM-W310183801`, CAM, polígono, 1537.1 m², procedencia OSM, «Dato importado, sin verificar en campo» |
| Apuntado sin campus, permisos | Bloqueado («Puedes habilitarlo en Ajustes»), denegado («…frente a ti», «Dar permiso») y recuperación tras conceder |
| Apuntado activo en CAM | Rumbo 360°: Coliseo a unos 21 m más dos alternativas. Rumbo 86–89° (giro con el magnetómetro virtual): PostGrado Contaduría Pública a unos 49–50 m |
| Ficha desde el apuntado | Corresponde al candidato (código y campus) y vuelve al apuntado |
| Cambio a MOD con el apuntado | «Estás fuera del rango útil… (a 234 m)», sin candidatos de CAM |
| OCR | Foto de prueba «Módulo 243» desde CAM: MATCH, candidato de MOD, «Cambiar a Módulos universitarios y ver». Al aceptar, el campus pasa a MOD y se abre su ficha (991.9 m²) |
| Rutas | Válidas: 93, 120, 123, 134, 183 m (MOD) y 423 m con GPS (CAM). Ajustes al sendero informados y no dibujados |
| Rutas tras un cambio de campus | Origen, destino y recorrido limpiados al pasar a VAL |
| Origen fuera de la red | VAL, campo abierto: «El origen está demasiado lejos de los senderos cartografiados.», sin línea |
| GPS fuera del campus | MOD: «Tu ubicación está fuera del campus seleccionado. Elige el origen tocando el mapa.» |
| Backend inaccesible | Modo avión del emulador: «No se pudo conectar con el servidor. Revisa la conexión. Se mantienen los datos anteriores.» y «Reintentar». Tras restaurar la red: «Datos actualizados.» con el campus conservado |
| Ubicación apagada | «Activa el GPS del celular para usar Apuntar.» Al reactivarla, «Reintentar» recupera el apuntado |
| Excepciones | Ninguna visible. El registro del proceso no tiene errores de Flutter |

No reproducibles en el emulador y cubiertos por pruebas automatizadas: brújula ausente, campus inválido (código perdido en la recarga) y elemento o unidad trasladados. Moverlos en DEV implicaría modificar datos.

Con la APK final se repitieron el arranque, el multicampus, el apuntado y su ficha, el OCR con cambio de campus, el GPS fuera del campus y una ruta válida.

## 7. Apuntado físico y limitaciones

**«Apuntado aceptado técnicamente; precisión física pendiente de validación».**

Evidencia disponible:

- **Algoritmo y regresiones:** 83 pruebas de apuntado.
- **Emulador:** GPS inyectado (`geo fix` dentro de CAM) y orientación simulada.
- **Contraste independiente con PostGIS** (`ST_Distance` geográfica y `ST_Azimuth`) desde el mismo punto:

| Elemento | PostGIS | Aplicación |
|---|---|---|
| Coliseo | Borde a 21,1 m, rumbo 355°–1° | ≈ 21 m con rumbo 360° |
| PostGrado Contaduría Pública | Borde a 47,9 m, rumbo 92°–94° | ≈ 49–50 m con rumbo 86–89° (dentro del cono) |
| Límite de MOD | 233,8 m | «a 234 m» |

No hubo un teléfono físico conectado (`adb devices` vacío), así que no se ejecutaron los escenarios A–E.

**Protocolo pendiente.** Se ejecuta por campus accesible, con la declinación WMM configurada:

| Escenario | Qué hacer |
|---|---|
| A | Un edificio identificado desde una posición conocida |
| B | Dos edificios próximos: girar hacia cada uno |
| C | Junto al límite y a un acceso |
| D | GPS impreciso |
| E | Giro lento: oscilación y latencia |

En cada escenario se registran:

- el campus y la referencia;
- la ubicación aproximada, sin coordenadas personales en el repositorio;
- la precisión GPS;
- el rumbo esperado y el reportado, y la declinación;
- la distancia;
- el principal y las alternativas;
- el estado de la aplicación;
- el resultado esperado y el obtenido.

**Umbrales.** No se modificó ninguno: 150 m, 20 m, 30°, 10°, 12°, 5° y 4°. No hubo evidencia física que justificara un cambio.

### Antigüedad del GPS

| Aspecto | Contrato real verificado |
|---|---|
| Marca temporal | `Position.timestamp` (geolocator). Si el proveedor no la informa, el plugin usa `DateTime.now()` |
| Actualización | `getPositionStream` con `distanceFilter: 1`: sin desplazamiento no llegan lecturas nuevas |
| Proveedor | El fusionado de Android fecha con el reloj del sistema, el mismo que `DateTime.now()` |
| Segundo plano | Al volver, `start()` descarta la lectura anterior. El proveedor puede reentregar una posición en caché |

Por eso un umbral de edad fijo sería incorrecto: rechazaría a un usuario quieto. La validación mínima incorporada:

- Una lectura fechada **antes** de que comience la sesión de apuntado suma 1,4 m/s (marcha peatonal) por cada segundo de antigüedad.
- El umbral existente de 20 m decide: con 5 m de precisión, una caché de 11 s ya se trata como imprecisa.
- Dentro de la sesión no se envejece.
- No se agregó ningún umbral nuevo.
- Pruebas: `gps_age_test.dart` (referencias a mano) y una prueba del controlador (posición en caché al volver a la app).

## 8. Hallazgos y correcciones

| # | Hallazgo | Origen | Corrección | Prueba |
|---|---|---|---|---|
| 1 | Un elemento trasladado de campus se soltaba sin aviso | Pendiente de W6 | Aviso «ahora pertenece a otro campus: Nombre (código)» con «Ver en CÓDIGO»; nunca se cambia de campus en silencio | Controlador y widget |
| 2 | Una unidad trasladada se perdía en silencio | Revisión independiente | El destino se obtiene de las ubicaciones de la unidad. Si no se puede resolver: «ya no pertenece al campus seleccionado» | Controlador |
| 3 | Una posición en caché previa a la sesión se trataba como actual | W7.2 | `agedFix` (sección 7) | Dominio y controlador |
| 4 | La interfaz mezclaba voseo y usted | Pendiente de W6 | Tuteo neutro en 21 textos de `campus`, `pointing` y `core` (incluido «frente a ti», detectado en el emulador). `places` (monumentos) no se tocó | Pruebas que citan los textos |
| 5 | Borrado de registros OSM desde el Admin (S1) | Riesgo de W5 | `has_delete_permission` falso para OSM; un POST manipulado devuelve 403 | Backend |
| 6 | Atribución manual a la fuente OSM (S2) | Riesgo de W5 | `GeographicCurationForm.clean()` rechaza OSM en el alta y en el cambio | Backend |
| 7 | Renombrar o borrar la fuente OSM anulaba S1 y S2 | Revisión independiente | `DataSourceAdmin`: el código OSM es de solo lectura y la fuente no se puede borrar | Backend |

Las cuatro situaciones de recarga quedan cubiertas: eliminado, trasladado, campus eliminado y conservado sin cambios.

## 9. Seguridad administrativa

Todas las restricciones se imponen en Django, no ocultando botones.

| Caso | Resultado |
|---|---|
| Anónimo | `capacidades/` sin mantenimiento. El Admin redirige al login y un POST de borrado devuelve 403 (verificado en el build servido) |
| Autenticado sin permisos, staff de consulta, editor | Cubiertos por las pruebas de W5, sin regresión |
| Usuario con permiso de borrado | Registro OSM: 403, incluso con un POST manipulado. Registro propio: borrado y auditado (`LogEntry` `DELETION`) |
| Borrado masivo | `actions = None`: `delete_selected` no existe; un POST no borra |
| Alta o cambio con fuente OSM | Rechazado: «La fuente OSM es de importación automática: usa una fuente de levantamiento de campo.» |
| Alta con fuente de campo | Funciona y queda sin verificar |
| Fuente bloqueada, edición de atributos, procedencia, auditoría | Cubiertos por las pruebas de W5, sin regresión |
| Importador OSM | No pasa por el Admin; sus pruebas siguen pasando |

**S3, verificación** (solo evaluada):

- `VERIFICADO` exige evidencia escrita.
- Ninguna prueba ni dato marca registros reales como verificados.
- La Web y la aplicación distinguen «importado» de «verificado».

**Brecha para una certificación institucional:** la evidencia es texto libre, sin adjunto, sin identidad del verificador y sin doble aprobación. Exige un cambio de modelo y almacenamiento, que no se implementó.

Hay tres pruebas de W5 que creaban elementos atribuidos a OSM desde el Admin, justo lo que S2 prohíbe. Se adaptaron para usar una fuente de campo, o un registro OSM creado por ORM.

## 10. Regresiones Web

| Comprobación | Resultado |
|---|---|
| `npm ci` | Correcto |
| `npm run typecheck` | Correcto |
| `npm run test` | 180 aprobadas, 9 omitidas (DEV) |
| DEV (`SIG_DEV_API=http://127.0.0.1:8000`) | 9/9 aprobadas |
| `npm run build` | Correcto. Aviso heredado: chunk principal de 1172 kB (más de 500 kB) |
| `npm audit` | 5 moderadas, todas en dependencias de desarrollo (cadena de `@vue/test-utils`). En producción, 0 |

**Navegador.** Edge headless sobre `vite preview` (build de producción en 127.0.0.1:4173), con el recorrido de 23 pasos de W4:

- MOD, CAM y VAL con sus conteos;
- búsqueda y ficha de Módulo 243 (991,9 m², redondeo de 991,85);
- tabla, orden por superficie, filtros y búsqueda en todos los campus;
- enlaces directos (válido, inexistente y de otro predio);
- 1024 y 420 px;
- fallos interceptados y reintento.

Verificado además:

- máscara exterior, multipolígono de MOD, capas, leyenda y etiquetas;
- 13 glyphs locales con respuesta 200 y ninguna petición externa;
- el único error de consola es el fallo de unidades que la prueba provoca a propósito.

Esto **no es un despliegue público**: es el build servido localmente.

## 11. Regresiones backend

| Comprobación | Resultado |
|---|---|
| `manage.py check` | Sin problemas |
| `makemigrations --check --dry-run` | Sin cambios |
| `manage.py test` (base de pruebas aislada) | 199 pruebas OK, 1 omitida (heredada) |

**Rendimiento** (DEV, local): `zonas/` 176 ms, `elementos/` 146 ms (265), `senderos/` 129 ms (349), `unidades/` 34 ms, `servicios/` 28 ms y `categorias/` 19 ms. Búsqueda de ruta: 5,5 ms. OCR: 394 ms. No hay evidencia de un problema que justifique optimizar.

## 12. Integración Web + Mobile

Contrato verificado contra DEV (solo lectura; los POST calculan sin escribir):

| Endpoint | Resultado |
|---|---|
| `zonas/` | 3 Features con código, área, procedencia y verificación |
| `categorias/` | 27, con jerarquía (`parent`) y tipo de geometría |
| `elementos/` | 265 Features con ids únicos; CAM 77, MOD 166, VAL 22; todos `IMPORTADO`; con superficie, procedencia y zona |
| `senderos/` | 349 Features con longitud, tipo y zona |
| `unidades/` | 18, con ubicaciones por elemento y zona |
| `servicios/` | 3, con `element_id` y zona |
| `capacidades/` | Anónimo: `available: false` |
| `rutas/calcular/` | `RUTA_ENCONTRADA` (338,5 m, solo MOD, 10 senderos) y `ORIGEN_FUERA_DE_RED` sin ruta |
| `buscar-por-foto/` | `MATCH`: Módulo 243 (MOD) |

Las pruebas de DEV de Flutter (2/2) y de Web (9/9) consumen ese mismo contrato.

## 13. Integridad DEV

La huella (md5 por tabla de las 10 tablas del dominio, conteo por zona y última migración 21) es **idéntica antes y después** de W7, e idéntica a la de W6.

- No hubo `--apply`, migraciones, datos sintéticos ni marcado de verificación.
- Las pruebas de escritura usaron solo la base de pruebas de Django.
- No se crearon usuarios en DEV: el mantenimiento autorizado se validó con pruebas aisladas.

## 14. Configuración de entrega

| Entorno | Configuración |
|---|---|
| Desarrollo local | `docker compose up` (backend en `runserver` 0.0.0.0:8000), `npm run dev` (5173) o `npx vite preview` (4173), emulador con `API_URL=http://10.0.2.2:8000` |
| Demostración en red local | Backend accesible desde la red, con `DJANGO_DEBUG=1` en el entorno de demostración (habilita `ALLOWED_HOSTS`) y el firewall del host permitiendo el puerto 8000. La APK se compila con `--dart-define=API_URL=http://<IP-de-la-PC>:8000`. No hay credenciales en los clientes |
| Producción | **No preparada.** Ver la tabla de brechas |

| Brecha de producción | Detalle |
|---|---|
| `ALLOWED_HOSTS` | Vacío sin `DEBUG` y no configurable por entorno |
| Servidor | Compose usa el servidor de desarrollo |
| Seguridad web | No hay ajustes de HTTPS, cookies seguras ni HSTS |
| Archivos estáticos | No hay estrategia definida |
| Operación | No hay política de respaldo |
| Mobile | No hay firma de release |

Todo eso requiere una fase propia y autorización. No se hizo ningún despliegue público ni se configuraron dominios, túneles o servicios externos.

## 15. Inventario de artefactos

| Artefacto | Ubicación | Versionado |
|---|---|---|
| APK de depuración final | `mobile/build/app/outputs/flutter-apk/app-debug.apk` (SHA-256 en la sección 5) | No |
| Build Web | `web/dist/` | No |
| Código y pruebas | Commits de W7 (sección 20) | Sí |
| Documentación | Este documento, `README.md` y W2–W6 | Sí |
| Capturas del emulador y del navegador | Directorio temporal de la sesión | No (pueden contener la posición inyectada) |

## 16. Matriz académica

Situaciones: **1** implementado y validado técnicamente (pruebas), **2** validado en navegador o emulador, **3** validado físicamente, **4** datos pendientes de levantamiento o verificación.

| Requisito | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Datos vectoriales: puntos, líneas y polígonos | Sí | Sí (Web y móvil) | — | Sí: 265 elementos OSM provisionales |
| Digitalización | Sí | W5 (base aislada) | — | — |
| Edición de atributos | Sí | W5 (base aislada) | — | — |
| Cálculo de superficies | Sí | Sí (991,9 m², 1537.1 m²) | — | Superficies OSM sin levantamiento |
| Clasificación | Sí | Sí (categorías, filtros) | — | — |
| Capas, leyenda y tabla | Sí | Sí | — | — |
| Selección de campus | Sí | Sí (Web y móvil) | — | VAL sin cobertura completa |
| Apuntado | Sí | Sí (sensores virtuales) | **Pendiente** | — |
| Información alfanumérica | Sí | Sí | — | Datos sin verificar en campo |
| Ubicación GPS | Sí | Sí (GPS inyectado) | **Pendiente** | — |
| Navegación interna | Sí | Sí | — | Senderos OSM sin verificar |
| Fotografía / OCR | Sí | Sí (imagen de prueba) | Pendiente con carteles reales | — |
| Web: plano delimitado, elementos, metadatos, filtros y tabla | Sí | Sí | — | — |
| Mantenimiento autorizado | Sí | W5 (base aislada); anónimo en W7 | — | — |

No se declara completo el inventario institucional. Los 265 elementos son datos OSM provisionales, no oficiales.

## 17. Evidencias por requisito

| Requisito | Evidencia |
|---|---|
| Multicampus | Pruebas del selector (1, 3 y 4 zonas); recorrido del emulador (sección 6); recorrido del navegador (sección 10) |
| Apuntado | 83 pruebas; contraste con PostGIS (sección 7); emulador con giro simulado |
| Fichas | Coliseo y Módulo 243 en el emulador y en el navegador |
| OCR | `buscar-por-foto/` MATCH; flujo del emulador con cambio de campus |
| Rutas | API (`RUTA_ENCONTRADA` y `ORIGEN_FUERA_DE_RED`); emulador (válidas, limpieza al cambiar de campus, fuera de red) |
| Seguridad | 8 pruebas de procedencia protegida y la matriz de W5 |
| Integridad | Huella antes y después idéntica |

## 18. Guion de defensa

**Preparación:**
- `docker compose up -d`;
- `cd web && npm run dev` (o `npm run build` seguido de `npx vite preview`);
- emulador o teléfono con la APK correspondiente;
- la foto de prueba «Módulo 243» en la galería.

### Web (unos 6 minutos)

1. Abrir SIG-SEVEN Web y elegir **Módulos universitarios**.
2. Mostrar el plano delimitado (máscara exterior y multipolígono).
3. Activar y desactivar capas; mostrar la leyenda y las etiquetas.
4. Buscar «Módulo 243», seleccionar el polígono y mostrar la superficie (991,9 m²) y la ficha.
5. Abrir la tabla: fila sincronizada y orden por superficie.
6. Explicar la procedencia: OSM, «Dato importado, sin verificar en campo».

### SIG administrativo (unos 5 minutos, entorno aislado de W5)

1. Explicar la autenticación y los permisos: «capacidades» y el Admin.
2. Mostrar la digitalización de un punto o polígono con validación geográfica.
3. Editar atributos.
4. Mostrar la superficie calculada.
5. Clasificar por categoría.
6. Mostrar la auditoría (historial).
7. Intentar borrar un registro OSM (rechazado) y atribuir un alta a OSM (rechazado).
8. Actualizar el visor y consultar el registro.

### Móvil (unos 6 minutos)

1. Abrir la aplicación y elegir un campus.
2. Mostrar el mapa.
3. **Apuntar**: candidatos con distancia, código y estado. Abrir «Ver información» y volver.
4. Búsqueda por foto: Módulo 243, cambio explícito de campus.
5. Ruta interna: distancia, ajuste al sendero informado y origen fuera de la red sin línea.

**Recorrido alternativo sin sensores adecuados.** En el emulador:

```bash
adb emu geo fix -63.191802 -17.779432
adb emu sensor set magnetic-field -47.7452:9.88766:0
```

El primer comando ubica el dispositivo dentro de CAM. El segundo gira la orientación a unos 90°, y `0:9.88766:-47.7452` la devuelve a 0°. Se explica que es **simulación**, no evidencia física.

### Limitaciones que se declaran

- El catálogo es provisional (OSM).
- El apuntado depende del GPS y la brújula, y su precisión física está pendiente.
- El OCR reconoce texto, no fachadas.
- Las rutas dependen de la conectividad de los senderos cartografiados.

## 19. Riesgos residuales

| Riesgo | Impacto | Acción futura |
|---|---|---|
| Precisión física del apuntado sin medir | No se puede declarar validado en campo | Protocolo de la sección 7 en un teléfono físico |
| `OrganizationalUnitAdmin` sin protección de procedencia ni de borrado OSM | Bajo hoy: las 18 unidades vienen de `CONSIGNA_INF442`, ninguna de OSM, y el importador OSM no crea unidades | Extender las reglas si alguna vez se importan unidades de OSM |
| Borrado de zonas OSM y quitar servicios o ubicaciones de un elemento OSM desde los inlines | Zonas protegidas por las FK `PROTECT`; los inlines no borran el registro protegido | Revisar si la curaduría lo exige |
| Verificación con evidencia solo textual | Sin certificación institucional | Modelo de evidencia con adjunto y verificador (fase propia) |
| Producción no configurada (sección 14) | No apta para exposición pública | Fase de despliegue autorizada |
| Bundle Web de 1172 kB | Carga inicial mayor en redes lentas | División de código si se mide un problema |
| `npm audit`: 5 moderadas en desarrollo | Sin impacto en producción | Actualizar `@vue/test-utils` cuando haya versión compatible |
| `.env.example` bloqueado por el entorno del agente | No se pudo revisar ni actualizar con un agente | Revisión manual del propietario |
| `web/scripts/` (glyphs) fuera del inventario de `ARCHITECTURE_STANDARD.md` | Desalineación documental | Registrar con autorización bajo R16 |
| Widget del Admin con recursos externos (mapa base) | Depende de la red en el mantenimiento | Evaluar recursos locales |
| Umbrales de zoom fijos y posible superposición de etiquetas | Legibilidad en algunos niveles de zoom | Ajuste de estilo si se observa en la demostración |
| Desfase grande del reloj del dispositivo frente al del proveedor | Podría envejecer de más una posición | El proveedor fusionado usa el reloj del sistema; observarlo en la prueba física |

## 20. Estado Git y commits

- Rama `rama_diego`. Commits locales sin push.
- Archivos ajenos conservados y no incluidos: `.atl/.skill-registry.cache.json` y `docs/design/UAGRM10_ACEPTACION_INTEGRAL.md`.
- `b0b45f5` — `fix: proteger la procedencia y eliminación de elementos importados`.
- `3adb524` — `fix: estabilizar la selección móvil ante cambios de campus y lecturas GPS`.
- Este documento y el `README.md` se registran en un commit `docs:` posterior.

## 21. Dictamen de aceptación

**B. Aceptado técnicamente con validación física pendiente.**

- Backend: 199 pruebas, check y migraciones correctos.
- Web: typecheck, 180 pruebas más 9 de DEV, build y navegador correctos.
- Flutter: 203 pruebas más 2 de DEV, análisis sin nuevos avisos y APK final verificada por hash.
- Emulador: recorridos completos.
- Seguridad: S1 y S2 corregidos, incluida la evasión por la fuente OSM.
- DEV: intacto.

No se declara el dictamen A: el apuntado no se validó con un teléfono Android físico. El mantenimiento **no está listo para exposición pública** hasta resolver la configuración de producción (sección 14), aunque no quedan riesgos críticos abiertos en el flujo administrativo ordinario.
