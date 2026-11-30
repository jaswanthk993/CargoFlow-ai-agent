# Launch CargoFlow AI 100% locally (Backend + Frontend)
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"

if (-not (Test-Path (Join-Path $BackendDir ".env"))) {
    Copy-Item (Join-Path $BackendDir ".env.example") (Join-Path $BackendDir ".env")
}

Write-Host "Starting CargoFlow AI Backend on http://127.0.0.1:8000 (100% Local Mode)..."
$BackendProc = Start-Process -FilePath (Join-Path $BackendDir ".venv\Scripts\python.exe") `
    -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" `
    -WorkingDirectory $BackendDir `
    -PassThru

Write-Host "Starting CargoFlow AI Frontend on http://localhost:5173..."
$FrontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run dev" `
    -WorkingDirectory $FrontendDir `
    -PassThru

Write-Host ""
Write-Host "CargoFlow AI is running locally:"
Write-Host "  Frontend: http://localhost:5173"
Write-Host "  Backend API Docs: http://127.0.0.1:8000/docs"
Write-Host "Press Enter to stop both local servers..."
Read-Host | Out-Null

Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
Stop-Process -Id $FrontendProc.Id -Force -ErrorAction SilentlyContinue
