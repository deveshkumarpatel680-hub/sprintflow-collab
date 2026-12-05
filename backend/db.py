import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from backend.auth import hash_password
except ModuleNotFoundError:
    from auth import hash_password


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | Path) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('ADMIN', 'MEMBER')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('TODO', 'IN_PROGRESS', 'DONE')),
                priority TEXT NOT NULL CHECK(priority IN ('LOW', 'MEDIUM', 'HIGH')),
                assignee TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def _user_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "username": str(row["username"]),
        "full_name": str(row["full_name"]),
        "role": str(row["role"]),
        "created_at": str(row["created_at"]),
    }


def _task_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "title": str(row["title"]),
        "description": str(row["description"]),
        "status": str(row["status"]),
        "priority": str(row["priority"]),
        "assignee": str(row["assignee"]) if row["assignee"] is not None else None,
        "created_by": str(row["created_by"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def create_user(
    db_path: str | Path,
    username: str,
    full_name: str,
    password: str,
    role: str = "MEMBER",
) -> dict[str, Any]:
    now = utc_now_iso()
    pw_hash = hash_password(password)
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (username, full_name, password_hash, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, full_name, pw_hash, role, now),
        )
        user_id = int(cursor.lastrowid)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        assert row is not None
        return _user_row_to_dict(row)


def get_user_with_hash(db_path: str | Path, username: str) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if row is None:
            return None
        data = _user_row_to_dict(row)
        data["password_hash"] = str(row["password_hash"])
        return data


def get_user_by_username(db_path: str | Path, username: str) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return _user_row_to_dict(row) if row is not None else None


def list_users(db_path: str | Path) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
        return [_user_row_to_dict(r) for r in rows]


def record_audit_log(
    db_path: str | Path,
    actor: str,
    action: str,
    details: str,
    task_id: int | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO audit_logs (task_id, actor, action, details, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (task_id, actor, action, details, now),
        )
        log_id = int(cursor.lastrowid)
        return {
            "id": log_id,
            "task_id": task_id,
            "actor": actor,
            "action": action,
            "details": details,
            "created_at": now,
        }


def list_audit_logs(db_path: str | Path, limit: int = 25) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "task_id": int(r["task_id"]) if r["task_id"] is not None else None,
                "actor": str(r["actor"]),
                "action": str(r["action"]),
                "details": str(r["details"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]


def create_task_record(
    db_path: str | Path,
    title: str,
    description: str,
    status: str,
    priority: str,
    assignee: str | None,
    created_by: str,
) -> dict[str, Any]:
    now = utc_now_iso()
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO tasks (
                title, description, status, priority, assignee, created_by, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (title, description, status, priority, assignee, created_by, now, now),
        )
        task_id = int(cursor.lastrowid)
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        assert row is not None
        task = _task_row_to_dict(row)

    record_audit_log(
        db_path=db_path,
        actor=created_by,
        action="TASK_CREATED",
        details=f"created '{title}' in {status}",
        task_id=task["id"],
    )
    return task


def get_task_by_id(db_path: str | Path, task_id: int) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return _task_row_to_dict(row) if row is not None else None


def list_tasks_paginated(
    db_path: str | Path,
    status: str | None = None,
    priority: str | None = None,
    assignee: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []

    if status:
        clauses.append("status = ?")
        params.append(status)
    if priority:
        clauses.append("priority = ?")
        params.append(priority)
    if assignee:
        clauses.append("assignee = ?")
        params.append(assignee)
    if q:
        clauses.append("(LOWER(title) LIKE ? OR LOWER(description) LIKE ?)")
        pattern = f"%{q.lower()}%"
        params.extend([pattern, pattern])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size

    with _connect(db_path) as conn:
        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM tasks {where_sql}",
            params,
        ).fetchone()
        total = int(total_row["cnt"]) if total_row is not None else 0

        rows = conn.execute(
            f"""
            SELECT * FROM tasks
            {where_sql}
            ORDER BY
                CASE priority
                    WHEN 'HIGH' THEN 1
                    WHEN 'MEDIUM' THEN 2
                    ELSE 3
                END ASC,
                id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return {
        "items": [_task_row_to_dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def update_task_record(
    db_path: str | Path,
    task_id: int,
    updates: dict[str, Any],
    actor: str,
) -> dict[str, Any] | None:
    existing = get_task_by_id(db_path, task_id)
    if existing is None:
        return None

    allowed_fields = {"title", "description", "status", "priority", "assignee"}
    clean_updates = {k: v for k, v in updates.items() if k in allowed_fields}
    if not clean_updates:
        return existing

    clean_updates["updated_at"] = utc_now_iso()
    set_clause = ", ".join(f"{col} = ?" for col in clean_updates)
    values = [*clean_updates.values(), task_id]

    with _connect(db_path) as conn:
        conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", values)
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        assert row is not None
        updated = _task_row_to_dict(row)

    if set(clean_updates.keys()) == {"status", "updated_at"}:
        action = "TASK_MOVED"
        details = f"moved '{updated['title']}' to {updated['status']}"
    else:
        action = "TASK_UPDATED"
        details = f"updated '{updated['title']}'"

    record_audit_log(
        db_path=db_path,
        actor=actor,
        action=action,
        details=details,
        task_id=task_id,
    )
    return updated


def delete_task_record(
    db_path: str | Path,
    task_id: int,
    actor: str,
) -> bool:
    existing = get_task_by_id(db_path, task_id)
    if existing is None:
        return False

    with _connect(db_path) as conn:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    record_audit_log(
        db_path=db_path,
        actor=actor,
        action="TASK_DELETED",
        details=f"deleted '{existing['title']}'",
        task_id=task_id,
    )
    return True


def seed_board_from_file(db_path: str | Path, seed_file: str | Path) -> dict[str, int]:
    path = Path(seed_file)
    if not path.exists():
        return {"users": 0, "tasks": 0}

    data = json.loads(path.read_text(encoding="utf-8"))
    created_users = 0
    created_tasks = 0

    for user_item in data.get("users", []):
        if get_user_by_username(db_path, user_item["username"]) is None:
            create_user(
                db_path=db_path,
                username=user_item["username"],
                full_name=user_item["full_name"],
                password=user_item["password"],
                role=user_item.get("role", "MEMBER"),
            )
            created_users += 1

    existing_tasks = list_tasks_paginated(db_path, page=1, page_size=1)["total"]
    if existing_tasks == 0:
        for task_item in data.get("tasks", []):
            create_task_record(
                db_path=db_path,
                title=task_item["title"],
                description=task_item["description"],
                status=task_item.get("status", "TODO"),
                priority=task_item.get("priority", "MEDIUM"),
                assignee=task_item.get("assignee"),
                created_by="admin_devesh",
            )
            created_tasks += 1

    return {"users": created_users, "tasks": created_tasks}