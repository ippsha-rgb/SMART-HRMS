// Projects & Tasks Management Module
window.HRMSModules = window.HRMSModules || {};

HRMSModules.renderProjects = async function (container, user) {
  const canManage = user.roles.some((r) => ["admin", "project_manager", "hr_manager"].includes(r));
  container.innerHTML = UI.loadingHtml("Loading projects...");
  const [projects, emps] = await Promise.all([
    API.get("/api/projects"),
    canManage ? API.get("/api/employees") : Promise.resolve([]),
  ]);

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">Project Management</h4>
        <small class="text-muted">${projects.length} project(s) visible to your workspace role.</small>
      </div>
      <div class="d-flex gap-2">
        ${canManage ? `<button class="btn btn-primary btn-sm" id="btnCreateProject"><i class="bi bi-folder-plus me-1"></i>New Project</button>` : ""}
        <button class="btn btn-outline-primary btn-sm" onclick="window.AppNav && window.AppNav.go('tasks')"><i class="bi bi-check2-square me-1"></i>View Tasks</button>
      </div>
    </div>

    <div class="row g-3">
      ${projects.length ? projects.map((p) => `
        <div class="col-md-6 col-xl-4">
          <div class="surface-card p-3 h-100 d-flex flex-column">
            <div class="d-flex justify-content-between align-items-start mb-2">
              <div>
                <span class="small text-muted">${UI.esc(p.code || "PROJECT")}</span>
                <h6 class="fw-bold mb-0">${UI.esc(p.name)}</h6>
              </div>
              ${UI.statusBadge(p.priority)}
            </div>
            <p class="small text-muted flex-grow-1">${UI.esc(p.description || "No description provided.")}</p>
            <div class="mb-2">
              <div class="d-flex justify-content-between small mb-1">
                <span>Progress</span><strong>${p.progress_percent}%</strong>
              </div>
              <div class="progress" style="height:7px">
                <div class="progress-bar bg-primary" style="width:${p.progress_percent}%"></div>
              </div>
            </div>
            <div class="d-flex justify-content-between align-items-center small text-muted pt-2 border-top">
              <span>${UI.statusBadge(p.status)}</span>
              <span><i class="bi bi-people me-1"></i>${p.members.length} • <i class="bi bi-list-task ms-1 me-1"></i>${p.task_stats.completed}/${p.task_stats.total}</span>
            </div>
            <div class="d-flex justify-content-between align-items-center small text-muted mt-2">
              <span>Due: ${UI.esc(p.end_date || "TBD")}</span>
              ${canManage ? `<button class="btn btn-link btn-sm p-0 js-add-proj-member" data-proj-id="${p.id}" data-proj-name="${UI.esc(p.name)}">+ Member</button>` : ""}
            </div>
          </div>
        </div>`).join("") : `<div class="col-12"><div class="surface-card empty-state"><i class="bi bi-kanban"></i>No projects created yet.</div></div>`}
    </div>`;

  container.querySelectorAll(".js-add-proj-member").forEach((btn) => {
    btn.onclick = () => HRMSModules.openAddMemberModal(Number(btn.dataset.projId), btn.dataset.projName);
  });

  const createBtn = document.getElementById("btnCreateProject");
  if (createBtn) {
    createBtn.onclick = () => {
      const today = new Date().toISOString().slice(0, 10);
      UI.showModal("Create Project", `
        <form id="newProjForm" class="row g-3">
          <div class="col-md-8"><label class="form-label small">Project Name *</label><input class="form-control" name="name" required></div>
          <div class="col-md-4"><label class="form-label small">Code</label><input class="form-control" name="code" placeholder="PRJ-01"></div>
          <div class="col-12"><label class="form-label small">Description</label><textarea class="form-control" name="description" rows="2"></textarea></div>
          <div class="col-md-6"><label class="form-label small">Start Date *</label><input type="date" class="form-control" name="start_date" value="${today}" required></div>
          <div class="col-md-6"><label class="form-label small">End Date</label><input type="date" class="form-control" name="end_date"></div>
          <div class="col-md-4"><label class="form-label small">Priority</label>
            <select class="form-select" name="priority"><option value="low">Low</option><option value="medium" selected>Medium</option><option value="high">High</option><option value="critical">Critical</option></select>
          </div>
          <div class="col-md-4"><label class="form-label small">Status</label>
            <select class="form-select" name="status"><option value="planning">Planning</option><option value="active" selected>Active</option><option value="on_hold">On Hold</option><option value="completed">Completed</option></select>
          </div>
          <div class="col-md-4"><label class="form-label small">Project Manager</label>
            <select class="form-select" name="project_manager_id"><option value="">-- Self / Auto --</option>${emps.map((e) => `<option value="${e.id}">${UI.esc(e.full_name)}</option>`).join("")}</select>
          </div>
          <div class="col-12 text-end"><button type="submit" class="btn btn-primary">Create Project</button></div>
        </form>`, "modal-lg");
      document.getElementById("newProjForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          await API.post("/api/projects", {
            name: fd.get("name"),
            code: fd.get("code") || null,
            description: fd.get("description") || null,
            start_date: fd.get("start_date"),
            end_date: fd.get("end_date") || null,
            priority: fd.get("priority"),
            status: fd.get("status"),
            project_manager_id: fd.get("project_manager_id") ? Number(fd.get("project_manager_id")) : null,
          });
          UI.toast("Project created.");
          UI.closeModal();
          window.AppNav && window.AppNav.reload();
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }
};

HRMSModules.openAddMemberModal = async function (projectId, projectName) {
  const emps = await API.get("/api/employees");
  UI.showModal(`Assign Member — ${projectName}`, `
    <form id="addMemForm" class="row g-3">
      <div class="col-12"><label class="form-label small">Employee</label>
        <select class="form-select" name="employee_id">${emps.map((e) => `<option value="${e.id}">${UI.esc(e.full_name)} (${UI.esc(e.employee_code)})</option>`).join("")}</select>
      </div>
      <div class="col-12"><label class="form-label small">Role in Project</label><input class="form-control" name="role_in_project" value="Developer"></div>
      <div class="col-12 text-end"><button class="btn btn-primary">Assign Member</button></div>
    </form>`);
  document.getElementById("addMemForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    try {
      await API.post(`/api/projects/${projectId}/members`, {
        employee_id: Number(fd.get("employee_id")),
        role_in_project: fd.get("role_in_project"),
      });
      UI.toast("Member assigned.");
      UI.closeModal();
      window.AppNav && window.AppNav.reload();
    } catch (e) { UI.toast(e.message, "danger"); }
  };
};

HRMSModules.renderTasks = async function (container, user) {
  const canManage = user.roles.some((r) => ["admin", "project_manager", "hr_manager"].includes(r));
  container.innerHTML = UI.loadingHtml("Loading tasks...");
  const [tasks, projects, emps] = await Promise.all([
    API.get("/api/tasks"),
    API.get("/api/projects"),
    canManage ? API.get("/api/employees") : Promise.resolve([]),
  ]);

  container.innerHTML = `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <div>
        <h4 class="fw-bold mb-0">${canManage ? "Task Management" : "My Assigned Tasks"}</h4>
        <small class="text-muted">${tasks.length} task(s)</small>
      </div>
      ${canManage ? `<button class="btn btn-primary btn-sm" id="btnNewTask"><i class="bi bi-plus-lg me-1"></i>New Task</button>` : ""}
    </div>

    <div class="surface-card overflow-hidden">
      <div class="table-responsive">
        <table class="table table-hover table-hrms mb-0">
          <thead>
            <tr>
              <th>Task</th>
              <th>Project</th>
              <th>Assignee</th>
              <th>Priority</th>
              <th>Due Date</th>
              <th>Progress</th>
              <th>Status</th>
              <th class="text-end">Actions</th>
            </tr>
          </thead>
          <tbody id="tasksTableBody"></tbody>
        </table>
      </div>
      <div id="tasksPager"></div>
    </div>`;

  UI.paginate({
    rows: tasks,
    pagerEl: document.getElementById("tasksPager"),
    pageSize: 10,
    onRender: (slice) => {
      const tbody = document.getElementById("tasksTableBody");
      if (!slice.length) {
        tbody.innerHTML = `<tr><td colspan="8"><div class="empty-state"><i class="bi bi-check2-circle"></i>No tasks found.</div></td></tr>`;
        return;
      }
      tbody.innerHTML = slice.map((t) => `
        <tr>
          <td>
            <div class="fw-semibold">${UI.esc(t.title)}</div>
            ${t.is_overdue ? `<span class="badge badge-soft-danger">Overdue</span>` : ""}
          </td>
          <td class="small">${UI.esc(t.project_name || "-")}</td>
          <td class="small">${UI.esc(t.assignee_name || "Unassigned")}</td>
          <td>${UI.statusBadge(t.priority)}</td>
          <td class="small text-nowrap">${UI.esc(t.due_date || "-")}</td>
          <td style="min-width:110px">
            <div class="d-flex align-items-center gap-2">
              <div class="progress flex-grow-1" style="height:6px"><div class="progress-bar" style="width:${t.progress_percent}%"></div></div>
              <small>${t.progress_percent}%</small>
            </div>
          </td>
          <td>
            <select class="form-select form-select-sm" style="min-width:130px" onchange="HRMSModules.updateTaskStatus(${t.id}, this.value)">
              ${["todo","in_progress","in_review","completed"].map((st) => `<option value="${st}" ${t.status === st ? "selected" : ""}>${st.replace("_"," ").toUpperCase()}</option>`).join("")}
            </select>
          </td>
          <td class="text-end">
            <button class="btn btn-sm btn-outline-secondary js-task-comments" data-task-id="${t.id}" data-task-title="${UI.esc(t.title)}"><i class="bi bi-chat-left-text"></i></button>
          </td>
        </tr>`).join("");
      tbody.querySelectorAll(".js-task-comments").forEach((btn) => {
        btn.onclick = () => HRMSModules.openTaskComments(Number(btn.dataset.taskId), btn.dataset.taskTitle);
      });
    },
  });

  const btnNew = document.getElementById("btnNewTask");
  if (btnNew) {
    btnNew.onclick = () => {
      if (!projects.length) { UI.toast("Create a project first before adding tasks.", "warning"); return; }
      UI.showModal("Create Task", `
        <form id="newTaskForm" class="row g-3">
          <div class="col-12"><label class="form-label small">Project *</label>
            <select class="form-select" name="project_id" required>${projects.map((p) => `<option value="${p.id}">${UI.esc(p.name)}</option>`).join("")}</select>
          </div>
          <div class="col-12"><label class="form-label small">Task Title *</label><input class="form-control" name="title" required></div>
          <div class="col-12"><label class="form-label small">Description</label><textarea class="form-control" name="description" rows="2"></textarea></div>
          <div class="col-md-4"><label class="form-label small">Assignee</label>
            <select class="form-select" name="assignee_id"><option value="">-- Unassigned --</option>${emps.map((e) => `<option value="${e.id}">${UI.esc(e.full_name)}</option>`).join("")}</select>
          </div>
          <div class="col-md-4"><label class="form-label small">Priority</label>
            <select class="form-select" name="priority"><option value="low">Low</option><option value="medium" selected>Medium</option><option value="high">High</option><option value="critical">Critical</option></select>
          </div>
          <div class="col-md-4"><label class="form-label small">Due Date</label><input type="date" class="form-control" name="due_date"></div>
          <div class="col-12 text-end"><button type="submit" class="btn btn-primary">Create Task</button></div>
        </form>`);
      document.getElementById("newTaskForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.target);
        try {
          await API.post("/api/tasks", {
            project_id: Number(fd.get("project_id")),
            title: fd.get("title"),
            description: fd.get("description") || null,
            assignee_id: fd.get("assignee_id") ? Number(fd.get("assignee_id")) : null,
            priority: fd.get("priority"),
            due_date: fd.get("due_date") || null,
          });
          UI.toast("Task created.");
          UI.closeModal();
          window.AppNav && window.AppNav.reload();
        } catch (e) { UI.toast(e.message, "danger"); }
      };
    };
  }
};

HRMSModules.updateTaskStatus = async function (taskId, status) {
  const progressMap = { todo: 0, in_progress: 50, in_review: 80, completed: 100 };
  try {
    await API.put(`/api/tasks/${taskId}`, { status, progress_percent: progressMap[status] ?? 50 });
    UI.toast("Task status updated.");
    window.AppNav && window.AppNav.reload();
  } catch (e) { UI.toast(e.message, "danger"); }
};

HRMSModules.openTaskComments = async function (taskId, title) {
  const comments = await API.get(`/api/tasks/${taskId}/comments`);
  UI.showModal(`Comments — ${title}`, `
    <div class="mb-3" style="max-height:280px;overflow-y:auto">
      ${comments.length ? comments.map((c) => `
        <div class="p-2 mb-2 bg-light rounded">
          <div class="d-flex justify-content-between small"><strong class="text-primary">${UI.esc(c.author_name)}</strong><span class="text-muted">${UI.fmtDateTime(c.created_at)}</span></div>
          <div class="small mt-1">${UI.esc(c.comment)}</div>
        </div>`).join("") : `<div class="small text-muted text-center py-3">No comments yet.</div>`}
    </div>
    <form id="taskCommentForm" class="d-flex gap-2">
      <input class="form-control form-control-sm" name="comment" placeholder="Write a comment..." required>
      <button class="btn btn-primary btn-sm">Post</button>
    </form>`);
  document.getElementById("taskCommentForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    try {
      await API.post(`/api/tasks/${taskId}/comments`, { comment: fd.get("comment") });
      HRMSModules.openTaskComments(taskId, title);
    } catch (e) { UI.toast(e.message, "danger"); }
  };
};
