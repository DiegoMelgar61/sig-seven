# Fase 1.B — Plan de incorporación controlada del catálogo piloto

| Campo | Valor |
|---|---|
| Estado | **Ejecutado.** Lote A (Fase 1.C), registro del Lote B (Fase 1.D), aprobación y descarga del lote 1 (Fase 1.F). Ver §5 y §6 |
| Fecha | 2026-12-03 |
| Insumos | `FASE_1_CATALOGO_BLUEPRINT.md`, dry-runs del 2026-12-03, `docs/research/PILOT_COMMONS_INVENTORY.csv` |
| Estándar | `docs/ENGINEERING_RULES.md` v1.2 |

Los comandos usan Git Bash desde `C:\sig-seven`. Las credenciales se resuelven dentro del contenedor (`$POSTGRES_USER`, `$POSTGRES_DB`); nunca se escriben en la terminal.

---

## 1. Línea base verificada (2026-12-03)

- Migraciones `poi.0001_initial` y `poi.0002_catalog` aplicadas; `makemigrations --check` sin cambios.
- `POI`, `POI_FUENTE` y `POI_IMAGEN` existen y tienen **0 filas**. La tabla `poi_poi` ya no existe.
- 46 tests de `poi` pasan; `check_catalog` sin errores.
- Respaldo previo a 0002: `backups/db/20261203_pre_0002_catalog.dump` (SHA-256 en `backups/db/SHA256SUMS`).

## 2. Lote A — Información geográfica

### 2.1 Resultado esperado (dry-run del 2026-12-03)

| QID | Nombre (Wikidata) | Categoría | Lat, lon provisional | OSM | Asociación | Distancia | Operación |
|---|---|---|---|---|---|---|---|
| Q5758383 | Catedral Metropolitana Basílica de San Lorenzo | RELIGIOSO | -17.78416667, -63.18166667 | way/302935722 | CONFIRMADA (etiqueta wikidata) | 16.9 m | CREAR |
| Q42837590 | Libertador Simón Bolívar | MONUMENTO | -17.791858, -63.177777 | node/3996040457 | PENDIENTE_REVISION (nombre) | 2.8 m | CREAR |
| Q42837801 | Mujer Cívica Cruceña | MONUMENTO | -17.774874, -63.182229 | way/426615182 | PENDIENTE_REVISION (nombre; es la rotonda) | 3.4 m | CREAR |
| Q20014293 | Cristo Redentor de Santa Cruz de la Sierra | MONUMENTO | -17.7705, -63.1826 | node/2923720179 | CONFIRMADA (etiqueta wikidata) | 11.8 m | CREAR |
| Q42838756 | Casa Municipal de Cultura Raúl Otero Reiche | CULTURAL | -17.78329, -63.18279 | node/14324378217 | PENDIENTE_REVISION (nombre) | 1.2 m | CREAR |
| Q42837293 | Coronel José Manuel Mercado | MONUMENTO | -17.798013, -63.186196 | node/4083151075 | PENDIENTE_REVISION (nombre) | 2.7 m | CREAR |
| Q42837224 | Coronel Ignacio Warnes | MONUMENTO | -17.783297, -63.182121 | node/1773713892 | PENDIENTE_REVISION (nombre) | 4.2 m | CREAR |
| Q42837688 | Monumento Madre India | MONUMENTO | -17.798064, -63.175165 | node/598264040 | PENDIENTE_REVISION (nombre) | 2.9 m | CREAR |

Todos quedarían con `ESTADO_UBICACION = PROVISIONAL`, `FUENTE_UBICACION = WIKIDATA`, `ESTADO_PATRIMONIAL = FUENTE_SECUNDARIA` (WLM, no oficial) y `verified = false` en la API. Ningún conflicto.

**Registros previstos:** 8 en `POI` y 16 en `POI_FUENTE`:
- 8 WIKIDATA, `IDENTIFICADOR_DIRECTO`, `CONFIRMADA`.
- 2 OSM `CONFIRMADA` (Catedral y Cristo: OSM tiene la etiqueta `wikidata` con el mismo QID).
- 6 OSM `PENDIENTE_REVISION` (coincidencia por nombre; no son procedencia confirmada).

### 2.2 Dependencias

- Base sin POI cercanos sin fuente (por ejemplo, **no ejecutar `load_seed` antes**: el importador los reportaría como posibles duplicados y bloquearía esos lugares).
- Wikidata y la API de OSM accesibles.

### 2.3 Operaciones exactas

