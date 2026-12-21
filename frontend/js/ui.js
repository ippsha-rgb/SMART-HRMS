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
      cancelled: "badge-soft-secondary",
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

  confirmPromptModal({ title, message, inputLabel = "", inputPlaceholder = "", inputDefault = "", confirmLabel = "Confirm", confirmClass = "btn-primary", onConfirm }) {
    const bodyHtml = `
      <p class="small text-muted mb-3">${this.esc(message)}</p>
      ${inputLabel ? `
        <div class="mb-3">
          <label class="form-label small fw-semibold">${this.esc(inputLabel)}</label>
          <textarea class="form-control form-control-sm" id="modalPromptInput" rows="2" placeholder="${this.esc(inputPlaceholder)}">${this.esc(inputDefault)}</textarea>
        </div>` : ""}
      <div class="d-flex justify-content-end gap-2">
        <button type="button" class="btn btn-outline-secondary btn-sm" data-bs-dismiss="modal">Cancel</button>
        <button type="button" class="btn ${this.esc(confirmClass)} btn-sm" id="modalPromptConfirmBtn">${this.esc(confirmLabel)}</button>
      </div>`;
    this.showModal(title, bodyHtml);
    const btn = document.getElementById("modalPromptConfirmBtn");
    if (btn) {
      btn.onclick = async () => {
        btn.disabled = true;
        const val = inputLabel ? (document.getElementById("modalPromptInput")?.value || "").trim() : undefined;
        try {
          await onConfirm(val);
          this.closeModal();
        } catch (err) {
          this.toast(err.message || "Action failed.", "danger");
          btn.disabled = false;
        }
      };
    }
  },

  async refreshUnreadBell() {
    const badge = document.getElementById("shellNotifBadge");
    if (!badge) return;
    try {
      const unread = await API.get("/api/notifications?unread_only=true");
      const count = Array.isArray(unread) ? unread.length : 0;
      badge.textContent = count > 99 ? "99+" : String(count);
      badge.classList.toggle("d-none", count === 0);
    } catch {}
  },

  /**
   * Reusable client-side table pagination controller.
   * Calls `renderPage(slice)` immediately and whenever page/pageSize changes.
   * Keeps UI clean by showing compact bar only when rows exceed smallest page size (or pageSize > 0).
   */
  paginate({ rows = [], pagerEl, pageSize = 10, onRender }) {
    const list = Array.isArray(rows) ? rows : [];
    let state = { page: 1, size: pageSize };

    const draw = () => {
      const total = list.length;
      const totalPages = Math.max(1, Math.ceil(total / state.size));
      if (state.page > totalPages) state.page = totalPages;
      if (state.page < 1) state.page = 1;
      const startIdx = (state.page - 1) * state.size;
      const endIdx = Math.min(total, startIdx + state.size);

      onRender(list.slice(startIdx, endIdx));

      if (!pagerEl) return;
      if (total <= 10 && state.size === 10) {
        pagerEl.innerHTML = total ? `<div class="pager-bar"><span class="small text-muted">Showing ${total} record${total === 1 ? "" : "s"}</span></div>` : "";
        return;
      }
      pagerEl.innerHTML = `
        <div class="pager-bar">
          <div class="d-flex align-items-center gap-2 small text-muted">
            <span>Showing <strong>${total ? startIdx + 1 : 0}–${endIdx}</strong> of <strong>${total}</strong></span>
            <select class="form-select form-select-sm pager-size" aria-label="Rows per page" style="width:auto">
              ${[10, 25, 50, 100].map((sz) => `<option value="${sz}" ${sz === state.size ? "selected" : ""}>${sz} / page</option>`).join("")}
            </select>
          </div>
          <div class="btn-group btn-group-sm" role="group" aria-label="Pagination">
            <button type="button" class="btn btn-outline-secondary js-pg-prev" ${state.page <= 1 ? "disabled" : ""}><i class="bi bi-chevron-left"></i> Prev</button>
            <button type="button" class="btn btn-light disabled fw-semibold">${state.page} / ${totalPages}</button>
            <button type="button" class="btn btn-outline-secondary js-pg-next" ${state.page >= totalPages ? "disabled" : ""}>Next <i class="bi bi-chevron-right"></i></button>
          </div>
        </div>`;
      const sel = pagerEl.querySelector(".pager-size");
      if (sel) sel.onchange = () => { state.size = Number(sel.value); state.page = 1; draw(); };
      const prev = pagerEl.querySelector(".js-pg-prev");
      if (prev) prev.onclick = () => { if (state.page > 1) { state.page--; draw(); } };
      const next = pagerEl.querySelector(".js-pg-next");
      if (next) next.onclick = () => { if (state.page < totalPages) { state.page++; draw(); } };
    };

    draw();
    return {
      update(newRows) {
        list.length = 0;
        list.push(...(Array.isArray(newRows) ? newRows : []));
        state.page = 1;
        draw();
      },
    };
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

    const bellBtn = document.getElementById("shellNotifBell");
    if (bellBtn) {
      bellBtn.onclick = () => window.AppNav && window.AppNav.go("notifications");
    }
    this.refreshUnreadBell();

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
