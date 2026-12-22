// Reports & CSV/Excel Export Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderReports = async function (container, user) {
  const isAdminOrHR = user.roles.includes("admin") || user.roles.includes("hr_manager");
  const depts = await API.get("/api/departments");
  const reportOptions = [
    { key: "employees", label: "Employee Information" },
    { key: "attendance", label: "Daily & Monthly Attendance" },
    { key: "late_absent", label: "Late Arrivals & Absenteeism" },
    { key: "leaves", label: "Leave Records" },
    ...(isAdminOrHR ? [{ key: "payroll", label: "Payroll Summary" }] : []),
    { key: "projects", label: "Project Progress" },
    { key: "tasks", label: "Task Completion" },
  ];

  container.innerHTML = `
    <div class="mb-3">
      <h4 class="fw-bold mb-0">Reports & Exports</h4>
      <small class="text-muted">Filter live company records and export to CSV or Excel (.xlsx).</small>
    </div>

    <div class="surface-card p-3 mb-3">
      <div class="row g-2 align-items-end">
        <div class="col-md-3">
          <label class="form-label small text-muted mb-1">Report Type</label>
          <select id="repType" class="form-select form-select-sm">
            ${reportOptions.map((o) => `<option value="${o.key}">${o.label}</option>`).join("")}
          </select>
        </div>
        <div class="col-md-2">
          <label class="form-label small text-muted mb-1">Start Date</label>
          <input type="date" id="repStart" class="form-control form-control-sm">
        </div>
        <div class="col-md-2">
          <label class="form-label small text-muted mb-1">End Date</label>
          <input type="date" id="repEnd" class="form-control form-control-sm">
        </div>
        <div class="col-md-2">
          <label class="form-label small text-muted mb-1">Department</label>
          <select id="repDept" class="form-select form-select-sm">
            <option value="">All</option>
            ${depts.map((d) => `<option value="${d.id}">${UI.esc(d.name)}</option>`).join("")}
          </select>
        </div>
        <div class="col-md-3 d-flex gap-2">
          <button class="btn btn-primary btn-sm flex-grow-1" id="btnPreviewRep"><i class="bi bi-eye me-1"></i>Preview</button>
          <button class="btn btn-outline-success btn-sm" id="btnExpCsv" title="Export CSV">CSV</button>
          <button class="btn btn-outline-primary btn-sm" id="btnExpXlsx" title="Export Excel">XLSX</button>
        </div>
      </div>
    </div>

    <div id="repResult" class="surface-card overflow-hidden">
      <div class="empty-state"><i class="bi bi-file-earmark-spreadsheet"></i>Select filters and click Preview to load report data.</div>
    </div>`;

  const buildQuery = () => {
    const params = new URLSearchParams();
    const s = document.getElementById("repStart").value;
    const e = document.getElementById("repEnd").value;
    const d = document.getElementById("repDept").value;
    if (s) params.set("start_date", s);
    if (e) params.set("end_date", e);
    if (d) params.set("department_id", d);
    return params.toString();
  };

  const loadPreview = async () => {
    const type = document.getElementById("repType").value;
    const qs = buildQuery();
    const box = document.getElementById("repResult");
    box.innerHTML = UI.loadingHtml("Generating preview...");
    try {
      const data = await API.get(`/api/reports/${type}${qs ? "?" + qs : ""}`);
      box.innerHTML = `
        <div class="p-3 border-bottom d-flex justify-content-between align-items-center">
          <h6 class="fw-bold mb-0">${UI.esc(data.title)}</h6>
          <span class="badge bg-light text-dark">${data.count} rows</span>
        </div>
        <div class="table-responsive">
          <table class="table table-sm table-hover table-hrms mb-0">
            <thead><tr>${data.headers.map((h) => `<th>${UI.esc(h)}</th>`).join("")}</tr></thead>
            <tbody>
              ${data.rows.length ? data.rows.map((r) => `<tr>${r.map((c) => `<td class="small">${UI.esc(c)}</td>`).join("")}</tr>`).join("") : `<tr><td colspan="${data.headers.length}" class="text-center py-4 text-muted">No rows found.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } catch (e) { UI.toast(e.message, "danger"); }
  };

  document.getElementById("btnPreviewRep").onclick = loadPreview;
  document.getElementById("btnExpCsv").onclick = () => {
    const type = document.getElementById("repType").value;
    const qs = buildQuery();
    API.download(`/api/reports/${type}/export?format=csv${qs ? "&" + qs : ""}`, `${type}.csv`).catch((e) => UI.toast(e.message, "danger"));
  };
  document.getElementById("btnExpXlsx").onclick = () => {
    const type = document.getElementById("repType").value;
    const qs = buildQuery();
    API.download(`/api/reports/${type}/export?format=xlsx${qs ? "&" + qs : ""}`, `${type}.xlsx`).catch((e) => UI.toast(e.message, "danger"));
  };

  loadPreview();
};
