[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$pidFile=Join-Path $projectRoot 'handoff_local\public_demo\waitress.pid'
if (Test-Path -LiteralPath $pidFile) {
    $serverPid=0
    if (-not [int]::TryParse((Get-Content -LiteralPath $pidFile -Raw).Trim(),[ref]$serverPid)) { throw 'Invalid server PID.' }
    $process=Get-CimInstance Win32_Process -Filter "ProcessId=$serverPid"
    if ($process) {
        if ($process.Name -ne 'python.exe' -or $process.CommandLine -notmatch 'scripts[\\/]serve_public\.py') { throw 'PID does not identify this public server; nothing stopped.' }
        $expectedPython=Join-Path $projectRoot '.venv\Scripts\python.exe'
        $basePython=& $expectedPython -c 'import sys; print(sys._base_executable)'
        if ($process.ExecutablePath -notin @($expectedPython,$basePython) -or $process.CommandLine -notlike ('*"' + $expectedPython + '" scripts/serve_public.py*')) { throw 'Python command line does not match this project.' }
        Stop-Process -Id $serverPid
        Write-Host 'Public Waitress stopped. Requests through its tunnel can no longer reach the application.'
    }
    Remove-Item -LiteralPath $pidFile
} else { Write-Host 'No recorded public Waitress PID; use Ctrl+C in its terminal if running.' }
Write-Host 'Also disable the Qinglinji tunnel in http://127.0.0.1:9200/ . The shared cpolar service has not been stopped.'
