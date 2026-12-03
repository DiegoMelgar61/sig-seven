# SIG-SEVEN — Estándar de arquitectura

| Campo | Valor |
|---|---|
| Estado | Vigente — fuente canónica de la **estructura** del repositorio |
| Versión | 1.0 |
| Fecha | 2026-12-03 |
| Relación | Obligatorio según `docs/ENGINEERING_RULES.md` (R17). Las reglas de calidad, Git, SIG e IA siguen en ese documento |

Este documento define **dónde va cada cosa**. No repite las reglas de ingeniería: las complementa.

---

## 1. Principio rector

**Monolito modular por dominios funcionales**, con la jerarquía:

> **DOMINIO → RESPONSABILIDAD → ARCHIVO**

1. Cada funcionalidad pertenece a **un** dominio identificable (por ejemplo, el catálogo de lugares).
2. Dentro del dominio, el código se agrupa por **responsabilidad** con nombres fijos (§3 y §4).
3. Cada archivo tiene **una** finalidad que se deduce de su ruta.
4. Un dominio no mezcla lógica de otro; comparte datos solo a través de su interfaz pública (§6).
5. Una integración externa existe **una sola vez** en todo el repositorio.
6. Las excepciones que imponen Django o Flutter se aceptan y se documentan (§5).

### Principios de diseño

- **Responsabilidad única:** si un archivo necesita "y" para describirse, probablemente son dos.
- **Capas solo con comportamiento real:** no se crean carpetas, clases ni interfaces vacías "para el futuro". Una carpeta aparece cuando tiene su primer archivo.
- **Reutilizar antes de crear:** se busca primero un módulo existente que ya resuelva el problema.
- **Dependencias hacia adentro:** presentación → aplicación → dominio; la infraestructura (integraciones, persistencia) se usa desde la aplicación, nunca al revés.
- **El ORM es la persistencia:** no se envuelve en repositorios genéricos que solo dupliquen `Model.objects`.
- **Evolución sostenible:** se refactoriza cuando una responsabilidad crece, no antes.

---

## 2. Dominios actuales

| Dominio | Backend | Mobile | Capacidad (ENGINEERING_RULES) |
|---|---|---|---|
| Catálogo de lugares | app Django `poi` | `features/places/` | B (localización y cercanía) |
| Apuntado por sensores | — (solo cliente) | `features/pointing/` | C |

El reconocimiento visual (capacidad A), el OCR y la evaluación de evidencias **todavía no existen**; se crean siguiendo §7.

---

## 3. Backend (Django)

### 3.1 Estructura de un dominio

```
backend/<dominio>/
├── apps.py, models.py, admin.py     # convenciones obligatorias de Django (§5)
├── labels.py                        # etiquetas visibles en español (§5.3)
├── api/                             # contrato HTTP: serializers.py, views.py, urls.py
├── services/                        # reglas y cálculos del dominio, sin E/S externa
├── integrations/                    # clientes de servicios externos (HTTP, APIs)
├── importers/                       # incorporación de datos externos al dominio
├── validations/                     # comprobaciones de integridad de solo lectura
├── data/                            # archivos de datos versionados (JSON, listas)
├── management/commands/             # comandos delgados: parsean argumentos y delegan
├── migrations/                      # historial de esquema (nunca se reescribe)
└── tests/                           # un test_<funcionalidad>.py por responsabilidad
```

Todas son **convenciones disponibles**: se crean solo cuando el dominio las necesita.

### 3.2 Responsabilidades

| Carpeta / archivo | Contiene | No contiene |
|---|---|---|
| `models.py` | Modelos ORM, `TextChoices`, restricciones y `clean()` | Llamadas HTTP, lógica de importación |
| `admin.py` | Configuración de Django Admin y presentación de la curación | Reglas de negocio nuevas (usa `models.clean()`) |
| `api/serializers.py` | Forma del contrato JSON/GeoJSON | Consultas complejas |
| `api/views.py` | Endpoints delgados: validan parámetros, consultan y serializan | Cálculos de dominio |
| `api/urls.py` | Rutas públicas del dominio | — |
| `services/` | Funciones puras o casi puras (geometría, hashes, reglas) | Acceso a servicios externos |
| `integrations/` | Un módulo por servicio externo; un único cliente HTTP compartido | Escrituras en la base |
| `importers/` | Planificación (sin escribir) y aplicación transaccional de datos externos | Parseo de argumentos de consola |
| `validations/` | Chequeos de integridad que devuelven problemas, sin modificar datos | Correcciones automáticas |
| `management/commands/` | Interfaz de consola: argumentos, dry-run, informe | Lógica que no pueda probarse sin la consola |
| `tests/` | Pruebas por funcionalidad; `support.py` con dobles y bloqueo de red | Llamadas reales a servicios externos |

### 3.3 Base de datos

- Tablas y columnas físicas en **español y MAYÚSCULAS** (`db_table`, `db_column`); restricciones con prefijos `CK_`, `UQ_`, `IX_` (R07).
- Mover o renombrar módulos Python **no** debe generar migraciones. `makemigrations --check` es obligatorio tras cada reorganización.

---

## 4. Mobile (Flutter)

### 4.1 Estructura

```
mobile/lib/
├── main.dart                         # arranque y MaterialApp
├── app/                              # configuración global y navegación (cuando exista más de una ruta)
├── core/                             # utilidades realmente transversales a varias features
└── features/<feature>/
    ├── presentation/                 # pantallas y widgets
    ├── application/                  # estado y casos de uso (cuando exista estado compartido)
    ├── domain/                       # entidades y lógica pura, sin Flutter, con tests
    └── data/                         # clientes HTTP, DTO y parseo
mobile/test/features/<feature>/       # tests espejo de lib/
```

