// Employee Self-Service Dashboard Controller
(async () => {
  const user = await UI.requireAuth(["employee", "admin", "hr_manager", "project_manager"]);
  if (!user) return;
  UI.initShellControls(user, () => CameraManager.stop());

  const content = document.getElementById("mainContent");
  let activeKey = "dashboard";

  const renderEmployeeHome = async (c) => {
    c.innerHTML = UI.loadingHtml("Loading your workspace...");
    const data = await API.get("/api/dashboards/employee");
    const k = data.kpis;
    const t = data.today_attendance;

    c.innerHTML = `
      <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h4 class="fw-bold mb-0">Welcome, ${UI.esc(user.full_name)}</h4>
          <small class="text-muted">Personal attendance, leave balance, tasks, payslips & biometric registration.</small>
        </div>
        <div class="d-flex gap-2">
          ${k.face_status !== "registered"
            ? `<button class="btn btn-warning btn-sm" onclick="window.AppNav.go('face-registration')"><i class="bi bi-person-bounding-box me-1"></i>Complete Face Registration</button>`
            : `<button class="btn btn-success btn-sm" onclick="window.AppNav.go('attendance')"><i class="bi bi-camera-video me-1"></i>Mark Attendance</button>`}
        </div>
      </div>

      <div class="row g-3 mb-4">
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Today Status</div><div class="mt-1">${UI.statusBadge(t ? t.status : "not_marked")}</div></div><div class="kpi-icon bg-success-subtle text-success"><i class="bi bi-clock"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Present (Month)</div><div class="kpi-value">${k.present_this_month || 0}</div></div><div class="kpi-icon bg-primary-subtle text-primary"><i class="bi bi-calendar-check"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Leave Balance</div><div class="kpi-value">${k.leave_balance_total || 0}</div></div><div class="kpi-icon bg-info-subtle text-info"><i class="bi bi-calendar2-heart"></i></div></div></div>
        <div class="col-6 col-lg-3"><div class="kpi-card"><div><div class="kpi-label">Pending Tasks</div><div class="kpi-value">${k.pending_tasks || 0}</div></div><div class="kpi-icon bg-warning-subtle text-warning"><i class="bi bi-check2-square"></i></div></div></div>
      </div>

      <div class="row g-3">
        <div class="col-lg-7">
          <div class="surface-card p-3 h-100">
            <div class="d-flex justify-content-between align-items-center mb-3">
              <h6 class="fw-bold mb-0">My Assigned Tasks</h6>
              <button class="btn btn-link btn-sm p-0" onclick="window.AppNav.go('tasks')">View all</button>
            </div>
            <div class="table-responsive">
              <table class="table table-sm table-hrms mb-0">
                <thead><tr><th>Task</th><th>Priority</th><th>Due</th><th>Progress</th><th>Status</th></tr></thead>
                <tbody>
                  ${data.my_tasks.length ? data.my_tasks.map((tk) => `
                    <tr>
                      <td class="fw-semibold">${UI.esc(tk.title)}</td>
                      <td>${UI.statusBadge(tk.priority)}</td>
                      <td class="small">${UI.esc(tk.due_date || "-")}</td>
                      <td class="small">${tk.progress_percent}%</td>
                      <td>${UI.statusBadge(tk.status)}</td>
                    </tr>`).join("") : `<tr><td colspan="5" class="text-center text-muted py-4">No tasks assigned yet.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        <div class="col-lg-5">
          <div class="surface-card p-3 mb-3">
            <h6 class="fw-bold mb-2">Today's Check-in / Check-out</h6>
            <div class="small">
              <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Check-in</span><strong>${t && t.check_in_time ? UI.fmtTime(t.check_in_time) : "Not marked"}</strong></div>
              <div class="d-flex justify-content-between py-1 border-bottom"><span class="text-muted">Check-out</span><strong>${t && t.check_out_time ? UI.fmtTime(t.check_out_time) : "Not marked"}</strong></div>
              <div class="d-flex justify-content-between py-1"><span class="text-muted">Face Profile</span>${UI.statusBadge(k.face_status)}</div>
            </div>
          </div>
          <div class="surface-card p-3">
            <h6 class="fw-bold mb-2">Recent Notifications (${k.unread_notifications || 0} unread)</h6>
            <div class="list-group list-group-flush small">
              ${data.notifications.length ? data.notifications.map((n) => `
                <div class="list-group-item px-0">
                  <div class="fw-semibold">${UI.esc(n.title)}</div>
                  <div class="text-muted">${UI.esc(n.message)}</div>
                </div>`).join("") : `<div class="text-muted">No notifications.</div>`}
            </div>
          </div>
        </div>
      </div>`;
  };

  const renderMyProfile = async (c) => {
    c.innerHTML = UI.loadingHtml("Loading your profile...");
    const p = await API.get("/api/employees/me");
    c.innerHTML = `
      <h4 class="fw-bold mb-3">My Profile</h4>
      <div class="row g-3">
        <div class="col-lg-5">
          <div class="surface-card p-4">
            <div class="d-flex align-items-center gap-3 mb-3">
              ${p.profile_photo_url ? `<img src="${UI.esc(p.profile_photo_url)}" class="avatar-circle" style="width:60px;height:60px">` : `<span class="avatar-circle" style="width:60px;height:60px;font-size:1.3rem">${UI.esc(UI.initials(p.full_name))}</span>`}
              <div>
                <h5 class="fw-bold mb-0">${UI.esc(p.full_name)}</h5>
                <div class="small text-muted"><code>${UI.esc(p.employee_code)}</code> • ${UI.esc(p.designation_title || "")}</div>
              </div>
            </div>
            <div class="small">
              <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted">Email</span><span>${UI.esc(p.email)}</span></div>
              <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted">Department</span><span>${UI.esc(p.department_name || "-")}</span></div>
              <div class="d-flex justify-content-between py-2 border-bottom"><span class="text-muted">Joining Date</span><span>${UI.esc(p.joining_date || "-")}</span></div>
              <div class="d-flex justify-content-between py-2"><span class="text-muted">Face Enrollment</span>${UI.statusBadge(p.face_status)}</div>
            </div>
          </div>
        </div>
        <div class="col-lg-7">
          <form id="selfProfileForm" class="surface-card p-4">
            <h6 class="fw-bold mb-3">Update Contact Information</h6>
            <div class="mb-3"><label class="form-label small">Phone Number</label><input class="form-control" name="phone" value="${UI.esc(p.phone || "")}"></div>
            <div class="mb-3"><label class="form-label small">Address</label><textarea class="form-control" name="address" rows="2">${UI.esc(p.address || "")}</textarea></div>
            <div class="mb-3"><label class="form-label small">Emergency Contact</label><input class="form-control" name="emergency_contact" value="${UI.esc(p.emergency_contact || "")}"></div>
            <button type="submit" class="btn btn-primary">Save Profile</button>
          </form>
        </div>
      </div>`;
    document.getElementById("selfProfileForm").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ev.target);
      try {
        await API.put("/api/employees/me", {
          phone: fd.get("phone") || null,
          address: fd.get("address") || null,
          emergency_contact: fd.get("emergency_contact") || null,
        });
        UI.toast("Profile updated.");
      } catch (e) { UI.toast(e.message, "danger"); }
    };
  };

  const routes = {
    dashboard: renderEmployeeHome,
    profile: renderMyProfile,
    "face-registration": (c) => HRMSModules.renderFaceEnrollment(c, user),
    attendance: (c) => HRMSModules.renderAttendance(c, user),
    leaves: (c) => HRMSModules.renderLeaves(c, user),
    payroll: (c) => HRMSModules.renderPayroll(c, user),
    projects: (c) => HRMSModules.renderProjects(c, user),
    tasks: (c) => HRMSModules.renderTasks(c, user),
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
