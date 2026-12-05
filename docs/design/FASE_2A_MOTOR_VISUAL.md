# Fase 2.A — Motor experimental de reconocimiento visual

| Campo | Valor |
|---|---|
| Estado | Prototipo experimental. **No apto para producción** |
| Fecha | 2026-12-03 |
| Capacidad | A — reconocimiento visual de lugares (`docs/ENGINEERING_RULES.md`, R10) |
| Dominio | app Django `recognition` (`docs/ARCHITECTURE_STANDARD.md`, §7) |

El motor responde a la pregunta "¿a qué lugares del catálogo se parece visualmente esta foto?". Devuelve **similitudes**, no probabilidades: ningún número de este documento ni de la salida del motor es un porcentaje de certeza.

---

## 1. Entorno

| Recurso | Host | Contenedor `web` | Contenedor `vision` |
|---|---|---|---|
| CPU | 16 hilos | 16 | 16 (PyTorch usa 8 hilos) |
| RAM | 27,7 GB | 13,5 GB (Docker Desktop) | idem |
| GPU | AMD Radeon 780M integrada (sin CUDA) | ninguna | ninguna |
| Python | 3.13 | 3.12 | 3.12 |
| Disco libre | 548 GB | — | — |

- No hay aceleración GPU utilizable en Docker: la iGPU AMD no se expone en Docker Desktop y no existe CUDA. **Todo corre en CPU.**
- El motor corre en un **contenedor independiente** (`vision`, perfil de compose). La imagen `web` no cambia: PyTorch suma ~1,4 GB (imagen `vision` 3,06 GB frente a 1,68 GB de `web`).
- Las fotos y el manifiesto se montan en **solo lectura** dentro de `vision`; el motor no puede modificarlos.

## 2. Modelo

### 2.1 Alternativas evaluadas (sin descargarlas)

| Modelo | Licencia de pesos | Parámetros / pesos | Dim. | Fortalezas | Limitaciones |
|---|---|---|---|---|---|
| **DINOv2 ViT-S/14** (elegido) | Apache-2.0 | 22 M / 88 MB | 384 | Autosupervisado; buen desempeño publicado en recuperación de instancias y puntos de referencia (Oxford/Paris revisitados); rápido en CPU | Entrenado en imágenes generales, no en vistas de calle |
| DINOv2 ViT-B/14 | Apache-2.0 | 86 M / 346 MB | 768 | Mismo enfoque, más capacidad | ~4× más lento y pesado; se reserva como siguiente comparación |
| CLIP ViT-B/32 (OpenAI / OpenCLIP) | MIT | 151 M / ~350 MB | 512 | Alineado con texto, útil para búsqueda semántica | Tiende a capturar la **categoría** ("una iglesia") más que la **instancia** ("esta catedral") |
| Modelos de *visual place recognition* (CosPlace, EigenPlaces, MixVPR, SALAD) | Varía (algunos GPL) | 25–90 M | 512–8448 | Entrenados para geolocalizar vistas urbanas: candidatos naturales para lugares fuera del catálogo | Licencias y pesos a revisar uno por uno; más dependencias |

### 2.2 Selección

**DINOv2 ViT-S/14 (LVD-142M)**, vía `timm`, por:

- licencia permisiva (Apache-2.0) compatible con el uso académico;
- representación de instancia adecuada para fachadas, monumentos y detalles arquitectónicos;
- tamaño y latencia razonables en CPU (§6);
- pesos con SHA-256 publicado y revisión fija.

| Dato | Valor |
|---|---|
| Arquitectura timm | `vit_small_patch14_dinov2.lvd142m` |
| Origen | `huggingface.co/timm/vit_small_patch14_dinov2.lvd142m`, revisión `4610ca143709d58a633b6397a74412c2c3842454` |
| SHA-256 | `04d27f3400d059fc0cfd7d17dd1909a75bf3ea8fb3eeb48b97cb99e57ee20081` (88 240 510 bytes) |
| Entrada | 224 × 224 (embeddings de posición reajustados desde 518) |
| Salida | token CLS, normalizado L2, 384 dimensiones |
| Identificador | `vit_small_patch14_dinov2.lvd142m@4610ca14/224px/cls/pre1` |

No se entrenó ni ajustó nada.

## 3. Arquitectura

