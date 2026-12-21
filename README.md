# Smart HRMS — AI-Powered Multi-Company Human Resource Management System

A full-stack, responsive, multi-company SaaS Human Resource Management System built with **FastAPI**, **SQLAlchemy 2.0**, **MySQL 8.0**, **Bootstrap 5**, **Chart.js**, and real **Exadel CompreFace** AI face recognition attendance.

## Key Features
- **Multi-Company SaaS Isolation**: Independent company registration, unique `company_code`, company-level data scoping on every database query and API route, and per-company encrypted CompreFace API keys.
- **Role-Based Access Control (RBAC)**: Four dedicated portals enforced on the backend:
  - **Admin** (`admin-dashboard.html`)
  - **HR Manager** (`hr-dashboard.html` — with exact 11-item sidebar: Dashboard, Employee Management, Add Employee, Attendance, Face Registration Status, Leave Management, Payroll, Project Management, Reports, Notifications, Settings)
  - **Project Manager** (`pm-dashboard.html`)
  - **Employee** (`employee-dashboard.html`)
- **Real Exadel CompreFace Integration**:
  - One-time enrollment with informed biometric consent (`POST /api/face/consent` → `POST /api/face/enroll`)
  - Daily live-camera check-in / check-out (`POST /api/face/verify-checkin`, `POST /api/face/verify-checkout`)
  - Company-namespaced subject IDs (`cmp_{company_id}_emp_{employee_code}`) + isolated CompreFace Recognition Service API keys
  - Raw biometric images are streamed directly in memory to CompreFace and **never stored** on disk or in the database
  - Revocation/deletion, liveness signal evaluation, duplicate check-in/invalid check-out prevention, and manual attendance fallback workflow
- **Complete HR Suite**: Employee onboarding & invitation links, departments & designations, attendance tracking & corrections, leave policies & approvals, attendance-linked payroll & ReportLab PDF payslips, projects & tasks with comments, notifications & announcements, CSV/Excel exports, and security audit logs.

## Quick Start (Local Development)

### 1. Configure Environment
```powershell
copy .env.example .env
# Edit .env with your MySQL credentials, strong SECRET_KEY, and SETTINGS_ENCRYPTION_KEY
```

### 2. Import MySQL Schema (or use Docker Compose)
```powershell
# Using MySQL Workbench or CLI:
mysql -u root -p < database/schema.sql
```
*(Or launch MySQL + Smart HRMS together via `docker compose -f docker/docker-compose.yml up --build`.)*

### 3. Install Python Dependencies
```powershell
pip install -r backend/requirements.txt
```

### 4. Seed RBAC Roles & Optional Demo Companies
```powershell
cd backend
python seed.py
```
Demo credentials created by `seed.py` (two strictly isolated companies):
- **Acme Corp (`ACME-1001`)**: `admin@acme-hrms.com`, `hr@acme-hrms.com`, `pm@acme-hrms.com`, `employee@acme-hrms.com`
- **NovaTech Ltd (`NOVA-2002`)**: `admin@novatech-hrms.com`, `hr@novatech-hrms.com`, `pm@novatech-hrms.com`, `employee@novatech-hrms.com`
- Password for all demo accounts: `Password@123`

### 5. Run Exadel CompreFace (Docker Desktop)
```powershell
docker compose -f docker/docker-compose.compreface.yml up -d
```
1. Open CompreFace UI at `http://localhost:8001`.
2. Create a **separate Recognition Service** for each company workspace.
3. In Smart HRMS → **Admin Settings**, set `CompreFace Base URL` to `http://localhost:8001` and paste that company's Recognition Service API key (stored encrypted on server).

### 6. Start Smart HRMS Server
```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```
- Web App: `http://127.0.0.1:8000`
- Interactive API Docs (Swagger): `http://127.0.0.1:8000/docs`

## Running Tests
```powershell
cd backend
pytest -v
```

## Quick Start (Local Demo — No MySQL Required)
```powershell
.\run_local_demo.ps1
```
*(Seeds an isolated local SQLite demo DB `backend/smart_hrms_demo.db` and launches Smart HRMS at `http://127.0.0.1:8000`. For full MySQL 8.0 setup, follow the steps below.)*

## Project Documentation
- [API Documentation](docs/API_DOCUMENTATION.md) — Complete REST endpoint reference
- [Testing Documentation](docs/TESTING_DOCUMENTATION.md) — Automated pytest suite & manual QA checklist
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) — Docker Compose & production hardening guide
- [Final Project Report & User Guide](docs/PROJECT_REPORT.md) — Architecture summary & role-by-role guide
- [Database Schema](database/schema.sql) — 25 normalized MySQL 8.0 InnoDB tables
- [Postman Collection](docs/postman_collection.json) — Ready-to-import API tests
- [Docker Full Stack](docker/docker-compose.yml) & [CompreFace Stack](docker/docker-compose.compreface.yml)
