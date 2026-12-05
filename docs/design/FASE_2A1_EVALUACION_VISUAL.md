# Fase 2.A.1 — Banco de evaluación independiente del motor visual

| Campo | Valor |
|---|---|
| Estado | Evaluador **técnicamente preparado**. Medición de precisión: **PENDIENTE** (no hay fotos independientes) |
| Fecha | 2026-12-03 |
| Motor evaluado | `docs/design/FASE_2A_MOTOR_VISUAL.md` (DINOv2 ViT-S/14, sin cambios) |

Este documento define cómo medir el motor con fotos que **no** forman parte del índice de referencia. Ninguna cifra de precisión de este documento existe todavía: se publicará solo cuando haya fotos reales independientes.

---

## 1. Protocolo

### 1.1 Tipos de fotografía

| Tipo | `category` | Qué mide | Ejemplos |
|---|---|---|---|
| Lugares conocidos | `CONOCIDO` + `qid` | Si el motor ubica la foto en el lugar correcto (Top-1, Top-3) | Fotos nuevas de los 8 POIs con otra perspectiva, distancia, hora o clima |
| Fuera del catálogo | `FUERA_CATALOGO` (sin `qid`) | Si el motor **se abstiene** ante lugares que no conoce | Las Brisas, Cine Center, Aeropuerto El Trompillo, calles y edificios del centro |
| Difíciles | Cualquiera de los dos + `tags` | Dónde falla el motor | Ver las etiquetas de §2.2 |

Al motor no se le pide nombrar los lugares fuera del catálogo: el resultado correcto es `EVIDENCIA_INSUFICIENTE`. El campo `place_label` solo sirve para analizar los errores.

### 1.2 Conjuntos separados

| Conjunto | Origen | Uso |
|---|---|---|
| Referencia | `docs/dataset/REFERENCIA_LOTE1.jsonl` (71 fotos aprobadas) | Construir el índice. **Nunca** para medir generalización |
| `VALIDACION` | Fotos independientes | Comparar umbrales (`--sweep`) y analizar errores |
| `PRUEBA` | Fotos independientes, de **otras sesiones** que las de validación | Solo para el informe final. No se usa para elegir parámetros |

La política activa del motor (`recognition/data/experiment.json`) no cambia por un resultado de evaluación. Cambiarla requiere:
1. elegir los umbrales sobre `VALIDACION`;
2. reportarlos sobre `PRUEBA` sin volver a tocarlos;
3. obtener la aprobación del propietario.

### 1.3 Recomendaciones de recolección

- **Separar por sesión:** asignar todas las fotos de una misma salida al mismo conjunto. Fotos consecutivas en ambos conjuntos inflan el resultado.
- **Variedad en lugares conocidos:**
  - perspectiva: frente, lateral, contrapicado;
  - distancia: detalle, plano medio, plano general;
  - iluminación: mañana, tarde, noche, nublado.
- **Fuera del catálogo:** incluir lugares parecidos a los del catálogo, como iglesias, monumentos ecuestres y plazas, no solo edificios muy distintos.
- **Cantidad orientativa** para que los intervalos de confianza sean útiles: al menos 10 fotos de `PRUEBA` por lugar conocido y 50 fuera del catálogo. Con 5 de 5 aciertos, el intervalo de confianza al 95 % todavía empieza en ~57 % (§4).

## 2. Dataset

### 2.1 Ubicación

| Elemento | Host | Contenedor `vision` |
|---|---|---|
| Fotos y borrador | `backend/var/evaluation/` (ignorado por Git) | `/app/var/evaluation/` |
| Manifiesto generado | `backend/var/evaluation/evaluation.jsonl` | `/app/var/evaluation/evaluation.jsonl` |
| Resultados de cada corrida | volumen `recognition_data` | `/data/recognition/evaluations/<experimento>/<fecha>/` |

Las fotos de evaluación **no** se guardan en `MEDIA_ROOT` ni en la base: no se crean tablas ni registros en `POI_IMAGEN`, y el catálogo no cambia. Si en el futuro el propietario quiere registrarlas en la base, `POI_IMAGEN` ya prevé las finalidades `EVALUACION` y `FUERA_CATALOGO`.

