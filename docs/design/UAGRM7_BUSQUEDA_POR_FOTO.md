# UAGRM-7 — Consultar infraestructura desde un cartel fotografiado

La búsqueda por foto lee texto con OCR local y presenta coincidencias del catálogo universitario. La foto no demuestra dónde se tomó; el usuario revisa los candidatos y confirma cuál abrir. No se usan GPS, brújula, coordenadas EXIF ni reconocimiento de fachadas.

## Prueba rápida en DEV

1. Ejecutar `docker compose up -d --build --no-deps web`. No requiere migraciones de aplicación.
2. Verificar con `docker compose exec -T web tesseract --version` y `docker compose exec -T web tesseract --list-langs`.
3. Desde el mapa, abrir **Buscar por foto**, elegir una imagen JPEG, PNG o WebP y pulsar **Analizar fotografía**. Con HTTP local, usar exclusivamente una imagen de prueba sin datos sensibles.
4. Pulsar **Ver en el mapa**. La app reutiliza el catálogo en memoria o consulta el detalle del elemento, centra su geometría y abre la ficha. Sin geometría, el resultado es textual y no genera un marcador.

## Responsabilidades

| Módulo | Responsabilidad |
|---|---|
| `ocr/services/images.py` | Valida, decodifica y prepara la imagen en memoria. |
| `ocr/integrations/tesseract.py` | Ejecuta Tesseract en CPU por tuberías. Usa español e inglés y Pillow ya instalado; no requiere otro paquete Python. |
| `infraestructura/services/photo_matching.py` | Normaliza y resuelve entidades sobre el catálogo. Usa nombres, códigos de módulos y vínculos registrados; no deduce relaciones por cercanía. |
| `infraestructura/api/` | Carga multipart, errores, límites y representación JSON. La configuración de URL inyecta el extractor. |
| `features/photo_search/` | Galería, vista previa, estado y resultados; usa `image_picker` y `core/api_client.dart`. Cancela la solicitud mobile y descarta respuestas tardías al cambiar de foto o salir. |
| `features/campus/` | Reutiliza selección, encuadre y ficha; no activa un recorrido automáticamente. |

Tesseract (Apache 2.0) y los datos de idiomas se instalan desde Debian en el Dockerfile. OCR no necesita red ni credenciales. El selector Flutter usa la galería del sistema sin pedir acceso general a fotos ni permiso de cámara. Si Android interrumpe la selección, al volver a abrir la pantalla se intenta recuperar la foto mediante el plugin.

## Contrato HTTP

**POST /api/infraestructura/buscar-por-foto/**, con Content-Length y exactamente un archivo en el campo multipart **photo**. Ejemplo DEV con imagen controlada:

    curl -F 'photo=@cartel-sintetico.png' http://127.0.0.1:8000/api/infraestructura/buscar-por-foto/

| HTTP | Respuesta |
|---|---|
| 200 | Objeto con `status`, `candidates` y `warnings`. No se almacena en caché. |
| 400 | Campo `photo` inválido: archivo vacío, ilegible, con formato o dimensiones no admitidos; campos extra o tamaño no indicado. |
| 403 | Se necesita HTTPS fuera de DEBUG. |
| 413 / 415 | Solicitud demasiado grande o tipo de carga distinto de multipart. |
| 429 / 503 | Límite temporal por cliente, capacidad ocupada u OCR no disponible o fuera de tiempo. |

Estados: `MATCH` (específica y ubicada), `AMBIGUOUS` (varias alternativas o evidencia genérica), `INSUFFICIENT` (abstención) y `UNLOCATED` (entidad específica sin geometría). Cada candidato incluye `kind`, `id`, `code`, `name`, `category`, `element_id`, `element_code`, `zone`, `geometry` (GeoJSON WGS84, [longitud, latitud], o null), `source`, `attribution`, `verification_status` y `evidence` (`type` y `label`). La identidad del candidato es el par `kind/id`; para la ficha se usa `element_id` comprobado con `element_code`.

Se ignoran tildes, caja, espacios y signos. «Módulo 243» y «Mód. 243» usan un número entero delimitado; «Módulo 24» no equivale a «Módulo 243». Se evalúan nombres completos, códigos de módulo y vínculos de unidad antes que categorías genéricas. Una categoría genérica no identifica automáticamente una ubicación. Se muestran hasta cinco alternativas; las etiquetas provienen del catálogo, no del OCR completo.

## Privacidad y límites

- JPEG, PNG o WebP estático, hasta 8 MiB por archivo y 16 KiB de margen para multipart; máximo 16 megapíxeles y 6.000 píxeles por lado. Se verifica y decodifica en Pillow, y se reduce a un máximo de 2.000 píxeles por lado para OCR.
- Solo se usa la orientación de la imagen; se descartan los metadatos antes de OCR. No se escriben fotos ni resultados a disco o PostgreSQL ni se envían a terceros. No se devuelve ni registra el texto OCR completo.
- Tesseract tiene un plazo de 5 segundos. Se limitan dos análisis simultáneos por proceso y aproximadamente ocho solicitudes por minuto por IP directa (caché local en DEV). En producción, el proxy debe aplicar TLS, límites de tamaño y tiempo de carga y una cuota compartida si hay varios procesos; no debe registrar cuerpos. Flutter fuera de debug no permite subir fotos por HTTP.

## Verificación y pendientes

- Imagen web: Tesseract 5.5.0 con `spa`, `eng` y `osd`. DEV: 265 elementos consultados sin escritura.
- Contra DEV, con imágenes sintéticas: «UAGRM MODULO 243» → `MATCH` (OSM-W250729567, importado); «MODULO 243 MODULO 212» → `AMBIGUOUS`; «ESTACION FERROVIARIA» → `INSUFFICIENT`.
- Las pruebas Django usan una base separada. Flutter prueba multipart, estados y selección en el mapa con dependencias simuladas.
- No se midió precisión con fotos independientes ni se probó la galería en un Android físico. Reflejos, desenfoque y nombres ausentes o coincidentes pueden producir errores; los datos importados no se consideran verificados.
- DINOv2 y sus referencias históricas quedan intactos. Una integración futura requeriría referencias universitarias autorizadas, identificadores del catálogo universitario, índice separado y evaluación independiente con casos fuera del catálogo.
