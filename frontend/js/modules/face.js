// Face Recognition Enrollment & HR Face Registration Status Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderFaceStatus = async function (container) {
  container.innerHTML = UI.loadingHtml("Loading face registration status...");
  const [rows, health] = await Promise.all([
    API.get("/api/face/status"),
    API.get("/api/face/health"),
  ]);

  const counts = {
    registered: rows.filter((r) => r.registration_status === "registered").length,
    pending: rows.filter((r) => r.registration_status === "pending").length,
    not_registered: rows.filter((r) => r.registration_status === "not_registered").length,
    verification_failed: rows.filter((r) => r.registration_status === "verification_failed").length,
    revoked: rows.filter((r) => r.registration_status === "revoked").length,
  };

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">Face Registration Status</h4>
        <small class="text-muted">Monitor employee biometric enrollment via company-isolated Exadel CompreFace collection.</small>
      </div>
      <div>
        ${health.status === "connected"
          ? `<span class="badge bg-success-subtle text-success border border-success-subtle px-3 py-2"><i class="bi bi-check-circle me-1"></i>CompreFace Connected (${health.subject_count} subjects)</span>`
          : `<span class="badge bg-warning-subtle text-warning border border-warning-subtle px-3 py-2" title="${UI.esc(health.detail || "")}"><i class="bi bi-exclamation-triangle me-1"></i>CompreFace Offline / Unconfigured</span>`}
      </div>
    </div>

    <div class="row g-3 mb-3">
      <div class="col-6 col-md-4 col-xxl"><div class="kpi-card"><div><div class="kpi-label">Registered</div><div class="kpi-value text-success">${counts.registered}</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-person-check"></i></div></div></div>
      <div class="col-6 col-md-4 col-xxl"><div class="kpi-card"><div><div class="kpi-label">Pending</div><div class="kpi-value text-warning">${counts.pending}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-hourglass-split"></i></div></div></div>
      <div class="col-6 col-md-4 col-xxl"><div class="kpi-card"><div><div class="kpi-label">Not Registered</div><div class="kpi-value text-secondary">${counts.not_registered}</div></div><div class="kpi-icon bg-light text-secondary"><i class="bi bi-person-dash"></i></div></div></div>
      <div class="col-6 col-md-4 col-xxl"><div class="kpi-card"><div><div class="kpi-label">Failed</div><div class="kpi-value text-danger">${counts.verification_failed}</div></div><div class="kpi-icon bg-danger-subtle text-danger"><i class="bi bi-shield-x"></i></div></div></div>
      <div class="col-6 col-md-4 col-xxl"><div class="kpi-card"><div><div class="kpi-label">Revoked</div><div class="kpi-value text-danger">${counts.revoked}</div></div><div class="kpi-icon bg-danger-subtle text-danger"><i class="bi bi-slash-circle"></i></div></div></div>
    </div>

    <div class="surface-card p-3 mb-3 d-flex flex-wrap gap-2 align-items-center">
      <span class="small text-muted fw-semibold">Filter Status:</span>
      <select id="faceStatusFilter" class="form-select form-select-sm" style="max-width:220px">
        <option value="">All Statuses</option>
        <option value="registered">Registered</option>
        <option value="pending">Registration Pending</option>
        <option value="not_registered">Not Registered</option>
        <option value="verification_failed">Verification Failed</option>
        <option value="revoked">Registration Revoked</option>
      </select>
    </div>

    <div class="surface-card overflow-hidden">
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              <th>Employee ID</th>
              <th>Employee Name</th>
              <th>Department</th>
              <th>Status</th>
              <th>Consent</th>
              <th>Registration Date</th>
              <th>Last Verification</th>
              <th class="text-end">Actions</th>
            </tr>
          </thead>
          <tbody id="faceStatusBody"></tbody>
        </table>
      </div>
      <div id="faceStatusPager"></div>
    </div>`;

  const drawFaceSlice = (list) => {
    const tbody = document.getElementById("faceStatusBody");
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="8"><div class="empty-state"><i class="bi bi-camera"></i>No records match the selected filter.</div></td></tr>`;
      return;
    }
    tbody.innerHTML = list.map((r) => `
      <tr>
        <td><code>${UI.esc(r.employee_code)}</code></td>
        <td class="fw-semibold">${UI.esc(r.employee_name)}</td>
        <td>${UI.esc(r.department_name || "-")}</td>
        <td>${UI.statusBadge(r.registration_status)}</td>
        <td>${r.consent_given ? `<span class="badge badge-soft-success">Granted</span>` : `<span class="badge badge-soft-secondary">Pending</span>`}</td>
        <td>${UI.fmtDateTime(r.registered_at)}</td>
        <td>
          ${r.last_verification_status ? `${UI.statusBadge(r.last_verification_status)} <small class="text-muted ms-1">${r.last_similarity_score ? (r.last_similarity_score * 100).toFixed(1) + "%" : ""}</small>` : "-"}
        </td>
        <td class="text-end text-nowrap">
          <button class="btn btn-sm btn-outline-secondary" title="Toggle HR Authorization" onclick="HRMSModules.toggleFaceAuth(${r.employee_id}, ${!r.hr_authorized})">
            <i class="bi ${r.hr_authorized ? "bi-unlock" : "bi-lock"}"></i>
          </button>
          <button class="btn btn-sm btn-outline-warning" title="Reset for Re-enrollment" onclick="HRMSModules.resetFace(${r.employee_id})"><i class="bi bi-arrow-counterclockwise"></i></button>
          ${r.registration_status !== "revoked" ? `<button class="btn btn-sm btn-outline-danger js-revoke-face" title="Revoke & Delete Biometrics" data-emp-id="${r.employee_id}" data-emp-name="${UI.esc(r.employee_name)}"><i class="bi bi-trash"></i></button>` : ""}
        </td>
      </tr>`).join("");
    tbody.querySelectorAll(".js-revoke-face").forEach((btn) => {
      btn.onclick = () => HRMSModules.revokeFace(Number(btn.dataset.empId), btn.dataset.empName);
    });
  };

  const facePager = UI.paginate({
    rows,
    pagerEl: document.getElementById("faceStatusPager"),
    pageSize: 10,
    onRender: drawFaceSlice,
  });
  document.getElementById("faceStatusFilter").onchange = (ev) => {
    const val = ev.target.value;
    facePager.update(val ? rows.filter((r) => r.registration_status === val) : rows);
  };
};

