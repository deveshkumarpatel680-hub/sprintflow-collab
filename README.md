# SprintFlow Collab

[![Full-Stack CI](https://github.com/deveshkumarpatel680-hub/sprintflow-collab/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/deveshkumarpatel680-hub/sprintflow-collab/actions/workflows/ci.yml)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6_Strict-3178C6?logo=typescript&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Relational-003B57?logo=sqlite&logoColor=white)

A full-stack collaborative Kanban sprint board and issue tracker engineered with **FastAPI**, **WebSockets**, **SQLite**, **React 18**, and **TypeScript**. Built around stateless JWT authentication, Role-Based Access Control (`ADMIN` vs. `MEMBER`), server-side paginated filtering, real-time multi-client WebSocket synchronization, and an immutable activity audit trail.

---

## Key Engineering Highlights

* **Stateless JWT Auth & Salted Password Hashing:** Authenticates users with `HS256` signed tokens (`PyJWT`) and hashes credentials with per-user salted `PBKDF2-HMAC-SHA256` (120,000 iterations) verified via constant-time comparison (`hmac.compare_digest`).
* **Role-Based Access Control (RBAC):** Enforces permissions across both API routes and UI controls—`MEMBER` accounts can create, edit, and transition issues across workflow columns, while destructive `DELETE` operations are restricted exclusively to `ADMIN` accounts (`403 Forbidden` otherwise).
* **Real-Time WebSocket Board Sync:** Maintains active connections in a server-side `BoardConnectionManager` (`/ws/board`) that broadcasts `BOARD_UPDATED` events on every task creation, status transition, edit, or deletion, paired with an auto-reconnecting client socket.
* **Server-Side Filtering, Debounced Search & Pagination:** Queries SQLite with parameterized `status`, `priority`, `assignee`, and case-insensitive keyword filters (`q`) ordered by priority weight, driven by a 300ms debounced search bar in React.
* **Immutable Activity Audit Trail:** Automatically records `TASK_CREATED`, `TASK_MOVED`, `TASK_UPDATED`, and `TASK_DELETED` mutations with actor attribution and UTC timestamps in `audit_logs`.
* **Automated CI Pipeline:** Runs a 5-test `pytest` integration suite (covering auth, duplicate registration conflicts, RBAC enforcement, pagination, audit logs, and WebSocket frames) alongside strict TypeScript (`tsc --noEmit`) and Vite production builds on every push and pull request.

---

## Screenshots

### 1. Role-Based Authentication & Demo Quick-Fill
![Role-Based Login Screen](screenshots/01_login_rbac.png)

### 2. Kanban Sprint Board & Live Activity Audit Feed
![Kanban Board and Audit Trail](screenshots/02_kanban_board_audit.png)

### 3. Multi-Window WebSocket Synchronization & RBAC Enforcement
![Real-Time WebSocket Sync Across Admin and Member Sessions](screenshots/03_websocket_sync_rbac.png)

---

## Repository Structure

```text
sprintflow-collab/
├── .github/
│   └── workflows/
│       └── ci.yml                 # GitHub Actions CI (pytest + tsc/Vite build)
├── backend/
│   ├── sample_data/
│   │   └── seed_board.json        # Initial ADMIN/MEMBER accounts & sample sprint tasks
│   ├── tests/
│   │   └── test_api.py            # Pytest integration & WebSocket test suite
│   ├── __init__.py
│   ├── auth.py                    # PBKDF2 password hashing & HS256 JWT helpers
│   ├── db.py                      # SQLite schema, parameterized queries, audit logging & seeding
│   ├── main.py                    # FastAPI REST endpoints, RBAC dependencies & WebSocket manager
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api.ts                 # Typed REST fetch wrapper & auto-reconnecting WebSocket client
│   │   ├── App.tsx                # Auth view, filter toolbar, 3-column Kanban board & audit feed
│   │   ├── main.tsx               # React 18 root mount
│   │   ├── styles.css             # Responsive Kanban & modal styling
│   │   ├── types.ts               # Shared TypeScript domain interfaces
│   │   └── vite-env.d.ts
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts             # Dev server proxy for /api and /ws
├── screenshots/                   # Application walkthrough captures
└── README.md
```

---

## API & WebSocket Reference

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Returns service status and active WebSocket client count |
| `POST` | `/api/auth/login` | Public | Validates credentials and returns an `HS256` Bearer token |
| `POST` | `/api/auth/register` | Public | Creates a new `MEMBER` or `ADMIN` user (`409` on duplicate username) |
| `GET` | `/api/auth/me` | Authenticated | Returns the active user's profile from JWT claims |
| `GET` | `/api/users` | Authenticated | Lists workspace members for issue assignment dropdowns |
| `GET` | `/api/tasks` | Authenticated | Paginated tasks supporting `status`, `priority`, `assignee`, `q`, `page`, and `page_size` |
| `POST` | `/api/tasks` | `ADMIN`, `MEMBER` | Creates an issue, writes an audit entry, and broadcasts `TASK_CREATED` |
| `PATCH` | `/api/tasks/{task_id}` | `ADMIN`, `MEMBER` | Updates issue fields or moves status (`TODO`, `IN_PROGRESS`, `DONE`) |
| `DELETE` | `/api/tasks/{task_id}` | **`ADMIN` only** | Deletes an issue and broadcasts `TASK_DELETED` (`403` for `MEMBER`) |
| `GET` | `/api/audit` | Authenticated | Returns recent chronological audit events (`limit` up to 100) |
| `WS` | `/ws/board` | Client | Real-time broadcast channel pushing `CONNECTED` and `BOARD_UPDATED` JSON frames |

---

## Local Development & Verification

### 1. Start the FastAPI Backend
```bash
python -m venv backend/venv

# Windows (Command Prompt):
backend\venv\Scripts\activate
# macOS / Linux:
source backend/venv/bin/activate

python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```
The database (`backend/sprintflow.db`) initializes and seeds automatically on first startup. Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### 2. Start the React + TypeScript Frontend
Open a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** and sign in using the one-click demo buttons or pre-seeded credentials:

| Role | Username | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin_devesh` | `AdminPassword123!` | Full board CRUD + issue deletion |
| **Member** | `dev_ananya` | `MemberPassword123!` | Create, edit, and move issues (delete disabled) |

### 3. Run Tests & Production Type-Checks
```bash
# Backend integration & WebSocket tests
python -m pytest -v

# Frontend strict TypeScript check & production bundle
cd frontend && npm run build
```