```
backend/recognition/
├── apps.py
├── data/experiment.json              # modelo, preprocesamiento, exclusiones y política provisional (versionado)
├── services/                         # sin red ni modelo: testeable con numpy
│   ├── experiment.py                 # carga de la configuración e identificador de modelo
│   ├── images.py                     # 1. carga y validación de la foto (tipo, tamaño, decodificación, EXIF)
│   ├── preprocessing.py              # 2. redimensionado, recorte central y normalización
│   ├── embedding_cache.py            # 4. caché de embeddings por SHA-256 y versión de modelo
│   ├── index.py                      # 4–5. índice local (.npz + .json) y búsqueda por similitud coseno
│   ├── ranking.py                    # 6–7. agrupación por lugar y ranking
│   ├── decision.py                   # política de rechazo (provisional y experimental)
│   ├── contracts.py                  # 8. contratos: Reference, Match, Candidate, Decision, RecognitionResult
│   ├── recognition.py                # operación foto → resultado (modelo inyectado)
│   └── exploration.py                # comparación exploratoria "dejar una fuera"
├── integrations/dinov2.py            # 3. descarga verificada de pesos y extracción de embeddings
├── importers/
│   ├── references.py                 # lectura del manifiesto y vínculo con el POI
│   └── index.py                      # construcción del índice con caché
├── validations/references.py         # chequeos de solo lectura contra la base y los archivos
├── management/commands/              # fetch_visual_model, build_visual_index, recognize_photo, explore_visual_index
└── tests/                            # 28 tests (modelo simulado salvo test_dinov2.RealModelTests)
```

Dependencias entre módulos:

- `services/` no importa `integrations/`. La operación `recognize` recibe el modelo como parámetro (`model_id`, `dim`, `embed(arrays)`), así que los tests usan un modelo simulado.
- El reconocimiento no depende de vistas HTTP. Lee el catálogo solo a través de `poi.models`.
- La descarga de pesos reutiliza el cliente HTTP único del proyecto (`poi.integrations.http`). Es una excepción registrada y aprobada en `ARCHITECTURE_STANDARD.md` §5.4.
- No se crearon tablas ni migraciones, ni se usa pgvector. El índice es un archivo local, suficiente para 71 vectores.

## 4. Dependencias

`backend/requirements-vision.txt`, que se instala solo en `Dockerfile.vision`:

| Paquete | Versión | Licencia |
|---|---|---|
| torch (CPU) | 2.15.0+cpu | BSD-3 |
| torchvision (CPU) | 0.29.2+cpu | BSD-3 |
| timm | 1.0.31 | Apache-2.0 |
| safetensors | 0.8.0 | Apache-2.0 |
| numpy | 2.5.5 | BSD-3 |

En ejecución `HF_HUB_OFFLINE=1`: el modelo se carga solo desde el archivo local verificado.

## 5. Datos

### 5.1 Preparación

`build_visual_index` lee `docs/dataset/REFERENCIA_LOTE1.jsonl` (71 fotos) y verifica cada referencia contra `POI_IMAGEN`, sin modificarla:

- la foto existe en la base;
- su finalidad es `REFERENCIA` y su estado `APROBADA`;
- su licencia está permitida;
- el archivo y el SHA-256 coinciden con el manifiesto;
- el POI tiene el QID declarado;
- el archivo físico existe y su SHA-256 coincide.

Resultado: **71 válidas, 0 con problemas, 0 excluidas**.

**Exclusiones temporales:** van en la lista `exclusions` de `data/experiment.json`, como `{"image_id": N, "reason": "..."}`. Así quedan versionadas y se registran en los metadatos del índice. No alteran el catálogo. Hoy la lista está vacía, porque ninguna exclusión fue revisada ni autorizada.

### 5.2 Observaciones

Las medidas de esta tabla son similitudes coseno entre referencias del mismo lugar.

| Lugar | n | Similitud media | Mínima | Pares > 0,9 | Observación |
|---|---|---|---|---|---|
| Coronel José Manuel Mercado | 10 | 0,834 | 0,626 | 15 | **Diversidad limitada**: serie de casi-duplicados |
| Casa Municipal de Cultura | 8 | 0,873 | 0,763 | 8 | También muy homogénea (hallazgo nuevo) |
| Monumento Madre India | 5 | 0,769 | 0,684 | 0 | **Pocas referencias** |
| Catedral Metropolitana | 10 | 0,595 | 0,200 | 0 | **Ambiguas**: #38 ("True Colors Of Religion", mejor similitud con su propio lugar 0,384) y #156 (manifestación en la plaza) |
| Cristo Redentor | 9 | 0,547 | 0,248 | 0 | **Ambiguas**: #241 (panorámica de la ciudad, 0,598) y #247 (tráfico, 0,529) |
| Libertador Simón Bolívar | 10 | 0,487 | 0,010 | 3 | Placas conmemorativas #204 y #205 (ver §7) |
| Mujer Cívica Cruceña | 10 | 0,653 | 0,108 | 1 | Placa #228 (ver §7) |
| Coronel Ignacio Warnes | 9 | 0,676 | 0,382 | 0 | — |

