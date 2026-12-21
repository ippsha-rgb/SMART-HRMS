# Smart HRMS — REST API Documentation

- **Base URL:** `http://127.0.0.1:8000`
- **Interactive OpenAPI / Swagger UI:** `/docs`
- **ReDoc UI:** `/redoc`
- **Authentication:** JWT Bearer Token (`Authorization: Bearer <access_token>`)
- **Multi-Company Isolation:** Every authenticated request is scoped to the `company_id` embedded in the verified JWT and cross-checked against the user's database record.

---

## 1. System

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | API health status and version |

---

## 2. Authentication & User Management (`/api/auth`)

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `POST` | `/api/auth/register-company` | Public | Create isolated company workspace, unique `company_code`, initial Admin user, default department/designation, and leave types |
| `POST` | `/api/auth/login` | Public | Authenticate active/activated user and return JWT + user profile |
| `POST` | `/api/auth/activate` | Public | Activate invited employee account using single-use token and set password |
| `POST` | `/api/auth/forgot-password` | Public | Request password reset link/token (rate-limited) |
| `POST` | `/api/auth/reset-password` | Public | Reset password with valid reset token |
| `POST` | `/api/auth/change-password` | Any | Change password for current authenticated user |
| `GET` | `/api/auth/me` | Any | Return current user, company info, roles, and permissions |
| `POST` | `/api/auth/logout` | Any | Log logout event to audit logs |
| `GET` | `/api/auth/users` | Admin | List all user accounts within the company |
| `POST` | `/api/auth/users` | Admin | Create HR Manager, Project Manager, Employee, or Admin account |
| `PATCH` | `/api/auth/users/{user_id}` | Admin | Update user name, role, or activation status |

---

## 3. Company Settings & Organization

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/company/settings` | Any | Read company policies (`compreface_api_key_masked` shown only to Admin/HR) |
| `PUT` | `/api/company/settings` | Admin, HR | Update working hours, shifts, grace period, currency, fallback policy. **Only Admin** can update `compreface_base_url` or `compreface_api_key` |
| `GET` | `/api/departments` | Any | List departments with active headcount |
| `POST` | `/api/departments` | Admin, HR | Create department |
| `PUT` | `/api/departments/{id}` | Admin, HR | Update department |
| `DELETE` | `/api/departments/{id}` | Admin, HR | Soft-deactivate department |
| `GET` | `/api/designations` | Any | List designations (optional `?department_id=`) |
| `POST` | `/api/designations` | Admin, HR | Create designation |
| `PUT` | `/api/designations/{id}` | Admin, HR | Update designation |

---

## 4. Employee Management (`/api/employees`)

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/employees/me` | Any | Current user's employee profile + face status |
| `PUT` | `/api/employees/me` | Any | Update permitted self-service contact fields (`phone`, `address`, `emergency_contact`) |
| `GET` | `/api/employees` | Admin, HR, PM | Search (`?search=`), filter (`?department_id=`, `?status=`), and sort employees |
| `GET` | `/api/employees/{id}` | Authorized | Full employee details (salary structure restricted to Admin/HR/self) |
| `POST` | `/api/employees` | Admin, HR | Create employee biodata, user account (pending activation), isolated face profile record, optional salary structure, leave balances, and activation link |
| `PUT` | `/api/employees/{id}` | Admin, HR | Update employee details and append employment history |
| `POST` | `/api/employees/{id}/deactivate` | Admin, HR | Deactivate employee while preserving historical records |
| `POST` | `/api/employees/{id}/resend-invitation` | Admin, HR | Regenerate and resend account activation token |
| `POST` | `/api/employees/{id}/profile-photo` | Admin, HR, Self | Upload profile photo (separate from biometric enrollment) |

---

## 5. AI Face Recognition — Exadel CompreFace (`/api/face`)

All biometric image bytes are forwarded directly in memory to the company's isolated CompreFace Recognition Service and **never stored** in Smart HRMS. Subject IDs are namespaced as `cmp_{company_id}_emp_{employee_code}`.

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/face/health` | Any | Check connectivity to company's CompreFace service |
| `GET` | `/api/face/my-status` | Any | Current employee's consent & enrollment status |
| `POST` | `/api/face/consent` | Any | Accept/withdraw informed biometric processing consent |
| `POST` | `/api/face/enroll` | Self / Admin / HR | One-time multipart image enrollment into CompreFace |
| `POST` | `/api/face/verify-checkin` | Any | Verify live face capture against CompreFace and record daily check-in |
| `POST` | `/api/face/verify-checkout` | Any | Verify live face capture against CompreFace and record daily check-out |
| `GET` | `/api/face/status` | Admin, HR | Face Registration Status table (`not_registered`, `pending`, `registered`, `verification_failed`, `revoked`) |
| `PATCH` | `/api/face/{employee_id}/authorization` | Admin, HR | Toggle HR authorization for enrollment |
| `POST` | `/api/face/{employee_id}/reset` | Admin, HR | Delete CompreFace subject and allow re-enrollment |
| `POST` | `/api/face/{employee_id}/revoke` | Admin, HR | Revoke consent and delete biometric embeddings from CompreFace |

---

## 6. Attendance (`/api/attendance`)

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/attendance/today` | Any | Today's check-in/out status and fallback flag |
| `GET` | `/api/attendance` | Any | Attendance history (Employees see only their own records) |
| `GET` | `/api/attendance/summary` | Admin, HR, PM | Monthly per-employee summary (`?month=&year=`) |
| `POST` | `/api/attendance/manual` | Admin, HR | Create/override manual attendance entry |
| `GET` | `/api/attendance/corrections` | Any | List correction / face-fallback requests |
| `POST` | `/api/attendance/corrections` | Any | Submit attendance correction or face fallback request |
| `POST` | `/api/attendance/corrections/{id}/review` | Admin, HR | Approve or reject correction request |

