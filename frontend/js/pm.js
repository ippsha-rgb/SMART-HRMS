// Project Manager Dashboard Controller
(async () => {
  const user = await UI.requireAuth(["project_manager", "admin"]);
  if (!user) return;
  UI.initShellControls(user, () => CameraManager.stop());

  const content = document.getElementById("mainContent");
  let activeKey = "dashboard";

  const renderPMHome = async (c) => {
    c.innerHTML = UI.loadingHtml("Loading project analytics...");
    const data = await API.get("/api/dashboards/pm");
    const k = data.kpis;
    const tb = data.task_status_breakdown;

    c.innerHTML = `
      <div class="mb-3">
        <h4 class="fw-bold mb-0">Project Manager Dashboard</h4>
        <small class="text-muted">Monitor active projects, team allocation, task progress & overdue alerts.</small>
      </div>
      <div class="row g-3 mb-4">
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Active Projects</div><div class="kpi-value">${k.active_projects}</div></div><div class="kpi-icon bg-primary-subtle text-primary"><i class="bi bi-kanban"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Assigned Staff</div><div class="kpi-value">${k.assigned_employees}</div></div><div class="kpi-icon bg-info-subtle text-info"><i class="bi bi-people"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Total Tasks</div><div class="kpi-value">${k.total_tasks}</div></div><div class="kpi-icon bg-secondary-subtle text-dark"><i class="bi bi-list-task"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Completed</div><div class="kpi-value text-success">${k.completed_tasks}</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-check2-circle"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Pending</div><div class="kpi-value text-warning">${k.pending_tasks}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-hourglass-split"></i></div></div></div>
        <div class="col-6 col-md-4 col-xxl-2"><div class="kpi-card"><div><div class="kpi-label">Overdue</div><div class="kpi-value text-danger">${k.overdue_tasks}</div></div><div class="kpi-icon bg-danger-subtle text-danger"><i class="bi bi-exclamation-octagon"></i></div></div></div>
      </div>
      <div class="row g-3">
        <div class="col-lg-7">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Project Progress (%)</h6>
            <div class="chart-box"><canvas id="pmProjChart"></canvas></div>
          </div>
        </div>
        <div class="col-lg-5">
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Task Status Breakdown</h6>
            <div class="chart-box"><canvas id="pmTaskChart"></canvas></div>
          </div>
        </div>
      </div>`;

    Charts.lineOrBar(
      "pmProjChart",
      "bar",
      data.projects_progress.map((p) => p.name),
      [{ label: "Progress %", data: data.projects_progress.map((p) => p.progress), backgroundColor: ["#cf8b57", "#8f885a", "#d6922c", "#bca182", "#c6b223"], borderRadius: 8, maxBarThickness: 52 }],
      { scales: { y: { beginAtZero: true, max: 100 } } }
    );
    Charts.doughnut(
      "pmTaskChart",
      ["To Do", "In Progress", "In Review", "Completed"],
      [tb.todo, tb.in_progress, tb.in_review, tb.completed],
      ["#b9c0c7", "#cf8b57", "#d6922c", "#8f885a"]
    );
  };

  const routes = {
    dashboard: renderPMHome,
    projects: (c) => HRMSModules.renderProjects(c, user),
    tasks: (c) => HRMSModules.renderTasks(c, user),
    employees: (c) => HRMSModules.renderEmployees(c, user),
    attendance: (c) => HRMSModules.renderAttendance(c, user),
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
    UI.refreshUnreadBell();
  };

  window.AppNav = { go, reload: () => go(activeKey) };
  document.querySelectorAll(".sidebar-link[data-route]").forEach((btn) => {
    btn.onclick = () => go(btn.dataset.route);
  });
  go("dashboard");
})();