## 6. Embeddings y rendimiento

Todo lo de esta sección se midió en CPU, en el contenedor `vision`, con 16 hilos y 8 de ellos para PyTorch.

| Medida | Valor |
|---|---|
| Carga del modelo (incluye la verificación SHA-256 de 88 MB) | 1,7–3,4 s |
| Extracción por imagen (1 imagen por lote) | ~40 ms |
| Carga + preprocesamiento de una foto de catálogo (decodificación JPEG reducida) | ~64 ms (mediana) |
| Búsqueda en 71 vectores | 0,1 ms |
| Consulta completa en caliente | ~103 ms (mediana de 20) |
| Construcción del índice, primera vez (71 embeddings) | 11,5 s |
| Construcción con caché (0 embeddings nuevos) | 2,0 s |
| Memoria pico del proceso | ~580 MB |
| Índice | 108 KB de vectores + 24 KB de metadatos |
| Caché | 300 KB (71 × 384 float32) |

**Reproducibilidad:**

- El preprocesamiento es determinista.
- Repetir la extracción da el mismo resultado con tolerancia 1e-5, y extraer por lote o de a uno, con tolerancia 1e-4 (por test).
- Reconstruir el índice desde la caché da vectores idénticos.

**Caché:**

- La clave combina el SHA-256 del archivo con el identificador del modelo, que incluye la versión de pesos, la entrada, el pooling y la versión de preprocesamiento. Si cambia cualquiera de ellos, la caché se separa.
- Una entrada dañada o con otra dimensión se recalcula.
- La foto de consulta **no** se guarda ni se cachea.

## 7. Reconocimiento

**Agrupación y ranking:**

- La puntuación de un lugar es la **máxima** similitud entre sus referencias.
- No se suma ni se cuenta: un lugar con más fotos o con casi-duplicados no gana por cantidad. Hay un test con 20 duplicados que lo verifica.
- Se informan las 3 referencias que más respaldan cada candidato.
- `--top-k` controla cuántos candidatos se devuelven (`--top-k 1` = Top-1).

**Decisión** (`services/decision.py`):

| Resultado | Condición |
|---|---|
| `IDENTIFICADO` | Supera los umbrales provisionales |
| `AMBIGUO` | Los dos primeros lugares quedan más cerca que el margen provisional |
| `EVIDENCIA_INSUFICIENTE` | La mejor similitud no alcanza el umbral provisional |

Los umbrales (`min_similarity` 0,5 y `min_margin` 0,03) son **experimentales**: no salen de un conjunto independiente y van marcados así en cada resultado.

### 7.1 Ejemplos técnicos

Estos ejemplos prueban que el motor funciona. **No miden precisión.**

| Consulta | Resultado |
|---|---|
| Referencia #168 (Catedral) tal cual | Top-1 Catedral, similitud 1,000 (es la misma foto: prueba de funcionamiento) |
| Derivada de #168: recorte, espejo y reducción a 1/3 | Top-1 Catedral 0,916; segundo lugar 0,243 → `IDENTIFICADO` |
| Ruido aleatorio sintético | Mejor similitud 0,081 → `EVIDENCIA_INSUFICIENTE` |
| Gradiente sintético | Mejor similitud 0,077 → `EVIDENCIA_INSUFICIENTE` |

### 7.2 Comparación exploratoria: dejar una fuera

`explore_visual_index` consulta cada referencia contra las otras 70.

- En **67 de 71** consultas, el lugar con mayor similitud fue el propio.
- Las 4 excepciones:
  - #204 y #205 (placas de Bolívar) → Mujer Cívica;
  - #216 (Bolívar desde abajo) → Mercado;
  - #228 (placa de Mujer Cívica) → Bolívar.
- Lectura: **las placas conmemorativas se parecen entre sí más que a su monumento**. Es un rasgo visual de "placa con texto", no del lugar.

Este número **no es exactitud**:
- las referencias no son independientes;
- los casi-duplicados de Mercado y Casa de Cultura inflan el resultado;
- no hay fotos fuera del catálogo.

## 8. Uso desde la terminal

