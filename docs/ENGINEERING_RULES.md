# SIG-SEVEN — Estándar de ingeniería

| Campo | Valor |
|---|---|
| Estado | Vigente — documento canónico |
| Versión | 1.5 (1.4 + cliente Web en el contexto y Vitest como herramienta de pruebas; decisión D-01 de W0/W1) |
| Fecha | 2026-12-04 |
| Aprobación de cambios | Propietario del proyecto (ver R16) |
| Puntos de entrada | `AGENTS.md` (Codex y agentes genéricos), `CLAUDE.md` (Claude) |

Este documento es la **única fuente de reglas de ingeniería** del repositorio. `AGENTS.md` y `CLAUDE.md` solo remiten aquí. Si otra instrucción contradice este documento dentro de este repositorio, prevalece este documento, salvo una orden explícita del propietario en la tarea en curso.

---

## Contexto del proyecto

- **Backend:** Django + Django REST Framework + GeoDjango, en Python (`backend/`).
- **Base de datos:** PostgreSQL 16 + PostGIS 3.4 (`docker-compose.yml`).
- **Mobile:** Flutter/Dart orientado a Android (`mobile/`). El docente confirmó que el entregable es una aplicación móvil Flutter (ver `docs/design/REORIENTACION_UAGRM.md`).
- **Web:** visor SIG en Vue 3 + TypeScript + Vite + MapLibre GL JS (`web/`, a partir de la fase W2), cliente de primer nivel del mismo backend (ver `docs/design/SIGSEVEN_WEB_BLUEPRINT.md` y `docs/ARCHITECTURE_STANDARD.md`).
- **Infraestructura:** Docker Compose.
- **Objetivo:** SIG-SEVEN comprende un visor SIG Web y una aplicación móvil operativa, ambos sobre un backend geográfico compartido, para localizar, consultar y navegar por la infraestructura y los servicios de la Universidad Autónoma Gabriel René Moreno (UAGRM), utilizando información geográfica.
- **Cobertura geográfica inicial:** zonas Módulos y Campo Universitario de la UAGRM (Santa Cruz de la Sierra, Bolivia); El Vallecito registrado sin cobertura completa.
- **Capacidades históricas conservadas:** el catálogo de monumentos del casco viejo y el reconocimiento visual experimental se mantienen, pero no son el objetivo principal.

El proyecto contempla **cuatro capacidades conceptualmente distintas** que no deben mezclarse:

| Capacidad | Pregunta que responde | Entrada | Estado |
|---|---|---|---|
| **A. Reconocimiento visual de lugares** | ¿Qué lugar del catálogo aparece en esta foto? | Píxeles de una imagen (cámara o galería) | Experimental y complementaria (`backend/recognition`, monumentos) |
| **B. Localización actual del usuario** | ¿Dónde estoy y qué hay cerca? | Servicios de localización de Android | Implementada (`/api/poi/nearby/`, mapa) |
| **C. Apuntado por sensores** | ¿Hacia qué punto cercano apunta el celular? | GPS + brújula | Implementada (`mobile/lib/features/pointing/domain/pointing.dart`) |
| **D. Infraestructura universitaria** | ¿Dónde está un ambiente o servicio de la UAGRM y cómo llego? | Catálogo geográfico (zonas, elementos, unidades, senderos) | Catálogo y API iniciales (`backend/infraestructura`); rutas pendientes |

La capacidad A debe funcionar aunque el usuario esté en otra ubicación y debe poder responder "no identificable con suficiente confianza".

---

## R01 — Lectura y validación de instrucciones

Antes de cualquier tarea:

1. Leer este estándar completo.
2. Identificar los módulos afectados (`backend/poi`, `backend/config`, `mobile/lib/features/...`, infraestructura, documentación).
3. Revisar las convenciones y los componentes existentes en esos módulos.
4. Verificar que la tarea esté dentro del alcance autorizado (R13).
5. Identificar los riesgos importantes antes de modificar código.

Al finalizar, contrastar el trabajo ejecutado con estas reglas e informarlo según R15.