- `app/`, `core/` y `application/` **no existen todavía**: no hay navegación múltiple, utilidades compartidas ni estado compartido. Se crean con su primer archivo real.
- Un único cliente HTTP por backend (R05); si aparece una segunda feature que lo necesite, se mueve a `core/`.

### 4.2 Correspondencia actual

| Archivo | Feature | Responsabilidad |
|---|---|---|
| `features/places/data/places_api.dart` | places | Cliente HTTP del catálogo (`--dart-define=API_URL`) |
| `features/places/domain/poi.dart` | places | Entidad `Poi` y parseo GeoJSON |
| `features/places/presentation/map_screen.dart` | places | Mapa, GPS y brújula (usa `pointing`) |
| `features/pointing/domain/pointing.dart` | pointing | Cálculo puro del punto apuntado |

---

## 5. Excepciones justificadas

### 5.1 La app Django `poi`

- El dominio funcional es el **catálogo de lugares**, pero el paquete se llama `poi` y se conserva: `AppConfig.name = 'poi'`, `app_label = 'poi'`, migraciones `poi.0001`/`poi.0002`, ContentTypes y permisos dependen de ese nombre.
- Renombrarlo exigiría reescribir el historial de migraciones o tablas de Django. **No se renombra.** Los dominios nuevos sí usan nombres funcionales.

### 5.2 Archivos de convención de Django

`apps.py`, `models.py`, `admin.py`, `migrations/` y `management/commands/` permanecen en la raíz del dominio porque Django los descubre por convención. Si un dominio crece, `models.py` y `admin.py` pueden convertirse en paquetes (`models/__init__.py`) sin cambiar su ubicación lógica.

### 5.3 Etiquetas visibles del admin

Las etiquetas en español (`verbose_name`) viven en `labels.py` y se aplican en `AppConfig.ready()`. Declararlas en los campos de `models.py` generaría migraciones de solo estado; aplicarlas en tiempo de ejecución no las genera, porque el autodetector de migraciones usa los argumentos originales del modelo. Los identificadores, las claves JSON y las columnas no cambian.

---

## 6. Reglas de dependencias

| Desde | Puede importar | No puede importar |
|---|---|---|
| `api/` | `models`, `services/` | `integrations/`, `importers/` |
| `admin.py` | `models`, `services/`, `integrations/` (solo utilidades puras, p. ej. URL de miniaturas), `data/` | `importers/` |
| `services/` | `models` (constantes y tipos) | `api/`, `admin.py`, `integrations/`, `importers/` |
| `integrations/` | otras `integrations/`, constantes de `models` | `api/`, `importers/`, `validations/` |
| `importers/` | `models`, `services/`, `integrations/`, `data/` | `api/`, `admin.py` |
| `validations/` | `models`, `services/` | `integrations/`, `importers/` |
| `management/commands/` | `importers/`, `validations/`, `integrations/`, `models` | lógica propia más allá de argumentos e informe |
| `models.py` | Django y librerías | cualquier módulo del dominio |

- **Entre dominios:** solo a través de modelos y `services/` públicos; nunca módulos privados (`_funcion`) ni `importers/` ajenos.
- **Sin ciclos:** `models` es la hoja; el resto depende de él.
- **Mobile:** `presentation → domain/data`; `domain` no importa Flutter; una feature puede usar el `domain/` público de otra (`pointing` usa `places/domain/poi.dart`), nunca su `presentation/`.

---

## 7. Crecimiento: cómo incorporar una funcionalidad nueva

1. **Identificar el dominio.** ¿Amplía uno existente (por ejemplo, un nuevo tipo de lugar = catálogo) o es una capacidad nueva (reconocimiento visual, OCR, geolocalización, evaluación de evidencias)?
2. **Si es nueva:** crear una app Django con nombre funcional en inglés (por ejemplo, `recognition`, `ocr`, `evidence`) y, en mobile, `features/<feature>/`. Debatir antes la decisión si cambia la arquitectura (R13).
3. **Ubicar cada archivo** según §3.2 o §4.1; crear solo las carpetas que reciben código.
4. **Reutilizar:** clientes HTTP, cálculo geográfico (`poi.services.geo`) y hashes de imagen (`poi.services.image_hash`) no se duplican.
5. **Definir el contrato** (API, tablas en español y MAYÚSCULAS) y documentarlo en `README.md`.
6. **Probar** en `tests/test_<funcionalidad>.py` (backend) o `test/features/<feature>/` (mobile), con servicios externos simulados.
7. **Verificar** con los criterios de §8.

---

## 8. Criterios de cumplimiento

Una implementación cumple el estándar si:

- [ ] Cada archivo nuevo está en la carpeta de su responsabilidad y su ruta explica qué hace.
- [ ] No hay carpetas vacías, clases sin comportamiento ni repositorios que dupliquen el ORM.
- [ ] Las importaciones respetan §6 (sin ciclos; `python -c "import <modulo>"` funciona para cada módulo nuevo).
- [ ] No se duplicó una integración, un cliente HTTP ni un cálculo existente.
- [ ] `manage.py check` y `makemigrations --check` pasan sin cambios.
- [ ] Los tests backend (`manage.py test <app>`) y mobile (`flutter analyze`, `flutter test`) pasan.
- [ ] Los contratos HTTP existentes no cambiaron (o el cambio está aprobado y documentado).
- [ ] Las excepciones al estándar están registradas en §5.