```bash
# 1. Respaldo previo
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/pre_lote_a.dump'
docker compose cp db:/tmp/pre_lote_a.dump backups/db/$(date +%Y%m%d)_pre_lote_a.dump
(cd backups/db && sha256sum $(date +%Y%m%d)_pre_lote_a.dump >> SHA256SUMS)

# 2. Dry-run de control: debe dar "CREAR 8" y ningún CONFLICTO; si difiere de §2.1, detenerse
docker compose exec -T web python manage.py import_catalog

# 3. Carga (una sola transacción)
docker compose exec -T web python manage.py import_catalog --apply
```

### 2.4 Validaciones posteriores

```bash
docker compose exec -T web python manage.py import_catalog          # idempotencia: "SIN_CAMBIOS 8"
docker compose exec -T web python manage.py check_catalog           # sin errores
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT \"FUENTE\", \"ESTADO_ASOCIACION\", count(*) FROM \"POI_FUENTE\" GROUP BY 1, 2 ORDER BY 1, 2;"'
curl -s "http://127.0.0.1:8000/api/poi/nearby/?lat=-17.7839&lon=-63.1820&radius=200"   # Catedral, Warnes, Casa de la Cultura
```

Esperado: `OSM CONFIRMADA 2`, `OSM PENDIENTE_REVISION 6`, `WIKIDATA CONFIRMADA 8`; ningún POI `VERIFICADA`.

### 2.5 Recuperación

- **Fallo durante `--apply`:** la transacción se revierte completa; no queda nada a medias. Corregir y repetir desde el paso 2.
- **Carga correcta pero no deseada:** borrar solo los 8 POI del piloto (sus fuentes caen por `CASCADE`). Requiere autorización:
  `DELETE FROM "POI" WHERE id IN (SELECT "POI_ID" FROM "POI_FUENTE" WHERE "FUENTE" = 'WIKIDATA' AND "ID_EXTERNO" IN ('Q5758383', …));`
- **Último recurso:** restaurar `pre_lote_a.dump` en una base nueva, comprobarla y recién entonces reemplazar DEV (destructivo; requiere autorización).

### 2.6 Efecto visible

La app Android mostrará 8 lugares con el aviso "Datos sin verificar". Es el comportamiento esperado hasta la verificación en campo.

## 3. Lote B — Información fotográfica

### 3.1 Inventario (dry-run del 2026-12-03)

Archivos encontrados por `haswbstatement:P180=QID` más la categoría directa de Commons. Inventario completo y reproducible: `register_commons_images --inventory <ruta.csv>` → `docs/research/PILOT_COMMONS_INVENTORY.csv`.

| Lugar | Encontrados | Licencia permitida | Autor | ≥ 1600 px | Duplicados | Pistas de revisión | Útiles sin pistas ≥ 1600 px | Cargadores (principal) | Propuesta lote 1 |
|---|---|---|---|---|---|---|---|---|---|
| Catedral | 187 | 187 | 187 | 132 | 0 | 6 posible interior por título | 126 | 45 (21 %) | 10 (10 cargadores) |
| Simón Bolívar | 21 | 21 | 21 | 20 | 0 | 0 | 20 | 8 (23 %) | 10 (8) |
| Mujer Cívica | 18 | 18 | 18 | 15 | 0 | 0 | 15 | 11 (16 %) | 10 (8) |
| Cristo Redentor | 15 | 15 | 15 | 9 | 0 | 0 | 9 | 13 (13 %) | 9 (8) |
| Casa de la Cultura | 14 | 14 | 14 | 8 | 0 | 0 | 8 | 8 (35 %) | 8 (6) |
| José Manuel Mercado | 14 | 14 | 14 | 13 | 1 (compartida con Warnes; ver §5) | 0 | 13 | 6 (42 %) | 10 (6) |
| Ignacio Warnes | 13 | 13 | 13 | 10 | 0 (ver §5) | 0 | 10 | 8 (25 %) | 10 (6) |
| Madre India | 9 | 9 | 9 | 5 | 0 | 0 | 5 | 7 (33 %) | 5 (3) |
| **Total** | **291** | **291** | **291** | **212** | **1** | **6** | **206** | — | **72** |

Licencias: CC-BY-SA-4.0 223, CC-BY-SA-3.0 30, CC-BY-SA-2.0 18, CC-BY-2.0 8, CC-BY-4.0 5, CC-BY-3.0 4, PD 2. Ningún archivo declara restricciones.

