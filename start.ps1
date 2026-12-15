# Open SubmittalSearch: if the server already answers, just open the tab; otherwise start it hidden, wait, then open it.
# usage: powershell -NoProfile -ExecutionPolicy Bypass -File start.ps1 [-NoBrowser]
param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cfgPath = Join-Path $here 'config.local.json'
if (-not (Test-Path $cfgPath)) { throw "Missing $cfgPath. Copy config.example.json to config.local.json and set the paths." }
$cfg = Get-Content $cfgPath -Raw | ConvertFrom-Json
$port = 8790
if ($cfg.port) { $port = [int]$cfg.port }
$url = "http://localhost:$port/"

function Test-Server {
    # probe 127.0.0.1, not localhost: Windows PowerShell tries ::1 first and times out against an IPv4-only server
    try { $r = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 2; return $r.app -eq 'sd-browser' } catch { return $false }
}

if (-not (Test-Server)) {
    $py = $cfg.python
    if (-not $py) { $py = (Get-Command python -ErrorAction Stop).Source }
    $pyw = Join-Path (Split-Path $py) 'pythonw.exe'
    if (-not (Test-Path $pyw)) { $pyw = $py }
    Start-Process -FilePath $pyw -ArgumentList @('-I', (Join-Path $here 'server.py')) -WorkingDirectory $here -WindowStyle Hidden
    $deadline = (Get-Date).AddSeconds(15)
    while (-not (Test-Server)) {
        if ((Get-Date) -gt $deadline) { throw "Server did not start on port $port; see server.log" }
        Start-Sleep -Milliseconds 250
    }
}
if (-not $NoBrowser) { Start-Process $url }
