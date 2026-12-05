# Fuentes de datos para el catálogo de POIs de SIG-SEVEN

| Campo | Valor |
|---|---|
| Fecha de consulta | 2026-12-03 (UTC) |
| Fase | 0.E — investigación (sin implementación) |
| Datos tabulares | [`POI_CANDIDATES.csv`](POI_CANDIDATES.csv) (25 candidatos) |
| Estándar aplicable | `docs/ENGINEERING_RULES.md` (R09, R10, R11, R14) |

**Convención de este documento.** "Verificado" significa que el dato se obtuvo de una consulta ejecutada y está citado. "Inferido" es una interpretación del análisis. "Pendiente" indica que no se pudo comprobar.

---

## 0. Fe de erratas (revisión 2026-12-03, cierre de Fase 0.E)

Las 9 filas afectadas se re-midieron con un script que **falla explícitamente** ante errores de la API. La causa de las discrepancias fue el HTTP 429 de Commons, que la versión original contaba como cero.

| Observación | Resultado comprobado | Corrección aplicada |
|---|---|---|
| Madre India: ¿8 o 9 imágenes? | **9** = 8 en la categoría + 1 que solo tiene la declaración P180. El CSV decía 8 porque la consulta de P180 había fallado en silencio | CSV corregido a 9. El informe ya decía 9 |
| Licencias que no cubren todos los archivos | La columna original contaba solo los archivos de la categoría (Catedral: 134 de 187) | Re-medido sobre la unión categoría ∪ P180: cobertura del **100 %** en las 9 filas. Columna renombrada a `commons_licenses` |
| Biblioteca Municipal: 4 imágenes y 5 uploaders | La consulta de la categoría había fallado (cero falso). El valor real es **9 archivos y 5 uploaders** | CSV corregido. Sigue descartada: 5 uploaders (< 6) y sin match OSM |
| Emparejamientos OSM por etiqueta | **5 de 20** (Catedral, Museo de Historia, Cristo Redentor, Cementerio, MAC). El resumen anterior decía "8", pero esos 8 incluían elementos que no son candidatos | Texto corregido |
| Designación WLM | Fuente secundaria, no oficial | Reforzado: no sirve para la verificación patrimonial |
| Catedral, imágenes ≥ 1600 px (nuevo) | **121** (antes 85, que era solo la categoría) | CSV corregido |
| Mercado, imágenes ≥ 1600 px (nuevo) | **13** (antes 12) | CSV corregido |
| Mujer Cívica, elemento OSM (nuevo) | `way/426615182` "Rotonda Mujer Civica" es la rotonda, no un nodo del monumento | Marcado para revisión |
| Filas fuera del piloto | Pueden tener subconteos por 429 | Columna `commons_count_status` = "sin re-medir" |

**Criterios de selección contrastados con los datos re-medidos:** los 8 lugares piloto cumplen ≥ 9 archivos, ≥ 6 uploaders y distancia OSM–Wikidata ≤ 12 m. Madre India está en el límite (9 archivos, solo 5 de ellos ≥ 1600 px) y queda como **piloto condicionado**. Ningún archivo duplicado por SHA-1 dentro de cada lugar.

## 1. Resumen

- **Wikidata** es la fuente más útil para descubrir lugares: tiene 112 elementos con coordenadas a ≤ 3 km de la Plaza 24 de Septiembre, con identificadores estables (QID) y enlaces a Commons. Licencia CC0.
- **OpenStreetMap** confirma las coordenadas: en 20 de los 25 candidatos hubo coincidencia, con una distancia de 1 a 53 m respecto de Wikidata (en la mayoría ≤ 12 m). **Solo 5 de esos 20 emparejamientos usan la etiqueta `wikidata` de OSM**; los otros 15 son por nombre y deben revisarse. En el piloto, solo Catedral y Cristo Redentor están enlazados por etiqueta.
- **Wikimedia Commons** reúne entre 3 y 187 fotografías por candidato, todas con licencias CC BY / CC BY-SA o dominio público. Solo 9 candidatos superan las 10 fotos *y* los 5 fotógrafos distintos.
- **Las coordenadas semilla actuales (`backend/poi/management/commands/load_seed.py`) están desplazadas entre 59 y 679 m** respecto de OSM y Wikidata, que coinciden entre sí. No deben usarse.
- **No se encontró** un catálogo municipal ni una capa de GeoBolivia con datos geográficos abiertos y descargables sobre el patrimonio del casco viejo.

