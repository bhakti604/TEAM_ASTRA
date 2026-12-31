# Start PRATISAAD locally: backend on :8000 and frontend on :3000, each in its own window.
#   powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)  # 01_Source_Code

if (-not (Test-Path "$root\backend\.venv\Scripts\python.exe")) {
    Write-Host "Backend virtual environment missing. Run first:" -ForegroundColor Yellow
    Write-Host "  cd backend; python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}
if (-not (Test-Path "$root\frontend\node_modules")) {
    Write-Host "Frontend packages missing. Run first:  cd frontend; npm install" -ForegroundColor Yellow
    exit 1
}

# Is something already answering? A second server on the same port would stop at once with an error nobody sees.
function Test-Url($url) { try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { $false } }
$api = "http://localhost:8000/api/health"
$web = "http://localhost:3000/"

if (Test-Url $api) { Write-Host "Backend is already running (started earlier; restart its window to load new code)." }
else { Start-Process powershell -ArgumentList "-NoExit", "-Command",
    "Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000" }
# npm.cmd, not npm: the new window may block npm.ps1 under the default execution policy
if (Test-Url $web) { Write-Host "Frontend is already running." }
else { Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command",
    "Set-Location '$root\frontend'; npm.cmd run dev" }

Write-Host "Waiting for both servers..."
for ($i = 0; $i -lt 45 -and -not ($apiUp -and $webUp); $i++) {
    if (-not $apiUp) { $apiUp = Test-Url $api }
    if (-not $webUp) { $webUp = Test-Url $web }
    if (-not ($apiUp -and $webUp)) { Start-Sleep 2 }
}
if ($apiUp) { Write-Host ("Backend OK, AI mode: " + (Invoke-RestMethod $api).mode) -ForegroundColor Green }
else { Write-Host "Backend did NOT start. Read the error in its window: without it no complaint can be sent." -ForegroundColor Red }
if ($webUp) { Write-Host "Frontend OK" -ForegroundColor Green } else { Write-Host "Frontend did NOT start. Read the error in its window." -ForegroundColor Red }

Write-Host "Backend : http://localhost:8000/docs"
Write-Host "Citizen : http://localhost:3000/citizen"
Write-Host "Officer : http://localhost:3000/officer"
