# Smart HRMS — Final Project Report & User Documentation

## 1. Executive Summary
**Smart HRMS** is an AI-powered, multi-company SaaS Human Resource Management System engineered to unify employee lifecycle management, AI biometric attendance, leave tracking, payroll automation, PDF payslip generation, project/task management, notifications, and analytics in a single secure web application.

## 2. Architecture Overview
- **Presentation Layer:** Responsive HTML5, CSS3, Bootstrap 5, Bootstrap Icons, Chart.js, and modular vanilla JavaScript with WebRTC live camera integration.
- **Application Layer:** Python FastAPI REST API with Pydantic v2 validation, dependency-injected JWT authentication, RBAC permission checks, sliding-window rate limiting, and audit logging.
- **Data Layer:** MySQL 8.0 InnoDB database modeled via SQLAlchemy 2.0 ORM across 25 normalized tables with strict `company_id` tenant scoping.
- **Biometric AI Layer:** Real Exadel CompreFace REST API client (`app/services/compreface.py`) enforcing per-company API key isolation, company-namespaced subject identifiers (`cmp_{company_id}_emp_{employee_code}`), informed consent, in-memory image forwarding (zero raw biometric storage), revocation, and safe manual attendance fallback.

## 3. Role-Based User Guide

### A. Company Admin (`admin-dashboard.html`)
1. Register your company workspace at `/register-company.html`.
2. Open **Settings** → configure shift hours, grace period, currency, CompreFace URL, and your company's unique CompreFace Recognition Service API key.
3. Manage HR Manager, Project Manager, and Employee accounts under **User Accounts & RBAC**.
4. Monitor organization-wide KPIs, payroll summaries, project completion charts, and **Audit Logs**.

### B. HR Manager (`hr-dashboard.html`)
Sidebar options:
1. **Dashboard** — Daily attendance counts, late arrivals, pending leaves, department chart, and face enrollment donut chart.
2. **Employee Management** — Search, filter, edit, deactivate employees, resend invitations, and manage departments/designations.
3. **Add Employee** — Complete onboarding biodata + optional initial salary structure; automatically generates an invitation/activation link.
4. **Attendance** — Monitor history, add manual HR entries, and approve/reject attendance correction and face-fallback requests.
5. **Face Registration Status** — Track `Not Registered`, `Pending`, `Registered`, `Verification Failed`, and `Revoked` statuses; toggle HR authorization, reset, or permanently revoke biometrics.
6. **Leave Management** — Manage leave types and approve/reject employee leave requests.
7. **Payroll** — Configure salary structures, process monthly attendance-linked payroll, approve runs, mark paid, and download PDF payslips.
8. **Project Management** — View company projects and member allocations.
9. **Reports** — Preview and download CSV or Excel (`.xlsx`) reports across modules.
10. **Notifications** — View inbox and publish role-targeted company announcements.
11. **Settings** — Manage attendance policies and account password.

### C. Project Manager (`pm-dashboard.html`)
- Create and manage projects, assign team members, allocate prioritized tasks, track progress percentages, comment on tasks, monitor overdue items, and review team availability.

### D. Employee (`employee-dashboard.html`)
- Activate account via HR invitation link → log in → open **Face Registration** → accept informed biometric consent → enroll face once using live camera.
- Use **Attendance** daily for live-camera Check-in / Check-out (or submit a **Correction / Fallback Request** if camera/API is unavailable).
- Apply for leaves and view balances, download approved PDF payslips, update assigned task statuses/progress, post task comments, and update contact details.

## 4. Security & Privacy Controls
- Passwords hashed with `bcrypt` (cost factor 12).
- Short-lived signed JWT tokens carrying `user_id`, `company_id`, and `roles`; verified against database state on every request.
- Per-company CompreFace API keys encrypted at rest using Fernet (SHA-256 derived key from `SETTINGS_ENCRYPTION_KEY`) and masked in API responses.
- SQL injection protection via SQLAlchemy ORM parameterized queries.
- Strict backend RBAC and cross-company tenant checks on every protected route.
- Sliding-window rate limiting on login, registration, activation, password reset, and biometric endpoints.
- Profile photos are stored separately from biometric face enrollment.
