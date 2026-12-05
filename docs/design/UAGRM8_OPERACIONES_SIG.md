# UAGRM-8 — Operaciones SIG y evidencia para la defensa

El mapa del campus y la tabla consultan los mismos registros. Las métricas se calculan en PostGIS y el mantenimiento de datos se hace en el Admin existente. Esto demuestra las operaciones SIG, no un inventario físico completo.

## Demostración académica

1. Abrir el mapa en Flutter. En **Capas y leyenda**, activar zonas, senderos peatonales, vías internas e infraestructura. La leyenda distingue puntos y polígonos cuando se dibujan.
2. Aplicar una zona y una categoría o grupo. Revisar el conteo, abrir **Listado de infraestructura** y comprobar que conserva el filtro. Desde allí también se puede buscar por nombre o código.
3. Abrir una fila con geometría y pulsar **Ver en el mapa**. Comparar código, categoría, zona, geometría, superficie, fuente y verificación con la ficha. Los registros sin ubicación solo ofrecen consulta textual.
4. Consultar una zona en el mapa: muestra superficie en m² y hectáreas. Consultar un sendero: muestra longitud en metros. Limpiar filtros devuelve las capas a su alcance anterior sin recalcular una ruta.
5. Usar **Actualizar datos** para recargar el catálogo sin reiniciar la app. Demostrar las altas y ediciones en una base separada, no con objetos ficticios en DEV.

## Arquitectura y contrato

| Componente | Responsabilidad |
|---|---|
| `infraestructura/services/measure.py` | Área y longitud sobre UTM 20S (EPSG:32720), proyección métrica de Santa Cruz. El GeoJSON sigue en WGS84, longitud/latitud. |
| `infraestructura/api/` | Conserva `area_m2` y `length_m` con precisión de cálculo y agrega `area_status` a zonas y elementos. Los filtros `zona` y `categoria` se combinan; una categoría incluye toda su rama. |
| `infraestructura/admin.py`, importadores | Curaduría con permisos y validación del modelo; sin API móvil de escritura. |
| `features/campus/domain/` y `application/campus_controller.dart` | Identidad, catálogo y filtros compartidos; independientes de la red y su versión. |
| `features/campus/presentation/` | El mismo mapa, leyenda, ficha y tabla adaptable: cada fila conserva rótulos legibles en pantallas estrechas. |

El área equivale a `ST_Area(ST_Transform(geometría, 32720))` para polígonos válidos y no vacíos; los huecos restan y un multipolígono aporta todas sus partes. La API devuelve `AVAILABLE`, `UNAVAILABLE` (por ejemplo, punto o geometría nula) o `INVALID_GEOMETRY`. Los dos últimos estados entregan `area_m2: null` y nunca reparan ni sustituyen la geometría. La app distingue «No aplica» para puntos. La longitud usa `ST_Length` en la misma proyección. Los valores derivados no se persisten; el redondeo de métricas consultadas ocurre al mostrarlas.

### Lectura de DEV

| Zona | Superficie proyectada | Hectáreas |
|---|---:|---:|
| CAM | 119.897,7 m² | 11,99 ha |
| MOD | 347.429,7 m² | 34,74 ha |
| VAL | 348.628,1 m² | 34,86 ha |

Ejemplo de edificio: **Módulo 243** (`OSM-W250729567`), **991,9 m²**. Se consultaron **265 elementos** (224 polígonos, 41 puntos), de los cuales **194** están clasificados como edificios. Los **349 senderos** suman **25.919,8 m** de tramos; no es la longitud de un recorrido. Los 265 elementos constan como `IMPORTADO`. Hay 18 unidades, seis vínculos a elementos y tres registros de servicios asociados; estos últimos no son puntos independientes.

El diagnóstico de solo lectura detectó un cruce sin vértice común y 110 extremos sueltos. Un extremo suelto no implica necesariamente un error; no se unieron tramos automáticamente.

La API devolvió **113 edificios de MOD con superficie** al combinar ambos filtros. Como regresiones en DEV, el catálogo histórico respondió con ocho monumentos y una imagen sintética pasó por OCR local y devolvió el Módulo 243. No son pruebas de campo.

### Clasificación

Se usan las categorías registradas (por ejemplo, Edificaciones y ambientes, Servicios, Deporte, Seguridad, Accesos). No se deduce una facultad ni una actividad por cercanía a otro objeto. El filtro por zona acota las capas de referencia; el de categoría y el texto acotan la infraestructura. La ruta ya calculada sigue visible. La búsqueda general aplica estos filtros a resultados de infraestructura; unidades, zonas y servicios conservan su consulta propia. Abrir explícitamente desde OCR o Apuntar un elemento excluido limpia filtros para revelarlo.

Para preparar categorías faltantes sin incorporar geometrías, ejecutar:

    docker compose exec -T web python manage.py extend_infrastructure_categories

El plan no escribe. Tras revisar el listado, `--apply` agrega únicamente Auditorio, Gimnasio, Estadio, Guardería y Hospital veterinario, en una transacción. Un código existente discrepante o un nombre equivalente detiene la operación; repetir el comando no duplica filas. No se aplicó en DEV en esta fase. El alta de una categoría no suma registros de infraestructura ni habilita la importación automática de exclusiones OSM.

