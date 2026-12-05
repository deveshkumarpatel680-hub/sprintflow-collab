import {
  AuditLog,
  AuthResponse,
  PaginatedTasksResponse,
  Role,
  Task,
  TaskCreatePayload,
  TaskUpdatePayload,
  User,
  WsBoardMessage,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(path, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Fallback to HTTP status message if body is not JSON
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export function loginUser(username: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function registerUser(
  username: string,
  fullName: string,
  password: string,
  role: Role = "MEMBER"
): Promise<AuthResponse> {
  return request<AuthResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({
      username,
      full_name: fullName,
      password,
      role,
    }),
  });
}

export function fetchCurrentUser(token: string): Promise<User> {
  return request<User>("/api/auth/me", {}, token);
}

export function fetchUsers(token: string): Promise<User[]> {
  return request<User[]>("/api/users", {}, token);
}

export interface TaskQueryParams {
  status?: string;
  priority?: string;
  assignee?: string;
  q?: string;
  page?: number;
  pageSize?: number;
}

export function fetchTasks(
  token: string,
  params: TaskQueryParams = {}
): Promise<PaginatedTasksResponse> {
  const query = new URLSearchParams();
  if (params.status) query.set("status", params.status);
  if (params.priority) query.set("priority", params.priority);
  if (params.assignee) query.set("assignee", params.assignee);
  if (params.q) query.set("q", params.q);
  query.set("page", String(params.page ?? 1));
  query.set("page_size", String(params.pageSize ?? 20));

  return request<PaginatedTasksResponse>(`/api/tasks?${query.toString()}`, {}, token);
}

export function createTask(token: string, payload: TaskCreatePayload): Promise<Task> {
  return request<Task>(
    "/api/tasks",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function updateTask(
  token: string,
  taskId: number,
  payload: TaskUpdatePayload
): Promise<Task> {
  return request<Task>(
    `/api/tasks/${taskId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function deleteTask(
  token: string,
  taskId: number
): Promise<{ deleted: boolean; task_id: number }> {
  return request<{ deleted: boolean; task_id: number }>(
    `/api/tasks/${taskId}`,
    { method: "DELETE" },
    token
  );
}

export function fetchAuditLogs(token: string, limit = 25): Promise<AuditLog[]> {
  return request<AuditLog[]>(`/api/audit?limit=${limit}`, {}, token);
}

export function connectBoardSocket(
  onMessage: (msg: WsBoardMessage) => void,
  onStatusChange: (connected: boolean) => void
): () => void {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${protocol}//${window.location.host}/ws/board`;
  let socket: WebSocket | null = null;
  let reconnectTimer: number | undefined;
  let closedByUser = false;

  const connect = () => {
    socket = new WebSocket(wsUrl);
    socket.onopen = () => onStatusChange(true);
    socket.onmessage = (event: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(event.data) as WsBoardMessage;
        onMessage(parsed);
      } catch {
        // Ignore malformed frames
      }
    };
    socket.onclose = () => {
      onStatusChange(false);
      if (!closedByUser) {
        reconnectTimer = window.setTimeout(connect, 2500);
      }
    };
    socket.onerror = () => {
      socket?.close();
    };
  };

  connect();

  return () => {
    closedByUser = true;
    if (reconnectTimer !== undefined) {
      window.clearTimeout(reconnectTimer);
    }
    socket?.close();
  };
}