**Las cifras de licencia y autoría son metadatos declarados en Commons, no una aprobación.** Todas las fotos requieren revisión visual: los títulos no revelan la mayoría de los interiores (en la Catedral solo 6 de 187 lo indican).

### 3.2 Propuesta de primer lote (72 fotos)

`docs/research/PILOT_COMMONS_LOTE1_PROPUESTA.csv`, generado con `docs/research/scripts/select_commons_batch.py` (criterios en su encabezado): solo ≥ 1600 px y sin pistas de revisión, reparto por turnos entre cargadores y hasta 10 por lugar. Es una **lista de candidatas para curación**, no de aprobadas. No se proponen fotos de EVALUACION: según el blueprint (§6.4) la evaluación formal usa fotos propias de campo.

### 3.3 Operaciones exactas

```bash
# B1. Registro de metadatos (sin archivos), siempre PENDIENTE y REFERENCIA.
#     Warnes primero: su foto principal también aparece en Mercado y se asigna al primer lugar procesado (corregido en §5).
docker compose exec -T web python manage.py register_commons_images --qid Q42837224 --apply
docker compose exec -T web python manage.py register_commons_images --apply
#     Esperado: 290 filas en POI_IMAGEN, todas PENDIENTE y sin archivo.

# B2. Curación humana en /admin/poi/poiimage/ de las 72 candidatas:
#     APROBADA solo si es exterior, representa el lugar, sin personas identificables y no duplicada;
#     si no, RECHAZADA con motivo. El resto queda PENDIENTE.

# B3. Descarga limitada, lugar por lugar (solo APROBADA con licencia permitida)
docker compose exec -T web python manage.py download_images --poi <ID> --limit 10          # dry-run
docker compose exec -T web python manage.py download_images --poi <ID> --limit 10 --apply
```

Requiere: Lote A aplicado (B1 se niega a registrar sin POI importado).

### 3.4 Validaciones posteriores

- `check_catalog`: sin errores; desaparecen los avisos "aprobada sin archivo".
- Cada descarga verifica el SHA-1 de Commons, decodifica la imagen con Pillow, calcula SHA-256 y dHash, y rechaza SHA-256 repetidos.
- Los archivos quedan en `backend/media/catalog/poi_<id>/` (montaje persistente del host, ignorado por Git).

### 3.5 Recuperación

- B1 escribe por lugar en una transacción; un fallo de Commons omite ese lugar sin escribirlo. Repetir es idempotente (`YA_REGISTRADA`).
- Para deshacer B1: borrar las filas `PENDIENTE` sin archivo del piloto (requiere autorización).
- B3: un archivo inválido no se guarda y no detiene el lote. `pg_dump` **no** incluye las fotos: respaldar `backend/media/catalog/` aparte antes de curar a gran escala.

## 4. Riesgos y observaciones

| Riesgo | Mitigación |
|---|---|
| 6 asociaciones OSM por nombre sin revisar (Mujer Cívica apunta a una rotonda) | Quedan `PENDIENTE_REVISION`; revisión humana en el admin antes de usarlas como procedencia |
| Coordenadas de Wikidata no verificadas | `PROVISIONAL`; la verificación exige método, fecha y evidencia |
| La asignación de fotos compartidas depende del orden | Ejecutar Warnes primero (B1); revisar en la curación las fotos con varios lugares |
| Interiores y escenas compartidas (Catedral, Warnes, Plaza 24 de Septiembre) | Curación visual obligatoria; la propuesta solo prioriza |
| Concentración de autores (Mercado 42 %, Casa de la Cultura 35 %) | Reparto por turnos en la propuesta; completar con fotos propias de campo |
| Madre India con solo 5 fotos útiles | Piloto condicionado: completar referencias antes de la Fase 2 |
| Casi-duplicados entre referencias del mismo lugar | `check_catalog` solo compara referencia contra evaluación; revisar en la curación |
| Archivo huérfano si falla el guardado de la fila tras escribir la imagen | Poco probable; revisar `backend/media/catalog/` si una descarga termina en error de base |

---

## 5. Ejecución (2026-12-03)

### 5.1 Lote A (Fase 1.C)

Respaldo `backups/db/20261203_021435_pre_lote_a.dump`. Resultado idéntico a §2.1: 8 POI y 16 fuentes (8 WIKIDATA y 2 OSM confirmadas, 6 OSM `PENDIENTE_REVISION`). Todos `PROVISIONAL`; el dry-run posterior da `SIN_CAMBIOS 8`.

