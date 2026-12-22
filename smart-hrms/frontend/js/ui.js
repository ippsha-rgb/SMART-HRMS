// Shared UI helpers: escaping, toasts, badges, modal, auth guard
const UI = {
  esc(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  initials(name) {
    return (name || "U")
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((s) => s[0].toUpperCase())
      .join("");
  },

  fmtDate(iso) {
    if (!iso) return "-";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  },

  fmtDateTime(iso) {
    if (!iso) return "-";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleString(undefined, {
      year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  },

  fmtTime(iso) {
    if (!iso) return "-";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  },

  fmtMoney(val, currency = "USD") {
    return `${currency} ${Number(val || 0).toLocaleString(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  },

  statusBadge(status) {
    const s = String(status || "").toLowerCase();
    const map = {
      active: "badge-soft-success",
      present: "badge-soft-success",
      registered: "badge-soft-success",
      approved: "badge-soft-success",
      completed: "badge-soft-success",
      paid: "badge-soft-success",
      verified: "badge-soft-success",
      enrolled: "badge-soft-success",
      late: "badge-soft-warning",
      pending: "badge-soft-warning",
      pending_approval: "badge-soft-warning",
      pending_activation: "badge-soft-warning",
      probation: "badge-soft-warning",
      half_day: "badge-soft-warning",
      in_review: "badge-soft-warning",
      on_hold: "badge-soft-warning",
      planning: "badge-soft-info",
      in_progress: "badge-soft-primary",
      on_leave: "badge-soft-info",
      absent: "badge-soft-danger",
      rejected: "badge-soft-danger",
      revoked: "badge-soft-danger",
      verification_failed: "badge-soft-danger",
      inactive: "badge-soft-secondary",
      resigned: "badge-soft-secondary",
      terminated: "badge-soft-danger",
      not_registered: "badge-soft-secondary",
      critical: "badge-soft-danger",
      high: "badge-soft-warning",
      medium: "badge-soft-info",
      low: "badge-soft-secondary",
      urgent: "badge-soft-danger",
      normal: "badge-soft-info",
    };
    const cls = map[s] || "badge-soft-secondary";
    const label = s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) || "-";
    return `<span class="badge ${cls} rounded-pill px-2 py-1">${this.esc(label)}</span>`;
  },

  toast(message, type = "success") {
    let container = document.getElementById("toastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "toastContainer";
      document.body.appendChild(container);
    }
    const bg = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    }[type] || "text-bg-dark";

    const el = document.createElement("div");
    el.className = `toast align-items-center ${bg} border-0 show`;
    el.setAttribute("role", "alert");
    el.innerHTML = `
      <div class="d-flex">
        <div class="toast-body">${this.esc(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" aria-label="Close"></button>
      </div>`;
    el.querySelector("button").onclick = () => el.remove();
    container.appendChild(el);
    setTimeout(() => el.remove(), 4500);
  },

  loadingHtml(text = "Loading data...") {
    return `<div class="text-center py-5 text-muted">
      <div class="spinner-border text-primary mb-2" role="status"></div>
      <div class="small">${this.esc(text)}</div>
    </div>`;
  },

  showModal(title, bodyHtml, sizeClass = "") {
    let modalEl = document.getElementById("hrmsDynamicModal");
    if (!modalEl) {
      modalEl = document.createElement("div");
      modalEl.id = "hrmsDynamicModal";
      modalEl.className = "modal fade";
      modalEl.tabIndex = -1;
      document.body.appendChild(modalEl);
    }
    modalEl.innerHTML = `
      <div class="modal-dialog ${sizeClass} modal-dialog-scrollable">
        <div class="modal-content border-0 shadow">
          <div class="modal-header">
            <h5 class="modal-title fw-semibold">${this.esc(title)}</h5>
            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
          </div>
          <div class="modal-body">${bodyHtml}</div>
        </div>
      </div>`;
    const instance = bootstrap.Modal.getOrCreateInstance(modalEl);
    instance.show();
    return instance;
  },

  closeModal() {
    const modalEl = document.getElementById("hrmsDynamicModal");
    if (modalEl) {
      const inst = bootstrap.Modal.getInstance(modalEl);
      if (inst) inst.hide();
    }
  },

  async requireAuth(allowedRoles = []) {
    if (!API.getToken()) {
      window.location.href = "login.html";
      return null;
    }
    try {
      const me = await API.get("/api/auth/me");
      API.setSession(API.getToken(), me);
      if (allowedRoles.length && !me.roles.some((r) => allowedRoles.includes(r))) {
        UI.toast("Redirecting to your authorized dashboard.", "warning");
        API.redirectToDashboard(me.primary_role);
        return null;
      }
      return me;
    } catch {
      return null;
    }
  },

  initShellControls(user, onLogout) {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const backdrop = document.getElementById("sidebarBackdrop");
    if (toggleBtn) {
      toggleBtn.onclick = () => {
        if (window.innerWidth < 992) {
          document.body.classList.toggle("sidebar-open");
        } else {
          document.body.classList.toggle("sidebar-collapsed");
        }
      };
    }
    if (backdrop) {
      backdrop.onclick = () => document.body.classList.remove("sidebar-open");
    }

    const companyEl = document.getElementById("shellCompanyName");
    if (companyEl) companyEl.textContent = `${user.company_name} (${user.company_code})`;
    const userNameEl = document.getElementById("shellUserName");
    if (userNameEl) userNameEl.textContent = user.full_name;
    const userRoleEl = document.getElementById("shellUserRole");
    if (userRoleEl) userRoleEl.textContent = user.primary_role.replace(/_/g, " ").toUpperCase();
    const avatarEl = document.getElementById("shellUserAvatar");
    if (avatarEl) avatarEl.textContent = this.initials(user.full_name);

    const logoutBtns = document.querySelectorAll(".js-logout-btn");
    logoutBtns.forEach((btn) => {
      btn.onclick = async () => {
        try { await API.post("/api/auth/logout"); } catch {}
        API.clearSession();
        if (onLogout) onLogout();
        window.location.href = "login.html";
      };
    });
  },
};
