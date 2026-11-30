# Revisión narrada de aplicaciones de escritorio en Windows

La aplicación y la captura se ejecutan en una sesión interactiva de Windows.
El usuario maneja la app y el agente relaciona el video, las observaciones y
los diagnósticos para reconstruir la prueba. Puedes usar el cliente en Windows
o en WSL. Esta guía no habilita control remoto del escritorio.

## Instalar

1. En el entorno donde ejecutes tu cliente, [instala las skills con `desktop`
   o `both`](../README.md#instalar-las-skills-compartidas).
2. Instala [WinApp CLI](https://github.com/microsoft/WinAppCli/releases/tag/v0.8.0)
   en Windows. Usa la versión 0.8.0 o una más reciente que incluya `ui record`
   con `--cursor`. Puedes instalarlo con WinGet o extraer el ZIP oficial para
   tu arquitectura y usar la ruta completa a `winapp.exe`. En PowerShell:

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
   WinApp CLI para el video.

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
   usar, que se distingan los clics y, si usas OBS, que la voz sea audible.
   Con WinApp CLI, una prueba de 10 segundos en PowerShell se haría así,
   desde una carpeta de evidencias nueva y fuera del repositorio, con
   `$hwnd` ya asignado al identificador de la ventana verificada:

   ```powershell
   winapp ui record -w $hwnd --cursor --duration-sec 10 --output prueba.mp4
   ```

3. Inicia la grabación acordada, recorre la app y señala qué esperabas y qué
   pasó. Escribe **«terminé»** al acabar y detén la grabación según lo acordado.
   Comprueba que el informe enlace el video, las capturas o diagnósticos y los
   pasos con su resultado. El agente indicará si pudo reproducir el caso.

Mantén las evidencias fuera de Git. Evita capturar credenciales o datos reales.
Si necesitas capturar un diálogo que no sale en el video, comprueba primero
qué otras ventanas quedarían visibles antes de probar la captura de pantalla.