### 5.2 Lote B — registro de metadatos (Fase 1.D)

Respaldo previo: `backups/db/20261203_022722_pre_lote_b.dump` (SHA-256 en `SHA256SUMS`, restauración probada).

**Corrección del §3.1:** el archivo compartido es `File:Monumento al Coronel Ignacio Warnes.jpg` (pageid 73215698), que aparece en **Mercado** y en Warnes, no en la Catedral. En el orden del catálogo quedaba en Mercado, y la propuesta anterior lo incluía como candidata de Mercado. `register_commons_images` ahora respeta el orden de `--qid`, y la ejecución procesó Warnes primero:

```bash
docker compose exec -T web python manage.py register_commons_images   --qid Q42837224 --qid Q5758383 --qid Q42837590 --qid Q42837801   --qid Q20014293 --qid Q42838756 --qid Q42837293 --qid Q42837688 --apply
```

El inventario y la propuesta (`docs/research/PILOT_COMMONS_*.csv`) se regeneraron con ese orden. Diferencia en la propuesta: Warnes cambia 73103039 por 73215698 y Mercado cambia 73215698 por 73106998. Siguen siendo 72.

| Lugar | Registradas | ≥ 1600 px | Cargadores | Candidatas lote 1 |
|---|---|---|---|---|
| Catedral | 187 | 132 | 45 | 10 |
| Simón Bolívar | 21 | 20 | 8 | 10 |
| Mujer Cívica | 18 | 15 | 11 | 10 |
| Cristo Redentor | 15 | 9 | 13 | 9 |
| Casa de la Cultura | 14 | 8 | 8 | 8 |
| José Manuel Mercado | 13 | 12 | 5 | 10 (un cargador aporta 4) |
| Ignacio Warnes | 13 | 11 | 9 | 10 |
| Madre India | 9 | 5 | 7 | 5 |
| **Total** | **290** | **212** | — | **72** |

- 291 archivos encontrados, igual que en el inventario de la Fase 1.B; 1 duplicado por pageid descartado (asignado a Warnes); **290 registros únicos** por pageid y SHA-1.
- Licencias: CC-BY-SA-4.0 223, CC-BY-SA-3.0 30, CC-BY-SA-2.0 18, CC-BY-2.0 8, CC-BY-4.0 5, CC-BY-3.0 4, PD 2. Todas con autor y atribución declarados en Commons.
- Todas `PENDIENTE`, `REFERENCIA`, `COMMONS`, sin archivo ni SHA-256: **no se descargó ninguna foto**.

### 5.3 Curación en Django Admin

Acceso: `/admin/poi/poiimage/` (requiere un usuario del staff).

- **Lista:** miniatura de 120 px, título, lugar, autor, licencia, resolución, estado, motivo de rechazo y finalidad. Filtros: *lote de curación* (Lote 1: 72 candidatas), estado, lugar, finalidad, licencia y origen. Búsqueda por título, autor, cargador, lugar o pageid exacto.
- **Ficha:** vista previa de 500 px, enlace a la página del archivo en Commons, atribución completa y procedencia (solo lectura).
- Las miniaturas las sirve Commons (`upload.wikimedia.org/.../thumb/`) y no se guardan; el navegador del revisor las pide directamente a Wikimedia, sin enviar el referer. El texto de Commons se escapa siempre.
- El lote 1 está definido en `backend/poi/data/curation_batch_1.txt`, generado desde `PILOT_COMMONS_LOTE1_PROPUESTA.csv`.

**Proceso manual por foto** (abrir la ficha; si hace falta, ver el original en Commons):

1. Comprobar que muestra **el lugar asociado**, desde el **exterior**.
2. Rechazar (`RECHAZADA` más motivo) si: es un interior (`INTERIOR`), hay personas identificables (`PERSONAS`), no representa el lugar o muestra otro (`NO_REPRESENTA`), repite otra candidata (`DUPLICADO`) o la calidad no alcanza (`BAJA_RESOLUCION`).
3. Aprobar (`APROBADA`) solo si pasa todo lo anterior. El admin rechaza la aprobación si la licencia no está permitida o faltan autor o atribución.
4. Anotar en *notas de curación* cualquier duda (por ejemplo, escenas compartidas Catedral/Warnes/Plaza).
5. Diversidad: dentro de cada lugar, preferir ángulos, distancias y horas distintas. En Mercado, no aprobar más de 2 del mismo cargador si hay alternativas.

