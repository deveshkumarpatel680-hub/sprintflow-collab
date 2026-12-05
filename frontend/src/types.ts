export type Role = "ADMIN" | "MEMBER";
export type TaskStatus = "TODO" | "IN_PROGRESS" | "DONE";
export type TaskPriority = "LOW" | "MEDIUM" | "HIGH";

export interface User {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Task {
  id: number;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  assignee: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedTasksResponse {
  items: Task[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface TaskCreatePayload {
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  assignee: string | null;
}

export interface TaskUpdatePayload {
  title?: string;
  description?: string;
  status?: TaskStatus;
  priority?: TaskPriority;
  assignee?: string | null;
}

export interface AuditLog {
  id: number;
  task_id: number | null;
  actor: string;
  action: string;
  details: string;
  created_at: string;
}

export interface WsBoardMessage {
  type: "BOARD_UPDATED" | "CONNECTED";
  event?: string;
  task_id?: number;
  actor?: string;
}