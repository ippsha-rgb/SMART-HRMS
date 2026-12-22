// Employee Management & Add Employee Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderEmployees = async function (container, user) {
  container.innerHTML = UI.loadingHtml("Loading employee directory...");
  const [depts, emps] = await Promise.all([
    API.get("/api/departments"),
    API.get("/api/employees"),
  ]);
  const canManage = user.roles.includes("admin") || user.roles.includes("hr_manager");

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">Employee Directory</h4>
        <small class="text-muted">${emps.length} employees in ${UI.esc(user.company_name)}</small>
      </div>
      <div class="d-flex gap-2">
        ${canManage ? `<button class="btn btn-outline-success btn-sm" id="btnExportEmpsCsv"><i class="bi bi-download me-1"></i>CSV</button>` : ""}
        ${canManage ? `<button class="btn btn-outline-secondary btn-sm" id="btnManageDepts"><i class="bi bi-diagram-3 me-1"></i>Departments</button>` : ""}
        ${canManage ? `<button class="btn btn-primary btn-sm" id="btnQuickAddEmp"><i class="bi bi-person-plus me-1"></i>Add Employee</button>` : ""}
      </div>
    </div>

    <div class="surface-card p-3 mb-3">
      <div class="row g-2 align-items-end">
        <div class="col-md-5">
          <label class="form-label small text-muted mb-1">Search</label>
          <input type="text" id="empSearch" class="form-control form-control-sm" placeholder="Name, email, or employee ID...">
        </div>
        <div class="col-md-3">
          <label class="form-label small text-muted mb-1">Department</label>
          <select id="empDeptFilter" class="form-select form-select-sm">
            <option value="">All Departments</option>
            ${depts.map((d) => `<option value="${d.id}">${UI.esc(d.name)}</option>`).join("")}
          </select>
        </div>
        <div class="col-md-2">
          <label class="form-label small text-muted mb-1">Status</label>
          <select id="empStatusFilter" class="form-select form-select-sm">
            <option value="">All Status</option>
            <option value="active">Active</option>
            <option value="probation">Probation</option>
            <option value="on_leave">On Leave</option>
            <option value="inactive">Inactive</option>
          </select>
        </div>
        <div class="col-md-2">
          <button class="btn btn-outline-primary btn-sm w-100" id="btnApplyEmpFilter"><i class="bi bi-funnel me-1"></i>Filter</button>
        </div>
      </div>
    </div>

    <div class="surface-card p-0 overflow-hidden">
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              <th>Employee</th>
              <th>ID</th>
              <th>Department</th>
              <th>Designation</th>
              <th>Role</th>
              <th>Account</th>
              <th>Face ID</th>
              <th>Status</th>
              ${canManage ? "<th class='text-end'>Actions</th>" : ""}
            </tr>
          </thead>
          <tbody id="empTableBody"></tbody>
        </table>
      </div>
      <div id="empPager"></div>
    </div>`;

  const drawEmpSlice = (rows) => {
    const tbody = document.getElementById("empTableBody");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="9"><div class="empty-state"><i class="bi bi-people"></i>No matching employees found.</div></td></tr>`;
      return;
    }
    tbody.innerHTML = rows.map((e) => `
      <tr>
        <td>
          <div class="d-flex align-items-center gap-2">
            ${e.profile_photo_url
              ? `<img src="${UI.esc(e.profile_photo_url)}" class="avatar-circle" alt="">`
              : `<span class="avatar-circle">${UI.esc(UI.initials(e.full_name))}</span>`}
            <div>
              <button type="button" class="btn btn-link p-0 fw-semibold text-start text-decoration-none js-view-emp" data-emp-id="${e.id}">${UI.esc(e.full_name)}</button>
              <div class="small text-muted">${UI.esc(e.email)}</div>
            </div>
          </div>
        </td>
        <td><code>${UI.esc(e.employee_code)}</code></td>
        <td>${UI.esc(e.department_name || "-")}</td>
        <td>${UI.esc(e.designation_title || "-")}</td>
        <td><span class="small text-capitalize">${UI.esc((e.role || "employee").replace(/_/g, " "))}</span></td>
        <td>${UI.statusBadge(e.account_status)}</td>
        <td>${UI.statusBadge(e.face_registration_status)}</td>
        <td>${UI.statusBadge(e.employment_status)}</td>
        ${canManage ? `
          <td class="text-end text-nowrap">
            <button class="btn btn-sm btn-outline-secondary js-view-emp" title="View 360° Profile" data-emp-id="${e.id}"><i class="bi bi-eye"></i></button>
            <button class="btn btn-sm btn-outline-primary" title="Edit" onclick="HRMSModules.openEmployeeEdit(${e.id})"><i class="bi bi-pencil"></i></button>
            ${e.account_status === "pending_activation" ? `<button class="btn btn-sm btn-outline-info" title="Resend Invite" onclick="HRMSModules.resendInvite(${e.id})"><i class="bi bi-envelope-arrow-up"></i></button>` : ""}
            ${e.employment_status !== "inactive" ? `<button class="btn btn-sm btn-outline-danger js-deact-emp" title="Deactivate" data-emp-id="${e.id}" data-emp-name="${UI.esc(e.full_name)}"><i class="bi bi-person-slash"></i></button>` : ""}
          </td>` : ""}
      </tr>`).join("");
    tbody.querySelectorAll(".js-view-emp").forEach((el) => {
      el.onclick = () => HRMSModules.openEmployeeProfile(Number(el.dataset.empId));
    });
    tbody.querySelectorAll(".js-deact-emp").forEach((el) => {
      el.onclick = () => HRMSModules.deactivateEmp(Number(el.dataset.empId), el.dataset.empName);
    });
  };

  const empPager = UI.paginate({
    rows: emps,
    pagerEl: document.getElementById("empPager"),
    pageSize: 10,
    onRender: drawEmpSlice,
  });

  const applyFilter = async () => {
    const params = new URLSearchParams();
    const s = document.getElementById("empSearch").value.trim();
    const d = document.getElementById("empDeptFilter").value;
    const st = document.getElementById("empStatusFilter").value;
    if (s) params.set("search", s);
    if (d) params.set("department_id", d);
    if (st) params.set("status", st);
    const filtered = await API.get(`/api/employees?${params.toString()}`);
    empPager.update(filtered);
  };

  document.getElementById("btnApplyEmpFilter").onclick = applyFilter;
  let searchTimer = null;
  document.getElementById("empSearch").oninput = () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(applyFilter, 260);
  };
  document.getElementById("empSearch").onkeydown = (ev) => { if (ev.key === "Enter") applyFilter(); };
  document.getElementById("empDeptFilter").onchange = applyFilter;
  document.getElementById("empStatusFilter").onchange = applyFilter;
  const exportBtn = document.getElementById("btnExportEmpsCsv");
  if (exportBtn) exportBtn.onclick = () => {
    const d = document.getElementById("empDeptFilter").value;
    API.download(`/api/reports/employees/export?format=csv${d ? `&department_id=${d}` : ""}`, "employees_report.csv").catch((e) => UI.toast(e.message, "danger"));
  };
  const addBtn = document.getElementById("btnQuickAddEmp");
  if (addBtn) addBtn.onclick = () => window.AppNav && window.AppNav.go("add-employee");
  const deptBtn = document.getElementById("btnManageDepts");
  if (deptBtn) deptBtn.onclick = () => HRMSModules.openDepartmentsModal();
};

