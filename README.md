# SprintFlow Collab — Real-Time Kanban Sprint Board & Issue Tracker

A full-stack collaborative Kanban board and sprint issue tracker built with **FastAPI**, **WebSockets**, **SQLite**, **React 18**, and **TypeScript**. Designed to demonstrate stateless JWT authentication, Role-Based Access Control (`ADMIN` vs. `MEMBER`), paginated server-side filtering, real-time multi-client WebSocket synchronization, and an immutable activity audit feed.

---

## Live Preview

### 1. Role-Based Authentication & Demo Access
![Login and Demo RBAC](screenshots/01_login_rbac.png)

### 2. Kanban Sprint Board & Live Activity Audit Feed
![Kanban Board and Audit Feed](screenshots/02_kanban_board_audit.png)

### 3. Multi-Tab WebSocket Sync & RBAC Enforcement (`ADMIN` vs. `MEMBER`)
![Real-Time WebSocket Sync and RBAC](screenshots/03_websocket_sync_rbac.png)

---

## Architecture & Tech Stack

| Layer | Technology | Responsibilities |
| :--- | :--- | :--- |
| **Backend API** | Python, FastAPI, Pydantic v2 | REST endpoints, request validation, OpenAPI docs, CORS |
| **Real-Time Sync** | FastAPI WebSockets (`/ws/board`) | Connection manager broadcasting `BOARD_UPDATED` events on mutations |
| **Auth & Security** | PyJWT (`HS256`), PBKDF2-HMAC-SHA256 | Salted password hashing (120k iterations), JWT claims, RBAC guards |
| **Persistence** | SQLite (`sqlite3`) | Relational storage for `users`, `tasks`, and `audit_logs` |
| **Frontend UI** | React 18, TypeScript (Strict), Vite | Typed API client, debounced search, pagination, modal CRUD, auto-reconnecting WS client |
| **CI/CD** | GitHub Actions, Pytest, `tsc` | Automated backend API/WebSocket test suite and strict TypeScript build checks |

---

## API Endpoints & RBAC Matrix

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Health check and active WebSocket client count |
| `POST` | `/api/auth/login` | Public | Verify credentials and issue signed `HS256` JWT |
| `POST` | `/api/auth/register` | Public | Register a new `MEMBER` or `ADMIN` workspace account |
| `GET` | `/api/auth/me` | Authenticated | Return current authenticated user profile |
| `GET` | `/api/users` | Authenticated | List workspace members for task assignment |
| `GET` | `/api/tasks` | Authenticated | Paginated tasks with `status`, `priority`, `assignee`, and `q` filters |
| `POST` | `/api/tasks` | `ADMIN`, `MEMBER` | Create a sprint issue, log audit event, and broadcast via WebSocket |
| `PATCH` | `/api/tasks/{id}` | `ADMIN`, `MEMBER` | Update fields or move columns (`TODO` / `IN_PROGRESS` / `DONE`) |
| `DELETE` | `/api/tasks/{id}` | **`ADMIN` only** | Delete an issue (`403 Forbidden` for `MEMBER` accounts) |
| `GET` | `/api/audit` | Authenticated | Retrieve chronological audit trail of board mutations |
| `WS` | `/ws/board` | Public / Client | Real-time broadcast channel pushing `BOARD_UPDATED` frames |

---

## Local Setup & Testing

### 1. Backend Setup (FastAPI + SQLite)
```bash
python -m venv backend/venv
# Windows:
backend\venv\Scripts\activate
# macOS/Linux:
source backend/venv/bin/activate

python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload --port 8000