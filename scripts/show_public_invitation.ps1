# Run manually in your local terminal. Never paste its output into chat or Git.
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$path=Join-Path $projectRoot 'handoff_local\public_demo\runtime.json'
if(-not (Test-Path -LiteralPath $path)) { throw 'Public runtime is not initialized.' }
$saved=Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
$credential=New-Object System.Management.Automation.PSCredential('demo',($saved.password | ConvertTo-SecureString))
Write-Host 'Invitation username: demo'
Write-Host ('Invitation password: ' + $credential.GetNetworkCredential().Password)
Write-Host 'Share only with your demo participants. This is separate from seller/buyer account passwords.'
