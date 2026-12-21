// Notifications & Company Announcements Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderNotifications = async function (container, user) {
  const isHR = user.roles.includes("admin") || user.roles.includes("hr_manager");
  container.innerHTML = UI.loadingHtml("Loading notifications...");
  const [notifs, announcements] = await Promise.all([
    API.get("/api/notifications"),
    API.get("/api/announcements"),
  ]);

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">Notifications & Announcements</h4>
        <small class="text-muted">Stay up to date with leaves, tasks, biometrics, payroll, and HR updates.</small>
      </div>
      <div class="d-flex gap-2">
        <button class="btn btn-outline-secondary btn-sm" id="btnMarkAllRead"><i class="bi bi-check2-all me-1"></i>Mark All Read</button>
        ${isHR ? `<button class="btn btn-primary btn-sm" id="btnNewAnnouncement"><i class="bi bi-megaphone me-1"></i>Post Announcement</button>` : ""}
      </div>
    </div>

    <div class="row g-3">
      <div class="col-lg-7">
        <div class="surface-card overflow-hidden">
          <div class="p-3 border-bottom fw-bold">Inbox (${notifs.length})</div>
          <div class="list-group list-group-flush">
            ${notifs.length ? notifs.map((n) => `
              <div class="list-group-item ${n.is_read ? "" : "bg-primary-subtle bg-opacity-25"}">
                <div class="d-flex justify-content-between align-items-start gap-2">
                  <div>
                    <div class="fw-semibold small">${!n.is_read ? `<span class="badge bg-primary me-1">New</span>` : ""}${UI.esc(n.title)}</div>
                    <div class="small text-muted mt-1">${UI.esc(n.message)}</div>
                    <div class="text-muted" style="font-size:0.75rem">${UI.esc(n.category)} • ${UI.fmtDateTime(n.created_at)}</div>
                  </div>
                  ${!n.is_read ? `<button class="btn btn-sm btn-link p-0" onclick="HRMSModules.markRead(${n.id})">Mark read</button>` : ""}
                </div>
              </div>`).join("") : `<div class="empty-state py-4"><i class="bi bi-bell-slash"></i>No notifications yet.</div>`}
          </div>
        </div>
      </div>

      <div class="col-lg-5">
        <div class="surface-card overflow-hidden">
          <div class="p-3 border-bottom fw-bold"><i class="bi bi-megaphone me-2 text-primary"></i>Company Announcements</div>
          <div class="list-group list-group-flush">
            ${announcements.length ? announcements.map((a) => `
              <div class="list-group-item">
                <div class="d-flex justify-content-between align-items-center mb-1">
                  <strong class="small">${UI.esc(a.title)}</strong>
                  ${UI.statusBadge(a.priority)}
                </div>
                <p class="small text-muted mb-1">${UI.esc(a.body)}</p>
                <div class="text-muted" style="font-size:0.72rem">${UI.fmtDateTime(a.created_at)}</div>
              </div>`).join("") : `<div class="empty-state py-4"><i class="bi bi-megaphone"></i>No announcements published.</div>`}
          </div>
        </div>
      </div>
    </div>`;

  document.getElementById("btnMarkAllRead").onclick = async () => {
    await API.post("/api/notifications/read-all");
    UI.toast("All notifications marked as read.");
    HRMSModules.renderNotifications(container, user);
  };

  const annBtn = document.getElementById("btnNewAnnouncement");
  if (annBtn) {
    annBtn.onclick = () => {
      UI.showModal("Post Company Announcement", `
        <form id="annForm" class="row g-3">
          <div class="col-12"><label class="form-label small">Title *</label><input class="form-control" name="title" required></div>
          <div class="col-12"><label class="form-label small">Message *</label><textarea class="form-control" name="body" rows="4" required></textarea></div>
          <div class="col-md-6"><label class="form-label small">Priority</label>
            <select class="form-select" name="priority"><option value="low">Low</option><option value="normal" selected>Normal</option><option value="high">High</option><option value="urgent">Urgent</option></select>
          </div>
          <div class="col-md-6"><label class="form-label small">Target Audience</label>
            <select class="form-select" name="target_role"><option value="">All Employees</option><option value="employee">Employees Only</option><option value="project_manager">Project Managers</option><option value="hr_manager">HR Managers</option></select>
          </div>
          <div class="col-12 text-end"><button class="btn btn-primary">Publish Announcement</button></div>
        </form>`);
      document.getElementById("annForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          await API.post("/api/announcements", {
            title: fd.get("title"),
            body: fd.get("body"),
            priority: fd.get("priority"),
            target_role: fd.get("target_role") || null,
          });
          UI.toast("Announcement published & sent.");
          UI.closeModal();
          HRMSModules.renderNotifications(container, user);
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }
};

HRMSModules.markRead = async function (id) {
  await API.post(`/api/notifications/${id}/read`);
  window.AppNav && window.AppNav.reload();
};