Al delegar trabajo a subagentes, incluir en su instrucción la orden explícita de leer `docs/ENGINEERING_RULES.md`. No asumir que el subagente lo hereda.

## R02 — Control de Git

**Prohibido sin autorización explícita del propietario en la tarea en curso:**

- `commit`, `commit --amend`, `push`, `merge`, `rebase`, `reset`, `cherry-pick`, `stash`.
- `checkout`/`switch` de rama, creación o borrado de ramas.
- Crear, editar o publicar pull requests e issues.
- Hacer staging (`git add`) de cambios, incluso de forma automática.

Además:

- Se permiten comandos de solo lectura (`status`, `log`, `diff`, `branch`, `show`).
- No alterar archivos ajenos a la tarea.
- Preservar los cambios preexistentes de otros desarrolladores.
- No asumir que los archivos no versionados pueden eliminarse.
- La rama de trabajo esperada es `rama_diego`. Si la activa es otra, informarlo antes de modificar archivos.

## R03 — Arquitectura modular

- Cada módulo tiene una responsabilidad definida.
- Separar presentación, negocio, acceso a datos e integraciones cuando corresponda.
- Evitar lógica de negocio extensa dentro de pantallas, vistas, controladores o endpoints.
- Evitar dependencias circulares.
- Mantener contratos explícitos entre frontend y backend (formato, campos, unidades, códigos de error).
- Priorizar los componentes existentes que ya satisfagan la necesidad.
- No crear abstracciones sin una utilidad concreta y presente.
- No introducir patrones de diseño únicamente por formalidad.
- Las capacidades A, B, C y D se implementan en módulos separados. Pueden compartir datos, pero no lógica de decisión.

## R04 — Código limpio

- Nombres descriptivos y coherentes con los existentes (identificadores en inglés, como el código actual).
- Funciones con responsabilidades claras.
- Evitar duplicaciones.
- Evitar el código muerto y la lógica provisional abandonada.
- Evitar funciones y clases desproporcionadamente complejas.
- Preferir soluciones sencillas y mantenibles.
- No incorporar lógica aislada que contradiga los patrones del sistema.
- No introducir refactorizaciones extensas durante correcciones pequeñas, salvo que sean estrictamente necesarias y estén justificadas en el reporte.

## R05 — Consistencia transversal

Las funcionalidades que comparten un problema usan criterios compatibles. Convenciones vigentes que se deben reutilizar:

| Aspecto | Convención actual | Referencia |
|---|---|---|
| Respuestas API de puntos | GeoJSON (`Feature` / `FeatureCollection`) vía `rest_framework_gis` | `backend/poi/api/serializers.py` |
| Procedencia de datos geográficos | Fuente (`FUENTE_DATOS`), identificador de origen y estado de verificación por registro | `backend/infraestructura/models.py` |
| Validación de parámetros | `ValidationError` de DRF → HTTP 400 con `{campo: mensaje}` en español | `backend/poi/api/views.py` (`_float_param`) |
| Configuración backend | Variables de entorno; plantilla en `.env.example` | `backend/config/settings.py` |
| Configuración mobile | `--dart-define` (por ejemplo, `API_URL`) | `mobile/lib/features/places/data/places_api.dart` |
| Comunicación HTTP mobile | Un único cliente en `places_api.dart`, con timeout | `mobile/lib/features/places/data/places_api.dart` |
| Lógica pura mobile | `domain/` de cada feature, sin dependencias de Flutter, con tests | `mobile/lib/features/pointing/domain/pointing.dart` |
| Modelos mobile | `domain/` de cada feature, con parseo desde GeoJSON | `mobile/lib/features/places/domain/poi.dart` |
| Permisos Android | Declarados en `AndroidManifest.xml` y solicitados en tiempo de ejecución antes de usar el recurso | `mobile/android/app/src/main/AndroidManifest.xml` |
| Coordenadas y unidades | Ver R09 | — |

También se deben compartir los criterios de manejo de errores, estados de carga y acceso a datos. No crear mecanismos paralelos (un segundo cliente HTTP, otro formato de error, otra fuente de configuración) sin justificar por qué el existente no sirve.

