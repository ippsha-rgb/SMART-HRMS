# Convenient Windows PowerShell launcher for immediate local preview (SQLite demo DB)
# For MySQL 8.0 production mode, configure .env and run: uvicorn app.main:app --reload --port 8000

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$DemoDb = Join-Path $BackendDir "smart_hrms_demo.db"

$env:DATABASE_URL = "sqlite:///$($DemoDb -replace '\\', '/')"
$env:DEBUG = "true"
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
Write-Host "Starting Smart HRMS at http://127.0.0.1:8000 (Swagger docs at /docs)..." -ForegroundColor Cyan
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
