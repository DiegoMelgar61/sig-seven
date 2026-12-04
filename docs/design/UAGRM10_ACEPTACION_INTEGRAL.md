# UAGRM-10 — Aceptación técnica integral de SIG-SEVEN

**Resultado: aceptación técnica en DEV, con inventario y validación física pendientes.** La aplicación consulta datos reales, calcula recorridos, enlaza el OCR local con las fichas y conserva los contextos verificados por pruebas. No se acredita cobertura completa de la universidad ni se usaron sensores físicos.

## Entorno y niveles de evidencia

| Nivel | Qué se ejecutó | Qué no acredita |
|---|---|---|
| A — automatizado | Django con base de pruebas separada; Flutter con controladores, transporte, widgets y sensores simulados. | Que la galería, la brújula y los gestos funcionen en un teléfono concreto. |
| B — DEV real | Compose con PostgreSQL 16.4, PostGIS 3.4.3, Django y Tesseract 5.5.0 (`spa`, `eng`); HTTP por loopback, polígonos reales y fotos sintéticas. | Precisión de OCR con fotografías independientes ni aptitud de la red en campo. |
| C — físico | No ejecutado: no había un Android conectado ni un emulador configurado. | Galería Android, permisos reales, GPS, brújula, accesos y levantamiento. |

Se validó la configuración de Compose y se reinició solo `web`; el servicio volvió a responder junto con `db` en estado saludable. No se recreó el volumen ni se cambiaron credenciales. Flutter resolvió las dependencias con el lockfile, sin actualizaciones.

## Ejecutar la aceptación

Desde la raíz, con el inventario DEV existente:

    docker compose config --quiet
    docker compose up -d db web
    docker compose exec -T web tesseract --list-langs
    docker compose exec -T web python manage.py check
    docker compose exec -T web python manage.py makemigrations --check --dry-run
    docker compose exec -T web python manage.py test infraestructura poi --noinput
    docker compose exec -T web python manage.py shell -c 'from infraestructura.tests.acceptance_dev import main; main()'

La prueba HTTP vive en `backend/infraestructura/tests/acceptance_dev.py`: usa el catálogo existente, genera imágenes sintéticas en memoria y espera la cuota si la API responde 429. El proceso de prueba solo hace lecturas de PostgreSQL; los POST HTTP calculan una ruta, validan que el catálogo no acepte escritura o analizan una foto. No ejecutar los importadores con `--apply` para la demostración. Si no existe el entorno DEV, seguir el arranque del README con los datos autorizados, no sustituirlos por registros de prueba.

Desde `mobile/`:

    flutter pub get --enforce-lockfile
    flutter analyze
    flutter test --dart-define=CAMPUS_DEV_API=http://127.0.0.1:8000
    flutter build apk --debug

`CAMPUS_DEV_API` habilita la prueba Flutter contra el backend real del host. Para la aplicación en el emulador Android, `API_URL` apunta a `http://10.0.2.2:8000`; desde un equipo o teléfono se usa la dirección correspondiente al host. En Android, HTTP se habilita solo en debug. Para fotos reales y despliegue usar HTTPS. No se publicó el servicio.

## Resultados ejecutados

