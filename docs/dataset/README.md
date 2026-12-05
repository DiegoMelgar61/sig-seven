# Conjunto visual de referencia

| Archivo | Contenido |
|---|---|
| `REFERENCIA_LOTE1.jsonl` | Manifiesto del lote 1: 71 fotos `REFERENCIA` `APROBADA`, descargadas y verificadas (Fase 1.F, 2026-12-03) |

## Formato

JSON Lines, una foto por línea, con los campos del blueprint (§6): `poi_wikidata`, `poi_nombre`, `imagen_id`, `finalidad`, `origen`, `commons_pageid`, `titulo_origen`, `url_origen`, `url_archivo`, `archivo`, `autor`, `cargador`, `atribucion`, `licencia`, `url_licencia`, `fecha_captura`, `ancho_px`, `alto_px`, `hash_sha1_origen`, `hash_sha256`, `hash_perceptual`, `estado_curacion`.

- El POI se identifica por **QID** (estable); `imagen_id` es el `ID` de `POI_IMAGEN` en esta base.
- `archivo` es **relativo a `MEDIA_ROOT`** (`backend/media/` en el host, `/app/media/` en el contenedor). No hay rutas absolutas.
- Las imágenes **no** se versionan en Git; solo este manifiesto, que contiene metadatos públicos de Commons.
- Toda reutilización debe mostrar el campo `atribucion` (licencias CC BY y CC BY-SA).

## Regenerar

```bash
docker compose exec -T web python manage.py export_manifest /app/manifest.jsonl
mv backend/manifest.jsonl docs/dataset/REFERENCIA_LOTE1.jsonl
```

El comando solo exporta fotos `APROBADA` con archivo, vuelve a calcular el SHA-256 de cada una y no escribe nada si falta un archivo o un hash no coincide.

## Recuperación conjunta (base + fotos)

Los respaldos viven en `backups/` (fuera de Git, acceso restringido al usuario), con sus sumas en `SHA256SUMS`:

| Respaldo | Contenido |
|---|---|
| `backups/db/20261203_024834_post_descarga_lote1.dump` | Base con las rutas de `ARCHIVO`, hashes y atribuciones |
| `backups/media/20261203_024823_catalogo_lote1.tar` | `catalog/poi_<id>/<pageid>.<ext>` y el manifiesto |

Los dos se tomaron después de la descarga y deben restaurarse **juntos**:

1. Verificar las sumas: `sha256sum -c SHA256SUMS` en cada carpeta.
2. Restaurar la base en una base nueva y comprobarla antes de reemplazar DEV (operación destructiva: requiere autorización).
3. Extraer las fotos en `backend/media/`: `tar -xf backups/media/<archivo>.tar -C backend/media catalog`.
4. Validar: `check_catalog` y `export_manifest` (este último falla si algún archivo falta o no coincide con su `HASH_SHA256`).
5. Si la base se perdiera, el manifiesto basta para reconstruir la relación foto–POI (QID, pageid, hashes y atribución).