HRMSModules.openEmployeeProfile = async function (empId) {
  const emp = await API.get(`/api/employees/${empId}`);
  const history = Array.isArray(emp.employment_history) ? emp.employment_history : [];
  const sal = emp.salary_structure;
  UI.showModal(`Employee Profile — ${emp.employee_code}`, `
    <div class="d-flex align-items-center gap-3 mb-3 pb-3 border-bottom">
      ${emp.profile_photo_url
        ? `<img src="${UI.esc(emp.profile_photo_url)}" class="avatar-circle" style="width:64px;height:64px">`
        : `<span class="avatar-circle" style="width:64px;height:64px;font-size:1.35rem">${UI.esc(UI.initials(emp.full_name))}</span>`}
      <div class="flex-grow-1">
        <h5 class="fw-bold mb-0">${UI.esc(emp.full_name)}</h5>
        <div class="small text-muted">${UI.esc(emp.designation_title || "Staff")} • ${UI.esc(emp.department_name || "Unassigned")}</div>
        <div class="mt-1 d-flex flex-wrap gap-1">${UI.statusBadge(emp.employment_status)} ${UI.statusBadge(emp.face_registration_status)}</div>
      </div>
    </div>
    <div class="row g-3 small mb-3">
      <div class="col-md-6"><span class="text-muted d-block">Email</span><strong>${UI.esc(emp.email)}</strong></div>
      <div class="col-md-6"><span class="text-muted d-block">Phone</span><strong>${UI.esc(emp.phone || "-")}</strong></div>
      <div class="col-md-4"><span class="text-muted d-block">Joined</span><strong>${UI.esc(emp.joining_date || "-")}</strong></div>
      <div class="col-md-4"><span class="text-muted d-block">Type</span><strong class="text-capitalize">${UI.esc((emp.employment_type || "").replace("_", " "))}</strong></div>
      <div class="col-md-4"><span class="text-muted d-block">Biometric Consent</span><strong>${emp.face_consent_given ? "Granted" : "Pending"}</strong></div>
      <div class="col-12"><span class="text-muted d-block">Address</span><strong>${UI.esc(emp.address || "-")}</strong></div>
    </div>
    ${sal ? `
      <div class="p-3 bg-light rounded-3 small mb-3">
        <div class="fw-semibold mb-1"><i class="bi bi-wallet2 me-1 text-primary"></i>Compensation Snapshot</div>
        <div class="d-flex flex-wrap gap-4">
          <span>Basic: <strong>${UI.fmtMoney(sal.basic_salary, sal.currency)}</strong></span>
          <span>Gross: <strong>${UI.fmtMoney(sal.basic_salary + sal.hra_allowance + sal.transport_allowance + sal.other_allowances, sal.currency)}</strong></span>
          <span>Fixed Ded.: <strong>${UI.fmtMoney(sal.tax_deduction + sal.pf_deduction + sal.other_deductions, sal.currency)}</strong></span>
        </div>
      </div>` : ""}
    <div>
      <div class="fw-semibold small mb-2"><i class="bi bi-clock-history me-1 text-primary"></i>Employment Timeline</div>
      <div class="list-group list-group-flush small">
        ${history.length ? history.slice().reverse().map((h) => `
          <div class="list-group-item px-0 d-flex justify-content-between">
            <span>${UI.esc(h.event || "Update")}</span>
            <span class="text-muted">${UI.esc(h.date || "")}</span>
          </div>`).join("") : `<div class="text-muted">No timeline entries.</div>`}
      </div>
    </div>`, "modal-lg");
};