**Conclusión:** los datos abiertos alcanzan para *construir* un catálogo piloto de 8 lugares (coordenadas e imágenes de referencia). Para *evaluar* el reconocimiento de forma honesta sigue haciendo falta trabajo de campo: fotos propias de evaluación y verificación de coordenadas.

---

## 2. Fuentes consultadas

### 2.1 OpenStreetMap (Overpass API)

| Aspecto | Resultado | Estado |
|---|---|---|
| Consulta | Caja `-17.811,-63.210,-17.757,-63.154` (~6 × 6 km sobre el centro); etiquetas `historic`, `heritage`, `tourism` (attraction, museum, artwork, viewpoint, gallery), `amenity=place_of_worship`, `place=square`, `leisure=park` con nombre, `amenity` con `wikidata` | Verificado |
| Snapshot | `timestamp_osm_base` 2026-12-03T04:57:35Z, endpoint `overpass-api.de` | Verificado |
| Registros | 256 (92 nodos, 158 vías, 6 relaciones) | Verificado |
| Distribución | `place_of_worship` 97 · `leisure=park` 77 · `place=square` 33 · `historic=monument` 18 · `tourism=artwork` 15 · `tourism=museum` 13 · `tourism=attraction` 11 · `historic=memorial` 8 · otros | Verificado |
| Calidad de atributos | 230 con nombre, **8 con `wikidata`**, 5 con `wikimedia_commons`, 17 con `description`, 8 con `start_date`, 26 sin nombre | Verificado |
| Duplicados | Nombres repetidos (p. ej. "plaza", "parque urbano", "ñuflo de chávez") | Verificado |
| Identificadores | `node/way/relation` + id. **No son totalmente estables**: una vía puede rehacerse con otro id | Inferido (comportamiento conocido de OSM) |
| Licencia | ODbL 1.0: atribución "© OpenStreetMap contributors"; una base derivada que se *publique* debe compartirse bajo ODbL | Verificado (licencia pública de OSM) |

La consulta por área municipal completa falló con 502/504 en 4 instancias públicas de Overpass. La caja reducida sí funcionó. Para una importación real, la consulta tendría que repetirse o usar un extracto (por ejemplo, Geofabrik).

### 2.2 Wikidata

| Aspecto | Resultado | Estado |
|---|---|---|
| Ciudad | `Q170688` (Santa Cruz de la Sierra, Bolivia) | Verificado |
| Consulta | SPARQL `wikibase:around`, centro `(-63.182, -17.7839)`, radio 3 km | Verificado |
| Elementos | 112, incluyendo ruido (líneas eléctricas, hostales, eventos) | Verificado |
| Campos útiles | P625 coordenadas, P31 tipo, P18 imagen, P373 categoría de Commons, P571 fundación, P1435 designación, P2186 ID de Wiki Loves Monuments, alias, artículo en es.wikipedia | Verificado |
| Designación patrimonial | 45 elementos con P1435 = `Q36981690` ("monumento nacional de Bolivia"). **La referencia es la base de datos de Wiki Loves Monuments** (`Q28563569`, importada en 2017), no un registro oficial | Verificado |
| Enlace a OSM | P402/P10689 casi ausentes en los candidatos | Verificado |
| Licencia | CC0 (datos estructurados de Wikidata) | Verificado (licencia pública) |

### 2.3 Wikimedia Commons

| Aspecto | Resultado | Estado |
|---|---|---|
| Método | Archivos de la categoría P373 (sin subcategorías) ∪ archivos con declaración estructurada `P180` (representa) = QID | Verificado |
| Licencias | Por archivo. Solo aparecieron CC BY 2.0/3.0/4.0, CC BY-SA 2.0/3.0/4.0 y dominio público | Verificado |
| Independencia | Medida con *uploaders* distintos (aproximación de autores), proporción del uploader dominante y días de captura distintos (EXIF `DateTimeOriginal`) | Verificado (con la limitación de que uploader ≠ autor en algunos casos) |
| Interior / exterior | **No clasificado.** Requiere curación manual | Pendiente |
| Personas identificables | No revisado | Pendiente |
| Coordenadas EXIF | **No se usan como coordenadas del monumento**: indican dónde estaba la cámara | Regla aplicada |
| Límite de tasa | La API devolvió HTTP 429. La primera versión de los scripts convertía ese error en "0 archivos" sin avisar. Las filas del piloto y Biblioteca se re-midieron con fallo explícito (ver §0); el resto del CSV queda marcado como "sin re-medir" | Verificado |