HRMSModules.toggleFaceAuth = async function (empId, authorize) {
  try {
    await API.patch(`/api/face/${empId}/authorization`, { hr_authorized: authorize });
    UI.toast(`Face enrollment ${authorize ? "authorized" : "paused"}`);
    window.AppNav && window.AppNav.reload();
  } catch (e) { UI.toast(e.message, "danger"); }
};

HRMSModules.resetFace = function (empId) {
  UI.confirmPromptModal({
    title: "Reset Face Registration",
    message: "Clear this employee's current face registration so they can enroll again?",
    confirmLabel: "Reset Profile",
    confirmClass: "btn-warning",
    onConfirm: async () => {
      await API.post(`/api/face/${empId}/reset`);
      UI.toast("Face registration reset.");
      window.AppNav && window.AppNav.reload();
    },
  });
};

HRMSModules.revokeFace = function (empId, name) {
  UI.confirmPromptModal({
    title: "Revoke & Delete Biometric Data",
    message: `Permanently revoke consent and delete biometric embeddings for ${name} from CompreFace?`,
    inputLabel: "Reason for Revocation",
    inputDefault: "Employee request / security reset",
    confirmLabel: "Revoke & Delete",
    confirmClass: "btn-danger",
    onConfirm: async (reason) => {
      await API.post(`/api/face/${empId}/revoke`, { reason: reason || "Revoked by HR" });
      UI.toast("Face registration revoked and removed from CompreFace.");
      window.AppNav && window.AppNav.reload();
    },
  });
};