| Comprobación | Evidencia |
|---|---|
| Catálogo y PostGIS | **3 zonas, 265 elementos** (41 puntos, 224 polígonos), **349 senderos, 18 unidades, 3 servicios y 8 monumentos**. Páginas de 50: 6 de elementos y 7 de senderos, sin IDs repetidos ni perdidos. Las áreas y las longitudes coincidieron con el cálculo en EPSG:32720. |
| Módulo 243 | ID **41**, código `OSM-W250729567`, **991,9 m²** y estado importado. Listado y detalle coincidieron. El filtro MOD + Edificio devolvió **113 elementos**. Flutter cargó DEV sin teselas, encontró la fila por código, abrió la ficha y mostró el polígono en el mapa. Una nueva carga conservó la identidad seleccionada y los filtros. |
| Rutas conectadas | **CAM: 107,3 m** (28/29); **MOD: 108,8 m** (129/205); **VAL: 296,2 m** (339/340, incluyendo vías internas); **mismo tramo: 28,2 m** (28). Los extremos coinciden con el ajuste declarado; se comprobó longitud métrica y que la línea no abandona la traza de los senderos utilizados. |
| Rutas sin recorrido | **CAM–MOD:** `COMPONENTES_DESCONECTADAS`. **Origen fuera:** `ORIGEN_FUERA_DE_RED`. Ambos devuelven geometría y distancia nulas; Flutter no inventa un tramo. |
| OCR DEV | Módulo 243: `MATCH` con el ID, código y geometría del catálogo; dos módulos: `AMBIGUOUS` con dos candidatos; «Biblioteca»: `AMBIGUOUS`; texto ajeno y sin texto: `INSUFFICIENT`. Imagen inválida: HTTP 400; excesiva: HTTP 413. |
| OCR y experiencia A | Las pruebas aisladas cubrieron error 503, reintento, cancelación/cambio de foto, respuesta tardía, candidato fuera de la instantánea y entidad sin geometría. No se probó el selector de galería en Android físico. |
| Apuntado A | Tests de rumbo (incluido 359°/0°), precisión insuficiente, ambigüedad, sin candidatos, dentro de edificio y cercanía, datos provisionales, permisos, falta de brújula, segundo plano, cancelación y apertura de ficha. |
| SIG y móvil A | Pruebas con geometría nula, multipolígonos y huecos; edición, procedencia, validación e idempotencia en base aislada. Widgets: 320 × 568 con texto al 140 %, tabla–mapa, ficha, filtros, carga, reintento y catálogo conservado al fallar la actualización. También ocultar/limpiar recorrido y filtros sin recalcularlo. |
| Django | **160 pruebas pasaron**; `check` sin incidencias; `makemigrations --check --dry-run` no detectó cambios. |
| Flutter | **121 pruebas pasaron**, incluida la integración con DEV; `flutter analyze` estricto salió con código **1** por **20 diagnósticos informativos** de deprecación de Material, sin errores ni advertencias. Se corrigió el aviso de estilo del mapa histórico sin cambiar el comportamiento. |
| APK | `flutter build apk --debug` pasó. Artefacto: `mobile/build/app/outputs/flutter-apk/app-debug.apk`. Gradle conserva el aviso de compatibilidad futura de Kotlin. |

### Seguridad y conservación

- Se compararon las filas completas de las tablas de ambos catálogos antes y después de la prueba HTTP y de nuevo tras el reinicio. Huella idéntica: `a50789d91239319e9e5f8c871601808a60d9bf93271c5947c3f4cfda850fc74a`. No se aplicaron importaciones, categorías ni correcciones de geometría.
- La API de catálogo devolvió HTTP 405 ante POST; las escrituras autorizadas de Admin se probaron solo en base aislada. No se introdujeron secretos, esquemas ni dependencias.
- El OCR no guarda las imágenes y sus respuestas exitosas llevan `Cache-Control: no-store`. No se encontró el nombre de archivo ni el texto centinela de las imágenes sintéticas en los logs de `web`. Se comprobó el rechazo HTTP fuera de debug en prueba aislada. Esto no certifica logs de infraestructura no desplegada.
- Apuntar procesa sensores localmente. Las pruebas de rutas consultan coordenadas de senderos, no posiciones personales, y no escriben en la base. La atribución y el carácter provisional de OSM se conservan. OCR es lectura de carteles, no reconocimiento de fachadas; DINOv2 no intervino.

## Defectos

| ID | Severidad | Reproducción y resolución |
|---|---|---|
| QA-01 | P1 | Elegir A o B mientras llegaba un cálculo anterior desactivaba la selección y el siguiente toque se ignoraba. Se reprodujo para ambos extremos. La nueva selección descarta el resultado anterior y bloquea Calcular hasta completar el toque. Dos regresiones pasan. |
| QA-02 | P1 | Una cadena no finita en latitud, longitud o radio llegaba a cálculo o serialización y provocaba HTTP 500. La API ahora responde HTTP 400 con el campo invalidado antes de calcular. Prueba aislada para los tres campos y confirmación en DEV del radio. |

