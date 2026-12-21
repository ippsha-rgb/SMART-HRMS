// Leave Management Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderLeaves = async function (container, user) {
  const isHR = user.roles.includes("admin") || user.roles.includes("hr_manager");
  container.innerHTML = UI.loadingHtml("Loading leave management...");
  const [types, balances, requests] = await Promise.all([
    API.get("/api/leaves/types"),
    API.get("/api/leaves/balances"),
    API.get("/api/leaves/requests"),
  ]);

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">Leave Management</h4>
        <small class="text-muted">Balances, leave applications, approvals, and company leave policies.</small>
      </div>
      <div class="d-flex gap-2">
        ${isHR ? `<button class="btn btn-outline-secondary btn-sm" id="btnAddLeaveType"><i class="bi bi-sliders me-1"></i>Add Leave Type</button>` : ""}
        <button class="btn btn-primary btn-sm" id="btnApplyLeave"><i class="bi bi-calendar-plus me-1"></i>Apply for Leave</button>
      </div>
    </div>

    <!-- Balance Cards -->
    <div class="row g-3 mb-4">
      ${balances.map((b) => `
        <div class="col-6 col-md-3">
          <div class="surface-card p-3">
            <div class="d-flex justify-content-between align-items-center">
              <span class="small fw-semibold text-muted">${UI.esc(b.leave_type_name)}</span>
              <span class="badge ${b.is_paid ? "badge-soft-success" : "badge-soft-secondary"}">${b.is_paid ? "Paid" : "Unpaid"}</span>
            </div>
            <div class="fs-3 fw-bold mt-1">${b.remaining_days} <span class="fs-6 text-muted fw-normal">/ ${b.allocated_days}</span></div>
            <div class="small text-muted">Used: ${b.used_days} • Pending: ${b.pending_days}</div>
          </div>
        </div>`).join("")}
    </div>

    <div class="surface-card overflow-hidden">
      <div class="p-3 border-bottom d-flex flex-wrap justify-content-between align-items-center gap-2">
        <h6 class="fw-bold mb-0">${isHR ? "All Company Leave Requests" : "My Leave History"}</h6>
        <div class="d-flex align-items-center gap-2">
          <select id="leaveStatusFilter" class="form-select form-select-sm" style="width:155px">
            <option value="">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <span class="badge bg-light text-dark" id="leaveCountBadge">${requests.length} requests</span>
        </div>
      </div>
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              ${isHR ? "<th>Employee</th>" : ""}
              <th>Leave Type</th>
              <th>Dates</th>
              <th>Days</th>
              <th>Reason</th>
              <th>Status</th>
              <th class='text-end'>Action</th>
            </tr>
          </thead>
          <tbody id="leaveTableBody"></tbody>
        </table>
      </div>
      <div id="leavePager"></div>
    </div>`;

  const drawLeaveSlice = (list) => {
    const tbody = document.getElementById("leaveTableBody");
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="7"><div class="empty-state"><i class="bi bi-calendar2-check"></i>No matching leave requests.</div></td></tr>`;
      return;
    }
    tbody.innerHTML = list.map((r) => {
      const isOwner = user.employee_id && r.employee_id === user.employee_id;
      let actions = `<small class="text-muted">${UI.esc(r.approval_notes || "Done")}</small>`;
      if (r.status === "pending") {
        const btns = [];
        if (isHR) {
          btns.push(`<button class="btn btn-sm btn-success" onclick="HRMSModules.decideLeave(${r.id},'approved')">Approve</button>`);
          btns.push(`<button class="btn btn-sm btn-outline-danger" onclick="HRMSModules.decideLeave(${r.id},'rejected')">Reject</button>`);
        }
        if (isOwner) {
          btns.push(`<button class="btn btn-sm btn-outline-secondary" onclick="HRMSModules.cancelLeave(${r.id})">Cancel</button>`);
        }
        actions = btns.join(" ") || "-";
      }
      return `
        <tr>
          ${isHR ? `<td><strong>${UI.esc(r.employee_name || "")}</strong><div class="small text-muted">${UI.esc(r.department_name || "")}</div></td>` : ""}
          <td>${UI.esc(r.leave_type_name || "")}</td>
          <td class="small text-nowrap">${UI.esc(r.start_date)} → ${UI.esc(r.end_date)}</td>
          <td><strong>${r.total_days}</strong></td>
          <td class="small">${UI.esc(r.reason)}</td>
          <td>${UI.statusBadge(r.status)}</td>
          <td class="text-end text-nowrap">${actions}</td>
        </tr>`;
    }).join("");
  };
  const leavePager = UI.paginate({
    rows: requests,
    pagerEl: document.getElementById("leavePager"),
    pageSize: 10,
    onRender: drawLeaveSlice,
  });
  document.getElementById("leaveStatusFilter").onchange = (ev) => {
    const val = ev.target.value;
    const filtered = val ? requests.filter((r) => r.status === val) : requests;
    const badge = document.getElementById("leaveCountBadge");
    if (badge) badge.textContent = `${filtered.length} requests`;
    leavePager.update(filtered);
  };

  document.getElementById("btnApplyLeave").onclick = () => {
    const today = new Date().toISOString().slice(0, 10);
    UI.showModal("Apply for Leave", `
      <form id="applyLeaveForm" class="row g-3">
        <div class="col-12">
          <label class="form-label small">Leave Type</label>
          <select class="form-select" name="leave_type_id" required>
            ${types.map((t) => `<option value="${t.id}">${UI.esc(t.name)} (${t.annual_quota} days/yr)</option>`).join("")}
          </select>
        </div>
        <div class="col-md-6">
          <label class="form-label small">Start Date</label>
          <input type="date" class="form-control" name="start_date" value="${today}" required>
        </div>
        <div class="col-md-6">
          <label class="form-label small">End Date</label>
          <input type="date" class="form-control" name="end_date" value="${today}" required>
        </div>
        <div class="col-12">
          <label class="form-label small">Reason *</label>
          <textarea class="form-control" name="reason" rows="3" required></textarea>
        </div>
        <div class="col-12 text-end">
          <button class="btn btn-primary" type="submit">Submit Application</button>
        </div>
      </form>`);
    document.getElementById("applyLeaveForm").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ev.target);
      try {
        await API.post("/api/leaves/requests", {
          leave_type_id: Number(fd.get("leave_type_id")),
          start_date: fd.get("start_date"),
          end_date: fd.get("end_date"),
          reason: fd.get("reason"),
        });
        UI.toast("Leave request submitted.");
        UI.closeModal();
        window.AppNav && window.AppNav.reload();
      } catch (e) { UI.toast(e.message, "danger"); }
    };
  };

  const addTypeBtn = document.getElementById("btnAddLeaveType");
  if (addTypeBtn) {
    addTypeBtn.onclick = () => {
      UI.showModal("Create Leave Type", `
        <form id="newLeaveTypeForm" class="row g-3">
          <div class="col-md-8"><label class="form-label small">Name</label><input class="form-control" name="name" required></div>
          <div class="col-md-4"><label class="form-label small">Code</label><input class="form-control" name="code" placeholder="ML" required></div>
          <div class="col-md-6"><label class="form-label small">Annual Quota (Days)</label><input type="number" class="form-control" name="annual_quota" value="10" required></div>
          <div class="col-md-6 d-flex align-items-end"><div class="form-check"><input class="form-check-input" type="checkbox" name="is_paid" id="ltPaid" checked><label class="form-check-label small" for="ltPaid">Paid Leave</label></div></div>
          <div class="col-12 text-end"><button class="btn btn-primary">Save</button></div>
        </form>`);
      document.getElementById("newLeaveTypeForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          await API.post("/api/leaves/types", {
            name: fd.get("name"),
            code: fd.get("code"),
            annual_quota: Number(fd.get("annual_quota")),
            is_paid: document.getElementById("ltPaid").checked,
          });
          UI.toast("Leave type created.");
          UI.closeModal();
          window.AppNav && window.AppNav.reload();
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }
};