### 5.4 Requisitos antes de descargar (B3)

1. Autorización explícita para la descarga.
2. Curación completa del lote 1 por una persona; `check_catalog` sin errores.
3. Respaldo nuevo de la base y espacio en disco para `backend/media/catalog/` (estimado: 72 × ~5 MB ≈ 350 MB como máximo).
4. Ejecutar por lugar: `download_images --poi <ID> --limit 10` (dry-run) y luego con `--apply`.
5. Después: respaldar `backend/media/catalog/` aparte (`pg_dump` no incluye las fotos) y revisar los casi-duplicados entre referencias.

## 6. Aprobación, descarga y cierre (Fase 1.F, 2026-12-03)

El propietario revisó visualmente el lote 1 y autorizó su aprobación y descarga. Las otras 218 fotos siguen `PENDIENTE`.

**Validación previa (metadatos):** 72 referencias presentes, únicas, en el POI correcto, con licencia admitida, autor, atribución, JPEG/PNG y ≥ 1600 px.

**Aprobadas: 71. Conservada pendiente: 1. Rechazadas: 0.**
- Pendiente: pageid 73215698 (`File:Monumento al Coronel Ignacio Warnes.jpg`). Conflicto de identidad: el título dice Warnes, pero su GPS está a 0 m de Mercado (1692 m de Warnes) y en Commons también está asociada a Mercado. Queda anotado en `NOTAS_CURACION`; requiere revisión humana.

**Cambios técnicos necesarios para descargar** (sin cambios de esquema):
- `http.fetch_bytes(allowed_hosts=…)`: exige HTTPS y valida el dominio inicial y el final tras redirecciones (`upload.wikimedia.org`).
- `download_images --pause` (2 s por defecto entre archivos).
- Los JPEG multiimagen de celulares (formato `MPO` en Pillow) se aceptan como JPEG; se capturan las imágenes "bomba de descompresión".
- El hash perceptual se calcula con la orientación EXIF aplicada.
- Si falla el guardado de la fila, se borra el archivo recién escrito (sin huérfanos).
- Nuevo comando `export_manifest` (ver `docs/dataset/README.md`).

**Descarga:** 71 de 71, sin errores. 262,7 MB en `backend/media/catalog/poi_<id>/<pageid>.<ext>`. Cada archivo coincide con el SHA-1 de Commons y con su SHA-256, y se decodifica. No hay huérfanos ni duplicados exactos. Sobrevive al reinicio de los contenedores.

| Lugar | Aprobadas y descargadas | Pendientes | Observación |
|---|---|---|---|
| Catedral | 10 | 177 | Revisar escenas con personas (por ejemplo, «Manifestación Incendios…») |
| Simón Bolívar | 10 | 11 | — |
| Mujer Cívica | 10 | 8 | — |
| Cristo Redentor | 9 | 6 | Dos títulos genéricos («Santa Cruz de La Sierra Bolívia», «Traffico…»): el monumento puede no ser el objeto principal |
| Casa de la Cultura | 8 | 6 | — |
| José Manuel Mercado | 10 | 3 | 7 de 10 son una misma sesión (autor Yerlhy, 2018-09-16); 4 pares con dHash ≤ 10 bits |
| Ignacio Warnes | 9 | 4 | 1 pendiente por conflicto de identidad |
| Madre India | 5 | 4 | Material insuficiente |

**Casi-duplicados (dHash, umbral heurístico de 10 bits):** solo dentro de la serie «M JOSE MANUEL M» de Mercado (pares 04–05 a 6 bits, 01–04 a 9 bits, 04–07 y 05–07 a 10 bits). Entre lugares distintos la distancia mínima es de 14 bits. No hay fotos de evaluación todavía. No se borró nada.

**Manifiesto:** `docs/dataset/REFERENCIA_LOTE1.jsonl` (71 líneas).

**Respaldos:**
- Base: `backups/db/20261203_024251_pre_descarga_lote1.dump` (antes) y `20261203_024834_post_descarga_lote1.dump` (después).
- Fotos: `backups/media/20261203_024823_catalogo_lote1.tar` (71 archivos verificados desde el tar).
- La recuperación conjunta está descrita en `docs/dataset/README.md`.

**Material adicional necesario:** Madre India (5 fotos), Casa de la Cultura (8), Cristo y Warnes (9 cada uno), Mercado (diversidad real: una sola sesión domina). Las fotos propias de campo siguen siendo necesarias para la evaluación formal (blueprint §6.4).