```bash
docker compose --profile vision build vision
# 1) Pesos (una sola vez; se verifica tamaño y SHA-256)
docker compose --profile vision run --rm vision python manage.py fetch_visual_model
# 2) Índice (reutiliza la caché; solo lee catálogo y fotos)
docker compose --profile vision run --rm vision python manage.py build_visual_index
# 3) Consulta de una foto local (JSON). La ruta es la del contenedor: /app/... equivale a backend/... en el host
docker compose --profile vision run --rm vision python manage.py recognize_photo /app/media/catalog/poi_1/120123512.jpg --top-k 3
# 4) Comparación exploratoria entre referencias
docker compose --profile vision run --rm vision python manage.py explore_visual_index
# Tests del motor (los de poi también corren en esta imagen)
docker compose --profile vision run --rm vision python manage.py test recognition
```

En Git Bash (Windows), anteponer `MSYS_NO_PATHCONV=1` para que no se reescriban las rutas `/app/...`.

### 8.1 Estructura del resultado

```json
{
  "experimental": true,
  "query": "120123512.jpg",
  "model_id": "vit_small_patch14_dinov2.lvd142m@4610ca14/224px/cls/pre1",
  "score_kind": "similitud_coseno",
  "score_note": "Similitud coseno entre embeddings en [-1, 1]. No es una probabilidad ni un porcentaje de certeza.",
  "decision": {"outcome": "IDENTIFICADO", "reason": "...",
               "policy": {"min_similarity": 0.5, "min_margin": 0.03, "experimental": true, "note": "..."}},
  "candidates": [{"rank": 1, "poi_id": 1, "qid": "Q5758383", "name": "Catedral Metropolitana ...",
                  "similarity": 1.0, "references_in_index": 10,
                  "supporting_references": [{"image_id": 168, "commons_pageid": 120123512,
                                             "file": "catalog/poi_1/120123512.jpg", "similarity": 1.0}]}],
  "timings_ms": {"load_preprocess": 72.9, "embed": 40.4, "search": 0.2, "rank": 0.1, "total": 113.7,
                 "model_and_index_load": 2868.5}
}
```

Ubicación de los artefactos, todos en el volumen `recognition_data` y fuera de Git:

| Artefacto | Ruta |
|---|---|
| Pesos | `/data/recognition/models/` |
| Caché de embeddings | `/data/recognition/cache/<modelo>/<sha256>.npy` |
| Índice | `/data/recognition/index/<experimento>/<modelo>/{vectors.npz,index.json}` (`base` o el nombre de un archivo de exclusiones; ver Fase 2.A.1) |

`index.json` registra:
- el modelo y el SHA-256 de los pesos;
- el SHA-256 del manifiesto y de `experiment.json`;
- las exclusiones aplicadas y los problemas encontrados;
- cada referencia, con su POI y su archivo.

## 9. Limitaciones

1. **No hay conjunto de evaluación independiente.** Ninguna cifra de este documento es precisión ni exactitud.
2. **Los umbrales no están calibrados.** La decisión es orientativa.
3. **Las similitudes no son probabilidades** y no son comparables entre modelos distintos.
4. **Lugares fuera del catálogo:** el motor solo ordena los 8 lugares conocidos. Una foto de otro lugar urbano parecido puede recibir similitudes altas. El rechazo depende de umbrales que todavía no se pueden fijar.
5. **Las placas y los textos** confunden al modelo. El OCR queda fuera de esta fase.
6. **El conjunto de referencias es desparejo:** hay casi-duplicados (Mercado, Casa de Cultura), pocas fotos de Madre India y algunas referencias ambiguas (§5.2).
7. **El recorte central** de 224 px puede dejar afuera parte de fotos muy panorámicas.
8. **Rendimiento** medido solo en CPU de este equipo.

## 10. Preparación para la evaluación independiente

Lo que falta para poder medir de verdad:

- **Conjunto de evaluación** de fotos `EVALUACION`, tomadas en campo o de otros autores. Debe estar separado de las referencias y no contener casi-duplicados de ellas (control por `HASH_PERCEPTUAL`).
- **Fotos `FUERA_CATALOGO`** de la misma zona, para medir el rechazo. El modelo `PoiImage` ya contempla esa finalidad.
- **Protocolo:**
  - Top-1 y Top-k;
  - tasa de falsos positivos sobre fotos fuera de catálogo;
  - curva de similitud y margen para fijar umbrales sobre un subconjunto de validación;
  - informe final sobre un subconjunto de prueba distinto.
- **Comparación de modelos con el mismo protocolo:** DINOv2 ViT-B/14 y un modelo de *visual place recognition*, después de revisar su licencia.
- **Decisiones del propietario** antes de seguir:
  - qué hacer con las referencias ambiguas (§5.2);
  - si las placas se tratan como una categoría aparte.