// Employee Self-Service One-Time Face Registration (Consent + Live Camera)
HRMSModules.renderFaceEnrollment = async function (container) {
  container.innerHTML = UI.loadingHtml("Loading face registration status...");
  const [profile, health] = await Promise.all([
    API.get("/api/face/my-status"),
    API.get("/api/face/health"),
  ]);

  container.innerHTML = `
    <div class="mb-3">
      <h4 class="fw-bold mb-0">One-Time Face Registration</h4>
      <small class="text-muted">Register your face once using your live camera for daily attendance verification. Raw images are never stored in Smart HRMS.</small>
    </div>

    ${health.status !== "connected" ? `
      <div class="alert alert-warning">
        <i class="bi bi-exclamation-triangle me-2"></i>
        <strong>CompreFace Service Notice:</strong> ${UI.esc(health.detail || "Service is unreachable.")}
        Enrollment requires a running Exadel CompreFace server configured by your Admin.
      </div>` : ""}

    <div class="row g-3">
      <div class="col-lg-5">
        <div class="surface-card p-4 h-100">
          <h6 class="fw-bold mb-3">1. Registration Status & Biometric Consent</h6>
          <div class="mb-3 small">
            <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Employee ID</span><code>${UI.esc(profile.employee_code)}</code></div>
            <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Current Status</span>${UI.statusBadge(profile.registration_status)}</div>
            <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">HR Authorized</span>${profile.hr_authorized ? "<span class='text-success fw-semibold'>Yes</span>" : "<span class='text-danger fw-semibold'>No</span>"}</div>
            <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Biometric Consent</span>${profile.consent_given ? "<span class='text-success fw-semibold'>Accepted</span>" : "<span class='text-warning fw-semibold'>Required</span>"}</div>
            <div class="d-flex justify-content-between py-1"><span class="text-muted">Registered On</span><span>${UI.fmtDateTime(profile.registered_at)}</span></div>
          </div>

          <div class="bg-light rounded p-3 small mb-3">
            <strong>Informed Biometric Privacy Notice (v1.0)</strong>
            <p class="text-muted mb-2 mt-1">
              Your live camera capture is transmitted securely to your company's isolated Exadel CompreFace service strictly for attendance identity verification.
              Smart HRMS stores only your encrypted subject reference and verification timestamps—never raw photos. You may request revocation and deletion via HR at any time.
            </p>
            <div class="form-check">
              <input class="form-check-input" type="checkbox" id="biometricConsentChk" ${profile.consent_given ? "checked" : ""}>
              <label class="form-check-label fw-semibold" for="biometricConsentChk">
                I give my informed consent to biometric face enrollment for attendance verification.
              </label>
            </div>
          </div>
          <button class="btn btn-outline-primary w-100" id="btnSaveConsent">
            <i class="bi bi-shield-check me-1"></i>Save Biometric Consent
          </button>
        </div>
      </div>

      <div class="col-lg-7">
        <div class="surface-card p-4 h-100">
          <h6 class="fw-bold mb-3">2. Live Camera Enrollment</h6>
          <div class="camera-stage mb-3">
            <video id="enrollVideo" autoplay playsinline muted></video>
            <div class="camera-guide-oval"></div>
          </div>
          <div id="enrollCamStatus" class="small text-muted mb-3">Click "Start Camera" to begin live face capture.</div>
          <div class="d-flex flex-wrap gap-2">
            <button class="btn btn-outline-secondary" id="btnStartEnrollCam"><i class="bi bi-camera-video me-1"></i>Start Camera</button>
            <button class="btn btn-primary" id="btnCaptureEnroll" ${(!profile.consent_given || !profile.hr_authorized) ? "disabled" : ""}>
              <i class="bi bi-person-bounding-box me-1"></i>Capture & Register Face
            </button>
            <button class="btn btn-outline-danger" id="btnStopEnrollCam"><i class="bi bi-stop-circle me-1"></i>Stop</button>
          </div>
          <div id="enrollFeedback" class="mt-3"></div>
        </div>
      </div>
    </div>`;

  const videoEl = document.getElementById("enrollVideo");
  const statusEl = document.getElementById("enrollCamStatus");
  const feedbackEl = document.getElementById("enrollFeedback");

  document.getElementById("btnSaveConsent").onclick = async () => {
    const checked = document.getElementById("biometricConsentChk").checked;
    try {
      await API.post("/api/face/consent", { consent_given: checked, consent_version: "1.0" });
      UI.toast(checked ? "Biometric consent saved." : "Consent withdrawn.");
      document.getElementById("btnCaptureEnroll").disabled = !checked || !profile.hr_authorized;
    } catch (e) { UI.toast(e.message, "danger"); }
  };

  document.getElementById("btnStartEnrollCam").onclick = async () => {
    try { await CameraManager.start(videoEl, statusEl); }
    catch (e) { UI.toast(e.message, "danger"); }
  };
  document.getElementById("btnStopEnrollCam").onclick = () => {
    CameraManager.stop();
    statusEl.textContent = "Camera stopped.";
  };

  document.getElementById("btnCaptureEnroll").onclick = async () => {
    const btn = document.getElementById("btnCaptureEnroll");
    btn.disabled = true;
    feedbackEl.innerHTML = "";
    try {
      const blob = await CameraManager.captureBlob(videoEl);
      const fd = new FormData();
      fd.append("file", blob, "face_enroll.jpg");
      const res = await API.post("/api/face/enroll", fd);
      CameraManager.stop();
      UI.toast(res.message, "success");
      feedbackEl.innerHTML = `<div class="alert alert-success mb-0"><i class="bi bi-check-circle me-2"></i>${UI.esc(res.message)}</div>`;
      setTimeout(() => HRMSModules.renderFaceEnrollment(container), 1400);
    } catch (e) {
      feedbackEl.innerHTML = `<div class="alert alert-danger mb-0"><i class="bi bi-x-circle me-2"></i>${UI.esc(e.message)}</div>`;
      UI.toast(e.message, "danger");
    } finally {
      btn.disabled = false;
    }
  };
};