## R06 — Comentarios y documentación

- Comentarios en **español**, preferentemente de una línea y con lenguaje sencillo.
- Comentar decisiones importantes y el porqué, no repetir lo que hace cada instrucción.
- Evitar comentarios excesivamente técnicos cuando alcance con una explicación sencilla.
- Documentar contratos, operaciones complejas y decisiones relevantes cuando corresponda (por ejemplo, la tabla de endpoints del `README.md`).
- No reemplazar la claridad del código con grandes cantidades de comentarios.
- No modificar comentarios existentes fuera del alcance de la tarea.

## R07 — Backend Python

Seguir los patrones propios de Django, DRF y GeoDjango, separando:

| Responsabilidad | Ubicación esperada |
|---|---|
| Modelos de datos | `models.py` |
| Serialización y validación de entrada | `serializers.py` |
| Endpoints (delgados) | `views.py` |
| Reglas de negocio y cálculos | Módulos propios de la app (por ejemplo, `geo.py`) |
| Consultas geográficas | ORM de GeoDjango (`Distance`, `D`, lookups espaciales) |
| Integraciones externas (IA, APIs) | Módulo dedicado, aislado y simulable en tests |

- Evitar la lógica pesada, las llamadas bloqueantes largas y las dependencias innecesarias en los endpoints.
- No modificar el esquema sin analizar sus efectos, generar la migración correspondiente y describir su impacto sobre los datos existentes.
- No editar migraciones ya aplicadas.
- Tablas y columnas físicas en **español y MAYÚSCULAS** mediante `db_table` y `db_column` (por ejemplo, `POI.NOMBRE`); clases y atributos de Python en inglés idiomático. Las restricciones con nombre usan prefijos `CK_`, `UQ_` e `IX_`.
- Toda escritura por API exige autenticación y validación explícitas.

## R08 — Mobile Android

Seguir los patrones existentes de Flutter/Dart mientras esta tecnología siga aprobada para el proyecto.

- Separar UI (`presentation/`), estado (`application/`), acceso a datos (`data/`) y lógica (`domain/`) dentro de cada feature.
- Gestionar los permisos de forma explícita (ubicación, cámara, fotos o medios), con mensajes claros y una vía de recuperación cuando se deniegan.
- Mantener una única suscripción por sensor. Si varias pantallas usan GPS o brújula, compartir la fuente en lugar de abrir suscripciones nuevas.
- Gestionar el ciclo de vida: cancelar las suscripciones en `dispose` y comprobar `mounted` tras operaciones asíncronas.
- Implementar estados coherentes de carga, error, éxito y ausencia de resultados. Ninguna pantalla queda en blanco ante un error.
- No bloquear la interfaz con procesamiento pesado (imágenes, cálculos): usar asincronía o isolates.
- No duplicar la lógica de mapas ni de sensores; reutilizar `features/pointing/domain/pointing.dart`.
- No mostrar al usuario final errores técnicos crudos.

## R09 — Sistemas de Información Geográfica

Convenciones obligatorias del proyecto:

| Elemento | Convención |
|---|---|
| Sistema de referencia | WGS84, **SRID 4326**, en todas las capas |
| Orden en PostGIS, GEOS y GeoJSON | **(longitud, latitud)** → `Point(lon, lat)`, `coordinates: [lon, lat]` |
| Campos explícitos | Nombrar `lat` y `lon` por separado; nunca un par anónimo ambiguo |
| Distancias y radios | **Metros**. Sufijo `_m` cuando el nombre no sea obvio (`distance_m`) |
| Rumbo (bearing) y orientación | **Grados 0–360**, 0 = norte, sentido horario |
| Precisión GPS | Metros, tal como la reporta el dispositivo |

