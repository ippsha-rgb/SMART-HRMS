// Admin Dashboard Controller
(async () => {
  const user = await UI.requireAuth(["admin"]);
  if (!user) return;
  UI.initShellControls(user, () => CameraManager.stop());

  const content = document.getElementById("mainContent");
  let activeKey = "dashboard";

  const renderAdminHome = async (c) => {
    c.innerHTML = UI.loadingHtml("Loading admin analytics...");
    const data = await API.get("/api/dashboards/admin");
    const k = data.kpis;
    c.innerHTML = `
      <div class="mb-3">
        <h4 class="fw-bold mb-0">Admin Dashboard</h4>
        <small class="text-muted">Organization overview for ${UI.esc(user.company_name)} (${UI.esc(user.company_code)})</small>
      </div>
      <div class="row g-3 mb-4">
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Total Employees</div><div class="kpi-value">${k.total_employees}</div></div><div class="kpi-icon bg-primary-subtle text-primary"><i class="bi bi-people"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Departments</div><div class="kpi-value">${k.total_departments}</div></div><div class="kpi-icon bg-info-subtle text-info"><i class="bi bi-diagram-3"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Present Today</div><div class="kpi-value text-success">${k.present_today}</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-person-check"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Absent Today</div><div class="kpi-value text-danger">${k.absent_today}</div></div><div class="kpi-icon bg-danger-subtle text-danger"><i class="bi bi-person-x"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Pending Leaves</div><div class="kpi-value text-warning">${k.pending_leaves}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-calendar-event"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Active Projects</div><div class="kpi-value">${k.active_projects}</div></div><div class="kpi-icon bg-primary-subtle text-primary"><i class="bi bi-kanban"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Project Completion</div><div class="kpi-value">${k.project_completion_avg}%</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-graph-up-arrow"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Payroll This Month</div><div class="kpi-value fs-5">${UI.fmtMoney(k.payroll_this_month, k.currency)}</div></div><div class="kpi-icon bg-dark-subtle text-dark"><i class="bi bi-wallet2"></i></div></div></div>
      </div>

      <div class="surface-card p-3 mb-4">
        <div class="row g-2">
          <div class="col-sm-6 col-xl-3"><button type="button" class="action-tile" onclick="window.AppNav.go('leaves')"><div><div class="small fw-semibold">Pending Leaves</div><div class="text-muted" style="font-size:0.74rem">Awaiting decision</div></div><span class="badge ${k.pending_leaves ? "bg-warning text-dark" : "badge-soft-success"} rounded-pill">${k.pending_leaves}</span></button></div>
          <div class="col-sm-6 col-xl-3"><button type="button" class="action-tile" onclick="window.AppNav.go('attendance')"><div><div class="small fw-semibold">Pending Corrections</div><div class="text-muted" style="font-size:0.74rem">Attendance overrides</div></div><span class="badge ${(k.pending_corrections || 0) ? "bg-warning text-dark" : "badge-soft-success"} rounded-pill">${k.pending_corrections || 0}</span></button></div>
          <div class="col-sm-6 col-xl-3"><button type="button" class="action-tile" onclick="window.AppNav.go('employees')"><div><div class="small fw-semibold">Pending Activations</div><div class="text-muted" style="font-size:0.74rem">Invited users</div></div><span class="badge ${(k.pending_activations || 0) ? "bg-primary" : "badge-soft-success"} rounded-pill">${k.pending_activations || 0}</span></button></div>
          <div class="col-sm-6 col-xl-3"><button type="button" class="action-tile" onclick="window.AppNav.go('face-status')"><div><div class="small fw-semibold">Face Enrollment Rate</div><div class="text-muted" style="font-size:0.74rem">Biometric readiness</div></div><span class="badge badge-soft-info rounded-pill">${k.face_enrollment_rate_pct ?? 0}%</span></button></div>
        </div>
      </div>

      <div class="row g-3 mb-4">
        <div class="col-lg-8">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Attendance Trend (Last 14 Days)</h6>
            <div class="chart-box"><canvas id="adminAttChart"></canvas></div>
          </div>
        </div>
        <div class="col-lg-4">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Project Status Breakdown</h6>
            <div class="chart-box"><canvas id="adminProjChart"></canvas></div>
          </div>
        </div>
      </div>

      <div class="row g-3">
        <div class="col-lg-6">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Department Distribution</h6>
            <div class="chart-box"><canvas id="adminDeptChart"></canvas></div>
          </div>
        </div>
        <div class="col-lg-6">
          <div class="surface-card p-3 h-100">
            <h6 class="fw-bold mb-3">Recent Security & Audit Events</h6>
            <div class="list-group list-group-flush small">
              ${data.recent_activity.length ? data.recent_activity.map((a) => `
                <div class="list-group-item px-0 d-flex justify-content-between">
                  <span><code>${UI.esc(a.action)}</code> <span class="text-muted">(${UI.esc(a.entity_type)})</span></span>
                  <span class="text-muted">${UI.fmtDateTime(a.created_at)}</span>
                </div>`).join("") : `<div class="text-muted">No recent audit logs.</div>`}
            </div>
          </div>
        </div>
      </div>`;

    Charts.lineOrBar(
      "adminAttChart",
      "line",
      data.attendance_trend.map((t) => t.label),
      [
        { label: "Present", data: data.attendance_trend.map((t) => t.present), borderColor: "#8f885a", backgroundColor: "rgba(143,136,90,0.16)", tension: 0.35, fill: true },
        { label: "Late", data: data.attendance_trend.map((t) => t.late), borderColor: "#d6922c", backgroundColor: "rgba(214,146,44,0.12)", tension: 0.35 },
        { label: "On Leave", data: data.attendance_trend.map((t) => t.on_leave), borderColor: "#c6b223", tension: 0.35 },
      ]
    );
    Charts.doughnut(
      "adminProjChart",
      ["Planning", "Active", "On Hold", "Completed"],
      [data.project_statuses.planning, data.project_statuses.active, data.project_statuses.on_hold, data.project_statuses.completed],
      ["#b9c0c7", "#cf8b57", "#d6922c", "#8f885a"]
    );
    Charts.lineOrBar(
      "adminDeptChart",
      "bar",
      data.department_distribution.map((d) => d.name),
      [{ label: "Employees", data: data.department_distribution.map((d) => d.count), backgroundColor: ["#cf8b57", "#8f885a", "#d6922c", "#bca182", "#c6b223", "#b9c0c7"], borderRadius: 8, maxBarThickness: 48 }]
    );
  };

  const renderAuditLogs = async (c) => {
    c.innerHTML = UI.loadingHtml("Loading audit logs...");
    const logs = await API.get("/api/reports/audit/logs?limit=150");
    c.innerHTML = `
      <h4 class="fw-bold mb-3">Security Audit Logs</h4>
      <div class="surface-card overflow-hidden">
        <div class="table-responsive">
          <table class="table table-sm table-hover table-hrms mb-0">
            <thead><tr><th>Timestamp</th><th>Action</th><th>Entity</th><th>IP</th><th>Details</th></tr></thead>
            <tbody id="auditLogsBody"></tbody>
          </table>
        </div>
        <div id="auditLogsPager"></div>
      </div>`;
    UI.paginate({
      rows: logs,
      pagerEl: document.getElementById("auditLogsPager"),
      pageSize: 25,
      onRender: (slice) => {
        const tbody = document.getElementById("auditLogsBody");
        if (!slice.length) {
          tbody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-muted">No audit logs recorded yet.</td></tr>`;
          return;
        }
        tbody.innerHTML = slice.map((l) => `<tr>
          <td class="small text-nowrap">${UI.fmtDateTime(l.created_at)}</td>
          <td><code>${UI.esc(l.action)}</code></td>
          <td class="small">${UI.esc(l.entity_type)} #${UI.esc(l.entity_id || "-")}</td>
          <td class="small">${UI.esc(l.ip_address || "-")}</td>
          <td class="small text-muted">${UI.esc(JSON.stringify(l.details))}</td>
        </tr>`).join("");
      },
    });
  };

  const routes = {
    dashboard: renderAdminHome,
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
    audit: renderAuditLogs,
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
    UI.refreshUnreadBell();
  };

  window.AppNav = { go, reload: () => go(activeKey) };
  document.querySelectorAll(".sidebar-link[data-route]").forEach((btn) => {
    btn.onclick = () => go(btn.dataset.route);
  });
  go("dashboard");
})();