HRMSModules.decideLeave = function (reqId, decision) {
  const isApprove = decision === "approved";
  UI.confirmPromptModal({
    title: `${isApprove ? "Approve" : "Reject"} Leave Request`,
    message: `Confirm that you want to mark this leave request as ${decision}.`,
    inputLabel: "Notes for Employee (optional)",
    inputPlaceholder: isApprove ? "Approved — enjoy your time off." : "Reason for rejection...",
    confirmLabel: isApprove ? "Approve Leave" : "Reject Leave",
    confirmClass: isApprove ? "btn-success" : "btn-danger",
    onConfirm: async (notes) => {
      await API.post(`/api/leaves/requests/${reqId}/decide`, { decision, approval_notes: notes });
      UI.toast(`Leave ${decision}.`);
      window.AppNav && window.AppNav.reload();
    },
  });
};

HRMSModules.cancelLeave = function (reqId) {
  UI.confirmPromptModal({
    title: "Cancel Leave Request",
    message: "Cancel this pending leave request? Reserved leave balance will be restored immediately.",
    confirmLabel: "Cancel Request",
    confirmClass: "btn-danger",
    onConfirm: async () => {
      await API.post(`/api/leaves/requests/${reqId}/cancel`);
      UI.toast("Leave request cancelled.");
      window.AppNav && window.AppNav.reload();
    },
  });
};