- No intercambiar posiciones geográficas con rumbos o ángulos.
- No confundir GPS (dónde está el dispositivo), brújula (hacia dónde apunta) y reconocimiento visual (qué muestra la foto).
- Conservar la consistencia geográfica entre PostGIS, la API y Android: un mismo punto debe tener las mismas coordenadas y el mismo orden en las tres capas.
- Las coordenadas del catálogo se obtienen en campo (ver `README.md`, sección Datos); `verified` solo se marca con datos contrastados.

## R10 — Inteligencia artificial y reconocimiento visual

- No incorporar modelos sin una evaluación técnica previa y la aprobación del propietario.
- No entrenar modelos sin datos y criterios de evaluación definidos de antemano.
- Diferenciar **similitud visual**, **puntuación de clasificación** y **probabilidad calibrada**. Solo la última puede presentarse como probabilidad, y únicamente si se calibró con datos.
- No presentar una similitud numérica como certeza geográfica.
- Evaluar siempre con imágenes **fuera del catálogo** y con imágenes separadas de las de referencia.
- Contemplar candidatos alternativos (top-k) y un mecanismo de rechazo ("no identificable con suficiente confianza").
- Separar la identificación visual (capacidad A) de la localización actual del usuario (capacidad B).
- No usar automáticamente el GPS actual para restringir la identificación de fotografías antiguas o de galería. Cualquier uso de ubicación como señal auxiliar debe ser explícito, opcional y documentado.
- Cuando se apruebe la solución, mantener trazabilidad del modelo (nombre y versión), los parámetros y umbrales, y los conjuntos de referencia y de evaluación.
- Los textos generados por IA (por ejemplo, descripciones con Gemini) no constituyen reconocimiento visual.

## R11 — Seguridad y privacidad

- Nunca hardcodear credenciales. Los secretos viven en `.env` (ignorado por Git) y sus nombres se documentan en `.env.example`, sin valores reales.
- Las claves de servicios externos (por ejemplo, `GEMINI_API_KEY`) viven solo en el backend, nunca en Flutter ni en el repositorio.
- No exponer secretos en respuestas, registros, reportes ni mensajes de error.
- Respetar los permisos del dispositivo y solicitar solo los necesarios.
- Validar los archivos e imágenes recibidos: tipo, tamaño y contenido decodificable.
- No conservar fotografías ni coordenadas personales sin una necesidad definida y autorizada.
- No transferir información sensible (fotos de usuarios, ubicaciones) a servicios externos sin autorización.
- Incorporar datos de terceros solo si sus condiciones permiten reutilizarlos; conservar la atribución exigida (por ejemplo, ODbL de OpenStreetMap). Una fuente sin permiso acreditado queda bloqueada.
- **No guardar información del proyecto en memorias persistentes externas, servicios o herramientas auxiliares sin aprobación explícita del propietario.** Esto incluye sistemas de memoria de agentes (por ejemplo, Engram) y almacenes de artefactos fuera del repositorio.

## R12 — Pruebas y validaciones

Toda modificación incorpora una validación proporcional a su impacto. Según corresponda:

| Tipo | Herramienta actual |
|---|---|
| Unitarias backend | `docker compose exec web python manage.py test poi` (requiere PostGIS) |
| Unitarias mobile | `flutter test` |
| Unitarias web | Vitest (`npm run test` en `web/`, desde W2) |
| Integración y contrato API | Tests de Django sobre los endpoints (formato GeoJSON, códigos HTTP) |
| Manejo de errores | Tests de casos inválidos (400, 401/403, 422, 5xx según el contrato) |
| Android | Verificación en dispositivo físico (GPS y brújula no funcionan en emulador) |
| Comportamiento geográfico | Casos con coordenadas, distancias y rumbos conocidos |
| Reconocimiento visual | Conjunto de evaluación separado de las referencias, incluidas imágenes ajenas al catálogo |

- No afirmar que algo fue probado cuando solo fue inspeccionado. Distinguir "ejecutado y pasó", "ejecutado y falló" y "no ejecutado".
- No ejecutar pruebas destructivas ni que alteren datos reales sin autorización.
- Las integraciones externas se simulan en los tests; no hacer llamadas reales a servicios pagos.

## R13 — Control del alcance

