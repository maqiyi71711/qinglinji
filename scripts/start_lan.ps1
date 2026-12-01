[CmdletBinding()]
param(
    [string]$Address,
    [ValidateRange(1024, 65535)][int]$Port = 8000,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Missing .venv\Scripts\python.exe. Create the project virtual environment first.' }
$interfaces = @(Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and $_.HardwareInterface })
$candidates = @(foreach ($adapter in $interfaces) {
    $config = Get-NetIPConfiguration -InterfaceIndex $adapter.ifIndex
    if ($config.IPv4DefaultGateway) {
        foreach ($ip in $config.IPv4Address) {
            if ($ip.IPAddress -notmatch '^(127\.|169\.254\.|0\.)') {
                [pscustomobject]@{ Address = $ip.IPAddress; Adapter = $adapter.Name; Index = $adapter.ifIndex }
            }
        }
    }
})
if ($Address) {
    $selected = @($candidates | Where-Object { $_.Address -eq $Address })
    if ($selected.Count -ne 1) { throw 'Address must belong to an active physical adapter with an IPv4 gateway.' }
    $selected = $selected[0]
} elseif ($candidates.Count -eq 1) {
    $selected = $candidates[0]
} elseif ($candidates.Count -gt 1) {
    for ($i = 0; $i -lt $candidates.Count; $i++) { Write-Host "[$i] $($candidates[$i].Adapter): $($candidates[$i].Address)" }
    $choice = 0
    if (-not [int]::TryParse((Read-Host 'Choose adapter number'), [ref]$choice) -or $choice -lt 0 -or $choice -ge $candidates.Count) { throw 'Invalid adapter selection.' }
    $selected = $candidates[$choice]
} else { throw 'No connected physical LAN adapter found. Connect to trusted Wi-Fi/Ethernet or a shared hotspot.' }
$listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
if ($listeners.Count) { throw "TCP port $Port is occupied. Stop its server or use -Port 8001. No process was stopped." }
$profile = Get-NetConnectionProfile -InterfaceIndex $selected.Index -ErrorAction SilentlyContinue
Write-Host "Network category: $($profile.NetworkCategory)"
if ($profile.NetworkCategory -ne 'Private') { Write-Warning 'This is not a Private network. No firewall or network-category changes will be made. Prefer a trusted shared hotspot for a demo.' }
$oldIp = $env:QINGLINJI_LAN_IP
$oldSettings = $env:DJANGO_SETTINGS_MODULE
Push-Location $projectRoot
try {
    $env:QINGLINJI_LAN_IP = $selected.Address
    $env:DJANGO_SETTINGS_MODULE = 'config.lan_settings'
    & $pythonPath manage.py check
    if ($LASTEXITCODE -ne 0) { throw 'Django checks failed.' }
    Write-Host "`nWebsite: http://$($selected.Address):$Port/" -ForegroundColor Green
    Write-Host 'Connect all computers and phones to the SAME trusted network. Refresh to see shared data.'
    Write-Host 'HTTP demo only. Keep this terminal open; Ctrl+C stops the server. No firewall rules are changed.'
    if (-not $CheckOnly) {
        & $pythonPath manage.py runserver "$($selected.Address):$Port" --noreload
        if ($LASTEXITCODE -ne 0) { throw 'Django server stopped with an error.' }
    }
} finally {
    $env:QINGLINJI_LAN_IP = $oldIp
    $env:DJANGO_SETTINGS_MODULE = $oldSettings
    Pop-Location
}