### 2.2 Borrador `evaluation.csv`

Se edita a mano. Columnas permitidas (cualquier otra columna es un error):

| Columna | Obligatoria | Contenido |
|---|---|---|
| `photo_id` | sí | Identificador único, por ejemplo `S01-0007` |
| `file` | sí | Ruta relativa a la carpeta de evaluación, por ejemplo `sesion01/IMG_0007.jpg` |
| `category` | sí | `CONOCIDO` o `FUERA_CATALOGO` |
| `split` | sí | `VALIDACION` o `PRUEBA` |
| `qid` | si es `CONOCIDO` | QID del lugar real (debe existir en el índice) |
| `place_label` | no | Descripción libre del lugar fuera del catálogo |
| `tags` | no | Separadas por `;`: `parcialmente_oculto`, `placa`, `edificio_parecido`, `perspectiva_distinta`, `escena_compartida`, `iluminacion`, `distancia` |
| `source` | sí | Autor o procedencia |
| `authorization` | sí | Autorización de uso, por ejemplo "foto propia" o "licencia CC BY 4.0" |
| `session` | no | Fecha o sesión de captura |
| `notes` | no | Observaciones |

**Ubicación del usuario:** columnas como `lat`, `lon`, `gps` o `ubicacion` se rechazan, porque la evaluación es solo visual (R10). El motor tampoco lee el EXIF de GPS: solo usa los píxeles y la orientación.

Plantilla:

```csv
photo_id,file,category,split,qid,place_label,tags,source,authorization,session,notes
S01-0001,sesion01/IMG_0001.jpg,CONOCIDO,VALIDACION,Q5758383,,perspectiva_distinta,Equipo SIG-SEVEN,foto propia,2026-12-10 mañana,
S01-0002,sesion01/IMG_0002.jpg,FUERA_CATALOGO,VALIDACION,,Cine Center,,Equipo SIG-SEVEN,foto propia,2026-12-10 mañana,
S02-0001,sesion02/IMG_0101.jpg,CONOCIDO,PRUEBA,Q42837590,,placa;parcialmente_oculto,Equipo SIG-SEVEN,foto propia,2026-12-17 tarde,
```

### 2.3 Manifiesto `evaluation.jsonl`

Lo genera `prepare_evaluation_manifest`. Tiene los mismos campos que el borrador más:
- `sha256`: archivo exacto;
- `perceptual_hash`: dHash de 64 bits, la misma función que el catálogo (`poi.services.image_hash`).

Los hashes quedan congelados: si una foto cambia después, la evaluación la rechaza.

Si el manifiesto solo describe fotos propias con autorización, se puede versionar. Las fotos nunca se versionan.

## 3. Prevención de contaminación

| Control | Tipo | Efecto |
|---|---|---|
| SHA-256 igual al de una referencia | Copia exacta | **Error**: la foto no se evalúa |
| SHA-256 repetido dentro del conjunto | Duplicado exacto | **Error** en la segunda aparición |
| dHash a ≤ 8 bits de una referencia | Posible copia reescalada o recomprimida | **Alerta**: se excluye de las métricas |
| dHash de una foto de `PRUEBA` a ≤ 8 bits de una de `VALIDACION` | Fuga entre conjuntos | **Alerta** |
| Similitud ≥ 0,95 con una referencia | Posible recorte o derivado que el dHash no ve | **Alerta** |
| SHA-256 distinto al del manifiesto | Archivo cambiado | **Error** |
| Ruta absoluta o con `..` | Fuera de la carpeta de evaluación | **Error** |
| QID fuera del índice, etiqueta desconocida, sin fuente o sin autorización | Datos incoherentes | **Error** |

**Ningún umbral detecta todos los casos.**
- El dHash detecta reescalados y recompresiones, pero no recortes, espejados ni tomas consecutivas desde otro ángulo.
- La similitud de embeddings detecta derivados cercanos, pero también puede marcar una foto legítima muy parecida a una referencia.

Por eso las alertas **no se descartan en silencio**: se listan en cada corrida. `--include-flagged` permite incluirlas después de una revisión humana.

