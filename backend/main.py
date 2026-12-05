import contextlib
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Literal

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from backend.auth import create_access_token, decode_access_token, verify_password
    from backend.db import (
        create_task_record,
        create_user,
        delete_task_record,
        get_user_by_username,
        get_user_with_hash,
        init_db,
        list_audit_logs,
        list_tasks_paginated,
        list_users,
        seed_board_from_file,
        update_task_record,
    )
except ModuleNotFoundError:
    from auth import create_access_token, decode_access_token, verify_password
    from db import (
        create_task_record,
        create_user,
        delete_task_record,
        get_user_by_username,
        get_user_with_hash,
        init_db,
        list_audit_logs,
        list_tasks_paginated,
        list_users,
        seed_board_from_file,
        update_task_record,
    )

BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BACKEND_DIR / "sprintflow.db"
DEFAULT_SEED_PATH = BACKEND_DIR / "sample_data" / "seed_board.json"

RoleType = Literal["ADMIN", "MEMBER"]
StatusType = Literal["TODO", "IN_PROGRESS", "DONE"]
PriorityType = Literal["LOW", "MEDIUM", "HIGH"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    full_name: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=6, max_length=128)
    role: RoleType = "MEMBER"


class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    description: str = Field(..., min_length=1, max_length=2000)
    status: StatusType = "TODO"
    priority: PriorityType = "MEDIUM"
    assignee: str | None = None


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    status: StatusType | None = None
    priority: PriorityType | None = None
    assignee: str | None = None


class BoardConnectionManager:
    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)
        await websocket.send_json({"type": "CONNECTED"})

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                self.disconnect(connection)


board_manager = BoardConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db_path = getattr(
        app.state,
        "db_path",
        os.getenv("SPRINTFLOW_DB_PATH", str(DEFAULT_DB_PATH)),
    )
    app.state.db_path = str(db_path)
    init_db(app.state.db_path)

    auto_seed = getattr(app.state, "auto_seed", os.getenv("SPRINTFLOW_AUTO_SEED", "1") == "1")
    if auto_seed and not list_users(app.state.db_path):
        seed_board_from_file(app.state.db_path, DEFAULT_SEED_PATH)

    yield


app = FastAPI(
    title="SprintFlow Collab API",
    description="Real-time Kanban board and issue tracker with JWT RBAC, paginated filtering, audit logging, and WebSocket sync.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Bearer token.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        claims = decode_access_token(token)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token.") from exc

    username = str(claims.get("sub", ""))
    user = get_user_by_username(app.state.db_path, username)
    if user is None:
        raise HTTPException(status_code=401, detail="User account no longer exists.")
    return user


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "active_ws_clients": len(board_manager.active_connections),
    }


@app.post("/api/auth/login")
def login(body: LoginRequest) -> dict[str, Any]:
    user_record = get_user_with_hash(app.state.db_path, body.username.strip())
    if user_record is None or not verify_password(body.password, user_record["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    user_public = {k: v for k, v in user_record.items() if k != "password_hash"}
    token = create_access_token(
        user_id=user_public["id"],
        username=user_public["username"],
        role=user_public["role"],
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_public,
    }


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterRequest) -> dict[str, Any]:
    clean_username = body.username.strip()
    try:
        user_public = create_user(
            db_path=app.state.db_path,
            username=clean_username,
            full_name=body.full_name.strip(),
            password=body.password,
            role=body.role,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Username is already taken.") from exc

    token = create_access_token(
        user_id=user_public["id"],
        username=user_public["username"],
        role=user_public["role"],
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_public,
    }


@app.get("/api/auth/me")
def read_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return current_user


@app.get("/api/users")
def read_users(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return list_users(app.state.db_path)


@app.get("/api/tasks")
def read_tasks(
    status: StatusType | None = Query(default=None),
    priority: PriorityType | None = Query(default=None),
    assignee: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return list_tasks_paginated(
        db_path=app.state.db_path,
        status=status,
        priority=priority,
        assignee=assignee,
        q=q,
        page=page,
        page_size=page_size,
    )


@app.post("/api/tasks", status_code=201)
async def create_task(
    body: TaskCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    task = create_task_record(
        db_path=app.state.db_path,
        title=body.title.strip(),
        description=body.description.strip(),
        status=body.status,
        priority=body.priority,
        assignee=body.assignee,
        created_by=current_user["username"],
    )
    await board_manager.broadcast(
        {
            "type": "BOARD_UPDATED",
            "event": "TASK_CREATED",
            "task_id": task["id"],
            "actor": current_user["username"],
        }
    )
    return task


@app.patch("/api/tasks/{task_id}")
async def patch_task(
    task_id: int,
    body: TaskUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    updates = body.model_dump(exclude_unset=True)
    if "title" in updates and updates["title"] is not None:
        updates["title"] = updates["title"].strip()
    if "description" in updates and updates["description"] is not None:
        updates["description"] = updates["description"].strip()

    updated = update_task_record(
        db_path=app.state.db_path,
        task_id=task_id,
        updates=updates,
        actor=current_user["username"],
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Task #{task_id} not found.")

    await board_manager.broadcast(
        {
            "type": "BOARD_UPDATED",
            "event": "TASK_UPDATED",
            "task_id": task_id,
            "actor": current_user["username"],
        }
    )
    return updated


@app.delete("/api/tasks/{task_id}")
async def remove_task(
    task_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    if current_user["role"] != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Admin role required to delete sprint issues.",
        )

    deleted = delete_task_record(
        db_path=app.state.db_path,
        task_id=task_id,
        actor=current_user["username"],
    )
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Task #{task_id} not found.")

    await board_manager.broadcast(
        {
            "type": "BOARD_UPDATED",
            "event": "TASK_DELETED",
            "task_id": task_id,
            "actor": current_user["username"],
        }
    )
    return {"deleted": True, "task_id": task_id}


@app.get("/api/audit")
def read_audit_logs(
    limit: int = Query(default=25, ge=1, le=100),
    _: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return list_audit_logs(app.state.db_path, limit=limit)


@app.websocket("/ws/board")
async def board_websocket(websocket: WebSocket) -> None:
    await board_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        board_manager.disconnect(websocket)
    except Exception:
        with contextlib.suppress(Exception):
            board_manager.disconnect(websocket)