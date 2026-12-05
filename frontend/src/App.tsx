import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  connectBoardSocket,
  createTask,
  deleteTask,
  fetchAuditLogs,
  fetchCurrentUser,
  fetchTasks,
  fetchUsers,
  loginUser,
  registerUser,
  updateTask,
} from "./api";
import { AuditLog, Role, Task, TaskPriority, TaskStatus, User } from "./types";

const TOKEN_STORAGE_KEY = "sprintflow_access_token";

const COLUMNS: { key: TaskStatus; label: string }[] = [
  { key: "TODO", label: "To Do" },
  { key: "IN_PROGRESS", label: "In Progress" },
  { key: "DONE", label: "Done" },
];

export default function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Auth form state
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState<string>("admin_devesh");
  const [fullName, setFullName] = useState<string>("");
  const [password, setPassword] = useState<string>("AdminPassword123!");
  const [registerRole, setRegisterRole] = useState<Role>("MEMBER");
  const [authLoading, setAuthLoading] = useState<boolean>(false);

  // Filter & pagination state
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [priorityFilter, setPriorityFilter] = useState<string>("");
  const [assigneeFilter, setAssigneeFilter] = useState<string>("");
  const [page, setPage] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [totalTasks, setTotalTasks] = useState<number>(0);

  // Task create/edit modal state
  const [modalOpen, setModalOpen] = useState<boolean>(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [formTitle, setFormTitle] = useState<string>("");
  const [formDesc, setFormDesc] = useState<string>("");
  const [formStatus, setFormStatus] = useState<TaskStatus>("TODO");
  const [formPriority, setFormPriority] = useState<TaskPriority>("MEDIUM");
  const [formAssignee, setFormAssignee] = useState<string>("");

  const handleLogout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setCurrentUser(null);
    setTasks([]);
    setAuditLogs([]);
    setWsConnected(false);
  }, []);

  // Debounce keyword search by 300ms
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const loadBoardData = useCallback(async () => {
    if (!token) return;
    try {
      const [taskRes, logsRes, userList] = await Promise.all([
        fetchTasks(token, {
          priority: priorityFilter || undefined,
          assignee: assigneeFilter || undefined,
          q: debouncedSearch || undefined,
          page,
          pageSize: 30,
        }),
        fetchAuditLogs(token, 25),
        fetchUsers(token),
      ]);
      setTasks(taskRes.items);
      setTotalPages(Math.max(1, taskRes.total_pages));
      setTotalTasks(taskRes.total);
      setAuditLogs(logsRes);
      setUsers(userList);
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleLogout();
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load board data.");
    }
  }, [token, priorityFilter, assigneeFilter, debouncedSearch, page, handleLogout]);

  // Verify token and load user profile
  useEffect(() => {
    if (!token) return;
    let active = true;
    fetchCurrentUser(token)
      .then((user) => {
        if (active) setCurrentUser(user);
      })
      .catch(() => {
        if (active) handleLogout();
      });
    return () => {
      active = false;
    };
  }, [token, handleLogout]);

  // Load tasks & audit feed when filters or page change
  useEffect(() => {
    void loadBoardData();
  }, [loadBoardData]);

  // Subscribe to real-time WebSocket board updates
  useEffect(() => {
    if (!token || !currentUser) return;
    return connectBoardSocket(
      (msg) => {
        if (msg.type === "BOARD_UPDATED") {
          void loadBoardData();
        }
      },
      (connected) => setWsConnected(connected)
    );
  }, [token, currentUser, loadBoardData]);

  const groupedTasks = useMemo(() => {
    const map: Record<TaskStatus, Task[]> = {
      TODO: [],
      IN_PROGRESS: [],
      DONE: [],
    };
    for (const task of tasks) {
      map[task.status].push(task);
    }
    return map;
  }, [tasks]);

  async function handleAuthSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthLoading(true);
    setError(null);
    try {
      const response =
        authMode === "login"
          ? await loginUser(username.trim(), password)
          : await registerUser(username.trim(), fullName.trim(), password, registerRole);
      localStorage.setItem(TOKEN_STORAGE_KEY, response.access_token);
      setToken(response.access_token);
      setCurrentUser(response.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setAuthLoading(false);
    }
  }

  function openCreateModal() {
    setEditingTask(null);
    setFormTitle("");
    setFormDesc("");
    setFormStatus("TODO");
    setFormPriority("MEDIUM");
    setFormAssignee(currentUser?.username ?? "");
    setModalOpen(true);
  }

  function openEditModal(task: Task) {
    setEditingTask(task);
    setFormTitle(task.title);
    setFormDesc(task.description);
    setFormStatus(task.status);
    setFormPriority(task.priority);
    setFormAssignee(task.assignee ?? "");
    setModalOpen(true);
  }

  async function handleTaskSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    try {
      if (editingTask) {
        await updateTask(token, editingTask.id, {
          title: formTitle.trim(),
          description: formDesc.trim(),
          status: formStatus,
          priority: formPriority,
          assignee: formAssignee || null,
        });
      } else {
        await createTask(token, {
          title: formTitle.trim(),
          description: formDesc.trim(),
          status: formStatus,
          priority: formPriority,
          assignee: formAssignee || null,
        });
      }
      setModalOpen(false);
      await loadBoardData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save task.");
    }
  }

  async function handleQuickMove(task: Task, nextStatus: TaskStatus) {
    if (!token) return;
    try {
      await updateTask(token, task.id, { status: nextStatus });
      await loadBoardData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to move task.");
    }
  }

  async function handleDelete(taskId: number) {
    if (!token) return;
    try {
      await deleteTask(token, taskId);
      await loadBoardData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  if (!token || !currentUser) {
    return (
      <div className="auth-wrapper">
        <div className="auth-card">
          <h1>SprintFlow Collab</h1>
          <p className="auth-subtitle">
            Real-time Kanban board with JWT RBAC &amp; WebSocket sync
          </p>

          <div className="demo-bar">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setAuthMode("login");
                setUsername("admin_devesh");
                setPassword("AdminPassword123!");
              }}
            >
              Fill Admin Demo
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setAuthMode("login");
                setUsername("dev_ananya");
                setPassword("MemberPassword123!");
              }}
            >
              Fill Member Demo
            </button>
          </div>

          {error && <div className="error-banner">{error}</div>}

          <form onSubmit={handleAuthSubmit}>
            <div className="form-group">
              <label htmlFor="username">Username</label>
              <input
                id="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>

            {authMode === "register" && (
              <>
                <div className="form-group">
                  <label htmlFor="fullName">Full Name</label>
                  <input
                    id="fullName"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    required
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="role">Workspace Role</label>
                  <select
                    id="role"
                    value={registerRole}
                    onChange={(e) => setRegisterRole(e.target.value as Role)}
                  >
                    <option value="MEMBER">MEMBER (Create &amp; Move)</option>
                    <option value="ADMIN">ADMIN (Full Access + Delete)</option>
                  </select>
                </div>
              </>
            )}

            <div className="form-group">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary btn-full"
              disabled={authLoading}
            >
              {authLoading
                ? "Authenticating..."
                : authMode === "login"
                ? "Sign In"
                : "Create Workspace Account"}
            </button>
          </form>

          <div style={{ marginTop: "1rem", textAlign: "center" }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setAuthMode(authMode === "login" ? "register" : "login");
                setError(null);
              }}
            >
              {authMode === "login"
                ? "Need an account? Register"
                : "Already registered? Sign In"}
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <header className="topbar">
        <div className="topbar-brand">
          <h1>SprintFlow Collab</h1>
          <span className="ws-badge">
            <span className={`ws-dot ${wsConnected ? "online" : "offline"}`} />
            {wsConnected ? "Live WebSocket Sync" : "Reconnecting..."}
          </span>
        </div>

        <div className="topbar-actions">
          <span>{currentUser.full_name}</span>
          <span className="role-pill">{currentUser.role}</span>
          <button type="button" className="btn btn-primary btn-sm" onClick={openCreateModal}>
            + New Issue
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
            Sign Out
          </button>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="toolbar">
        <div className="filter-group">
          <input
            type="search"
            placeholder="Search issues..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          <select
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Priorities</option>
            <option value="HIGH">High Priority</option>
            <option value="MEDIUM">Medium Priority</option>
            <option value="LOW">Low Priority</option>
          </select>
          <select
            value={assigneeFilter}
            onChange={(e) => {
              setAssigneeFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Assignees</option>
            {users.map((u) => (
              <option key={u.username} value={u.username}>
                {u.username}
              </option>
            ))}
          </select>
        </div>

        <div className="pagination-controls">
          <span>{totalTasks} issues</span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Prev
          </button>
          <span>
            Page {page} / {totalPages}
          </span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
      </section>

      <main className="workspace">
        <div className="kanban-grid">
          {COLUMNS.map((col) => {
            const colTasks = groupedTasks[col.key];
            return (
              <div key={col.key} className="kanban-column">
                <div className="column-header">
                  <h2>{col.label}</h2>
                  <span className="count-badge">{colTasks.length}</span>
                </div>

                {colTasks.map((task) => (
                  <article key={task.id} className="task-card">
                    <div className="task-card-top">
                      <span className={`priority-badge priority-${task.priority}`}>
                        {task.priority}
                      </span>
                      <span className="task-assignee">
                        @{task.assignee ?? "unassigned"}
                      </span>
                    </div>

                    <h3 className="task-title">{task.title}</h3>
                    <p className="task-desc">{task.description}</p>

                    <div className="task-actions">
                      <div className="move-buttons">
                        {task.status !== "TODO" && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() =>
                              void handleQuickMove(
                                task,
                                task.status === "DONE" ? "IN_PROGRESS" : "TODO"
                              )
                            }
                          >
                            &larr;
                          </button>
                        )}
                        {task.status !== "DONE" && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() =>
                              void handleQuickMove(
                                task,
                                task.status === "TODO" ? "IN_PROGRESS" : "DONE"
                              )
                            }
                          >
                            &rarr;
                          </button>
                        )}
                      </div>

                      <div className="move-buttons">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openEditModal(task)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          disabled={currentUser.role !== "ADMIN"}
                          title={
                            currentUser.role === "ADMIN"
                              ? "Delete issue"
                              : "Admin role required to delete issues"
                          }
                          onClick={() => void handleDelete(task.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            );
          })}
        </div>

        <aside className="audit-panel">
          <h3>Activity Audit Feed</h3>
          <ul className="audit-list">
            {auditLogs.map((log) => (
              <li key={log.id} className="audit-item">
                <div>
                  <strong>@{log.actor}</strong> {log.details}
                </div>
                <div className="audit-meta">
                  <span>{log.action}</span>
                  <span>{log.created_at}</span>
                </div>
              </li>
            ))}
          </ul>
        </aside>
      </main>

      {modalOpen && (
        <div className="modal-backdrop" onClick={() => setModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>{editingTask ? `Edit Issue #${editingTask.id}` : "Create Sprint Issue"}</h3>
            <form onSubmit={handleTaskSave}>
              <div className="form-group">
                <label htmlFor="taskTitle">Title</label>
                <input
                  id="taskTitle"
                  value={formTitle}
                  onChange={(e) => setFormTitle(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="taskDesc">Description</label>
                <textarea
                  id="taskDesc"
                  rows={3}
                  value={formDesc}
                  onChange={(e) => setFormDesc(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="taskStatus">Status</label>
                <select
                  id="taskStatus"
                  value={formStatus}
                  onChange={(e) => setFormStatus(e.target.value as TaskStatus)}
                >
                  <option value="TODO">To Do</option>
                  <option value="IN_PROGRESS">In Progress</option>
                  <option value="DONE">Done</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="taskPriority">Priority</label>
                <select
                  id="taskPriority"
                  value={formPriority}
                  onChange={(e) => setFormPriority(e.target.value as TaskPriority)}
                >
                  <option value="LOW">LOW</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="HIGH">HIGH</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="taskAssignee">Assignee</label>
                <select
                  id="taskAssignee"
                  value={formAssignee}
                  onChange={(e) => setFormAssignee(e.target.value)}
                >
                  <option value="">Unassigned</option>
                  {users.map((u) => (
                    <option key={u.username} value={u.username}>
                      {u.username} ({u.role})
                    </option>
                  ))}
                </select>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setModalOpen(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  {editingTask ? "Save Changes" : "Create Issue"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}