HRMSModules.openDepartmentsModal = async function () {
  const depts = await API.get("/api/departments");
  const desigs = await API.get("/api/designations");
  UI.showModal("Departments & Designations", `
    <div class="row g-3">
      <div class="col-md-6">
        <h6 class="fw-semibold">Departments</h6>
        <form id="newDeptForm" class="d-flex gap-2 mb-2">
          <input class="form-control form-control-sm" name="name" placeholder="Department name" required>
          <input class="form-control form-control-sm" name="code" placeholder="Code" style="max-width:85px">
          <button class="btn btn-primary btn-sm">Add</button>
        </form>
        <ul class="list-group list-group-flush small">
          ${depts.map((d) => `<li class="list-group-item d-flex justify-content-between"><span>${UI.esc(d.name)} <code>${UI.esc(d.code || "")}</code></span><span class="badge bg-light text-dark">${d.employee_count} staff</span></li>`).join("")}
        </ul>
      </div>
      <div class="col-md-6">
        <h6 class="fw-semibold">Designations</h6>
        <form id="newDesigForm" class="d-flex gap-2 mb-2">
          <input class="form-control form-control-sm" name="title" placeholder="Job title" required>
          <button class="btn btn-primary btn-sm">Add</button>
        </form>
        <ul class="list-group list-group-flush small">
          ${desigs.map((d) => `<li class="list-group-item">${UI.esc(d.title)} <span class="text-muted">${UI.esc(d.level || "")}</span></li>`).join("")}
        </ul>
      </div>
    </div>`, "modal-lg");

  document.getElementById("newDeptForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    try {
      await API.post("/api/departments", { name: fd.get("name"), code: fd.get("code") || null });
      UI.toast("Department added");
      HRMSModules.openDepartmentsModal();
    } catch (e) { UI.toast(e.message, "danger"); }
  };
  document.getElementById("newDesigForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    try {
      await API.post("/api/designations", { title: fd.get("title") });
      UI.toast("Designation added");
      HRMSModules.openDepartmentsModal();
    } catch (e) { UI.toast(e.message, "danger"); }
  };
};

