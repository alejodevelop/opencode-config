# Revisión narrada de aplicaciones de escritorio en Windows

La aplicación y la captura se ejecutan en una sesión interactiva de Windows.
El usuario maneja la app y el agente relaciona el video, las observaciones y
los diagnósticos para reconstruir la prueba. Puedes usar el cliente en Windows
o en WSL. Esta guía no habilita control remoto del escritorio.

## Instalar

1. En el entorno donde ejecutes tu cliente, [instala las skills con `desktop`
   o `both`](../README.md#instalar-las-skills-compartidas). Si ya tienes
   `narrated-desktop-review`, integra el [SKILL.md actualizado](../skills/narrated-desktop-review/SKILL.md)
   y copia [`scripts/select-evidence.py`](../skills/narrated-desktop-review/scripts/select-evidence.py)
   a `scripts/` dentro de esa misma skill. El instalador no sobrescribe la
   copia que ya usa tu cliente.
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

1. Abre una instancia de pruebas de tu app en Windows con datos ficticios.
   En el chat pide: «Inicia una revisión narrada de escritorio de esta app».
   Identifica la instancia o comparte su PID. El agente confirma la ventana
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

### Texto visible

El agente lee el **texto visible** en los fotogramas de antes y después. Por
ejemplo, puede confirmar que el campo pasó de vacío a «Colombia», pero no
distinguir solo por el video si se escribió o se pegó. El flujo no registra
pulsaciones ni lee el portapapeles. Si el texto no se ve completo o no es
legible, el agente lo indicará sin adivinarlo.

Mantén las evidencias fuera de Git. Evita capturar credenciales o datos reales.
Si necesitas capturar un diálogo que no sale en el video, comprueba primero
qué otras ventanas quedarían visibles antes de probar la captura de pantalla.
