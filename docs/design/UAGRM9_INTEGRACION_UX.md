# UAGRM-9 — El mapa como centro de consulta

La aplicación abre directamente en el mapa. La búsqueda textual y por foto quedan arriba; Apuntar, Ruta, Capas, Tabla y Ubicación tienen una barra fija con iconos y etiquetas. La ficha y el panel de ruta tienen espacio propio, sin cubrir los controles ni la atribución del mapa. No se agrega otro mapa, sistema de diseño ni dependencias.

## Recorridos

| Desde el mapa | Acción y regreso |
|---|---|
| **Buscar** | Busca facultades, zonas, servicios e infraestructura; abre la ficha y pulsa **Ver en el mapa**. Atrás conserva la selección previa. |
| **Buscar por foto** | Elige una foto de un cartel legible, revisa la vista previa y analiza. Confirma un candidato para ver la ficha; el texto no verifica dónde se tomó la foto. |
| **Apuntar** | Concede ubicación y orienta el teléfono. Revisa la incertidumbre y pulsa **Ver ficha**. Sin brújula o permiso, vuelve al mapa y usa búsqueda o tabla. |
| **Ruta** | Marca A y B sobre el mapa y calcula. **Ocultar panel de ruta** vuelve a la ficha o al mapa sin borrar el cálculo; **Limpiar** elimina los puntos y la línea. No hay tramos inventados. |
| **Capas / Tabla** | Consulta y filtra por zona, categoría y texto. La tabla conserva los filtros al volver; un resultado explícito quita solo los filtros incompatibles. Un elemento sin geometría no genera marcador. |

Las pantallas devuelven el resultado al mismo mapa. La ficha usa la identidad del catálogo vigente, no una copia de los atributos. Si OCR devuelve un elemento que la instantánea aún no tiene, se comparte una única recarga y luego se verifica su ID y código; no se abre un resultado obsoleto. Una respuesta tardía no reemplaza otra selección hecha mientras tanto. Las vistas de catálogo y ficha siguen usando `CampusController`, `CampusCatalog` e `InfoPanel`.

## Carga, errores y rendimiento

- Si falla una actualización, se conserva el catálogo anterior. Solo un cambio en la red invalida las rutas; los filtros no lo hacen.
- Foto muestra el procesamiento y un único botón para reintentar. Elegir otra foto descarta respuestas previas. Si el texto no alcanza, recomienda una foto con un nombre o número legible.
- Apuntar detiene sensores al salir y en segundo plano, incluso si el permiso todavía no vuelve. Al regresar, vuelve a iniciar las lecturas; no cambia el algoritmo de candidatos.
- La barra reemplaza cinco botones flotantes; los paneles se desplazan dentro de espacio acotado y el encuadre adapta sus márgenes al mapa disponible. El radar limita su dibujo a su espacio y aísla su repintado. No se incorporaron cachés de geometría ni animaciones de adorno.
- La verificación en host comprueba carga y representación del catálogo, no FPS en un teléfono. La latencia real con teselas, la precisión y la fluidez en hardware quedan pendientes.

## Probar sin teléfono

Con el servicio Django DEV disponible en el puerto 8000, desde `mobile/`:

    flutter pub get
    flutter test
    flutter test test/features/campus/presentation/dev_catalog_test.dart --dart-define=CAMPUS_DEV_API=http://127.0.0.1:8000
    flutter build apk --debug

La prueba optativa usa el cliente Flutter contra DEV en loopback y dibuja la geometría sin descargar teselas. No escribe registros. Si hay un emulador Android ya configurado, obtener su ID con `flutter devices` y ejecutar:

    flutter run -d <id> --dart-define=API_URL=http://10.0.2.2:8000

`10.0.2.2` apunta al host desde el emulador Android; desde un teléfono en la misma red se usa la IP de la computadora. El HTTP se permite en el manifiesto **debug** para DEV: solo usar imágenes de prueba sin datos sensibles. Para fotos reales y despliegue, configurar `API_URL` con el origen **HTTPS** del servicio; el manifiesto principal no permite tráfico en claro. No se incluyeron credenciales.

Para la validación física futura, comprobar selección de galería, regreso desde Ajustes, permisos de ubicación, estabilidad de brújula al volver de segundo plano y desplazamiento con texto grande. Medir fluidez con teselas reales en modo profile y no inferirla a partir del tiempo de los tests.

## Resultados de verificación

| Verificación | Resultado |
|---|---|
| Flutter con la prueba optativa contra DEV | 119 pruebas aprobadas. Incluye pantalla de 320 × 568 con texto al 140 %, retornos y respuestas tardías; DEV tiene 265 elementos, 349 senderos y 3 zonas. |
| Análisis estático sin flags | Sin errores ni advertencias. Código 1 por 21 diagnósticos informativos: 20 por deprecación de la importación Material (17 previos y 3 de archivos nuevos) y 1 de estilo previo en el mapa histórico. Los diagnósticos de estilo nuevos se corrigieron; no se migró Material. |
| APK debug | Compilado en `mobile/build/app/outputs/flutter-apk/app-debug.apk`. El manifiesto empaquetado habilita HTTP para debug. Gradle conserva un aviso de compatibilidad futura de Kotlin. |
| Django | `check` y `makemigrations --check --dry-run` sin incidencias; 159 pruebas de `infraestructura` y `poi` aprobadas. No se modificó el backend. |
| Dispositivo | No había un emulador configurado ni un Android conectado. Galería, sensores y rendimiento físico quedan pendientes. |