No quedaron P0/P1 **reproducibles en los escenarios ejecutados**. Quedan como deuda técnica menor los avisos de Material/Kotlin; no motivan una migración general del SDK en esta fase. Las brechas de datos y de validación física no son fallos técnicos reproducidos.

## Matriz académica

Base: [matriz de reorientación](REORIENTACION_UAGRM.md), no el PDF original. Las etiquetas OSM y las unidades catalogadas no prueban ubicación o verificación oficial.

| Clave | Estado |
|---|---|
| AT | ACEPTADO TÉCNICAMENTE |
| AF | ACEPTADO CON VALIDACIÓN FÍSICA PENDIENTE |
| PD | PARCIAL POR FALTA DE DATOS |

### Requerimientos funcionales

| ID y requisito | Estado | Datos reales y evidencia ejecutada | Límite / acción pendiente |
|---|---|---|---|
| R01. Oficinas del Rectorado (1) | PD | Catálogo DEV consultado; dos objetos clasificados como oficinas, sin asociación acreditada con este grupo. | Confirmar oficinas, accesos y piso en campo. |
| R02. Oficinas del Rectorado (2) | PD | Mapa y tabla probados; no hay identificación oficial del grupo en DEV. | Levantar nombres y ubicaciones. |
| R03. Oficinas del Rectorado (3) | PD | Mapa y tabla probados; no hay identificación oficial del grupo en DEV. | Levantar nombres y ubicaciones. |
| R04. Vicerrectorado (1) | PD | Catálogo DEV consultado; no se acredita la sede del grupo. | Identificar el grupo y ubicarlo. |
| R05. Vicerrectorado (2) | PD | Catálogo DEV consultado; no se acredita la sede del grupo. | Identificar el grupo y ubicarlo. |
| R06. Órganos especiales | PD | Se consultaron categorías y elementos; no se acredita el inventario de órganos especiales. | Obtener listado oficial y levantar sus ambientes. |
| R07. Federación y asociaciones docentes | PD | Catálogo DEV consultado; no se acreditaron emplazamientos oficiales. | Identificar sedes y vincular sus registros. |
| R08. Escuelas de postgrado | PD | La API de unidades funciona; no hay cobertura confirmada de postgrados. | Levantar sedes y vínculos por facultad. |
| R09. Facultades, decanaturas y vicedecanaturas | PD | 18 unidades y 6 vínculos provisionales en DEV; se probó la consulta de unidades y ubicaciones. | Verificar sedes, roles y plantas de decanaturas. |
| R10. Direcciones de carrera | PD | Modelo y consulta de relaciones probados en base aislada; sin inventario oficial de direcciones localizadas en DEV. | Levantar dependencias por carrera. |
| R11. Oficinas de acreditación | PD | Dos oficinas OSM, sin atribución confirmada a acreditación. | Identificar y asociar las oficinas reales. |
| R12. Extensión e investigación | PD | API y ficha probadas; no se acreditan emplazamientos de estas funciones. | Identificar unidades y su infraestructura. |
| R13. DTIC y CPD | PD | Existe vocabulario de clasificación; la consulta no acredita registros de DTIC/CPD localizados. | Levantar y verificar sus ubicaciones. |
| R14. Laboratorios | PD | Filtros y categoría preparados; no se encontraron elementos DEV clasificados como laboratorio. | Identificar, ubicar y vincular por facultad. |
| R15. Bibliotecas | PD | Cuatro elementos OSM, consultados; «Biblioteca» produjo alternativas al usar OCR. | Verificar identidad, entradas y horarios. |
| R16. Centros internos | PD | Vocabulario disponible, sin registros DEV acreditados para el requisito. | Definir el alcance y levantar centros. |
| R17. Quioscos y fotocopiadoras | PD | Un quiosco y una fotocopiadora clasificados en DEV; tabla y filtros probados. | Verificar cobertura y operación. |
| R18. Campos deportivos | PD | Diez objetos OSM clasificados; geometría y métricas comprobadas con DEV. | Verificar tipo de cancha y cobertura. |
| R19. Lugares de comida | PD | Un restaurante y un comedor OSM consultados; no se importaron datos bloqueados. | Verificar establecimientos y horarios. |
| R20. Parqueos y sanitarios | PD | 19 elementos de parqueo en DEV; hay servicios asociados, no equivalen a un inventario completo de sanitarios. | Verificar accesos, operación y ubicaciones internas. |
| R21. Consulta alfanumérica al apuntar | AF | Candidatos y ficha probados con sensores simulados y geometrías. DEV provee puntos y polígonos. | Calibrar declinación y umbrales con GPS/brújula físicos. |
| R22. Camino interno y elementos de seguridad | PD | Rutas DEV en las tres zonas y rechazo sin línea ficticia. Un centro médico OSM y ningún extintor localizado en DEV. | Verificar red, acceso y seguridad; completar los datos faltantes. |

