[CmdletBinding()]
param(
    [string]$PublicOrigin,
    [ValidateRange(1024,65535)][int]$Port=8088,
    [switch]$CheckOnly,
    [switch]$InitializeDemo
)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$pythonPath=Join-Path $projectRoot '.venv\Scripts\python.exe'
$privateRoot=Join-Path $projectRoot 'handoff_local\public_demo'
$privateConfig=Join-Path $privateRoot 'runtime.json'
$originFile=Join-Path $privateRoot 'origin.txt'
if (-not $PublicOrigin -and (Test-Path -LiteralPath $originFile)) { $PublicOrigin=(Get-Content -LiteralPath $originFile -Raw).Trim() }
if (-not $PublicOrigin) { $PublicOrigin=Read-Host 'Enter the current exact HTTPS public origin shown by cpolar' }
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Missing project virtual environment.' }
$cpolarService=Get-CimInstance Win32_Service -Filter "Name='cpolar'" -ErrorAction SilentlyContinue
if (-not $cpolarService) { throw 'Installed cpolar service not found. Do not reinstall; inspect the existing installation.' }
Write-Host "cpolar service state: $($cpolarService.State). Manage its single existing process at http://127.0.0.1:9200/ ."
Write-Host 'Verify cpolar authentication and that only the Qinglinji tunnel is enabled. This script starts no cpolar processes.'
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) { throw "Port $Port is occupied." }
$origin=[Uri]$PublicOrigin
if ($origin.Scheme -ne 'https' -or $origin.AbsolutePath -ne '/' -or $origin.UserInfo -or $origin.Query -or $origin.Fragment) { throw 'An exact HTTPS public origin is required.' }
& $pythonPath -c 'import waitress, whitenoise'
if ($LASTEXITCODE -ne 0) { throw 'Install requirements.txt first.' }
New-Item -ItemType Directory -Path $privateRoot -Force | Out-Null
if (-not (Test-Path -LiteralPath $privateConfig)) {
    Write-Host 'Set a separate invitation password (16+ characters). Share privately with demo participants.'
    $secretInput=Read-Host 'Demo invitation password' -AsSecureString
    $credential=New-Object System.Management.Automation.PSCredential('demo',$secretInput)
    $password=$credential.GetNetworkCredential().Password
    if ($password.Length -lt 16) { throw 'Invitation password must have at least 16 characters.' }
    $secret=& $pythonPath -c 'import secrets; print(secrets.token_urlsafe(64))'
    # Windows CurrentUser DPAPI, never plaintext project credentials.
    $protectedSecret=ConvertTo-SecureString -String $secret -AsPlainText -Force
    @{secret=($protectedSecret | ConvertFrom-SecureString); password=($secretInput | ConvertFrom-SecureString)} | ConvertTo-Json | Set-Content -LiteralPath $privateConfig -Encoding UTF8
    $password=$null
}
$saved=Get-Content -LiteralPath $privateConfig -Raw | ConvertFrom-Json
$credential=New-Object System.Management.Automation.PSCredential('demo',($saved.password | ConvertTo-SecureString))
$names=@('DJANGO_SETTINGS_MODULE','QINGLINJI_PUBLIC_ORIGIN','QINGLINJI_PUBLIC_SECRET','QINGLINJI_DEMO_PASSWORD','QINGLINJI_PUBLIC_PORT')
$previous=@{}
foreach($name in $names) { $previous[$name]=[Environment]::GetEnvironmentVariable($name,'Process') }
Push-Location $projectRoot
try {
    $env:DJANGO_SETTINGS_MODULE='config.public_settings'
    $env:QINGLINJI_PUBLIC_ORIGIN=$origin.GetLeftPart([UriPartial]::Authority)
    Set-Content -LiteralPath $originFile -Value $env:QINGLINJI_PUBLIC_ORIGIN -Encoding UTF8
    $secretCredential=New-Object System.Management.Automation.PSCredential('secret',($saved.secret | ConvertTo-SecureString))
    $env:QINGLINJI_PUBLIC_SECRET=$secretCredential.GetNetworkCredential().Password
    $env:QINGLINJI_DEMO_PASSWORD=$credential.GetNetworkCredential().Password
    $env:QINGLINJI_PUBLIC_PORT="$Port"
    foreach($arguments in @(@('migrate','--noinput'),@('collectstatic','--noinput'),@('check','--deploy'))) {
        & $pythonPath manage.py @arguments
        if($LASTEXITCODE -ne 0) { throw 'Public preparation failed.' }
    }
    if($InitializeDemo) {
        & $pythonPath manage.py shell -c 'from qa_tests.seed_demo import seed_demo; seed_demo(public=True)'
        if($LASTEXITCODE -ne 0) { throw 'Demo initialization failed.' }
    }
    Write-Host "HTTPS origin: $($env:QINGLINJI_PUBLIC_ORIGIN)" -ForegroundColor Green
    Write-Host "Waitress: 127.0.0.1:$Port; cpolar must use HTTPS-only (-proto=https)."
    Write-Host 'This script does NOT open a tunnel. Obtain approval before enabling it in cpolar.'
    Write-Host 'Invitation username: demo. Django accounts are separate. Ctrl+C stops Waitress.'
    if(-not $CheckOnly) { & $pythonPath scripts/serve_public.py }
} finally {
    foreach($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
    Pop-Location
}