Antes de implementar, dejar explícito:

1. Qué se solicitó.
2. Qué se modificará.
3. Qué no se modificará.
4. Qué comportamiento existente debe conservarse.

- No añadir funcionalidades no solicitadas.
- No hacer cambios cosméticos ni refactorizaciones generales fuera del alcance.
- Ante una decisión arquitectónica que cambie sustancialmente el proyecto (por ejemplo: tecnología mobile, modelo de IA, almacenamiento de vectores, inferencia local o remota), presentar alternativas con sus ventajas y limitaciones, y solicitar aprobación antes de avanzar.
- No avanzar a la siguiente fase sin una instrucción explícita.

**Política de evolución del proyecto.** SIG-SEVEN está en fase inicial. Se permite *proponer* funcionalidades, mejoras de arquitectura y experiencias distintivas, siempre que se debatan y justifiquen antes de tomar decisiones estructurales importantes. Las issues existentes no son el límite definitivo del producto. Proponer no autoriza a implementar: la implementación sigue sujeta a las reglas anteriores.

## R14 — Dependencias y configuración

- Revisar las dependencias existentes antes de incorporar otras.
- No actualizar paquetes de forma indiscriminada; cada actualización se justifica.
- Mantener la compatibilidad de versiones (Python del `Dockerfile`, SDK de Dart en `pubspec.yaml`, AGP, Gradle y Kotlin).
- Respetar los archivos de configuración por entorno (`.env`, `--dart-define`).
- Documentar los requisitos de instalación en `README.md`.
- Evitar dependencias con licencias incompatibles con el uso académico del proyecto, y revisar también la licencia de los modelos y pesos de IA.
- Considerar la reproducibilidad: versiones acotadas y lockfiles cuando la herramienta lo permita.
- No instalar paquetes, ejecutar migraciones ni levantar servicios sin que la tarea lo requiera y esté autorizado.

**Política de autonomía para preparación de entornos.** En tareas de preparación del entorno, los agentes pueden resolver de forma autónoma instalaciones, configuraciones y bloqueos técnicos rutinarios para habilitar el desarrollo. Las decisiones destructivas (borrar volúmenes, bases o archivos ajenos), sensibles (credenciales, firewall, permisos de seguridad) o que cambien la arquitectura siguen requiriendo autorización.

## R15 — Reporte obligatorio de cumplimiento

Al terminar cada tarea de implementación, entregar:

1. Resumen del trabajo ejecutado.
2. Archivos modificados.
3. Decisiones técnicas relevantes.
4. Validaciones realizadas y sus resultados (ejecutadas o no ejecutadas, ver R12).
5. Riesgos o limitaciones pendientes.
6. Verificación del cumplimiento del estándar, regla por regla cuando aplique.
7. Estado Git (`git status`), confirmando que no hubo staging, commit ni push salvo autorización.

Si una regla no pudo cumplirse, señalarlo expresamente con el motivo.

## R16 — Evolución del estándar

- `docs/ENGINEERING_RULES.md` es el documento canónico.
- Ningún agente puede modificar estas reglas por iniciativa propia durante una tarea ordinaria.
- Los cambios se proponen, se justifican y los aprueba el propietario del proyecto. Al aprobarse, se actualizan la versión y la fecha de este documento.
- `AGENTS.md` y `CLAUDE.md` no contienen reglas propias: solo remiten a este documento y a obligaciones de lectura.
- Evitar documentos duplicados con reglas contradictorias.

## R17 — Estándar de arquitectura

- Antes de crear, mover o reorganizar módulos, consultar **[`docs/ARCHITECTURE_STANDARD.md`](ARCHITECTURE_STANDARD.md)**, que define la estructura obligatoria del backend y del mobile, la nomenclatura y las reglas de dependencia.
- Todo código nuevo respeta esa estructura. Una excepción se justifica en el reporte de R15 y se registra en el propio estándar.
- `ARCHITECTURE_STANDARD.md` desarrolla R03, R07 y R08; no puede contradecir este documento. Sus cambios siguen el procedimiento de R16.