### Operaciones SIG

| ID y requisito | Estado | Datos reales y evidencia ejecutada | Límite / acción pendiente |
|---|---|---|---|
| G01. Puntos | PD | 41 puntos DEV, con entradas y servicios; geométricamente representables. | Completar y verificar puntos de seguridad y servicios. |
| G02. Líneas | AF | 349 senderos; longitud métrica y recorridos DEV comprobados. | Comprobar cruces, extremos y transitabilidad física. |
| G03. Polígonos | PD | Tres zonas y 224 elementos poligonales, incluidos edificios y canchas. | Verificar huellas, límites y cobertura; no se digitalizó sobre datos no autorizados. |
| G04. Digitalización | AT | Admin, importación, validación e idempotencia probados en base aislada; los datos reales se mantuvieron intactos. | Usar evidencia y fuente autorizada para nuevas altas. |
| G05. Edición de atributos | AT | Pruebas Admin de permisos y protección de geometría/procedencia; edición aislada. | Revisar la evidencia antes de verificar un dato. |
| G06. Superficies y métricas | AT | Cálculo en EPSG:32720 contrastado con geometría DEV; nulos, huecos y multipolígonos cubiertos en pruebas aisladas. | Verificar la exactitud de las geometrías de origen en campo. |
| G07. Clasificación | AT | Categorías reales y filtros combinados probados; idempotencia aislada. | Las categorías sin datos no cuentan como cobertura; no se aplicó la ampliación en DEV. |
| G08. Capas, leyenda y tabla | AF | Widget Flutter contra DEV: tabla–mapa, ficha, filtros y actualización con Módulo 243 real. Otras pruebas de widgets cubren capas, leyenda y pantalla pequeña. | Validar gestos, lectura y fluidez en Android. |

## Guion para la defensa

1. Iniciar `db` y `web`. Ejecutar la aceptación HTTP: confirma paginación, detalle/área del Módulo 243, filtro MOD + Edificio y preservación del inventario.
2. Mostrar el test Flutter contra DEV y los tests de operaciones SIG: la fila del módulo abre su ficha, y cambiar filtros conserva el recorrido. En un dispositivo, repetir manualmente Buscar → Módulo 243 → ficha → Tabla → filtro cuando esté disponible; la interacción Android no se ejecutó en esta fase.
3. Mostrar las salidas DEV de CAM, MOD o VAL, luego CAM–MOD desconectado. La geometría desaparece cuando no hay recorrido válido. En Flutter, los tests cubren los controles de origen/destino, ocultar y limpiar.
4. Ejecutar el OCR sintético DEV para Módulo 243. A continuación, mostrar el test Flutter de devolución y ficha; la imagen del script no proviene de la galería de un teléfono.
5. Ejecutar `flutter test test/features/pointing` como **simulación** de apuntado. Para edición y digitalización, ejecutar `docker compose exec -T web python manage.py test infraestructura.tests.test_admin infraestructura.tests.test_gis_operations --noinput`; toda escritura queda en la base de pruebas.

Cuando haya un Android físico: comprobar galería, selector y reintentos; repetir recorridos con accesos observados; comprobar permisos, revocación, segundo plano y rumbo cerca de 0°; calibrar declinación/umbrales con referencias del lugar; contrastar elementos faltantes y ensayar OCR con fotos independientes autorizadas.