HRMSModules.openEmployeeEdit = async function (empId) {
  const [emp, depts, desigs] = await Promise.all([
    API.get(`/api/employees/${empId}`),
    API.get("/api/departments"),
    API.get("/api/designations"),
  ]);
  UI.showModal(`Edit Employee — ${emp.employee_code}`, `
    <form id="editEmpForm" class="row g-3">
      <div class="col-md-6">
        <label class="form-label small">Full Name</label>
        <input class="form-control" name="full_name" value="${UI.esc(emp.full_name)}" required>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Phone</label>
        <input class="form-control" name="phone" value="${UI.esc(emp.phone || "")}">
      </div>
      <div class="col-md-6">
        <label class="form-label small">Department</label>
        <select class="form-select" name="department_id">
          <option value="">-- Select --</option>
          ${depts.map((d) => `<option value="${d.id}" ${emp.department_id === d.id ? "selected" : ""}>${UI.esc(d.name)}</option>`).join("")}
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Designation</label>
        <select class="form-select" name="designation_id">
          <option value="">-- Select --</option>
          ${desigs.map((d) => `<option value="${d.id}" ${emp.designation_id === d.id ? "selected" : ""}>${UI.esc(d.title)}</option>`).join("")}
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Employment Type</label>
        <select class="form-select" name="employment_type">
          ${["full_time","part_time","contract","intern"].map((t) => `<option value="${t}" ${emp.employment_type === t ? "selected" : ""}>${t.replace("_"," ")}</option>`).join("")}
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Employment Status</label>
        <select class="form-select" name="employment_status">
          ${["active","probation","on_leave","resigned","terminated","inactive"].map((t) => `<option value="${t}" ${emp.employment_status === t ? "selected" : ""}>${t.replace("_"," ")}</option>`).join("")}
        </select>
      </div>
      <div class="col-12">
        <label class="form-label small">Address</label>
        <textarea class="form-control" name="address" rows="2">${UI.esc(emp.address || "")}</textarea>
      </div>
      <div class="col-12 d-flex justify-content-between align-items-center pt-2 border-top">
        <small class="text-muted">Face ID Status: ${UI.statusBadge(emp.face_registration_status)}</small>
        <button type="submit" class="btn btn-primary">Save Changes</button>
      </div>
    </form>`, "modal-lg");

  document.getElementById("editEmpForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const body = {
      full_name: fd.get("full_name"),
      phone: fd.get("phone") || null,
      department_id: fd.get("department_id") ? Number(fd.get("department_id")) : null,
      designation_id: fd.get("designation_id") ? Number(fd.get("designation_id")) : null,
      employment_type: fd.get("employment_type"),
      employment_status: fd.get("employment_status"),
      address: fd.get("address") || null,
    };
    try {
      await API.put(`/api/employees/${empId}`, body);
      UI.toast("Employee updated successfully");
      UI.closeModal();
      window.AppNav && window.AppNav.reload();
    } catch (e) { UI.toast(e.message, "danger"); }
  };
};

HRMSModules.resendInvite = async function (empId) {
  try {
    const res = await API.post(`/api/employees/${empId}/resend-invitation`);
    UI.refreshUnreadBell();
    if (res.email_sent) {
      UI.toast(res.message || "Invitation email resent!", "success");
    } else if (res.activation_link) {
      UI.showModal("Email Delivery Issue — Copy Activation Link", `
        <div class="alert alert-warning small py-2 mb-2">
          <strong>Email could not be sent automatically.</strong>
          ${res.email_error ? `<div class="mt-1">${UI.esc(res.email_error)}</div>` : ""}
        </div>
        <p class="small text-muted mb-2">Share this activation link directly with the employee:</p>
        <div class="input-group mb-2">
          <input class="form-control form-control-sm" id="resendActLinkInput" value="${UI.esc(res.activation_link)}" readonly>
          <button class="btn btn-outline-primary btn-sm" type="button" id="btnCopyResendLink">Copy</button>
        </div>`);
      const copyBtn = document.getElementById("btnCopyResendLink");
      if (copyBtn) copyBtn.onclick = () => {
        navigator.clipboard.writeText(res.activation_link);
        UI.toast("Activation link copied!");
      };
    } else {
      UI.toast(res.message || "Invitation processed.", "warning");
    }
  } catch (e) { UI.toast(e.message, "danger"); }
};