---

## 7. Leave Management (`/api/leaves`)

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/leaves/types` | Any | List active company leave types |
| `POST` | `/api/leaves/types` | Admin, HR | Create leave category |
| `GET` | `/api/leaves/balances` | Any | Get employee leave balances (`?year=`) |
| `GET` | `/api/leaves/requests` | Any | List leave requests (Employees see own) |
| `POST` | `/api/leaves/requests` | Any | Apply for leave (validates balance & updates pending days) |
| `POST` | `/api/leaves/requests/{id}/decide` | Admin, HR | Approve or reject request (approved leaves mark attendance `on_leave`) |
| `GET` | `/api/leaves/calendar` | Any | Approved leaves overlapping a given month/year |

---

## 8. Payroll & PDF Payslips (`/api/payroll`)

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/payroll/structures` | Admin, HR | List employee salary structures |
| `POST` | `/api/payroll/structures` | Admin, HR | Create/update employee salary structure |
| `POST` | `/api/payroll/generate` | Admin, HR | Generate attendance-linked monthly draft payroll |
| `GET` | `/api/payroll` | Any | List payroll runs (Employees see only own approved/paid payslips) |
| `POST` | `/api/payroll/{id}/approve` | Admin, HR | Approve payroll and generate numbered payslip |
| `POST` | `/api/payroll/{id}/mark-paid` | Admin, HR | Mark approved payroll as paid |
| `GET` | `/api/payroll/payslips/{payroll_id}/pdf` | Admin, HR, Owner | Download ReportLab-generated PDF payslip |

---

## 9. Projects & Tasks (`/api/projects`, `/api/tasks`)

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/projects` | Any | List projects (Employees see assigned projects) |
| `POST` | `/api/projects` | Admin, PM, HR | Create project |
| `PUT` | `/api/projects/{id}` | Admin, PM, HR | Update project |
| `POST` | `/api/projects/{id}/members` | Admin, PM, HR | Assign employee to project |
| `DELETE` | `/api/projects/{id}/members/{emp_id}` | Admin, PM, HR | Remove member |
| `GET` | `/api/tasks` | Any | List tasks (Employees see assigned tasks) |
| `POST` | `/api/tasks` | Admin, PM, HR | Create task and auto-recalculate project progress |
| `PUT` | `/api/tasks/{id}` | Authorized | Update task (Employees restricted to `status` and `progress_percent`) |
| `GET` | `/api/tasks/{id}/comments` | Any | List task comments |
| `POST` | `/api/tasks/{id}/comments` | Any | Add comment |

---

## 10. Dashboards, Notifications, Reports & Audit Logs

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| `GET` | `/api/dashboards/admin` | Admin | KPIs, trends, project statuses, audit activity |
| `GET` | `/api/dashboards/hr` | Admin, HR | Workforce KPIs, face status breakdown, attendance trends |
| `GET` | `/api/dashboards/pm` | Admin, PM, HR | Project progress, task status breakdown, overdue count |
| `GET` | `/api/dashboards/employee` | Any | Personal attendance, leave balance, tasks, notifications |
| `GET` | `/api/notifications` | Any | User inbox (`?unread_only=true`) |
| `POST` | `/api/notifications/{id}/read` | Any | Mark notification read |
| `POST` | `/api/notifications/read-all` | Any | Mark all notifications read |
| `GET` | `/api/announcements` | Any | Company announcements targeted by role |
| `POST` | `/api/announcements` | Admin, HR | Publish announcement and fan out notifications |
| `GET` | `/api/reports/{type}` | Admin, HR, PM | Preview report (`employees`, `attendance`, `late_absent`, `leaves`, `payroll`, `projects`, `tasks`) |
| `GET` | `/api/reports/{type}/export?format=csv\|xlsx` | Admin, HR, PM | Download CSV or Excel report (`payroll` restricted to Admin/HR) |
| `GET` | `/api/reports/audit/logs` | Admin | Company-scoped security & operation audit trail |
