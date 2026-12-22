from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

# Point database to an isolated SQLite file for testing BEFORE importing app
TEST_DB_PATH = Path(__file__).resolve().parent / "test_smart_hrms.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-chars-long"
os.environ["SETTINGS_ENCRYPTION_KEY"] = "test-encryption-key-for-compreface"
os.environ["SMTP_HOST"] = ""
os.environ["DEBUG"] = "true"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, engine
from app.core.rate_limit import rate_limiter
from app.main import app


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except OSError:
            pass


@pytest.fixture(autouse=True)
def reset_limits():
    rate_limiter.reset()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _fake_jpeg() -> bytes:
    return b"\xff\xd8\xff\xe0" + b"\x00" * 1024 + b"\xff\xd9"


def test_health_and_static_pages(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    for page in (
        "/",
        "/login.html",
        "/register-company.html",
        "/activate.html",
        "/forgot-password.html",
        "/admin-dashboard.html",
        "/hr-dashboard.html",
        "/pm-dashboard.html",
        "/employee-dashboard.html",
    ):
        resp = client.get(page)
        assert resp.status_code == 200, f"Failed to serve {page}"

    # Verify HR Manager sidebar contains all 11 required exact labels
    hr_html = client.get("/hr-dashboard.html").text
    required_items = [
        "Dashboard",
        "Employee Management",
        "Add Employee",
        "Attendance",
        "Face Registration Status",
        "Leave Management",
        "Payroll",
        "Project Management",
        "Reports",
        "Notifications",
        "Settings",
    ]
    for item in required_items:
        assert f"<span>{item}</span>" in hr_html, f"Missing HR sidebar item: {item}"


def test_full_multicompany_rbac_and_modules(client: TestClient):
    # 1. Register Company A & Company B
    reg_a = client.post(
        "/api/auth/register-company",
        json={
            "company_name": "Alpha Systems",
            "company_email": "info@alpha-hrms.com",
            "currency": "USD",
            "admin_full_name": "Alice Admin",
            "admin_email": "alice@alpha-hrms.com",
            "admin_password": "Password@123",
        },
    )
    assert reg_a.status_code == 201
    token_a_admin = reg_a.json()["access_token"]
    company_a_id = reg_a.json()["user"]["company_id"]

    reg_b = client.post(
        "/api/auth/register-company",
        json={
            "company_name": "Beta Corp",
            "company_email": "info@beta-hrms.com",
            "currency": "EUR",
            "admin_full_name": "Bob Admin",
            "admin_email": "bob@beta-hrms.com",
            "admin_password": "Password@123",
        },
    )
    assert reg_b.status_code == 201
    token_b_admin = reg_b.json()["access_token"]
    assert reg_b.json()["user"]["company_id"] != company_a_id

    # Invalid token rejected
    assert client.get("/api/auth/me", headers=_auth("invalid.jwt.token")).status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    # 2. Department creation & isolation
    dept_a = client.post("/api/departments", json={"name": "Engineering", "code": "ENG"}, headers=_auth(token_a_admin))
    assert dept_a.status_code == 201
    dept_a_id = dept_a.json()["id"]

    # Company B must NOT see Company A's department
    b_depts = client.get("/api/departments", headers=_auth(token_b_admin)).json()
    assert all(d["name"] != "Engineering" for d in b_depts)

    # 3. Create HR Manager, PM, and Employee in Company A via onboarding flow
    hr_emp = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-100",
            "full_name": "Hannah HR",
            "email": "hannah@alpha-hrms.com",
            "department_id": dept_a_id,
            "joining_date": date.today().isoformat(),
            "role": "hr_manager",
            "basic_salary": 6000,
        },
        headers=_auth(token_a_admin),
    )
    assert hr_emp.status_code == 201
    hr_token_act = hr_emp.json()["dev_activation_token"]

    # Login before activation must fail
    r_unact = client.post("/api/auth/login", json={"email": "hannah@alpha-hrms.com", "password": "Password@123"})
    assert r_unact.status_code == 403

    # Activate HR Manager
    assert client.post("/api/auth/activate", json={"token": hr_token_act, "password": "Password@123"}).status_code == 200
    token_a_hr = client.post("/api/auth/login", json={"email": "hannah@alpha-hrms.com", "password": "Password@123"}).json()["access_token"]

    # HR cannot create an Admin account
    r_hr_admin = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-999",
            "full_name": "Bad Actor",
            "email": "bad@alpha-hrms.com",
            "joining_date": date.today().isoformat(),
            "role": "admin",
        },
        headers=_auth(token_a_hr),
    )
    assert r_hr_admin.status_code == 403

    # HR cannot alter CompreFace API credentials
    assert client.put("/api/company/settings", json={"compreface_api_key": "secret"}, headers=_auth(token_a_hr)).status_code == 403

    # Duplicate employee_code in same company rejected, allowed in Company B!
    emp_a = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-200",
            "full_name": "Eve Employee",
            "email": "eve@alpha-hrms.com",
            "department_id": dept_a_id,
            "joining_date": date.today().isoformat(),
            "role": "employee",
            "basic_salary": 5000,
            "hra_allowance": 1000,
            "tax_deduction": 500,
        },
        headers=_auth(token_a_hr),
    )
    assert emp_a.status_code == 201
    emp_a_id = emp_a.json()["id"]
    emp_a_act = emp_a.json()["dev_activation_token"]

    dup_a = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-200",
            "full_name": "Dup Employee",
            "email": "dup@alpha-hrms.com",
            "joining_date": date.today().isoformat(),
        },
        headers=_auth(token_a_hr),
    )
    assert dup_a.status_code == 409

    same_code_b = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-200",
            "full_name": "Beta Employee",
            "email": "betaemp@beta-hrms.com",
            "joining_date": date.today().isoformat(),
        },
        headers=_auth(token_b_admin),
    )
    assert same_code_b.status_code == 201

    # Strict cross-company read denial
    assert client.get(f"/api/employees/{emp_a_id}", headers=_auth(token_b_admin)).status_code == 404
    b_emps = client.get("/api/employees", headers=_auth(token_b_admin)).json()
    assert all(e["email"] != "eve@alpha-hrms.com" for e in b_emps)

    # Activate Eve (Employee) & login
    assert client.post("/api/auth/activate", json={"token": emp_a_act, "password": "Password@123"}).status_code == 200
    token_a_emp = client.post("/api/auth/login", json={"email": "eve@alpha-hrms.com", "password": "Password@123"}).json()["access_token"]

    # RBAC: Employee blocked from HR/Admin endpoints
    assert client.get("/api/employees", headers=_auth(token_a_emp)).status_code == 403
    assert client.get("/api/face/status", headers=_auth(token_a_emp)).status_code == 403
    assert client.get("/api/payroll/structures", headers=_auth(token_a_emp)).status_code == 403
    assert client.get("/api/reports/audit/logs", headers=_auth(token_a_emp)).status_code == 403
    assert client.get("/api/dashboards/admin", headers=_auth(token_a_emp)).status_code == 403

    # Forgot & Reset Password flow
    fp = client.post("/api/auth/forgot-password", json={"email": "eve@alpha-hrms.com"})
    assert fp.status_code == 200
    reset_tok = fp.json()["dev_reset_token"]
    assert client.post("/api/auth/reset-password", json={"token": reset_tok, "new_password": "NewPassword@456"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "eve@alpha-hrms.com", "password": "Password@123"}).status_code == 401
    token_a_emp = client.post("/api/auth/login", json={"email": "eve@alpha-hrms.com", "password": "NewPassword@456"}).json()["access_token"]

    # 4. CompreFace Biometric Workflow (consent, unconfigured failure, enroll, verify, mismatch, duplicate, checkout, revoke)
    # Enroll without consent fails
    r_no_consent = client.post(
        "/api/face/enroll",
        files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
        headers=_auth(token_a_emp),
    )
    assert r_no_consent.status_code == 400

    # Save biometric consent
    c_res = client.post("/api/face/consent", json={"consent_given": True, "consent_version": "1.0"}, headers=_auth(token_a_emp))
    assert c_res.status_code == 200
    subject_id = c_res.json()["compreface_subject_id"]
    assert subject_id == f"cmp_{company_a_id}_emp_EMP-200"

    # Unconfigured CompreFace key fails safely with 503
    r_unconf = client.post(
        "/api/face/enroll",
        files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
        headers=_auth(token_a_emp),
    )
    assert r_unconf.status_code == 503

    # Admin configures isolated CompreFace API key for Company A (plaintext never returned!)
    cfg = client.put(
        "/api/company/settings",
        json={"compreface_base_url": "http://compreface.test:8001", "compreface_api_key": "alpha-secret-cf-key-9999"},
        headers=_auth(token_a_admin),
    )
    assert cfg.status_code == 200
    assert cfg.json()["compreface_configured"] is True
    assert "alpha-secret-cf-key-9999" not in cfg.text

    # Mock CompreFace's httpx.Client directly so TestClient is unaffected
    def _cf_client_ctx(post_fn=None, delete_fn=None):
        cm = MagicMock()
        inst = MagicMock()
        if post_fn:
            inst.post.side_effect = post_fn
        if delete_fn:
            inst.delete.side_effect = delete_fn
        cm.__enter__.return_value = inst
        cm.__exit__.return_value = False
        return cm

    def _mock_post(url, params=None, headers=None, files=None):
        assert headers["x-api-key"] == "alpha-secret-cf-key-9999"
        if "/faces" in url:
            assert params["subject"] == subject_id
            resp = MagicMock(spec=httpx.Response)
            resp.status_code = 201
            resp.json.return_value = {"image_id": "img-123", "subject": subject_id}
            return resp
        raise AssertionError(f"Unexpected URL {url}")

    with patch("app.services.compreface.httpx.Client", return_value=_cf_client_ctx(post_fn=_mock_post)):
        enr = client.post(
            "/api/face/enroll",
            files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
            headers=_auth(token_a_emp),
        )
    assert enr.status_code == 200
    assert enr.json()["profile"]["registration_status"] == "registered"

    # Check-out before check-in must fail
    r_bad_co = client.post(
        "/api/face/verify-checkout",
        files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
        headers=_auth(token_a_emp),
    )
    assert r_bad_co.status_code == 400

    # Cross-company / wrong-subject match MUST be rejected with 403!
    def _mock_wrong_company(url, params=None, headers=None, files=None):
        resp = MagicMock(spec=httpx.Response)
        resp.status_code = 200
        resp.json.return_value = {
            "result": [{"box": {}, "subjects": [{"subject": "cmp_999_emp_EMP-200", "similarity": 0.96}]}]
        }
        return resp

    with patch("app.services.compreface.httpx.Client", return_value=_cf_client_ctx(post_fn=_mock_wrong_company)):
        bad_match = client.post(
            "/api/face/verify-checkin",
            files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
            headers=_auth(token_a_emp),
        )
    assert bad_match.status_code == 403

    # Valid face match -> Check-in recorded
    def _mock_valid_match(url, params=None, headers=None, files=None):
        resp = MagicMock(spec=httpx.Response)
        resp.status_code = 200
        resp.json.return_value = {
            "result": [{"box": {}, "subjects": [{"subject": subject_id, "similarity": 0.94}]}]
        }
        return resp

    with patch("app.services.compreface.httpx.Client", return_value=_cf_client_ctx(post_fn=_mock_valid_match)):
        ci = client.post(
            "/api/face/verify-checkin",
            files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
            headers=_auth(token_a_emp),
        )
    assert ci.status_code == 200
    assert ci.json()["similarity"] == 0.94

    # Duplicate check-in prevented
    with patch("app.services.compreface.httpx.Client", return_value=_cf_client_ctx(post_fn=_mock_valid_match)):
        dup_ci = client.post(
            "/api/face/verify-checkin",
            files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
            headers=_auth(token_a_emp),
        )
    assert dup_ci.status_code == 409

    # Valid check-out recorded
    with patch("app.services.compreface.httpx.Client", return_value=_cf_client_ctx(post_fn=_mock_valid_match)):
        co = client.post(
            "/api/face/verify-checkout",
            files={"file": ("face.jpg", _fake_jpeg(), "image/jpeg")},
            headers=_auth(token_a_emp),
        )
    assert co.status_code == 200

    # HR Revokes biometric profile
    def _mock_delete(url, params=None, headers=None):
        resp = MagicMock(spec=httpx.Response)
        resp.status_code = 200
        return resp

    with patch("app.services.compreface.httpx.Client", return_value=_cf_client_ctx(delete_fn=_mock_delete)):
        rev = client.post(
            f"/api/face/{emp_a_id}/revoke",
            json={"reason": "Security rotation"},
            headers=_auth(token_a_hr),
        )
    assert rev.status_code == 200
    assert rev.json()["compreface_deleted"] is True
    assert rev.json()["profile"]["registration_status"] == "revoked"

    # 5. Leave Application & Approval Workflow
    ltypes = client.get("/api/leaves/types", headers=_auth(token_a_emp)).json()
    casual = next(t for t in ltypes if t["code"] == "CL")
    lr_start = (date.today() + timedelta(days=2)).isoformat()
    lr_end = (date.today() + timedelta(days=3)).isoformat()
    lreq = client.post(
        "/api/leaves/requests",
        json={"leave_type_id": casual["id"], "start_date": lr_start, "end_date": lr_end, "reason": "Family event"},
        headers=_auth(token_a_emp),
    )
    assert lreq.status_code == 201
    lreq_id = lreq.json()["id"]

    # Employee cannot approve own leave
    assert client.post(f"/api/leaves/requests/{lreq_id}/decide", json={"decision": "approved"}, headers=_auth(token_a_emp)).status_code == 403
    assert client.post(f"/api/leaves/requests/{lreq_id}/decide", json={"decision": "approved"}, headers=_auth(token_a_hr)).status_code == 200

    # 6. Payroll Generation, Approval & PDF Payslip Download
    today = date.today()
    pg = client.post(
        "/api/payroll/generate",
        json={"pay_month": today.month, "pay_year": today.year},
        headers=_auth(token_a_hr),
    )
    assert pg.status_code == 201
    assert pg.json()["generated_count"] >= 2

    pr_rows = client.get("/api/payroll", headers=_auth(token_a_hr)).json()
    eve_pr = next(p for p in pr_rows if p["employee_id"] == emp_a_id)
    assert client.post(f"/api/payroll/{eve_pr['id']}/approve", json={}, headers=_auth(token_a_hr)).status_code == 200

    pdf = client.get(f"/api/payroll/payslips/{eve_pr['id']}/pdf", headers=_auth(token_a_emp))
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"

    # Cross-company payslip download MUST fail
    assert client.get(f"/api/payroll/payslips/{eve_pr['id']}/pdf", headers=_auth(token_b_admin)).status_code == 404

    # 7. Projects & Tasks Workflow
    proj = client.post(
        "/api/projects",
        json={"name": "Biometric Rollout", "code": "PRJ-1", "start_date": today.isoformat(), "status": "active", "priority": "high"},
        headers=_auth(token_a_admin),
    )
    assert proj.status_code == 201
    proj_id = proj.json()["id"]

    task = client.post(
        "/api/tasks",
        json={"project_id": proj_id, "title": "Mount entrance camera", "assignee_id": emp_a_id, "priority": "high"},
        headers=_auth(token_a_admin),
    )
    assert task.status_code == 201
    task_id = task.json()["id"]

    # Employee can update status/progress but not title
    assert client.put(f"/api/tasks/{task_id}", json={"title": "Hacked"}, headers=_auth(token_a_emp)).status_code == 403
    assert client.put(f"/api/tasks/{task_id}", json={"status": "completed", "progress_percent": 100}, headers=_auth(token_a_emp)).status_code == 200
    assert client.post(f"/api/tasks/{task_id}/comments", json={"comment": "Camera tested OK"}, headers=_auth(token_a_emp)).status_code == 201

    # Project progress auto-updated to 100%
    a_projs = client.get("/api/projects", headers=_auth(token_a_admin)).json()
    assert a_projs[0]["progress_percent"] == 100

    # 8. Dashboards, Announcements & Reports (CSV + XLSX)
    assert client.get("/api/dashboards/admin", headers=_auth(token_a_admin)).status_code == 200
    assert client.get("/api/dashboards/hr", headers=_auth(token_a_hr)).status_code == 200
    assert client.get("/api/dashboards/pm", headers=_auth(token_a_admin)).status_code == 200
    assert client.get("/api/dashboards/employee", headers=_auth(token_a_emp)).status_code == 200

    assert client.post("/api/announcements", json={"title": "Townhall", "body": "Friday 3pm", "priority": "high"}, headers=_auth(token_a_hr)).status_code == 201
    assert len(client.get("/api/notifications", headers=_auth(token_a_emp)).json()) >= 1

    csv_resp = client.get("/api/reports/employees/export?format=csv", headers=_auth(token_a_hr))
    assert csv_resp.status_code == 200
    assert b"EMP-200" in csv_resp.content

    xlsx_resp = client.get("/api/reports/attendance/export?format=xlsx", headers=_auth(token_a_hr))
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"

    # Audit logs strictly scoped to Company A
    audits = client.get("/api/reports/audit/logs", headers=_auth(token_a_admin)).json()
    assert any(a["action"] == "security.face_identity_mismatch" for a in audits)

    # 9. Regression tests for senior-audit fixes
    # (a) Leave overlap prevention, cross-year guard & employee self-cancellation
    cross_start = date(date.today().year, 12, 31).isoformat()
    cross_end = date(date.today().year + 1, 1, 1).isoformat()
    assert client.post(
        "/api/leaves/requests",
        json={"leave_type_id": casual["id"], "start_date": cross_start, "end_date": cross_end, "reason": "NYE"},
        headers=_auth(token_a_emp),
    ).status_code == 400

    ov_start_d = date(date.today().year + 1, 1, 10)
    ov_end_d = date(date.today().year + 1, 1, 11)
    ov_start = ov_start_d.isoformat()
    ov_end = ov_end_d.isoformat()
    lr1 = client.post(
        "/api/leaves/requests",
        json={"leave_type_id": casual["id"], "start_date": ov_start, "end_date": ov_end, "reason": "Trip"},
        headers=_auth(token_a_emp),
    )
    assert lr1.status_code == 201
    lr_ov = client.post(
        "/api/leaves/requests",
        json={"leave_type_id": casual["id"], "start_date": ov_start, "end_date": ov_end, "reason": "Dup"},
        headers=_auth(token_a_emp),
    )
    assert lr_ov.status_code == 409
    assert client.post(f"/api/leaves/requests/{lr1.json()['id']}/cancel", headers=_auth(token_a_emp)).status_code == 200

    # (b) Payroll cannot be re-approved after approval
    assert client.post(f"/api/payroll/{eve_pr['id']}/approve", json={}, headers=_auth(token_a_hr)).status_code == 400

    # (c) Empty department filter must NOT leak other departments' attendance
    empty_dept = client.post("/api/departments", json={"name": "Empty Dept", "code": "EMP0"}, headers=_auth(token_a_admin)).json()
    rep_empty = client.get(f"/api/reports/attendance?department_id={empty_dept['id']}", headers=_auth(token_a_hr)).json()
    assert rep_empty["count"] == 0

    # (d) Task comment IDOR protection for unrelated employee
    other_emp = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-201",
            "full_name": "Oscar O'Brien",
            "email": "oscar@alpha-hrms.com",
            "department_id": dept_a_id,
            "joining_date": date.today().isoformat(),
            "role": "employee",
        },
        headers=_auth(token_a_hr),
    )
    assert other_emp.status_code == 201
    assert client.post("/api/auth/activate", json={"token": other_emp.json()["dev_activation_token"], "password": "Password@123"}).status_code == 200
    token_a_oscar = client.post("/api/auth/login", json={"email": "oscar@alpha-hrms.com", "password": "Password@123"}).json()["access_token"]
    assert client.get(f"/api/tasks/{task_id}/comments", headers=_auth(token_a_oscar)).status_code == 403
    assert client.post(f"/api/tasks/{task_id}/comments", json={"comment": "Snooping"}, headers=_auth(token_a_oscar)).status_code == 403

    # (e) CSV formula injection sanitization
    from app.services.export_service import build_csv_bytes
    csv_safe = build_csv_bytes(["Name"], [["=CMD|' /C calc'!A0"]]).decode("utf-8-sig")
    assert "'=CMD" in csv_safe

    # (f) ReportLab XML escaping for special characters in company name
    from app.services.pdf_service import generate_payslip_pdf
    escaped_pdf = generate_payslip_pdf({"company_name": "Smith & Sons <Ltd>", "period_label": "Jan 2026", "net_salary": 1000})
    assert escaped_pdf[:4] == b"%PDF"

    # (g) HR dashboard enriched KPIs & health check database field
    health = client.get("/api/health").json()
    assert health["database"] == "ok"
    hr_dash = client.get("/api/dashboards/hr", headers=_auth(token_a_hr)).json()
    assert "pending_corrections" in hr_dash["kpis"]
    assert "face_enrollment_rate_pct" in hr_dash["kpis"]
    assert "upcoming_leaves" in hr_dash

    # (h) HR/Admin notifications on onboarding + account activation + email diagnostics
    assert other_emp.json()["email_sent"] is False
    assert other_emp.json()["activation_link"] is not None
    hr_notifs = client.get("/api/notifications", headers=_auth(token_a_hr)).json()
    assert any("Oscar O'Brien" in n["title"] for n in hr_notifs)
    assert any("Account Activated: Oscar O'Brien" in n["title"] for n in hr_notifs)

    smtp_test = client.post("/api/company/test-email", headers=_auth(token_a_admin))
    assert smtp_test.status_code == 200
    assert smtp_test.json()["sent"] is False
    assert "error" in smtp_test.json()
    assert client.post("/api/company/test-email", headers=_auth(token_a_emp)).status_code == 403
