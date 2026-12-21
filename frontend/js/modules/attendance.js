// Attendance Module: Live Face Check-in/out + History + Manual HR Entry + Corrections
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderAttendance = async function (container, user) {
  const isHR = user.roles.includes("admin") || user.roles.includes("hr_manager");
  container.innerHTML = UI.loadingHtml("Loading attendance data...");
  const [todayData, records, corrections, faceHealth] = await Promise.all([
    API.get("/api/attendance/today"),
    API.get("/api/attendance"),
    API.get("/api/attendance/corrections"),
    API.get("/api/face/health"),
  ]);

  const att = todayData.attendance;
  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">Attendance Management</h4>
        <small class="text-muted">Live AI face recognition check-in/check-out, working hours, corrections & fallback requests.</small>
      </div>
      <div class="d-flex gap-2">
        ${isHR ? `<button class="btn btn-outline-primary btn-sm" id="btnManualAtt"><i class="bi bi-plus-circle me-1"></i>Manual Entry</button>` : ""}
        <button class="btn btn-outline-secondary btn-sm" id="btnRequestCorrection"><i class="bi bi-pencil-square me-1"></i>Correction / Fallback Request</button>
      </div>
    </div>

    <!-- Live Face Attendance Panel -->
    <div class="row g-3 mb-4">
      <div class="col-lg-7">
        <div class="surface-card p-3">
          <div class="d-flex justify-content-between align-items-center mb-2">
            <h6 class="fw-bold mb-0"><i class="bi bi-camera-video me-2 text-primary"></i>Live Face Recognition Attendance</h6>
            ${faceHealth.status === "connected"
              ? `<span class="badge badge-soft-success">API Online</span>`
              : `<span class="badge badge-soft-warning">API Offline — Fallback Ready</span>`}
          </div>
          <div class="camera-stage mb-2" style="max-height:280px">
            <video id="attVideo" autoplay playsinline muted></video>
            <div class="camera-guide-oval"></div>
          </div>
          <div id="attCamStatus" class="small text-muted mb-2">Click Start Camera, then Mark Check-in or Check-out.</div>
          <div class="d-flex flex-wrap gap-2">
            <button class="btn btn-outline-secondary btn-sm" id="btnStartAttCam"><i class="bi bi-camera-video me-1"></i>Start Camera</button>
            <button class="btn btn-success btn-sm" id="btnFaceCheckIn" ${(att && att.check_in_time) ? "disabled" : ""}>
              <i class="bi bi-box-arrow-in-right me-1"></i>Mark Check-in
            </button>
            <button class="btn btn-danger btn-sm" id="btnFaceCheckOut" ${(!att || !att.check_in_time || att.check_out_time) ? "disabled" : ""}>
              <i class="bi bi-box-arrow-right me-1"></i>Mark Check-out
            </button>
          </div>
          <div id="attFeedback" class="mt-2"></div>
        </div>
      </div>

      <div class="col-lg-5">
        <div class="surface-card p-3 h-100">
          <h6 class="fw-bold mb-3"><i class="bi bi-calendar-check me-2 text-primary"></i>Today's Attendance Status</h6>
          <div class="mb-3">
            <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted small">Date</span><strong>${UI.esc(todayData.date || "-")}</strong></div>
            <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted small">Status</span>${att ? UI.statusBadge(att.status) : UI.statusBadge("not_marked")}</div>
            <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted small">Check-in</span><strong>${att ? UI.fmtTime(att.check_in_time) : "-"}</strong></div>
            <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted small">Check-out</span><strong>${att ? UI.fmtTime(att.check_out_time) : "-"}</strong></div>
            <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted small">Working Hours</span><strong>${att ? (att.work_minutes / 60).toFixed(2) + " hrs" : "-"}</strong></div>
            <div class="d-flex justify-content-between py-2"><span class="text-muted small">Method</span><span class="text-capitalize">${att ? UI.esc(att.check_in_method.replace("_", " ")) : "-"}</span></div>
          </div>
          ${todayData.manual_fallback_allowed ? `
            <div class="alert alert-light border small mb-0">
              <i class="bi bi-info-circle me-1 text-primary"></i>
              If camera access is denied or CompreFace is unavailable, submit a <strong>Correction / Fallback Request</strong> for HR approval.
            </div>` : ""}
        </div>
      </div>
    </div>

    <!-- History Table -->
    <div class="surface-card mb-4 overflow-hidden">
      <div class="p-3 border-bottom d-flex justify-content-between align-items-center">
        <h6 class="fw-bold mb-0">Attendance History</h6>
        <span class="badge bg-light text-dark">${records.length} records</span>
      </div>
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              <th>Date</th>
              ${isHR ? "<th>Employee</th>" : ""}
              <th>Check-in</th>
              <th>Check-out</th>
              <th>Method</th>
              <th>Match</th>
              <th>Work Hrs</th>
              <th>Late (m)</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody id="attHistoryBody"></tbody>
        </table>
      </div>
      <div id="attHistoryPager"></div>
    </div>

    <!-- Corrections / Fallback Requests -->
    <div class="surface-card overflow-hidden">
      <div class="p-3 border-bottom">
        <h6 class="fw-bold mb-0">Attendance Corrections & Fallback Requests</h6>
      </div>
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              <th>Date</th>
              ${isHR ? "<th>Employee</th>" : ""}
              <th>Type</th>
              <th>Requested Times</th>
              <th>Reason</th>
              <th>Status</th>
              ${isHR ? "<th class='text-end'>Action</th>" : ""}
            </tr>
          </thead>
          <tbody>
            ${corrections.length ? corrections.map((c) => `
              <tr>
                <td>${UI.esc(c.attendance_date)}</td>
                ${isHR ? `<td>${UI.esc(c.employee_name || "")}</td>` : ""}
                <td><span class="small text-capitalize">${UI.esc(c.request_type.replace("_"," "))}</span></td>
                <td class="small">${UI.fmtTime(c.requested_check_in)} → ${UI.fmtTime(c.requested_check_out)}</td>
                <td class="small">${UI.esc(c.reason)}</td>
                <td>${UI.statusBadge(c.status)}</td>
                ${isHR ? `<td class="text-end text-nowrap">
                  ${c.status === "pending" ? `
                    <button class="btn btn-sm btn-success" onclick="HRMSModules.reviewCorrection(${c.id},'approved')">Approve</button>
                    <button class="btn btn-sm btn-outline-danger" onclick="HRMSModules.reviewCorrection(${c.id},'rejected')">Reject</button>` : "-"}
                </td>` : ""}
              </tr>`).join("") : `<tr><td colspan="7"><div class="empty-state py-3">No correction requests.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>`;

  UI.paginate({
    rows: records,
    pagerEl: document.getElementById("attHistoryPager"),
    pageSize: 10,
    onRender: (slice) => {
      const tbody = document.getElementById("attHistoryBody");
      if (!slice.length) {
        tbody.innerHTML = `<tr><td colspan="9"><div class="empty-state"><i class="bi bi-calendar-x"></i>No attendance records yet.</div></td></tr>`;
        return;
      }
      tbody.innerHTML = slice.map((r) => `
        <tr>
          <td>${UI.esc(r.attendance_date)}</td>
          ${isHR ? `<td><strong>${UI.esc(r.employee_name || "")}</strong> <code class="small">${UI.esc(r.employee_code || "")}</code></td>` : ""}
          <td>${UI.fmtTime(r.check_in_time)}</td>
          <td>${UI.fmtTime(r.check_out_time)}</td>
          <td><span class="badge badge-soft-info">${UI.esc((r.check_in_method || "").replace("_"," "))}</span></td>
          <td>${r.check_in_similarity ? (r.check_in_similarity * 100).toFixed(1) + "%" : "-"}</td>
          <td>${((r.work_minutes || 0) / 60).toFixed(2)}</td>
          <td>${r.late_minutes || 0}</td>
          <td>${UI.statusBadge(r.status)}</td>
        </tr>`).join("");
    },
  });

  const videoEl = document.getElementById("attVideo");
  const statusEl = document.getElementById("attCamStatus");
  const feedbackEl = document.getElementById("attFeedback");

  document.getElementById("btnStartAttCam").onclick = async () => {
    try { await CameraManager.start(videoEl, statusEl); }
    catch (e) { UI.toast(e.message, "danger"); }
  };

  const runVerify = async (endpoint) => {
    feedbackEl.innerHTML = `<div class="small text-primary"><span class="spinner-border spinner-border-sm me-1"></span>Verifying identity with CompreFace...</div>`;
    try {
      const blob = await CameraManager.captureBlob(videoEl);
      const fd = new FormData();
      fd.append("file", blob, "attendance.jpg");
      const res = await API.post(endpoint, fd);
      CameraManager.stop();
      UI.toast(res.message, "success");
      HRMSModules.renderAttendance(container, user);
    } catch (e) {
      feedbackEl.innerHTML = `<div class="alert alert-danger py-2 small mb-0">${UI.esc(e.message)}</div>`;
      UI.toast(e.message, "danger");
    }
  };
  document.getElementById("btnFaceCheckIn").onclick = () => runVerify("/api/face/verify-checkin");
  document.getElementById("btnFaceCheckOut").onclick = () => runVerify("/api/face/verify-checkout");

  document.getElementById("btnRequestCorrection").onclick = () => HRMSModules.openCorrectionModal(user);
  const manualBtn = document.getElementById("btnManualAtt");
  if (manualBtn) manualBtn.onclick = () => HRMSModules.openManualAttModal(user);
};

HRMSModules.openCorrectionModal = function (user) {
  const today = new Date().toISOString().slice(0, 10);
  UI.showModal("Attendance Correction / Face Fallback Request", `
    <form id="corrForm" class="row g-3">
      <div class="col-md-6">
        <label class="form-label small">Date</label>
        <input type="date" class="form-control" name="attendance_date" value="${today}" required>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Request Type</label>
        <select class="form-select" name="request_type">
          <option value="face_fallback">Face Recognition Fallback</option>
          <option value="correction">Attendance Time Correction</option>
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Check-in Time (optional)</label>
        <input type="time" class="form-control" name="ci_time">
      </div>
      <div class="col-md-6">
        <label class="form-label small">Check-out Time (optional)</label>
        <input type="time" class="form-control" name="co_time">
      </div>
      <div class="col-12">
        <label class="form-label small">Reason *</label>
        <textarea class="form-control" name="reason" rows="3" placeholder="Explain camera issue, API downtime, or correction needed..." required></textarea>
      </div>
      <div class="col-12 text-end">
        <button type="submit" class="btn btn-primary">Submit Request</button>
      </div>
    </form>`);
  document.getElementById("corrForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const d = fd.get("attendance_date");
    const ci = fd.get("ci_time") ? `${d}T${fd.get("ci_time")}:00` : null;
    const co = fd.get("co_time") ? `${d}T${fd.get("co_time")}:00` : null;
    try {
      await API.post("/api/attendance/corrections", {
        attendance_date: d,
        request_type: fd.get("request_type"),
        requested_check_in: ci,
        requested_check_out: co,
        reason: fd.get("reason"),
      });
      UI.toast("Request submitted for HR approval.");
      UI.closeModal();
      window.AppNav && window.AppNav.reload();
    } catch (e) { UI.toast(e.message, "danger"); }
  };
};

HRMSModules.openManualAttModal = async function () {
  const emps = await API.get("/api/employees");
  const today = new Date().toISOString().slice(0, 10);
  UI.showModal("Manual Attendance Entry (HR)", `
    <form id="manualAttForm" class="row g-3">
      <div class="col-12">
        <label class="form-label small">Employee</label>
        <select class="form-select" name="employee_id" required>
          ${emps.map((e) => `<option value="${e.id}">${UI.esc(e.full_name)} (${UI.esc(e.employee_code)})</option>`).join("")}
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Date</label>
        <input type="date" class="form-control" name="attendance_date" value="${today}" required>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Status</label>
        <select class="form-select" name="status">
          <option value="present">Present</option>
          <option value="late">Late</option>
          <option value="half_day">Half Day</option>
          <option value="absent">Absent</option>
          <option value="on_leave">On Leave</option>
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label small">Check-in Time</label>
        <input type="time" class="form-control" name="ci_time" value="09:00">
      </div>
      <div class="col-md-6">
        <label class="form-label small">Check-out Time</label>
        <input type="time" class="form-control" name="co_time" value="18:00">
      </div>
      <div class="col-12">
        <label class="form-label small">Remarks</label>
        <input class="form-control" name="remarks" placeholder="HR manual override note">
      </div>
      <div class="col-12 text-end">
        <button type="submit" class="btn btn-primary">Save Attendance</button>
      </div>
    </form>`);
  document.getElementById("manualAttForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const d = fd.get("attendance_date");
    try {
      await API.post("/api/attendance/manual", {
        employee_id: Number(fd.get("employee_id")),
        attendance_date: d,
        status: fd.get("status"),
        check_in_time: fd.get("ci_time") ? `${d}T${fd.get("ci_time")}:00` : null,
        check_out_time: fd.get("co_time") ? `${d}T${fd.get("co_time")}:00` : null,
        remarks: fd.get("remarks") || null,
      });
      UI.toast("Manual attendance saved.");
      UI.closeModal();
      window.AppNav && window.AppNav.reload();
    } catch (e) { UI.toast(e.message, "danger"); }
  };
};

HRMSModules.reviewCorrection = function (id, decision) {
  const isApprove = decision === "approved";
  UI.confirmPromptModal({
    title: `${isApprove ? "Approve" : "Reject"} Attendance Request`,
    message: `Confirm marking this correction/fallback request as ${decision}.`,
    inputLabel: "Review Notes (optional)",
    inputPlaceholder: isApprove ? "Verified and approved." : "Reason for rejection...",
    confirmLabel: isApprove ? "Approve" : "Reject",
    confirmClass: isApprove ? "btn-success" : "btn-danger",
    onConfirm: async (notes) => {
      await API.post(`/api/attendance/corrections/${id}/review`, { decision, review_notes: notes });
      UI.toast(`Correction ${decision}.`);
      window.AppNav && window.AppNav.reload();
    },
  });
};