### 2.4 Otras fuentes

| Fuente | Hallazgo | Utilidad |
|---|---|---|
| Gobierno Municipal ([gmsantacruz.gob.bo](https://gmsantacruz.gob.bo/pdf/Leyes-Autonomicas-Municipales/LM-2014-028-J70HYjX1iZ.pdf)) | Existe una Dirección del Centro y Patrimonio Histórico. Una nota de prensa de 2016 menciona 290 viviendas patrimoniales catalogadas ([eju.tv](https://eju.tv/2016/02/alcaldia-crucena-protege-carnaval-fachadas-patrimoniales-centro-historico/)). **No se encontró un catálogo descargable ni georreferenciado** | Validación oficial futura (solicitud formal) |
| Reglamento del Centro Histórico (1988) | Incluye un "Catálogo de Edificios de Preservación" ([studylib](https://studylib.es/doc/9360714/reglamento-de-centro-historico)). No se confirmó su vigencia | Referencia documental |
| Leyes departamentales ([Gaceta Oficial](https://gacetaoficial.santacruz.gob.bo/verpdf/ley-departamental-77)) | Declaratorias individuales (por ejemplo, la Basílica de San Lorenzo). Son texto legal, no datos geográficos | Fuente citable para `verified` |
| GeoBolivia ([OSM wiki](https://wiki.openstreetmap.org/wiki/ES:Bolivia/Sitios_webs), [IDEEPB](https://ideepb.geo.gob.bo/wp-content/uploads/2024/12/DOC_PERFIL_DE_METADATOS.pdf)) | Infraestructura de datos espaciales con WMS/WFS. **No se encontró una capa de patrimonio de Santa Cruz** | Pendiente de consulta directa (`GetCapabilities`) |
| Mapillary ([licencia](https://help.mapillary.com/hc/en-us/articles/115001770409-Licenses), [términos](https://mapillary.com/legal)) | Imágenes CC BY-SA. Los términos no aclaran el uso para entrenar o evaluar ML, y el acceso a la API requiere token | No usar sin revisión legal |
| Google Landmarks Dataset v2 ([repositorio](https://github.com/cvdfoundation/google-landmark), [paper](https://arxiv.org/abs/2004.01804)) | Derivado de Commons, con licencia por imagen. Para nosotros sería redundante con Commons | Solo como referencia metodológica |
| Google Maps / Street View | Términos incompatibles con la descarga y reutilización | **Excluido** |
| Repositorios académicos (UCB, UPSA) | Hay tesis sobre el centro histórico, pero no datasets abiertos | Contexto histórico |

---

## 3. Inventario de candidatos

Hay 25 candidatos con datos completos en el CSV. Esta es una vista resumida (fotos = archivos en la categoría o etiquetados con "representa"; d = distancia OSM ↔ Wikidata):

| QID | Lugar | Fotos | Uploaders | Uploader dominante | OSM (d) | Recomendación |
|---|---|---|---|---|---|---|
| Q5758383 | Catedral Basílica de San Lorenzo | 187 | 45 | 22 % | way, 9 m | **Piloto** |
| Q42837590 | Estatua ecuestre Simón Bolívar | 21 | 8 | 24 % | node, 3 m | **Piloto** |
| Q42837801 | Mujer Cívica Cruceña | 18 | 11 | 17 % | way, 3 m | **Piloto** |
| Q20014293 | Cristo Redentor | 15 | 13 | 13 % | node, 12 m | **Piloto** |
| Q42838756 | Casa de la Cultura Raúl Otero Reiche | 14 | 8 | 36 % | node, 1 m | **Piloto** |
| Q42837293 | Estatua ecuestre José Manuel Mercado | 14 | 6 | 43 % | node, 3 m | **Piloto** |
| Q42837224 | Monumento Coronel Ignacio Warnes | 13 | 9 | 23 % | node, 4 m | **Piloto** |
| Q42837688 | Monumento Madre India | 9 | 7 | 33 % | node, 3 m | **Piloto condicionado** |
| Q16949690 | Avión Pirata | 12 | 4 | 67 % | way, 3 m | Reserva |
| Q42837118 | Monumento Cacique Chiriguano | 11 | no medido | — | node, 3 m | Reserva |
| Q42837063 | Monumento Andrés Ibáñez | 6 | 4 | 50 % | node, 2 m | Reserva |
| Q42837435 | Monumento Gabriel René Moreno | 5 | 3 | 40 % | sin match | Reserva |
| Q63064721 | Museo de Historia de Santa Cruz | 3 | 2 | 67 % | way, 10 m | Reserva (requiere campo) |
| Q56759554 | Cementerio General | 8 | 3 | 62 % | way, 6 m | Reserva |
| Q16024636 | Plaza 24 de Septiembre | 28 | 16 | 18 % | way, 3 m | No como clase propia |
| Q428171 | Terminal Bimodal | 55 | 6 | **82 %** | fuera de la caja | Descartar |
| Q2046803 | Palacio de Justicia | 7 | 5 | 43 % | ⚠ plaza homónima, 27 m | Descartar |
| Q60967041 | Convento de San Francisco | 0 (solo P18) | — | — | ⚠ nombre genérico, 37 m | Descartar por ahora |
| Q21806709 | Parque El Arenal | 0 | — | — | way, 53 m | Descartar por ahora |
| Q42838733 | Biblioteca Municipal | 9 | 5 | 44 % | sin match | Descartar por ahora |
| Otros 5 | Estadio, Parque Urbano, La Casona, MAC, Manzana Uno | 0–6 (sin re-medir) | — | — | — | Descartar |

Hay **14 candidatos con fotografías y coordenadas concordantes**. Los "monumento nacional" de la lista se apoyan en la base WLM y **deben contrastarse con una fuente oficial** antes de marcarse `verified`.

---

## 4. Catálogo piloto propuesto (8 lugares)

**Catedral, Warnes, Casa de la Cultura, Cristo Redentor, Mujer Cívica Cruceña, Bolívar, Mercado y Madre India.**

Lo elegí con criterios medidos (≥ 9 fotos, ≥ 6 uploaders, coordenadas OSM/Wikidata a ≤ 12 m) y con inferencias visuales que hay que comprobar:

| Riesgo | Lugares afectados | Tratamiento sugerido |
|---|---|---|
| Escena compartida | Catedral, Warnes (y la Plaza) | Las fotos amplias de la plaza muestran más de un lugar. Etiquetar por objeto principal y evaluar el top-k |
| Par visualmente similar | Bolívar ↔ Mercado (ambas estatuas ecuestres) | Mantenerlo a propósito: mide si el sistema confunde clases parecidas |
| Arquitectura repetida | Casa de la Cultura | Las galerías coloniales se repiten en el casco viejo. Incluir otras casonas como negativos |
| Pocas fotos | Madre India (9) | Completar con fotos de campo |
| Interior vs exterior | Catedral | Curar: la app reconoce fachadas, no interiores |

Ninguno de estos lugares se declara "reconocible" hasta medirlo (R10).

### Referencia vs evaluación

1. **Referencia:** fotos de Commons, curadas (exterior, sin casi-duplicados, sin personas identificables).
2. **Evaluación independiente:** **fotos propias tomadas en campo**, con otros dispositivos, horarios y ángulos. Nunca se mezclan con las de referencia.
3. **Si se usa Commons también para evaluar:** dividir *por uploader y fecha*, no al azar, para que fotos de la misma sesión no queden a ambos lados.
4. **Fuera de catálogo:** fotos de lugares descartados (Terminal Bimodal, Palacio de Justicia, otras casonas) para medir el rechazo.

---

## 5. Licencias y calidad

| Fuente | Licencia | Obligaciones para SIG-SEVEN |
|---|---|---|
| Wikidata | CC0 | Ninguna legal; se recomienda citar el QID |
| OSM | ODbL 1.0 | Atribución. Share-alike si se publica una base derivada |
| Commons | Por archivo: CC BY / CC BY-SA / DP | Guardar autor, licencia y URL de cada archivo. Atribución visible si la app *muestra* la foto. CC BY-SA exige compartir igual las versiones adaptadas que se redistribuyan (recortes, redimensiones) |

**Pendientes legales.** No los resolví y no deben asumirse:

- Si los embeddings o modelos derivados de imágenes CC BY-SA constituyen una obra adaptada. Para uso académico interno es de bajo riesgo, pero el tema no está resuelto.
- Si la libertad de panorama de Bolivia cubre las esculturas modernas protegidas por derechos de autor.
- Derechos de imagen de personas que aparezcan en las fotos.

---

## 6. Estrategias comparadas

| Criterio | A. Manual | B. Solo datos abiertos | C. Híbrida |
|---|---|---|---|
| Tiempo inicial | Alto (visitas, fotos, fuentes) | Bajo | Medio |
| Precisión de coordenadas | Alta si se mide bien con GPS (≈ 5 m) | OSM/Wikidata coinciden a ≤ 12 m en los candidatos piloto | Alta: abierta + verificada |
| Fotos de referencia | Pocas y homogéneas (mismo equipo) | Muchas, diversas, con licencia | Muchas, más las propias |
| Evaluación honesta de la IA | Sí | **No**: no hay datos independientes del entorno real de uso | **Sí** |
| Licencias | Propias | Atribución por archivo | Ambas |
| Fuente citable para `verified` | Hay que buscarla | Solo WLM (secundaria) | WLM + fuente oficial |

**Recomendación: C (híbrida).** Datos abiertos para descubrir lugares, obtener coordenadas iniciales y fotos de referencia. Trabajo de campo para verificar coordenadas, tomar las fotos de evaluación y conseguir fuentes oficiales.

---

## 7. Ajustes futuros para Django/PostGIS (no implementados)

Todo esto requiere migraciones y aprobación (R07, R13):

1. **Identificadores de origen en `Poi`**: `wikidata_qid` (único, nullable) y `osm_type` + `osm_id`, para deduplicar y actualizar sin duplicar.
2. **Procedencia**: fuente de la coordenada, fecha de consulta y licencia del registro.
3. **Categoría normalizada**: catálogo cerrado (Religioso, Monumento, Cultural, Museo, Plaza, Parque, Otro) en lugar del texto libre actual (`models.py:6`).
4. **Modelo `PoiImage`** (varias fotos por punto, que hoy no existe): FK a `Poi`, archivo, `role` (referencia / evaluación / fuera de catálogo), URL de origen, título en Commons, autor, licencia, texto de atribución, hash del archivo y hash perceptual para casi-duplicados, fecha de captura. **Sin campo de ubicación derivado del EXIF.**
5. **`verified`**: nunca lo marca un importador. Lo marca una persona con fuente citada (issue #8).
6. **Importador**: es conveniente como *management command* idempotente (`update_or_create` por `wikidata_qid`), con un modo `--dry-run` que muestre altas, cambios y conflictos sin escribir nada, y que guarde snapshots crudos de la fuente para trazabilidad.

---

## 8. Trabajo manual pendiente

- Verificar en campo las coordenadas de los 8 lugares piloto (precisión ≤ 5 m, issue #1).
- Tomar fotos de evaluación: sugiero ≥ 10 por lugar, en distintos horarios y ángulos, con ≥ 2 dispositivos.
- Tomar fotos fuera de catálogo para medir el rechazo.
- Curar las fotos de Commons: exterior/interior, casi-duplicados, personas.
- Conseguir una fuente oficial (municipal o departamental) para la designación patrimonial y la fecha de cada lugar.
- Revisar los matches de OSM hechos por nombre.
- Consultar GeoBolivia (`GetCapabilities`) y hacer una solicitud formal a la Dirección de Centro y Patrimonio Histórico.
- Medir la diversidad de autores del Cacique Chiriguano (la API no respondió).
- Confirmar que el Avión Pirata sigue en exhibición (sus fotos son de 1992 a 2014).

---

## 9. Criterios de aceptación para iniciar la Fase 1

1. Catálogo piloto aprobado por el propietario (o ajustado).
2. Decisión sobre el modelo de datos (§7) tomada antes de cargar cualquier registro.
3. Para cada lugar piloto: coordenada verificada en campo, QID de Wikidata y fuente citada.
4. Para cada lugar piloto: ≥ 8 fotos de referencia curadas, con autor y licencia registrados, y ≥ 10 fotos de evaluación propias, separadas.
5. Conjunto fuera de catálogo definido.
6. Ninguna coordenada de `load_seed.py` reutilizada sin verificar.

---

## 10. Reproducibilidad

Consultas ejecutadas el 2026-12-03:

- **Overpass:** caja y etiquetas de §2.1, `out center tags`.
- **Wikidata SPARQL:** `wikibase:around` (radio 3 km) con P31, P18, P373, P10689, P402, P571, P1435 y artículo en es.wikipedia; detalle con `wbgetentities` (P2186, P571, P1435, P18).
- **Commons API:** `categorymembers` (tipo `file`) e `imageinfo` (tamaño, licencia, uploader, `DateTimeOriginal`), más la búsqueda `haswbstatement:P180=<QID>`.

Los conteos de Commons y OSM cambian con el tiempo, así que hay que repetir las consultas antes de importar.
