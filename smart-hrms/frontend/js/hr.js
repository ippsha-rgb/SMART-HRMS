// HR Manager Dashboard Controller
// Exact 11 sidebar navigation routes:
// 1. Dashboard, 2. Employee Management, 3. Add Employee, 4. Attendance,
// 5. Face Registration Status, 6. Leave Management, 7. Payroll,
// 8. Project Management, 9. Reports, 10. Notifications, 11. Settings
(async () => {
  const user = await UI.requireAuth(["hr_manager", "admin"]);
  if (!user) return;
  UI.initShellControls(user, () => CameraManager.stop());

  const content = document.getElementById("mainContent");
  let activeKey = "dashboard";

  const renderHRHome = async (c) => {
    c.innerHTML = UI.loadingHtml("Loading HR Manager dashboard...");
    const data = await API.get("/api/dashboards/hr");
    const k = data.kpis;
    const f = data.face_summary;

    c.innerHTML = `
      <div class="d-flex flex-wrap justify-content-between align-items-center mb-3 gap-2">
        <div>
          <h4 class="fw-bold mb-0">HR Manager Dashboard</h4>
          <small class="text-muted">Live workforce metrics, attendance, leave requests & biometric enrollment status.</small>
        </div>
        <div class="d-flex gap-2">
          <button class="btn btn-primary btn-sm" onclick="window.AppNav.go('add-employee')"><i class="bi bi-person-plus me-1"></i>Add Employee</button>
          <button class="btn btn-outline-primary btn-sm" onclick="window.AppNav.go('face-status')"><i class="bi bi-camera me-1"></i>Face Status</button>
        </div>
      </div>

      <div class="row g-3 mb-4">
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Employees</div><div class="kpi-value">${k.total_employees}</div></div><div class="kpi-icon bg-primary-subtle text-primary"><i class="bi bi-people"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Present</div><div class="kpi-value text-success">${k.present_today}</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-person-check"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Late</div><div class="kpi-value text-warning">${k.late_today}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-clock-history"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Absent</div><div class="kpi-value text-danger">${k.absent_today}</div></div><div class="kpi-icon bg-danger-subtle text-danger"><i class="bi bi-person-x"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">On Leave</div><div class="kpi-value text-info">${k.on_leave_today}</div></div><div class="kpi-icon bg-info-subtle text-info"><i class="bi bi-calendar2-week"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Pending Leaves</div><div class="kpi-value text-warning">${k.pending_leaves}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-hourglass-split"></i></div></div></div>
      </div>

      <div class="row g-3 mb-4">
        <div class="col-lg-8">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Attendance Trend (Last 14 Days)</h6>
            <div class="chart-box"><canvas id="hrAttChart"></canvas></div>
          </div>
        </div>
        <div class="col-lg-4">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Face Registration Breakdown</h6>
            <div class="chart-box"><canvas id="hrFaceChart"></canvas></div>
          </div>
        </div>
      </div>

      <div class="row g-3">
        <div class="col-lg-5">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Department Distribution</h6>
            <div class="chart-box"><canvas id="hrDeptChart"></canvas></div>
          </div>
        </div>
        <div class="col-lg-7">
          <div class="surface-card p-3 h-100">
            <h6 class="fw-bold mb-3">Recent Employee Activity</h6>
            <div class="table-responsive">
              <table class="table table-sm table-hrms mb-0">
                <thead><tr><th>ID</th><th>Name</th><th>Department</th><th>Joined</th><th>Status</th></tr></thead>
                <tbody>
                  ${data.recent_employees.map((e) => `
                    <tr>
                      <td><code>${UI.esc(e.employee_code)}</code></td>
                      <td class="fw-semibold">${UI.esc(e.full_name)}</td>
                      <td>${UI.esc(e.department_name)}</td>
                      <td class="small">${UI.esc(e.joining_date || "-")}</td>
                      <td>${UI.statusBadge(e.employment_status)}</td>
                    </tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>`;

    Charts.lineOrBar(
      "hrAttChart",
      "line",
      data.attendance_trend.map((t) => t.label),
      [
        { label: "Present", data: data.attendance_trend.map((t) => t.present), borderColor: "#8f885a", backgroundColor: "rgba(143,136,90,0.16)", tension: 0.35, fill: true },
        { label: "Late", data: data.attendance_trend.map((t) => t.late), borderColor: "#d6922c", tension: 0.35 },
        { label: "On Leave", data: data.attendance_trend.map((t) => t.on_leave), borderColor: "#c6b223", tension: 0.35 },
      ]
    );
    Charts.doughnut(
      "hrFaceChart",
      ["Registered", "Pending", "Not Registered", "Failed", "Revoked"],
      [f.registered, f.pending, f.not_registered, f.verification_failed, f.revoked],
      ["#8f885a", "#c6b223", "#b9c0c7", "#cf8b57", "#8a4b2b"]
    );
    Charts.lineOrBar(
      "hrDeptChart",
      "bar",
      data.department_distribution.map((d) => d.name),
      [{ label: "Employees", data: data.department_distribution.map((d) => d.count), backgroundColor: ["#cf8b57", "#8f885a", "#d6922c", "#bca182", "#c6b223", "#b9c0c7"], borderRadius: 8, maxBarThickness: 48 }]
    );
  };

  const routes = {
    dashboard: renderHRHome,
    employees: (c) => HRMSModules.renderEmployees(c, user),
    "add-employee": (c) => HRMSModules.renderAddEmployee(c, user),
    attendance: (c) => HRMSModules.renderAttendance(c, user),
    "face-status": (c) => HRMSModules.renderFaceStatus(c, user),
    leaves: (c) => HRMSModules.renderLeaves(c, user),
    payroll: (c) => HRMSModules.renderPayroll(c, user),
    projects: (c) => HRMSModules.renderProjects(c, user),
    tasks: (c) => HRMSModules.renderTasks(c, user),
    reports: (c) => HRMSModules.renderReports(c, user),
    notifications: (c) => HRMSModules.renderNotifications(c, user),
    settings: (c) => HRMSModules.renderSettings(c, user),
  };

  const go = async (key) => {
    CameraManager.stop();
    activeKey = routes[key] ? key : "dashboard";
    document.querySelectorAll(".sidebar-link[data-route]").forEach((el) => {
      el.classList.toggle("active", el.dataset.route === activeKey);
    });
    document.body.classList.remove("sidebar-open");
    try { await routes[activeKey](content); }
    catch (e) { UI.toast(e.message, "danger"); content.innerHTML = `<div class="alert alert-danger">${UI.esc(e.message)}</div>`; }
  };

  window.AppNav = { go, reload: () => go(activeKey) };
  document.querySelectorAll(".sidebar-link[data-route]").forEach((btn) => {
    btn.onclick = () => go(btn.dataset.route);
  });
  go("dashboard");
})();
