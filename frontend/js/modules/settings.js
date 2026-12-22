// Company Settings, CompreFace Config, Users/RBAC & Profile Settings Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderSettings = async function (container, user) {
  const isAdmin = user.roles.includes("admin");
  const isHR = user.roles.includes("hr_manager");
  container.innerHTML = UI.loadingHtml("Loading settings...");

  const s = await API.get("/api/company/settings");
  const users = isAdmin ? await API.get("/api/auth/users") : [];

  container.innerHTML = `
    <div class="mb-3">
      <h4 class="fw-bold mb-0">Settings</h4>
      <small class="text-muted">Manage workspace policies, Exadel CompreFace integration, account security, and user roles.</small>
    </div>

    <div class="row g-3">
      ${(isAdmin || isHR) ? `
        <div class="col-lg-7">
          <form id="companySettingsForm" class="surface-card p-4">
            <h6 class="fw-bold mb-3"><i class="bi bi-building-gear me-2 text-primary"></i>Company & Attendance Policies</h6>
            <div class="row g-3">
              <div class="col-md-8"><label class="form-label small">Company Name</label><input class="form-control" name="name" value="${UI.esc(s.name)}"></div>
              <div class="col-md-4"><label class="form-label small">Company Code</label><input class="form-control" value="${UI.esc(s.company_code)}" disabled></div>
              <div class="col-md-4"><label class="form-label small">Work Start Time</label><input type="time" class="form-control" name="work_start_time" value="${UI.esc(s.work_start_time)}"></div>
              <div class="col-md-4"><label class="form-label small">Work End Time</label><input type="time" class="form-control" name="work_end_time" value="${UI.esc(s.work_end_time)}"></div>
              <div class="col-md-4"><label class="form-label small">Grace Period (min)</label><input type="number" class="form-control" name="grace_period_minutes" value="${s.grace_period_minutes}"></div>
              <div class="col-md-6"><label class="form-label small">Currency</label><input class="form-control" name="currency" value="${UI.esc(s.currency)}"></div>
              <div class="col-md-6"><label class="form-label small">Similarity Threshold (0.50–0.99)</label><input type="number" step="0.01" min="0.5" max="0.99" class="form-control" name="face_similarity_threshold" value="${s.face_similarity_threshold}"></div>
              <div class="col-12">
                <div class="form-check form-switch">
                  <input class="form-check-input" type="checkbox" id="chkManualFallback" ${s.allow_manual_attendance_fallback ? "checked" : ""}>
                  <label class="form-check-label small" for="chkManualFallback">Allow manual attendance fallback requests when CompreFace is unavailable</label>
                </div>
                <div class="form-check form-switch mt-1">
                  <input class="form-check-input" type="checkbox" id="chkRequireLiveness" ${s.face_require_liveness ? "checked" : ""}>
                  <label class="form-check-label small" for="chkRequireLiveness">Enforce liveness/anti-spoofing plugin signal (enable only when active in CompreFace)</label>
                </div>
              </div>

              ${isAdmin ? `
                <div class="col-12 pt-3 border-top">
                  <h6 class="fw-bold text-primary mb-2"><i class="bi bi-shield-lock me-2"></i>Exadel CompreFace API (Company-Isolated Collection)</h6>
                  <div class="small text-muted mb-2">Each company uses its own CompreFace Recognition Service API key. Stored encrypted on server; never exposed to browser JS.</div>
                  <div class="row g-2">
                    <div class="col-md-6">
                      <label class="form-label small">CompreFace Base URL</label>
                      <input class="form-control" name="compreface_base_url" value="${UI.esc(s.compreface_base_url || "http://localhost:8001")}" placeholder="http://localhost:8001">
                    </div>
                    <div class="col-md-6">
                      <label class="form-label small">Recognition Service API Key ${s.compreface_configured ? `<span class="badge badge-soft-success">${UI.esc(s.compreface_api_key_masked)}</span>` : `<span class="badge badge-soft-warning">Not Set</span>`}</label>
                      <input type="password" class="form-control" name="compreface_api_key" placeholder="Enter new API key to update...">
                    </div>
                    <div class="col-12 d-flex flex-wrap align-items-center justify-content-between gap-2 pt-1">
                      <span id="cfTestStatus" class="small text-muted">Save settings first, then verify live connectivity.</span>
                      <button type="button" class="btn btn-outline-secondary btn-sm" id="btnTestCompreFace"><i class="bi bi-plug me-1"></i>Test Connection</button>
                    </div>
                  </div>
                </div>
                <div class="col-12 pt-3 border-top">
                  <h6 class="fw-bold text-primary mb-2"><i class="bi bi-envelope-check me-2"></i>Email Delivery (SMTP / Gmail)</h6>
                  <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
                    <span id="smtpTestStatus" class="small text-muted">Sends a test email to <strong>${UI.esc(user.email)}</strong> to verify live delivery.</span>
                    <button type="button" class="btn btn-outline-secondary btn-sm" id="btnTestSmtp"><i class="bi bi-send me-1"></i>Send Test Email</button>
                  </div>
                </div>` : ""}

              <div class="col-12 text-end pt-2">
                <button type="submit" class="btn btn-primary">Save Settings</button>
              </div>
            </div>
          </form>
        </div>` : ""}

      <div class="${(isAdmin || isHR) ? "col-lg-5" : "col-lg-6"}">
        <form id="changePwForm" class="surface-card p-4 mb-3">
          <h6 class="fw-bold mb-3"><i class="bi bi-key me-2 text-primary"></i>Change Password</h6>
          <div class="mb-2"><label class="form-label small">Current Password</label><input type="password" class="form-control" name="current_password" required></div>
          <div class="mb-3"><label class="form-label small">New Password (min 8 chars)</label><input type="password" class="form-control" name="new_password" minlength="8" required></div>
          <button type="submit" class="btn btn-outline-primary w-100">Update Password</button>
        </form>

        <div class="surface-card p-4">
          <h6 class="fw-bold mb-2"><i class="bi bi-info-circle me-2 text-primary"></i>Workspace Info</h6>
          <div class="small">
            <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Company</span><strong>${UI.esc(s.name)}</strong></div>
            <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Company ID</span><code>${UI.esc(s.company_code)}</code></div>
            <div class="d-flex justify-content-between py-1"><span class="text-muted">Role</span><strong>${UI.esc(user.primary_role.replace(/_/g, " ").toUpperCase())}</strong></div>
          </div>
        </div>
      </div>

      ${isAdmin ? `
        <div class="col-12">
          <div class="surface-card overflow-hidden">
            <div class="p-3 border-bottom d-flex justify-content-between align-items-center">
              <h6 class="fw-bold mb-0"><i class="bi bi-people-fill me-2 text-primary"></i>User Accounts & RBAC (${users.length})</h6>
              <button class="btn btn-primary btn-sm" id="btnAddSysUser"><i class="bi bi-person-plus me-1"></i>Add Manager / User</button>
            </div>
            <div class="table-responsive">
              <table class="table table-hover table-hrms mb-0">
                <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last Login</th><th class="text-end">Action</th></tr></thead>
                <tbody>
                  ${users.map((u) => `
                    <tr>
                      <td class="fw-semibold">${UI.esc(u.full_name)}</td>
                      <td class="small">${UI.esc(u.email)}</td>
                      <td><span class="badge badge-soft-primary">${UI.esc(u.primary_role.replace(/_/g, " "))}</span></td>
                      <td>${UI.statusBadge(u.status)}</td>
                      <td class="small">${UI.fmtDateTime(u.last_login_at)}</td>
                      <td class="text-end">
                        ${u.id !== user.id ? `<button class="btn btn-sm btn-outline-${u.is_active ? "danger" : "success"}" onclick="HRMSModules.toggleUserActive(${u.id}, ${!u.is_active})">${u.is_active ? "Deactivate" : "Activate"}</button>` : `<span class="small text-muted">You</span>`}
                      </td>
                    </tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>` : ""}
    </div>`;

  const csForm = document.getElementById("companySettingsForm");
  if (csForm) {
    csForm.onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ev.target);
      const body = {
        name: fd.get("name"),
        work_start_time: fd.get("work_start_time"),
        work_end_time: fd.get("work_end_time"),
        grace_period_minutes: Number(fd.get("grace_period_minutes")),
        currency: fd.get("currency"),
        face_similarity_threshold: Number(fd.get("face_similarity_threshold")),
        allow_manual_attendance_fallback: document.getElementById("chkManualFallback").checked,
        face_require_liveness: document.getElementById("chkRequireLiveness").checked,
      };
      if (isAdmin) {
        body.compreface_base_url = fd.get("compreface_base_url");
        if (fd.get("compreface_api_key")) body.compreface_api_key = fd.get("compreface_api_key");
      }
      try {
        await API.put("/api/company/settings", body);
        UI.toast("Settings updated successfully.");
        HRMSModules.renderSettings(container, user);
      } catch (e) { UI.toast(e.message, "danger"); }
    };
  }

  const testCfBtn = document.getElementById("btnTestCompreFace");
  if (testCfBtn) {
    testCfBtn.onclick = async () => {
      const box = document.getElementById("cfTestStatus");
      testCfBtn.disabled = true;
      box.className = "small text-muted";
      box.textContent = "Testing connection...";
      try {
        const res = await API.get("/api/face/health");
        if (res.status === "connected") {
          box.className = "small text-success fw-semibold";
          box.textContent = `Connected (${res.subject_count} subject(s) in collection)`;
        } else {
          box.className = "small text-warning fw-semibold";
          box.textContent = res.detail || "Service unavailable.";
        }
      } catch (e) {
        box.className = "small text-danger";
        box.textContent = e.message;
      } finally {
        testCfBtn.disabled = false;
      }
    };
  }

  const testSmtpBtn = document.getElementById("btnTestSmtp");
  if (testSmtpBtn) {
    testSmtpBtn.onclick = async () => {
      const box = document.getElementById("smtpTestStatus");
      testSmtpBtn.disabled = true;
      box.className = "small text-muted";
      box.textContent = "Sending test email...";
      try {
        const res = await API.post("/api/company/test-email");
        if (res.sent) {
          box.className = "small text-success fw-semibold";
          box.textContent = `Test email sent to ${res.recipient}! Check Inbox (and Spam).`;
          UI.toast("SMTP test email sent!", "success");
        } else {
          const d = res.diagnostics;
          const meta = d
            ? ` (provider=${d.provider}, user=${d.smtp_username_preview || "-"}, pw_len=${d.smtp_password_length}, port=${d.smtp_port})`
            : "";
          box.className = "small text-danger fw-semibold";
          box.textContent = `Failed: ${res.error || "Unknown email error."}${meta}`;
          UI.toast("Email test failed.", "danger");
        }
      } catch (e) {
        box.className = "small text-danger";
        box.textContent = e.message;
      } finally {
        testSmtpBtn.disabled = false;
      }
    };
  }

  document.getElementById("changePwForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    try {
      await API.post("/api/auth/change-password", {
        current_password: fd.get("current_password"),
        new_password: fd.get("new_password"),
      });
      UI.toast("Password updated successfully.");
      ev.target.reset();
    } catch (e) { UI.toast(e.message, "danger"); }
  };

  const addSysBtn = document.getElementById("btnAddSysUser");
  if (addSysBtn) {
    addSysBtn.onclick = () => {
      UI.showModal("Create HR / Project Manager / Admin Account", `
        <form id="sysUserForm" class="row g-3">
          <div class="col-12"><label class="form-label small">Full Name *</label><input class="form-control" name="full_name" required></div>
          <div class="col-12"><label class="form-label small">Email *</label><input type="email" class="form-control" name="email" required></div>
          <div class="col-md-6"><label class="form-label small">Role</label>
            <select class="form-select" name="role">
              <option value="hr_manager">HR Manager</option>
              <option value="project_manager">Project Manager</option>
              <option value="employee">Employee</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <div class="col-md-6"><label class="form-label small">Initial Password (optional)</label><input type="password" class="form-control" name="password" minlength="8" placeholder="Leave blank to email invite"></div>
          <div class="col-12 text-end"><button type="submit" class="btn btn-primary">Create Account</button></div>
        </form>`);
      document.getElementById("sysUserForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          const res = await API.post("/api/auth/users", {
            full_name: fd.get("full_name"),
            email: fd.get("email"),
            role: fd.get("role"),
            password: fd.get("password") || null,
          });
          UI.toast("User account created.");
          UI.closeModal();
          HRMSModules.renderSettings(container, user);
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }
};

HRMSModules.toggleUserActive = async function (userId, active) {
  try {
    await API.patch(`/api/auth/users/${userId}`, { is_active: active });
    UI.toast(`User ${active ? "activated" : "deactivated"}.`);
    window.AppNav && window.AppNav.reload();
  } catch (e) { UI.toast(e.message, "danger"); }
};
