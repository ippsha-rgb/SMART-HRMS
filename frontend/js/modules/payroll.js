// Payroll & Downloadable PDF Payslips Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderPayroll = async function (container, user) {
  const isHR = user.roles.includes("admin") || user.roles.includes("hr_manager");
  container.innerHTML = UI.loadingHtml("Loading payroll records...");
  const payrollRows = await API.get("/api/payroll");
  const structures = isHR ? await API.get("/api/payroll/structures") : [];
  const now = new Date();

  const totalGross = payrollRows.reduce((a, p) => a + Number(p.gross_salary || 0), 0);
  const totalDed = payrollRows.reduce((a, p) => a + Number(p.total_deductions || 0), 0);
  const totalNet = payrollRows.reduce((a, p) => a + Number(p.net_salary || 0), 0);
  const pendingCount = payrollRows.filter((p) => p.status === "pending_approval").length;
  const currency = (payrollRows[0] && payrollRows[0].currency) || (structures[0] && structures[0].currency) || "USD";

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">${isHR ? "Payroll Management" : "My Salary & Payslips"}</h4>
        <small class="text-muted">Attendance-linked monthly payroll processing, approvals, and downloadable PDF payslips.</small>
      </div>
      ${isHR ? `
        <div class="d-flex gap-2">
          <button class="btn btn-outline-secondary btn-sm" id="btnEditSalaryStruct"><i class="bi bi-sliders me-1"></i>Salary Structures</button>
          <button class="btn btn-primary btn-sm" id="btnGeneratePayroll"><i class="bi bi-calculator me-1"></i>Process Monthly Payroll</button>
        </div>` : ""}
    </div>

    ${payrollRows.length ? `
      <div class="row g-3 mb-3">
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Total Gross</div><div class="kpi-value fs-5">${UI.fmtMoney(totalGross, currency)}</div></div><div class="kpi-icon bg-primary-subtle text-primary"><i class="bi bi-cash-stack"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Total Deductions</div><div class="kpi-value fs-5 text-danger">${UI.fmtMoney(totalDed, currency)}</div></div><div class="kpi-icon bg-danger-subtle text-danger"><i class="bi bi-dash-circle"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Net Payable</div><div class="kpi-value fs-5 text-success">${UI.fmtMoney(totalNet, currency)}</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-wallet2"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Pending Approval</div><div class="kpi-value text-warning">${pendingCount}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-hourglass-split"></i></div></div></div>
      </div>` : ""}

    <div class="surface-card mb-4 overflow-hidden">
      <div class="p-3 border-bottom d-flex justify-content-between align-items-center">
        <h6 class="fw-bold mb-0">${isHR ? "Payroll Runs & Payslips" : "Approved Payslips"}</h6>
        <span class="badge bg-light text-dark">${payrollRows.length} records</span>
      </div>
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              <th>Period</th>
              ${isHR ? "<th>Employee</th>" : ""}
              <th>Present / Days</th>
              <th>Gross</th>
              <th>Deductions</th>
              <th>Net Salary</th>
              <th>Status</th>
              <th class="text-end">Actions</th>
            </tr>
          </thead>
          <tbody id="payrollBody"></tbody>
        </table>
      </div>
      <div id="payrollPager"></div>
    </div>

    ${isHR ? `
      <div class="surface-card overflow-hidden">
        <div class="p-3 border-bottom"><h6 class="fw-bold mb-0">Configured Salary Structures (${structures.length})</h6></div>
        <div class="table-responsive">
          <table class="table table-hover table-hrms mb-0">
            <thead>
              <tr><th>Employee</th><th>Basic</th><th>Allowances</th><th>Tax/PF Ded.</th><th>OT Rate/hr</th><th>Effective</th></tr>
            </thead>
            <tbody>
              ${structures.length ? structures.map((s) => `
                <tr>
                  <td><strong>${UI.esc(s.employee_name)}</strong> <code class="small">${UI.esc(s.employee_code)}</code></td>
                  <td>${UI.fmtMoney(s.basic_salary, s.currency)}</td>
                  <td>${UI.fmtMoney(s.hra_allowance + s.transport_allowance + s.other_allowances, s.currency)}</td>
                  <td>${UI.fmtMoney(s.tax_deduction + s.pf_deduction + s.other_deductions, s.currency)}</td>
                  <td>${UI.fmtMoney(s.overtime_hourly_rate, s.currency)}</td>
                  <td class="small">${UI.esc(s.effective_from)}</td>
                </tr>`).join("") : `<tr><td colspan="6"><div class="empty-state py-3">No salary structures configured yet.</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>` : ""}`;

  UI.paginate({
    rows: payrollRows,
    pagerEl: document.getElementById("payrollPager"),
    pageSize: 10,
    onRender: (slice) => {
      const tbody = document.getElementById("payrollBody");
      if (!slice.length) {
        tbody.innerHTML = `<tr><td colspan="8"><div class="empty-state"><i class="bi bi-wallet2"></i>No payroll records available yet.</div></td></tr>`;
        return;
      }
      tbody.innerHTML = slice.map((p) => `
        <tr>
          <td class="fw-semibold">${UI.esc(p.period_label)}</td>
          ${isHR ? `<td><strong>${UI.esc(p.employee_name || "")}</strong> <code class="small">${UI.esc(p.employee_code || "")}</code></td>` : ""}
          <td class="small">${p.present_days} / ${p.working_days} <span class="text-muted">(OT ${p.overtime_hours}h)</span></td>
          <td>${UI.fmtMoney(p.gross_salary, p.currency)}</td>
          <td class="text-danger">${UI.fmtMoney(p.total_deductions, p.currency)}</td>
          <td class="fw-bold text-success">${UI.fmtMoney(p.net_salary, p.currency)}</td>
          <td>${UI.statusBadge(p.status)}</td>
          <td class="text-end text-nowrap">
            ${isHR && p.status === "pending_approval" ? `<button class="btn btn-sm btn-success me-1" onclick="HRMSModules.approvePayroll(${p.id})">Approve</button>` : ""}
            ${isHR && p.status === "approved" ? `<button class="btn btn-sm btn-outline-success me-1" onclick="HRMSModules.markPayrollPaid(${p.id})">Mark Paid</button>` : ""}
            <button class="btn btn-sm btn-outline-primary" onclick="HRMSModules.downloadPayslip(${p.id})"><i class="bi bi-file-earmark-pdf me-1"></i>PDF</button>
          </td>
        </tr>`).join("");
    },
  });

  const genBtn = document.getElementById("btnGeneratePayroll");
  if (genBtn) {
    genBtn.onclick = () => {
      UI.showModal("Process Monthly Payroll", `
        <form id="genPayrollForm" class="row g-3">
          <div class="col-6">
            <label class="form-label small">Month</label>
            <input type="number" min="1" max="12" class="form-control" name="pay_month" value="${now.getMonth() + 1}" required>
          </div>
          <div class="col-6">
            <label class="form-label small">Year</label>
            <input type="number" min="2020" max="2100" class="form-control" name="pay_year" value="${now.getFullYear()}" required>
          </div>
          <div class="col-12">
            <label class="form-label small">Working Days (optional override)</label>
            <input type="number" min="1" max="31" class="form-control" name="working_days_override" placeholder="Uses company policy default (22)">
          </div>
          <div class="col-12 text-end">
            <button type="submit" class="btn btn-primary">Generate Draft Payroll</button>
          </div>
        </form>`);
      document.getElementById("genPayrollForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          const body = {
            pay_month: Number(fd.get("pay_month")),
            pay_year: Number(fd.get("pay_year")),
          };
          if (fd.get("working_days_override")) body.working_days_override = Number(fd.get("working_days_override"));
          const res = await API.post("/api/payroll/generate", body);
          UI.toast(`Generated ${res.generated_count} payroll record(s). Skipped: ${res.skipped.length}`);
          UI.closeModal();
          window.AppNav && window.AppNav.reload();
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }

  const structBtn = document.getElementById("btnEditSalaryStruct");
  if (structBtn) {
    structBtn.onclick = async () => {
      const emps = await API.get("/api/employees");
      const today = new Date().toISOString().slice(0, 10);
      UI.showModal("Set Employee Salary Structure", `
        <form id="salStructForm" class="row g-3">
          <div class="col-12">
            <label class="form-label small">Employee</label>
            <select class="form-select" name="employee_id" required>
              ${emps.map((e) => `<option value="${e.id}">${UI.esc(e.full_name)} (${UI.esc(e.employee_code)})</option>`).join("")}
            </select>
          </div>
          <div class="col-md-4"><label class="form-label small">Basic Salary *</label><input type="number" step="0.01" min="0" class="form-control" name="basic_salary" required></div>
          <div class="col-md-4"><label class="form-label small">HRA Allowance</label><input type="number" step="0.01" min="0" class="form-control" name="hra_allowance" value="0"></div>
          <div class="col-md-4"><label class="form-label small">Transport Allowance</label><input type="number" step="0.01" min="0" class="form-control" name="transport_allowance" value="0"></div>
          <div class="col-md-4"><label class="form-label small">Other Allowances</label><input type="number" step="0.01" min="0" class="form-control" name="other_allowances" value="0"></div>
          <div class="col-md-4"><label class="form-label small">Tax Deduction</label><input type="number" step="0.01" min="0" class="form-control" name="tax_deduction" value="0"></div>
          <div class="col-md-4"><label class="form-label small">PF Deduction</label><input type="number" step="0.01" min="0" class="form-control" name="pf_deduction" value="0"></div>
          <div class="col-md-4"><label class="form-label small">Other Deductions</label><input type="number" step="0.01" min="0" class="form-control" name="other_deductions" value="0"></div>
          <div class="col-md-4"><label class="form-label small">Overtime Rate/hr</label><input type="number" step="0.01" min="0" class="form-control" name="overtime_hourly_rate" value="0"></div>
          <div class="col-md-4"><label class="form-label small">Effective From</label><input type="date" class="form-control" name="effective_from" value="${today}" required></div>
          <div class="col-12"><div class="p-2 px-3 bg-light rounded-3 small d-flex flex-wrap gap-4" id="salModalPreview"></div></div>
          <div class="col-12 text-end"><button type="submit" class="btn btn-primary">Save Structure</button></div>
        </form>`, "modal-lg");
      const salForm = document.getElementById("salStructForm");
      const structByEmp = Object.fromEntries(structures.map((st) => [st.employee_id, st]));
      const fillForEmp = (empId) => {
        const cur = structByEmp[Number(empId)];
        ["basic_salary","hra_allowance","transport_allowance","other_allowances","tax_deduction","pf_deduction","other_deductions","overtime_hourly_rate"].forEach((k) => {
          salForm.querySelector(`[name="${k}"]`).value = cur ? cur[k] : (k === "basic_salary" ? "" : 0);
        });
        salForm.querySelector('[name="effective_from"]').value = cur ? cur.effective_from : today;
        updateModalNet();
      };
      const updateModalNet = () => {
        const n = (k) => Number(salForm.querySelector(`[name="${k}"]`).value || 0);
        const gross = n("basic_salary") + n("hra_allowance") + n("transport_allowance") + n("other_allowances");
        const ded = n("tax_deduction") + n("pf_deduction") + n("other_deductions");
        document.getElementById("salModalPreview").innerHTML = `<span>Gross: <strong>${gross.toFixed(2)}</strong></span><span>Deductions: <strong>${ded.toFixed(2)}</strong></span><span class="text-success">Est. Net: <strong>${Math.max(0, gross - ded).toFixed(2)}</strong></span>`;
      };
      salForm.querySelector('[name="employee_id"]').onchange = (ev) => fillForEmp(ev.target.value);
      salForm.querySelectorAll('input[type="number"]').forEach((inp) => inp.addEventListener("input", updateModalNet));
      if (emps.length) fillForEmp(emps[0].id);

      salForm.onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          await API.post("/api/payroll/structures", {
            employee_id: Number(fd.get("employee_id")),
            basic_salary: Number(fd.get("basic_salary")),
            hra_allowance: Number(fd.get("hra_allowance") || 0),
            transport_allowance: Number(fd.get("transport_allowance") || 0),
            other_allowances: Number(fd.get("other_allowances") || 0),
            tax_deduction: Number(fd.get("tax_deduction") || 0),
            pf_deduction: Number(fd.get("pf_deduction") || 0),
            other_deductions: Number(fd.get("other_deductions") || 0),
            overtime_hourly_rate: Number(fd.get("overtime_hourly_rate") || 0),
            effective_from: fd.get("effective_from"),
          });
          UI.toast("Salary structure saved.");
          UI.closeModal();
          window.AppNav && window.AppNav.reload();
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }
};

HRMSModules.approvePayroll = async function (id) {
  try {
    await API.post(`/api/payroll/${id}/approve`, { notes: "Approved via HRMS portal" });
    UI.toast("Payroll approved & payslip generated.");
    window.AppNav && window.AppNav.reload();
  } catch (e) { UI.toast(e.message, "danger"); }
};

HRMSModules.markPayrollPaid = async function (id) {
  try {
    await API.post(`/api/payroll/${id}/mark-paid`);
    UI.toast("Payroll marked as paid.");
    window.AppNav && window.AppNav.reload();
  } catch (e) { UI.toast(e.message, "danger"); }
};

HRMSModules.downloadPayslip = async function (payrollId) {
  try {
    await API.download(`/api/payroll/payslips/${payrollId}/pdf`, `payslip_${payrollId}.pdf`);
  } catch (e) { UI.toast(e.message, "danger"); }
};
