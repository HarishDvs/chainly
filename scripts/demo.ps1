# Live demo launcher (Windows). From the repo root:
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1          # headless robots
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -Gui     # plus the Gazebo 3D view
# Opens two windows (chainly, robots) and the browser at /fleet. Close them (or Ctrl-C) to stop.
# Uses a fresh demo database in %TEMP%, so your real chainly data is never touched.
param([switch]$Gui, [int]$Robots = 3)

$repo = Split-Path -Parent $PSScriptRoot
$db = Join-Path $env:TEMP "chainly_demo.db"
if (Test-Path $db) { Remove-Item $db -Force -Confirm:$false }

# Throwaway token for this demo only, shared with the bridge in WSL through WSLENV.
$token = (& "$repo\.venv\Scripts\python.exe" -c "import secrets; print(secrets.token_urlsafe(24), end='')").Trim()
$env:WAREHOUSE_BRIDGE_TOKEN = $token
$env:CHAINLY_DB_PATH = $db
$env:WAREHOUSE_MODE = "local"
$env:GUI = if ($Gui) { "true" } else { "false" }
$env:ROBOTS = "$Robots"
$env:WSLENV = "WAREHOUSE_BRIDGE_TOKEN:GUI:ROBOTS"

Write-Host "Starting chainly on http://127.0.0.1:8000 (demo DB: $db)"
Start-Process powershell -WorkingDirectory $repo -ArgumentList "-NoExit", "-Command",
  "`$host.UI.RawUI.WindowTitle='chainly'; .venv\Scripts\python -m uvicorn backend.main:app --port 8000"

Write-Host "Starting the robots in WSL (first start takes about a minute)"
$wslRepo = "/mnt/c" + ($repo.Substring(2) -replace '\\', '/')
Start-Process wsl.exe -ArgumentList "-d", "Ubuntu", "--", "bash", "`"$wslRepo/scripts/demo.sh`""

Start-Sleep -Seconds 8
Start-Process "http://127.0.0.1:8000/fleet"
Write-Host "Browser opened. Robots show up on the page once the WSL window says Ready."