HRMSModules.deactivateEmp = function (empId, name) {
  UI.confirmPromptModal({
    title: "Deactivate Employee",
    message: `Deactivate "${name}"? Their login will be disabled while preserving all historical attendance, leave, and payroll records.`,
    confirmLabel: "Deactivate",
    confirmClass: "btn-danger",
    onConfirm: async () => {
      await API.post(`/api/employees/${empId}/deactivate`);
      UI.toast("Employee deactivated");
      window.AppNav && window.AppNav.reload();
    },
  });
};

// Dedicated Add Employee Onboarding Form (Module 2)
HRMSModules.renderAddEmployee = async function (container, user) {
  container.innerHTML = UI.loadingHtml("Loading onboarding form...");
  const [depts, desigs, emps] = await Promise.all([
    API.get("/api/departments"),
    API.get("/api/designations"),
    API.get("/api/employees"),
  ]);
  const isAdmin = user.roles.includes("admin");
  const today = new Date().toISOString().slice(0, 10);
  const maxNum = emps.reduce((acc, e) => {
    const m = String(e.employee_code || "").match(/(\d+)$/);
    return m ? Math.max(acc, Number(m[1])) : acc;
  }, 0);
  const suggestedCode = `EMP-${String(maxNum + 1).padStart(3, "0")}`;

  container.innerHTML = `
    <div class="mb-3">
      <h4 class="fw-bold mb-0">Add Employee</h4>
      <small class="text-muted">Create employee biodata, initialize account invitation, and prepare one-time biometric enrollment with consent.</small>
    </div>

    <div id="addEmpSuccessBanner"></div>

    <form id="addEmployeeForm" class="surface-card p-4">
      <h6 class="fw-bold text-primary mb-3"><i class="bi bi-person-vcard me-2"></i>1. Personal & Identity Details</h6>
      <div class="row g-3 mb-4">
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Employee ID (Unique) *</label>
          <input class="form-control" name="employee_code" value="${suggestedCode}" placeholder="e.g. EMP-105" required>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Full Name *</label>
          <input class="form-control" name="full_name" required>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Email Address *</label>
          <input type="email" class="form-control" name="email" required>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Phone Number</label>
          <input class="form-control" name="phone" placeholder="+1 555 0100">
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Date of Birth</label>
          <input type="date" class="form-control" name="date_of_birth">
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Gender (Optional)</label>
          <select class="form-select" name="gender">
            <option value="">Prefer not to say</option>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Non-binary">Non-binary</option>
            <option value="Other">Other</option>
          </select>
        </div>
        <div class="col-md-8">
          <label class="form-label small fw-semibold">Address</label>
          <input class="form-control" name="address" placeholder="Street, City, Country">
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Profile Photo (Optional — separate from Face ID)</label>
          <input type="file" class="form-control" name="profile_photo" accept="image/png,image/jpeg,image/webp">
        </div>
      </div>

      <h6 class="fw-bold text-primary mb-3"><i class="bi bi-briefcase me-2"></i>2. Employment Details</h6>
      <div class="row g-3 mb-4">
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Department</label>
          <select class="form-select" name="department_id">
            <option value="">-- Select Department --</option>
            ${depts.map((d) => `<option value="${d.id}">${UI.esc(d.name)}</option>`).join("")}
          </select>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Designation</label>
          <select class="form-select" name="designation_id">
            <option value="">-- Select Designation --</option>
            ${desigs.map((d) => `<option value="${d.id}">${UI.esc(d.title)}</option>`).join("")}
          </select>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Joining Date *</label>
          <input type="date" class="form-control" name="joining_date" value="${today}" required>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Employment Type</label>
          <select class="form-select" name="employment_type">
            <option value="full_time">Full Time</option>
            <option value="part_time">Part Time</option>
            <option value="contract">Contract</option>
            <option value="intern">Intern</option>
          </select>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Reporting Manager</label>
          <select class="form-select" name="reporting_manager_id">
            <option value="">-- None --</option>
            ${emps.map((e) => `<option value="${e.id}">${UI.esc(e.full_name)} (${UI.esc(e.employee_code)})</option>`).join("")}
          </select>
        </div>
        <div class="col-md-4">
          <label class="form-label small fw-semibold">Account Role</label>
          <select class="form-select" name="role">
            <option value="employee" selected>Employee</option>
            <option value="project_manager">Project Manager</option>
            <option value="hr_manager">HR Manager</option>
            ${isAdmin ? `<option value="admin">Admin</option>` : ""}
          </select>
        </div>
      </div>

      <h6 class="fw-bold text-primary mb-3"><i class="bi bi-cash-coin me-2"></i>3. Initial Salary Structure (Authorized HR Access Only)</h6>
      <div class="row g-3 mb-4">
        <div class="col-md-3">
          <label class="form-label small">Basic Salary</label>
          <input type="number" step="0.01" min="0" class="form-control" name="basic_salary" placeholder="0.00">
        </div>
        <div class="col-md-3">
          <label class="form-label small">HRA Allowance</label>
          <input type="number" step="0.01" min="0" class="form-control" name="hra_allowance" value="0">
        </div>
        <div class="col-md-3">
          <label class="form-label small">Transport Allowance</label>
          <input type="number" step="0.01" min="0" class="form-control" name="transport_allowance" value="0">
        </div>
        <div class="col-md-3">
          <label class="form-label small">Other Allowances</label>
          <input type="number" step="0.01" min="0" class="form-control" name="other_allowances" value="0">
        </div>
        <div class="col-md-4">
          <label class="form-label small">Tax Deduction</label>
          <input type="number" step="0.01" min="0" class="form-control" name="tax_deduction" value="0">
        </div>
        <div class="col-md-4">
          <label class="form-label small">PF Deduction</label>
          <input type="number" step="0.01" min="0" class="form-control" name="pf_deduction" value="0">
        </div>
        <div class="col-md-4">
          <label class="form-label small">Overtime Hourly Rate</label>
          <input type="number" step="0.01" min="0" class="form-control" name="overtime_hourly_rate" value="0">
        </div>
        <div class="col-12">
          <div class="p-2 px-3 bg-light rounded-3 small d-flex flex-wrap gap-4" id="addEmpSalPreview">
            <span>Est. Gross: <strong>0.00</strong></span>
            <span>Fixed Deductions: <strong>0.00</strong></span>
            <span class="text-success">Est. Net: <strong>0.00</strong></span>
          </div>
        </div>
      </div>

      <div class="form-check mb-3">
        <input class="form-check-input" type="checkbox" id="sendInviteChk" checked>
        <label class="form-check-label small" for="sendInviteChk">
          Send account activation invitation email to employee immediately
        </label>
      </div>

      <div class="d-flex justify-content-end gap-2">
        <button type="reset" class="btn btn-outline-secondary">Reset</button>
        <button type="submit" class="btn btn-primary px-4" id="btnSubmitEmployee">
          <i class="bi bi-check-lg me-1"></i>Register Employee & Send Invitation
        </button>
      </div>
    </form>`;

  const addFormEl = document.getElementById("addEmployeeForm");
  const updateSalPreview = () => {
    const num = (n) => Number(addFormEl.querySelector(`[name="${n}"]`)?.value || 0);
    const gross = num("basic_salary") + num("hra_allowance") + num("transport_allowance") + num("other_allowances");
    const ded = num("tax_deduction") + num("pf_deduction");
    const net = Math.max(0, gross - ded);
    const box = document.getElementById("addEmpSalPreview");
    if (box) {
      box.innerHTML = `<span>Est. Gross: <strong>${gross.toFixed(2)}</strong></span><span>Fixed Deductions: <strong>${ded.toFixed(2)}</strong></span><span class="text-success">Est. Net: <strong>${net.toFixed(2)}</strong></span>`;
    }
  };
  ["basic_salary","hra_allowance","transport_allowance","other_allowances","tax_deduction","pf_deduction"].forEach((n) => {
    const el = addFormEl.querySelector(`[name="${n}"]`);
    if (el) el.addEventListener("input", updateSalPreview);
  });

  addFormEl.onsubmit = async (ev) => {
    ev.preventDefault();
    const btn = document.getElementById("btnSubmitEmployee");
    btn.disabled = true;
    const fd = new FormData(ev.target);
    const photoFile = fd.get("profile_photo");

    const payload = {
      employee_code: fd.get("employee_code"),
      full_name: fd.get("full_name"),
      email: fd.get("email"),
      phone: fd.get("phone") || null,
      date_of_birth: fd.get("date_of_birth") || null,
      gender: fd.get("gender") || null,
      address: fd.get("address") || null,
      department_id: fd.get("department_id") ? Number(fd.get("department_id")) : null,
      designation_id: fd.get("designation_id") ? Number(fd.get("designation_id")) : null,
      joining_date: fd.get("joining_date"),
      employment_type: fd.get("employment_type"),
      reporting_manager_id: fd.get("reporting_manager_id") ? Number(fd.get("reporting_manager_id")) : null,
      role: fd.get("role"),
      send_invitation: document.getElementById("sendInviteChk").checked,
    };
    const basicVal = fd.get("basic_salary");
    if (basicVal !== "" && Number(basicVal) >= 0) {
      payload.basic_salary = Number(basicVal);
      payload.hra_allowance = Number(fd.get("hra_allowance") || 0);
      payload.transport_allowance = Number(fd.get("transport_allowance") || 0);
      payload.other_allowances = Number(fd.get("other_allowances") || 0);
      payload.tax_deduction = Number(fd.get("tax_deduction") || 0);
      payload.pf_deduction = Number(fd.get("pf_deduction") || 0);
      payload.overtime_hourly_rate = Number(fd.get("overtime_hourly_rate") || 0);
    }

    try {
      const created = await API.post("/api/employees", payload);
      if (photoFile && photoFile.size > 0) {
        const imgFd = new FormData();
        imgFd.append("file", photoFile);
        await API.post(`/api/employees/${created.id}/profile-photo`, imgFd);
      }
      UI.refreshUnreadBell();
      const banner = document.getElementById("addEmpSuccessBanner");
      if (payload.send_invitation && created.email_sent) {
        UI.toast(`Employee ${created.employee_code} registered & invitation email sent!`, "success");
        banner.innerHTML = `
          <div class="alert alert-success alert-dismissible fade show">
            <strong>${UI.esc(created.full_name)} (${UI.esc(created.employee_code)})</strong> has been created and the activation email was sent to <strong>${UI.esc(created.email)}</strong>.
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
          </div>`;
      } else if (payload.send_invitation && !created.email_sent) {
        UI.toast(`Employee created, but invitation email failed to send.`, "warning");
        banner.innerHTML = `
          <div class="alert alert-warning alert-dismissible fade show">
            <strong>${UI.esc(created.full_name)} (${UI.esc(created.employee_code)})</strong> was created, <strong>but the activation email could not be sent automatically</strong>.
            ${created.email_error ? `<div class="small mt-1 text-danger-emphasis">Reason: ${UI.esc(created.email_error)}</div>` : ""}
            ${created.activation_link ? `
              <div class="mt-2 small">
                <strong>Copy &amp; send this activation link directly:</strong>
                <div class="input-group input-group-sm mt-1">
                  <input class="form-control" value="${UI.esc(created.activation_link)}" readonly>
                  <button class="btn btn-outline-dark" type="button" id="btnCopyAddActLink">Copy</button>
                </div>
              </div>` : ""}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
          </div>`;
        const copyBtn = document.getElementById("btnCopyAddActLink");
        if (copyBtn && created.activation_link) {
          copyBtn.onclick = () => {
            navigator.clipboard.writeText(created.activation_link);
            UI.toast("Activation link copied!");
          };
        }
      } else {
        UI.toast(`Employee ${created.employee_code} registered successfully!`, "success");
        banner.innerHTML = `
          <div class="alert alert-success alert-dismissible fade show">
            <strong>${UI.esc(created.full_name)} (${UI.esc(created.employee_code)})</strong> has been created.
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
          </div>`;
      }
      ev.target.reset();
      updateSalPreview();
    } catch (e) {
      UI.toast(e.message, "danger");
    } finally {
      btn.disabled = false;
    }
  };
};