## 4. Métricas

Cada métrica informa `k/n`, la tasa y el **intervalo de confianza al 95 % de Wilson**. Con `n = 0` informa "sin datos", nunca 0 %.

| Métrica | Definición |
|---|---|
| Top-1 (conocidos) | El primer lugar del ranking es el real, sin importar la decisión |
| Top-3 (conocidos) | El lugar real está entre los 3 primeros |
| Identificado correcto / incorrecto | La decisión fue `IDENTIFICADO` y el lugar acierta / no acierta |
| Ambiguos | Decisión `AMBIGUO` |
| Abstenciones | `AMBIGUO` + `EVIDENCIA_INSUFICIENTE` sobre los conocidos |
| Matriz de confusión | Lugar real → lugar predicho si hubo `IDENTIFICADO`; si no, el resultado (`AMBIGUO` o `EVIDENCIA_INSUFICIENTE`) |
| Falsa identificación (fuera de catálogo) | Una foto desconocida recibió `IDENTIFICADO` |
| Rechazo (fuera de catálogo) | Una foto desconocida recibió `EVIDENCIA_INSUFICIENTE` |
| Top-1 por etiqueta | Top-1 separado por cada etiqueta de dificultad |
| Tiempo | Media y mediana por foto, sin contar la carga del modelo |

Las métricas se calculan **por separado** para `VALIDACION` y `PRUEBA`. El informe final es el de `PRUEBA`.

**Ranking base por máxima similitud:** un lugar con más referencias, o con referencias más diversas, tiene más oportunidades de contener una foto parecida a la consulta. Por eso conviene mirar la matriz de confusión junto con la cantidad de referencias por lugar (§6). Mercado y Bolívar tienen 10 cada uno, Madre India 5.

## 5. Comandos

En el contenedor `vision`; en Git Bash, anteponer `MSYS_NO_PATHCONV=1`.

```bash
# 1) Copiar las fotos a backend/var/evaluation/<sesion>/ y escribir backend/var/evaluation/evaluation.csv
# 2) Congelar hashes (si alguna fila falla, no escribe nada)
docker compose --profile vision run --rm vision python manage.py prepare_evaluation_manifest
# 3) Evaluar (sin manifiesto informa "Evaluación no realizable ... PENDIENTE")
docker compose --profile vision run --rm vision python manage.py evaluate_visual_engine
# 3b) Comparar umbrales candidatos usando solo VALIDACION (no cambia la política activa)
docker compose --profile vision run --rm vision python manage.py evaluate_visual_engine --sweep
# 4) Informe de calidad de referencias (exploratorio)
docker compose --profile vision run --rm vision python manage.py report_reference_quality --csv /app/var/calidad_referencias.csv
# 5) Experimento comparativo con exclusiones temporales (índice aislado; el base no cambia)
docker compose --profile vision run --rm vision python manage.py build_visual_index --exclusions recognition/data/exclusions/candidatas_revision_fase2a.json
docker compose --profile vision run --rm vision python manage.py evaluate_visual_engine --exclusions recognition/data/exclusions/candidatas_revision_fase2a.json
```

Cada corrida guarda en `/data/recognition/evaluations/<experimento>/<fecha UTC>/`:

| Archivo | Contenido |
|---|---|
| `results.jsonl` | Una fila por foto: resultado, top-3, similitudes, margen, referencia más cercana, tiempo, errores y alertas |
| `summary.json` | Métricas por conjunto (y el barrido de umbrales, si se pidió) |

`summary.json` registra también:
- el modelo y la política usada;
- el SHA-256 de la configuración y de ambos manifiestos;
- la fecha del índice.

Dos corridas con las mismas entradas dan las mismas predicciones (verificado por test).

## 6. Calidad del catálogo (exploratorio)

`report_reference_quality` señala referencias para **revisión humana**. No cambia estados ni excluye nada.

