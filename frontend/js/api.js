// Centralized REST API client for Smart HRMS
const API = {
  TOKEN_KEY: "smart_hrms_token",
  USER_KEY: "smart_hrms_user",

  getToken() {
    return localStorage.getItem(this.TOKEN_KEY);
  },

  setSession(token, user) {
    localStorage.setItem(this.TOKEN_KEY, token);
    localStorage.setItem(this.USER_KEY, JSON.stringify(user));
  },

  getUser() {
    try {
      return JSON.parse(localStorage.getItem(this.USER_KEY) || "null");
    } catch {
      return null;
    }
  },

  clearSession() {
    localStorage.removeItem(this.TOKEN_KEY);
    localStorage.removeItem(this.USER_KEY);
  },

  redirectToDashboard(role) {
    const map = {
      admin: "admin-dashboard.html",
      hr_manager: "hr-dashboard.html",
      project_manager: "pm-dashboard.html",
      employee: "employee-dashboard.html",
    };
    window.location.href = map[role] || "employee-dashboard.html";
  },

  async request(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    const token = this.getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    const res = await fetch(path, { ...options, headers });

    if (res.status === 401 && !options.skipAuthRedirect) {
      this.clearSession();
      window.location.href = "login.html?reason=session_expired";
      throw new Error("Session expired");
    }

    if (options.rawResponse) {
      if (!res.ok) {
        const errText = await res.text();
        let detail = errText;
        try { detail = JSON.parse(errText).detail || detail; } catch {}
        throw new Error(detail || `HTTP ${res.status}`);
      }
      return res;
    }

    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : null;
    if (!res.ok) {
      let msg = (data && data.detail) || `Request failed (${res.status})`;
      if (Array.isArray(msg)) {
        msg = msg.map((e) => `${(e.loc || []).slice(-1)[0]}: ${e.msg}`).join("; ");
      }
      const err = new Error(msg);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  },

  get(path) {
    return this.request(path, { method: "GET" });
  },

  post(path, body, options = {}) {
    return this.request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body || {}),
      ...options,
    });
  },

  put(path, body) {
    return this.request(path, {
      method: "PUT",
      body: JSON.stringify(body || {}),
    });
  },

  patch(path, body) {
    return this.request(path, {
      method: "PATCH",
      body: JSON.stringify(body || {}),
    });
  },

  delete(path) {
    return this.request(path, { method: "DELETE" });
  },

  async download(path, fallbackFilename) {
    const res = await this.request(path, { method: "GET", rawResponse: true });
    const blob = await res.blob();
    const disp = res.headers.get("content-disposition") || "";
    const match = disp.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : fallbackFilename || "download";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
