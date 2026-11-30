# Revisión narrada de aplicaciones de escritorio en Windows

La aplicación y la captura se ejecutan en una sesión interactiva de Windows.
El usuario maneja la app y el agente relaciona el video, las observaciones y
los diagnósticos para reconstruir la prueba. Puedes usar el cliente en Windows
o en WSL. Esta guía no habilita control remoto del escritorio.

## Cuándo usarla y cómo pedirla

Usa esta revisión cuando quieras manejar tú una app nativa de Windows para
demostrar un fallo, revisar un cambio o descubrir comportamientos inesperados.
Para páginas web usa `narrated-browser-review`.

En el chat de OpenCode, con la app de pruebas abierta:

> @narrated-desktop-review Quiero revisar esta app y ver qué pasa al pegar un valor en un campo.

También puedes pedir «Inicia una revisión narrada de escritorio de esta app».
El agente confirma la ventana y el modo de captura. Di **«listo»** cuando
tengas la app al frente; empieza a interactuar cuando el agente avise que ya
está grabando. Di **«terminé»** al acabar. No necesitas narrar ni indicar
minutos: el agente busca cambios en la grabación y los verifica en imágenes.

| Si necesitas… | Usa… |
| --- | --- |
| Grabación de la ventana con clics indexados | WinApp CLI |
| Ventana y micrófono en la misma toma | OBS; sin índice de clics ni captura directa de teclas |
| Teclas de navegación y atajos recibidos por el formulario | WinApp CLI con duración fija y [una app WinForms instrumentada](#teclas-en-una-app-de-pruebas-winforms) |

## Instalar

1. En el entorno donde ejecutes tu cliente, [instala las skills con `desktop`
   o `both`](../README.md#instalar-las-skills-compartidas). Si ya tienes
   `narrated-desktop-review`, integra el [SKILL.md actualizado](../skills/narrated-desktop-review/SKILL.md)
   y copia el directorio [`scripts/`](../skills/narrated-desktop-review/scripts)
   dentro de esa misma skill. El instalador no sobrescribe la copia que ya
   usa tu cliente.
2. Instala [WinApp CLI](https://github.com/microsoft/WinAppCli/releases/tag/v0.8.0)
   en Windows. Usa la versión 0.8.0 o una más reciente que incluya `ui record`
   con `--frames` y `--cursor`. Puedes instalarlo con WinGet o extraer el ZIP
   oficial para tu arquitectura y usar la ruta completa a `winapp.exe`.
   En PowerShell:

   ```powershell
   winget install Microsoft.winappcli --source winget
   ```

   Abre una nueva terminal de PowerShell después de instalarlo y comprueba
   `winapp --version` y `winapp ui record --help`. Si elegiste el ZIP,
   conserva sus archivos juntos y ejecuta esos comandos con la ruta completa.
3. **Solo para grabar voz en directo:** instala [OBS Studio](https://obsproject.com/download)
   en Windows. Añade una fuente de [Captura de ventana](https://obsproject.com/kb/window-capture-sources)
   para la app y comprueba el medidor del micrófono. Activa solo el audio que
   quieras registrar. Si usas notas escritas o dictadas por separado, basta
   WinApp CLI para el video y el registro de clics. OBS no genera ese registro.

### Si el cliente está en WSL

Si `winapp.exe` no se encuentra desde WSL, obtén su ruta en PowerShell con
`(Get-Command winapp.exe -ErrorAction Stop).Source`, o usa la ruta del ZIP
extraído. Reutiliza esa ruta desde WSL con `wslpath` y la interoperabilidad
de Windows:

```bash
read -r -p 'Ruta Windows a winapp.exe (sin comillas): ' winapp_windows
winapp_exe=$(wslpath -u "$winapp_windows") && "$winapp_exe" ui record --help
```

Con el ejecutable resuelto, pasa los archivos que escriba WinApp CLI como
rutas de Windows (`wslpath -w`). Para guardar la captura, usa un directorio
local de Windows fuera del repositorio, accesible desde WSL. Si el alias de
WinGet funciona en PowerShell pero no desde WSL, prueba con el ZIP oficial.
Si el agente no puede ejecutar el CLI en la sesión interactiva, usa PowerShell
en Windows.

## Probar el flujo

1. Abre una instancia de pruebas con datos ficticios. Identifícala o comparte
   su PID. El agente confirma la ventana
   con `winapp ui list-windows -a <PID> --json`, usa su identificador (HWND)
   para guardar la inspección inicial y espera a que estés listo.
2. Haz un clip corto de prueba. Comprueba que se vea el diálogo que vas a
   usar, que el texto sea legible y, si usas OBS, que la voz sea audible.
   Con WinApp CLI, una prueba de 10 segundos en PowerShell se haría así,
   desde una carpeta de evidencias nueva y fuera del repositorio, con
   `$hwnd` ya asignado al identificador de la ventana verificada:

   ```powershell
   winapp ui record -w $hwnd --frames --cursor --fps 10 --duration-sec 10 --output prueba.mp4
   ```

   Haz al menos un clic dentro de la ventana y comprueba que aparezca con
   coordenadas y tiempo en `prueba.frames/frames.ndjson`. La carpeta
   `prueba.frames/` guarda los JPEG, su índice y un `manifest.json` que
   indica si el índice quedó completo, parcial o truncado.
   Empieza a 10 FPS para formularios; usa 15–30 FPS si importan animaciones
   o estados fugaces. Si un grid no se lee, prueba a aumentar `--max-edge`.

3. Inicia la grabación acordada. Para probar el flujo, haz un clic, cambia
   una selección por teclado y abre un diálogo con datos ficticios. Indica
   qué esperabas y qué pasó. Escribe **«terminé»** al acabar y detén la
   grabación según lo acordado. Comprueba que el agente pueda reconstruir
   el recorrido con tiempos, fotogramas legibles y diagnósticos relevantes,
   sin inferir teclas a partir del video ni asumir qué control recibió cada
   clic. El agente indicará si pudo reproducir el caso.

## Qué recibe el agente

El video original queda intacto. [OpenCode V2](https://opencode.ai/docs/attachments)
no pasa video ni audio adjuntos al modelo. El selector genera `timeline.ndjson`
al acabar la captura, **sin marcas manuales**, tanto con WinApp CLI como con OBS.
Busca cambios pequeños y grandes, incluso cuando no hay un clic. El agente
comprueba los candidatos en las imágenes, no los trata como diagnósticos.

Para analizar, instala Python 3.10+ y [Pillow](https://pillow.readthedocs.io/en/stable/installation/basic-installation.html)
en Windows o WSL. Para OBS añade [FFmpeg 5.1+](https://ffmpeg.org/download.html)
al `PATH` del mismo entorno. Desde la raíz del repositorio en WSL, elige el
comando de tu grabador (`evidencias` apunta a tu carpeta de evidencias):

```bash
python3 skills/narrated-desktop-review/scripts/select-evidence.py \
  "$evidencias/prueba.frames" > "$evidencias/timeline.ndjson"

python3 skills/narrated-desktop-review/scripts/select-evidence.py \
  "$evidencias/prueba.mkv" --stills "$evidencias/stills" > "$evidencias/timeline.ndjson"
```

Con OBS también se acepta MP4. `stills` debe ser nueva y contiene solo las
imágenes seleccionadas. FFmpeg muestrea el video a 10 FPS para el análisis,
sin modificarlo. Puedes repetir con `--fps 30` si importan estados fugaces.
La captura de video no necesita Python. También puedes revisar el video a mano.

### Teclas en una app de pruebas WinForms

La captura de teclas es parte de la toma, no una opción que debas activar en
cada revisión. Para habilitarla en una app, su compilación de pruebas debe
integrar [`WinFormsReviewKeys.cs`](../skills/narrated-desktop-review/scripts/WinFormsReviewKeys.cs).
En el hilo de la interfaz, crea el formulario y luego construye
`new OpenCode.DesktopReview.WinFormsReviewKeys(form, evidenceDirectory)` con
el formulario que se graba y el directorio local nuevo de esa toma. Mantén
esa instancia durante la toma y llama a `Dispose()` en el mismo hilo al
cerrar la sesión. No integres el componente en la compilación de producción.
Una compilación existente de StaWiKon5 no registra teclas hasta integrarlo.

Para una toma de duración fija, el agente ejecuta
[`Record-WinAppReview.ps1`](../skills/narrated-desktop-review/scripts/Record-WinAppReview.ps1)
en Windows PowerShell. El script activa el registro tras el primer fotograma
de WinApp CLI, solo para el HWND que recibe el grabador. El plazo se mide
con un reloj monotónico: cambiar la hora de Windows no lo prolonga. El
registro se cierra al vencer el plazo o salir el grabador o el script,
incluso si queda `recording.active`. Si el video se detiene antes de tiempo,
WinApp puede seguir finalizándolo y el registro aún puede estar activo.
En ese caso, el agente retira `recording.active` y confirma que no esté
presente antes de que retomes trabajo con datos sensibles. No lo crees a mano.
OBS y las tomas sin duración fija siguen con evidencia visual: aún no se
activa la captura de teclas allí.

`keys.ndjson` guarda los eventos que recibe el formulario o sus controles hijos:
Tab, Shift+Tab, Enter, Escape, flechas, Home, End, PageUp, PageDown, Backspace,
Delete y Ctrl+C/V/X. No identifica un pegado desde un menú ni con Shift+Insert.
Otra ventana queda fuera, aunque pertenezca a la misma app. El registro no
guarda letras sueltas, texto ni contenido del portapapeles.

Al ejecutar el selector, el agente añade `--keys <ruta a keys.ndjson>` si la
toma lo produjo. WinApp CLI aporta los tiempos en el manifiesto. Si ya hay
un registro de la app separado para una toma de OBS sin pausas, se puede
importar con `--recording-start-utc` y `--recording-end-utc`, ambos con su
desfase horario. La asociación con el video es aproximada; una tecla
recibida no prueba que la app ejecutó la acción.

### Texto visible

El agente lee el **texto visible** en los fotogramas de antes y después. Por
ejemplo, puede confirmar que el campo pasó de vacío a «Colombia», pero no
distinguir solo por el video si se escribió o se pegó. Si existe evidencia de
`Ctrl+V`, se informa por separado del texto visible. Si el texto no se ve
completo o no es legible, el agente lo indicará sin adivinarlo.

Mantén las evidencias fuera de Git. Evita capturar credenciales o datos reales.
Si necesitas capturar un diálogo que no sale en el video, comprueba primero
qué otras ventanas quedarían visibles antes de probar la captura de pantalla.
