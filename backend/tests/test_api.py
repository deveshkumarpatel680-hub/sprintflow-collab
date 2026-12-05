from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_sprintflow.db"
    monkeypatch.setenv("SPRINTFLOW_DB_PATH", str(db_file))
    monkeypatch.setenv("SPRINTFLOW_AUTO_SEED", "1")
    with TestClient(app) as test_client:
        yield test_client


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


def test_seeded_login_and_profile_verification(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    bad_login = client.post(
        "/api/auth/login",
        json={"username": "admin_devesh", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    token = _login(client, "admin_devesh", "AdminPassword123!")
    me = client.get("/api/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["username"] == "admin_devesh"
    assert me.json()["role"] == "ADMIN"


def test_user_registration_and_duplicate_conflict(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "qa_rohan",
            "full_name": "Rohan Sharma",
            "password": "StrongPassword123!",
            "role": "MEMBER",
        },
    )
    assert reg.status_code == 201
    body = reg.json()
    assert body["user"]["username"] == "qa_rohan"
    assert body["user"]["role"] == "MEMBER"
    assert "access_token" in body

    dup = client.post(
        "/api/auth/register",
        json={
            "username": "qa_rohan",
            "full_name": "Rohan Duplicate",
            "password": "StrongPassword123!",
            "role": "MEMBER",
        },
    )
    assert dup.status_code == 409


def test_rbac_member_cannot_delete_but_admin_can(client: TestClient) -> None:
    member_token = _login(client, "dev_ananya", "MemberPassword123!")
    admin_token = _login(client, "admin_devesh", "AdminPassword123!")

    created = client.post(
        "/api/tasks",
        headers=_auth_header(member_token),
        json={
            "title": "Verify RBAC delete enforcement",
            "description": "Members can create and move issues, only admins can delete.",
            "status": "TODO",
            "priority": "HIGH",
            "assignee": "dev_ananya",
        },
    )
    assert created.status_code == 201
    task_id = int(created.json()["id"])

    moved = client.patch(
        f"/api/tasks/{task_id}",
        headers=_auth_header(member_token),
        json={"status": "IN_PROGRESS"},
    )
    assert moved.status_code == 200
    assert moved.json()["status"] == "IN_PROGRESS"

    forbidden_delete = client.delete(
        f"/api/tasks/{task_id}",
        headers=_auth_header(member_token),
    )
    assert forbidden_delete.status_code == 403

    admin_delete = client.delete(
        f"/api/tasks/{task_id}",
        headers=_auth_header(admin_token),
    )
    assert admin_delete.status_code == 200
    assert admin_delete.json() == {"deleted": True, "task_id": task_id}


def test_task_filtering_search_and_pagination(client: TestClient) -> None:
    token = _login(client, "admin_devesh", "AdminPassword123!")

    paginated = client.get(
        "/api/tasks?page=1&page_size=2",
        headers=_auth_header(token),
    )
    assert paginated.status_code == 200
    page_data = paginated.json()
    assert page_data["total"] == 4
    assert len(page_data["items"]) == 2
    assert page_data["total_pages"] == 2

    high_only = client.get(
        "/api/tasks?priority=HIGH",
        headers=_auth_header(token),
    )
    assert high_only.status_code == 200
    assert high_only.json()["total"] == 2
    assert all(item["priority"] == "HIGH" for item in high_only.json()["items"])

    search = client.get(
        "/api/tasks?q=WebSocket",
        headers=_auth_header(token),
    )
    assert search.status_code == 200
    assert search.json()["total"] == 1
    assert "WebSocket" in search.json()["items"][0]["title"]


def test_audit_log_and_websocket_board_sync(client: TestClient) -> None:
    token = _login(client, "admin_devesh", "AdminPassword123!")

    with client.websocket_connect("/ws/board") as ws:
        hello = ws.receive_json()
        assert hello == {"type": "CONNECTED"}

        created = client.post(
            "/api/tasks",
            headers=_auth_header(token),
            json={
                "title": "Test live WebSocket event broadcast",
                "description": "Ensure connected clients receive BOARD_UPDATED frames.",
                "status": "TODO",
                "priority": "MEDIUM",
                "assignee": "admin_devesh",
            },
        )
        assert created.status_code == 201
        new_id = int(created.json()["id"])

        broadcast_msg = ws.receive_json()
        assert broadcast_msg["type"] == "BOARD_UPDATED"
        assert broadcast_msg["event"] == "TASK_CREATED"
        assert broadcast_msg["task_id"] == new_id
        assert broadcast_msg["actor"] == "admin_devesh"

    audit = client.get("/api/audit?limit=5", headers=_auth_header(token))
    assert audit.status_code == 200
    logs = audit.json()
    assert len(logs) >= 1
    assert logs[0]["action"] == "TASK_CREATED"
    assert logs[0]["task_id"] == new_id