| Señal | Criterio orientativo |
|---|---|
| Aislada | Mejor similitud con su propio lugar < 0,45 |
| Confundible | Se parece más a otro lugar que al propio |
| Casi duplicada | Similitud ≥ 0,90 o dHash ≤ 8 bits con otra referencia del mismo lugar |
| Pocas referencias | Menos de 6 referencias en el lugar |
| Poca diversidad | Similitud media del lugar ≥ 0,80 |

### 6.1 Resultado actual (71 referencias)

24 referencias quedan señaladas.

| Lugar | Señal | Referencias |
|---|---|---|
| Coronel José Manuel Mercado | Poca diversidad; 15 pares > 0,9 | #270–#276 (casi duplicadas) |
| Casa Municipal de Cultura | Poca diversidad; 8 pares > 0,9 | #256, #257, #259, #260, #261, #267, #268 |
| Monumento Madre India | Pocas referencias (5) | — |
| Libertador Simón Bolívar | Aisladas y confundibles (placas) | #204, #205 |
| Libertador Simón Bolívar | Confundible con Mercado | #216 |
| Libertador Simón Bolívar | Casi duplicadas | #208, #212, #221 |
| Mujer Cívica Cruceña | Aislada y confundible (placa) | #228 |
| Mujer Cívica Cruceña | Casi duplicadas | #225, #236 |
| Catedral Metropolitana | Aislada | #38 |

- **Similitud cruzada entre Mercado y Bolívar:** sus referencias se parecen entre sí entre 0,73 y 0,82 (monumentos de estilo similar). Es un caso de "edificio parecido" que el conjunto de evaluación debe cubrir.
- **Señaladas solo por revisión humana:** #156 (Catedral), #241 y #247 (Cristo). El análisis automático no las marca, porque su mejor similitud con su propio lugar supera 0,45.

### 6.2 Experimento comparativo

`recognition/data/exclusions/candidatas_revision_fase2a.json` excluye de forma **temporal** las 7 referencias señaladas en la Fase 2.A: #38, #156, #241, #247, #204, #205 y #228. Usa su propio índice (`index/sin_candidatas_revision/`).

Comparación "dejar una fuera" (exploratoria):

| Índice | Primer lugar propio | Similitud mínima con el propio lugar |
|---|---|---|
| Base (71) | 67 de 71 | 0,245 |
| Sin candidatas (64) | 63 de 64 | 0,552 |

**Esto no es una mejora de precisión verificada:**
- al quitar justamente las referencias que fallaban, la comparación dentro del catálogo mejora por construcción;
- la única forma de saber si conviene excluirlas es comparar los dos índices sobre el mismo conjunto independiente (`evaluate_visual_engine --exclusions …`).

## 7. Limitaciones

1. **No hay fotos independientes.** Todas las métricas están PENDIENTES.
2. **Las fotos sintéticas de los tests** solo prueban el código; nunca se reportan como resultados.
3. **Los conjuntos pequeños** producen intervalos de confianza amplios. Los resultados describen el conjunto evaluado, no "toda la ciudad".
4. **El rechazo de desconocidos** depende de umbrales que se elegirán sobre `VALIDACION`. Los actuales siguen siendo provisionales.
5. **La detección de casi-duplicados es parcial** (§3).
6. **La calidad del catálogo** se mide con las propias referencias y con umbrales orientativos.

## 8. Criterios para iniciar OCR y búsqueda híbrida

Se recomienda iniciar la siguiente etapa cuando se cumplan los tres puntos:

1. Exista una evaluación de `PRUEBA` con fotos reales: al menos 10 por lugar conocido y 50 fuera del catálogo.
2. La matriz de confusión muestre errores concentrados en categorías que el texto podría resolver: placas, letreros, nombres en fachadas (etiqueta `placa`).
3. El propietario apruebe la tecnología de OCR y su licencia (R10, R13).

Señales que justificarían la búsqueda híbrida (visual + texto + ubicación opcional):
- Top-3 alto con Top-1 bajo, es decir, el lugar correcto aparece pero no gana;
- confusiones sistemáticas entre lugares parecidos (Mercado y Bolívar);
- una tasa de falsas identificaciones fuera del catálogo que no baja con ningún umbral de `VALIDACION`.

La ubicación del usuario sería, en cualquier caso, una señal **explícita y opcional** (R10).
