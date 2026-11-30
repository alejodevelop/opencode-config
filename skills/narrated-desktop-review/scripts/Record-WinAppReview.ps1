param(
    [Parameter(Mandatory = $true)][string]$WinAppExe,
    [Parameter(Mandatory = $true)][long]$Hwnd,
    [Parameter(Mandatory = $true)][string]$EvidenceDirectory,
    [Parameter(Mandatory = $true)][ValidateRange(1, 3600)][int]$DurationSec,
    [ValidateRange(1, 30)][int]$Fps = 10
)

$ErrorActionPreference = 'Stop'
$exe = (Get-Item -LiteralPath $WinAppExe).FullName
$directory = (Get-Item -LiteralPath $EvidenceDirectory).FullName
$marker = Join-Path $directory 'recording.active'
$staging = Join-Path $directory 'recording.pending'
$diagnostics = Join-Path $directory 'winapp-record.ndjson'
foreach ($path in @($marker, $staging, $diagnostics, (Join-Path $directory 'review.mp4'), (Join-Path $directory 'review.frames'))) {
    if (Test-Path -LiteralPath $path) { throw 'Use an evidence directory reserved for a new take.' }
}

$controller = [System.Diagnostics.Process]::GetCurrentProcess()
# Use the launch deadline, not the later readiness event, so a slow start shortens key coverage.
$deadline = [Diagnostics.Stopwatch]::GetTimestamp() + [Diagnostics.Stopwatch]::Frequency * $DurationSec
$process = Start-Process -FilePath $exe -WorkingDirectory $directory -NoNewWindow -PassThru `
    -RedirectStandardError $diagnostics `
    -ArgumentList "ui record -w $Hwnd --frames --cursor --fps $Fps --duration-sec $DurationSec --output review.mp4 --json"
try {
    # Keep an open handle so ExitCode remains available after a fast failure.
    $null = $process.Handle
    while (!$process.HasExited -and [Diagnostics.Stopwatch]::GetTimestamp() -lt $deadline) {
        if (Select-String -LiteralPath $diagnostics -SimpleMatch '"event":"recording-started"' -Quiet) {
            try {
                $identity = @($process.Id, $process.StartTime.ToUniversalTime().ToFileTimeUtc(),
                    $controller.Id, $controller.StartTime.ToUniversalTime().ToFileTimeUtc(), $deadline, $Hwnd)
                [IO.File]::WriteAllText($staging, ($identity -join ','))
                [IO.File]::Move($staging, $marker)
            } catch {
                Write-Warning 'Keyboard evidence could not be activated. The video take will continue.'
            }
            break
        }
        Start-Sleep -Milliseconds 50
    }
    $process.WaitForExit()
    exit $process.ExitCode
} finally {
    Remove-Item -LiteralPath $marker, $staging -ErrorAction SilentlyContinue
    $process.Dispose()
    $controller.Dispose()
}
