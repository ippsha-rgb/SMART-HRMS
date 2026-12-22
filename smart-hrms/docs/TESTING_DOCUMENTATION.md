# Smart HRMS — Testing Documentation

## 1. Automated Test Suite

Location: `backend/tests/test_hrms.py`

Run command:
```powershell
cd backend
pytest -v
```

### Verified Test Results (Last Run)
- **Result:** `2 passed, 0 failed` (`pytest 9.2.0`, Python `3.14.3`)
- **Coverage Areas:**
  1. **System & Frontend Serving (`test_health_and_static_pages`)**
     - `GET /api/health` returns HTTP `200` and `status: ok`.
     - All 9 frontend HTML pages serve cleanly (`index.html`, `login.html`, `register-company.html`, `activate.html`, `forgot-password.html`, `admin-dashboard.html`, `hr-dashboard.html`, `pm-dashboard.html`, `employee-dashboard.html`).
     - Verified HR Manager sidebar contains all 11 required exact labels in order.
  2. **End-to-End Multi-Company, RBAC, AI Face & Modules (`test_full_multicompany_rbac_and_modules`)**
     - Registers two independent companies (**Alpha Systems** and **Beta Corp**) with distinct `company_id`s.
     - Rejects missing and invalid JWT tokens with `401`.
     - Verifies department and employee isolation across companies.
     - Tests full employee onboarding: HR creates employee → unactivated login returns `403` → activation link sets password → login succeeds.
     - Verifies privilege escalation guards: HR cannot create `admin` accounts (`403`) or modify CompreFace API credentials (`403`).
     - Verifies per-company unique `employee_code` (duplicate rejected in same company with `409`, allowed in Company B).
     - Verifies employee RBAC restrictions (`403` on directory, face status, payroll structures, audit logs, admin dashboard).
     - Verifies forgot password and reset password flow invalidates old password.
     - Verifies **Exadel CompreFace** client workflow (patching `app.services.compreface.httpx.Client` to test real HTTP calls without faking production logic):
       - Rejects enrollment without biometric consent (`400`).
       - Fails safely with `503` when CompreFace API key is unconfigured.
       - Confirms API key is encrypted at rest and never returned in plaintext JSON.
       - Verifies `x-api-key` header and `cmp_{company_id}_emp_{employee_code}` subject parameter on enrollment.
       - Prevents check-out before check-in (`400`).
       - Rejects cross-company / mismatched face subject (`403`) and logs `security.face_identity_mismatch` audit event.
       - Records valid face check-in (`200`), blocks duplicate check-in (`409`), records valid check-out (`200`).
       - Verifies HR biometric revocation deletes CompreFace subject and marks status `revoked`.
     - Tests leave application, employee self-approval denial (`403`), and HR approval (`200`).
     - Tests attendance-linked payroll generation, approval, PDF payslip download (`%PDF` header), and cross-company payslip denial (`404`).
     - Tests project creation, task assignment, employee field restriction (`403` on editing title), progress auto-recalculation to `100%`, and task comments.
     - Tests all 4 role dashboard APIs, announcements, notifications, CSV export, XLSX export (`PK` zip header), and company-scoped audit logs.

## 2. Manual QA & Postman Checklist

Import [postman_collection.json](postman_collection.json) into Postman and verify:
- [ ] Live camera permission prompt & denial message in browser (`getUserMedia`).
- [ ] Live Exadel CompreFace enrollment & recognition using Docker Desktop (`docker/docker-compose.compreface.yml`).
- [ ] Two separate CompreFace Recognition Services (one API key per company) confirm zero cross-company recognition.
- [ ] MySQL 8.0 Workbench import of `database/schema.sql` and full CRUD against MySQL.
- [ ] Responsive sidebar drawer on mobile (< 992px) and collapsible rail on desktop.
- [ ] Face API downtime fallback: stop CompreFace container and confirm `503` response + submission of `face_fallback` attendance correction request.
- [ ] Liveness check failure when `face_require_liveness` is enabled on a CompreFace server with anti-spoofing plugin.