## Digitalización y edición con permisos

1. Con cuenta de personal y permiso de alta, ingresar a **Admin → Infraestructura universitaria → Elementos espaciales**. Definir código estable, categoría, zona, fuente autorizada, identificador de origen y estado de verificación.
2. Para un punto o polígono, usar el widget geográfico con evidencia y geometría de origen autorizado. Para coordenadas medidas o un lote, preparar la [plantilla de levantamiento](../../backend/infraestructura/data/plantilla_levantamiento.csv), usar el plan de `import_survey` y revisar rechazos antes de una aplicación autorizada. No atribuir a levantamiento propio geometrías dibujadas únicamente sobre las teselas OSM.
3. El modelo verifica tipo, validez, SRID y compatibilidad con la zona. El código es único y también lo es la pareja fuente/identificador cuando existe. Una figura vacía se rechaza; una ubicación pendiente se guarda sin geometría.
4. Con permiso de cambio, editar nombre, categoría, contenedor, piso, unidades y servicios vinculados. Usar **Observaciones** para descripción y notas, como en el flujo existente, sin columna nueva. El Admin registra la edición. La geometría OSM y la identidad y procedencia de origen están protegidas en el formulario. Para pasar a **Verificado**, registrar evidencia nueva (responsable, fecha, método y referencia); las notas importadas no cuentan por sí solas.
5. Para líneas, el Admin permite consulta pero no altas, cambios ni bajas. Usar el [flujo SIG](UAGRM1_CATALOGO_INFRAESTRUCTURA.md), con `import_infrastructure` primero en modo simulación. Revisar el alcance en una base aislada y correr `check_infrastructure` antes y después de una aplicación autorizada; comprobar componentes, cruces sin nodo e incidencias. No ajustar o mover automáticamente tramos para forzar conectividad.

## Matriz de cumplimiento

No se encontró el PDF original en el repositorio; se usa el alcance académico confirmado y la [matriz de reorientación](REORIENTACION_UAGRM.md). El entregable es Flutter Android.

| Requisito | Estado | Evidencia o brecha |
|---|---|---|
| G01. Puntos vectoriales | Parcial por datos | 41 puntos, entre ellos entradas y servicios importados. No hay puntos de extintores en el catálogo DEV. |
| G02. Líneas vectoriales | Implementado; validación física pendiente | 349 senderos y vías, longitud y representación diferenciada. Persisten incidencias topológicas. |
| G03. Polígonos vectoriales | Parcial por datos | Zonas y 224 elementos poligonales; incluye edificios y canchas importados, sin validación física. |
| G04. Digitalización | Implementado y probado técnicamente | Alta de punto/polígono y rechazo de geometría o identidad incompatible en base aislada. Las líneas siguen el flujo controlado. |
| G05. Edición de atributos | Implementado y probado técnicamente | Permisos, trazabilidad de Django y protección de geometría y procedencia OSM. Promoción requiere evidencia. |
| G06. Superficies | Implementado y probado técnicamente | EPSG:32720; pruebas con huecos, multipolígonos, puntos y geometría inválida no persistida. |
| G07. Clasificación | Implementado y probado técnicamente | Jerarquía registrada, zona y categoría combinadas; ampliación de vocabulario por separado, no de cobertura. |
| G08. Capas, leyenda y tabla | Implementado; validación física pendiente | Pruebas Flutter con selección tabla–mapa, áreas, filtros, ficha, estado vacío y actualización. |
| R01–R13. Organismos y oficinas/unidades oficiales | Parcial por datos | 18 unidades y seis vínculos; dos objetos etiquetados como oficinas, sin confirmar servicios, cargos ni emplazamientos oficiales. |
| R14–R20. Infraestructura y servicios | Parcial por datos | Hay objetos OSM de bibliotecas, canchas, establecimientos, parqueos y otros tipos. Faltan levantamiento de laboratorios, servicios internos y verificación de cobertura y horarios. |
| R21. Consulta alfanumérica y apuntado | Implementado; validación física pendiente | Fichas cartográficas y regresiones del modo Apuntar; sin prueba de sensores en campo. |
| R22. Localización y navegación | Parcial por datos | Rutas internas probadas; faltan cobertura verificada de seguridad y validación física de los senderos. |

No se trató una etiqueta de OSM, una categoría ni un vínculo como evidencia de inventario oficial. No se modificaron rutas, apuntado, OCR ni DINOv2. La validación física y el levantamiento quedan pendientes.

## Pruebas de esta fase

| Verificación | Resultado |
|---|---|
| Django `check` y `makemigrations --check --dry-run` | Sin incidencias ni cambios de esquema. |
| `manage.py test infraestructura poi` | 159 pruebas pasaron en una base aislada. Incluye OCR real y regresiones del catálogo histórico. |
| `flutter test` | 112 pruebas pasaron, incluidas rutas, Apuntar y búsqueda por foto. |
| `flutter analyze` | Código 1 por 18 diagnósticos informativos: deprecación de Material en el SDK y un indicador de estilo previo. Con `--no-fatal-infos` pasó sin errores ni advertencias. |
| `flutter build apk --debug` | Compiló el APK; queda un aviso de compatibilidad futura de Kotlin. No se instaló en teléfono. |
