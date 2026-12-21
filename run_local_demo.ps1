# Convenient Windows PowerShell launcher for immediate local preview (SQLite demo DB)
# For MySQL 8.0 production mode, update .env and run: cd backend; uvicorn app.main:app --reload --port 8000

param(
    [int]$Port = 8000,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$DemoDb = Join-Path $BackendDir "smart_hrms_demo.db"
$Url = "http://127.0.0.1:$Port"

# Check if Smart HRMS is already running on this port to avoid WinError 10048
$existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    try {
        $health = Invoke-RestMethod "$Url/api/health" -TimeoutSec 2 -ErrorAction Stop
        if ($health.app -eq "Smart HRMS") {
            Write-Host "Smart HRMS is already running at $Url (PID $($existing[0].OwningProcess))." -ForegroundColor Green
            Write-Host "Open $Url/login.html in your browser, or run with -Port 8005 to start another instance." -ForegroundColor Cyan
            if (-not $NoBrowser) { Start-Process "$Url/login.html" }
            exit 0
        }
    } catch {}
    Write-Host "ERROR: Port $Port is already in use by another process (PID $($existing[0].OwningProcess))." -ForegroundColor Red
    Write-Host "Run again with a different port, e.g.: .\run_local_demo.ps1 -Port 8005" -ForegroundColor Yellow
    exit 1
}

$env:DATABASE_URL = "sqlite:///$($DemoDb -replace '\\', '/')"
$env:DEBUG = "true"
$env:FRONTEND_BASE_URL = $Url
if (-not $env:SECRET_KEY) {
    $env:SECRET_KEY = "local-demo-only-change-before-production-secret-key-2026"
}
if (-not $env:SETTINGS_ENCRYPTION_KEY) {
    $env:SETTINGS_ENCRYPTION_KEY = "local-demo-only-encryption-key-change-in-production"
}

Set-Location $BackendDir
Write-Host "Seeding Smart HRMS demo companies (idempotent)..." -ForegroundColor Cyan
python seed.py

Write-Host ""
Write-Host "Demo Accounts (Password: Password@123):" -ForegroundColor Green
Write-Host "  Acme Corp  (ACME-1001): admin@acme-hrms.com | hr@acme-hrms.com | pm@acme-hrms.com | employee@acme-hrms.com"
Write-Host "  NovaTech   (NOVA-2002): admin@novatech-hrms.com | hr@novatech-hrms.com | pm@novatech-hrms.com | employee@novatech-hrms.com"
Write-Host ""
Write-Host "Starting Smart HRMS at $Url (Swagger docs at $Url/docs)..." -ForegroundColor Cyan
if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($TargetUrl)
        Start-Sleep -Seconds 2
        Start-Process "$TargetUrl/login.html"
    } -ArgumentList $Url | Out-Null
}
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port $Port
