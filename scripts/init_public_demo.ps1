[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$pythonPath=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runtimePath=Join-Path $projectRoot 'handoff_local\public_demo\runtime.json'
if(-not(Test-Path -LiteralPath $runtimePath)) { throw 'Initialize public runtime first with start_public.ps1.' }
$saved=Get-Content -LiteralPath $runtimePath -Raw | ConvertFrom-Json
$secretCredential=New-Object System.Management.Automation.PSCredential('secret',($saved.secret | ConvertTo-SecureString))
$invitationCredential=New-Object System.Management.Automation.PSCredential('demo',($saved.password | ConvertTo-SecureString))
$names=@('DJANGO_SETTINGS_MODULE','QINGLINJI_PUBLIC_ORIGIN','QINGLINJI_PUBLIC_SECRET','QINGLINJI_DEMO_PASSWORD')
$previous=@{}
foreach($name in $names) { $previous[$name]=[Environment]::GetEnvironmentVariable($name,'Process') }
Push-Location $projectRoot
try {
    $env:DJANGO_SETTINGS_MODULE='config.public_settings'
    # A non-routable placeholder is sufficient for this management-only process.
    # This script never starts a web server or tunnel.
    $env:QINGLINJI_PUBLIC_ORIGIN='https://initialization.invalid'
    $env:QINGLINJI_PUBLIC_SECRET=$secretCredential.GetNetworkCredential().Password
    $env:QINGLINJI_DEMO_PASSWORD=$invitationCredential.GetNetworkCredential().Password
    & $pythonPath manage.py migrate --noinput
    if($LASTEXITCODE -ne 0) { throw 'Public database migration failed.' }
    & $pythonPath manage.py shell -c 'from qa_tests.seed_demo import seed_demo; seed_demo(public=True)'
    if($LASTEXITCODE -ne 0) { throw 'Demo initialization failed.' }
} finally {
    foreach($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
    Pop-Location
}
