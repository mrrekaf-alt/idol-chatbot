from __future__ import annotations

import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import TEST_MANAGER_PASSWORD, ScriptedChatModel, auth_headers, parse_sse
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from pydantic import ValidationError
from test_chat_api import JSON_MESSAGES, PNG_BYTES, SSE_MESSAGES, count_rows, tool_call

SCHEDULE = {"idol_number": 4, "title": "배포 확인 라이브", "kind": "라이브 방송", "starts_at": "2040-01-01T20:00"}


def manager_token(client: TestClient) -> str:
    response = client.post("/auth/login", json={"username": "manager", "password": TEST_MANAGER_PASSWORD})
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
@pytest.mark.parametrize("key", [None, "", "wrong-service-key"])
def test_service_key_rejects_chat_before_model_and_storage(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
    key: str | None,
) -> None:
    headers = {"Authorization": f"Bearer {fans['tokens']['a']}"}
    if key is not None:
        headers["X-API-Key"] = key
    response = client.post(endpoint, headers=headers, json={"message": "민수야 안녕"})
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")
    assert "서비스 API 키" in response.json()["detail"]
    assert model.calls == 0
    for table in ("messages", "memories", "photo_requests"):
        assert count_rows(isolated_app, table) == 0


@pytest.mark.parametrize("key", [None, "wrong-service-key"])
def test_manager_token_alone_cannot_register_schedule(
    client: TestClient, isolated_app: Any, model: ScriptedChatModel, key: str | None
) -> None:
    token = manager_token(client)
    before = count_rows(isolated_app, "schedules")
    headers = {"Authorization": f"Bearer {token}"}
    if key is not None:
        headers["X-API-Key"] = key
    response = client.post("/manager/schedules", headers=headers, json=SCHEDULE)
    assert response.status_code == 401
    assert "서비스 API 키" in response.json()["detail"]
    assert count_rows(isolated_app, "schedules") == before
    assert model.calls == 0


def test_valid_service_key_does_not_grant_manager_role(
    client: TestClient, fans: dict[str, Any], isolated_app: Any
) -> None:
    before = count_rows(isolated_app, "schedules")
    response = client.post("/manager/schedules", headers=auth_headers(fans["tokens"]["a"]), json=SCHEDULE)
    assert response.status_code == 403
    assert count_rows(isolated_app, "schedules") == before


def test_manager_with_both_credentials_can_register_schedule(client: TestClient) -> None:
    response = client.post("/manager/schedules", headers=auth_headers(manager_token(client)), json=SCHEDULE)
    assert response.status_code == 201
    assert response.json()["title"] == SCHEDULE["title"]


@pytest.mark.parametrize("name", ["SERVICE_API_KEY", "MANAGER_PASSWORD"])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_blank_secrets_prevent_startup(
    agent_app: Any, monkeypatch: pytest.MonkeyPatch, name: str, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError) as error:
        with TestClient(agent_app):
            pass
    assert name.lower() in str(error.value)
    assert "input_value" not in str(error.value)
    assert TEST_MANAGER_PASSWORD not in str(error.value)
    assert not agent_app.state.test_database_path.exists()


def test_startup_rotates_existing_manager_password_and_only_manager_sessions(agent_app: Any) -> None:
    from app.db import database, user_store
    from app.services.auth_service import hash_password

    database.initialize_database()
    old_manager_token, fan_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    connection = database.connect_database()
    try:
        with connection:
            manager = user_store.add_member(connection, "manager", hash_password("manager1234"), "매니저", "manager")
            fan = user_store.add_member(connection, "existing_fan", "unused$hash", "기존 팬")
            assert manager is not None and fan is not None
            user_store.add_session(connection, old_manager_token, manager["member_id"])
            user_store.add_session(connection, fan_token, fan["member_id"])
    finally:
        connection.close()

    with TestClient(agent_app) as client:
        old_login = client.post("/auth/login", json={"username": "manager", "password": "manager1234"})
        assert old_login.status_code == 401
        assert client.get("/members/me", headers=auth_headers(manager_token(client))).json()["role"] == "manager"
        assert client.get("/members/me", headers=auth_headers(old_manager_token)).status_code == 401
        assert client.get("/members/me", headers=auth_headers(fan_token)).status_code == 200
        connection = database.connect_database()
        try:
            saved = user_store.find_by_username(connection, "manager")
            assert saved is not None
            assert saved["member_id"] == manager["member_id"]
            assert saved["password_hash"] != manager["password_hash"]
            assert connection.execute("SELECT COUNT(*) FROM members").fetchone()[0] == 2
        finally:
            connection.close()


def test_restarts_preserve_data_manager_login_and_deployment_metadata(
    agent_app: Any, model: ScriptedChatModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.agents import tools
    from app.db import database, memory_store, user_store

    monkeypatch.setenv("GIT_SHA", "a" * 40)
    monkeypatch.setenv("DEPLOYED_AT", "2026-12-30T12:00:00Z")

    def fake_photo(profile: dict, scene: str, filename: str) -> bool:
        (agent_app.state.test_photos_dir / filename).write_bytes(PNG_BYTES)
        return True

    monkeypatch.setattr(tools, "generate_scene_photo", fake_photo)
    model.responses = [tool_call("send_photo", {"scene": "작업실"}), AIMessage(content="사진 보냈어.")]
    password = secrets.token_urlsafe(24)
    with TestClient(agent_app) as first:
        signed_up = first.post("/auth/signup", json={"username": "persistent", "password": password, "nickname": "팬"})
        assert signed_up.status_code == 201
        login = first.post("/auth/login", json={"username": "persistent", "password": password})
        fan_headers = auth_headers(login.json()["access_token"])
        manager_headers = auth_headers(manager_token(first))
        photo = first.post(JSON_MESSAGES, headers=fan_headers, json={"message": "작업실 사진 보내 줘"})
        assert photo.status_code == 200
        photo_url = photo.json()["photo_url"]
        history = first.get(JSON_MESSAGES, headers=fan_headers).json()
        assert first.post("/manager/schedules", headers=manager_headers, json=SCHEDULE).status_code == 201
        connection = database.connect_database()
        try:
            with connection:
                memory_store.add_memory(
                    connection, signed_up.json()["member_id"], 4, "초콜릿을 좋아함", "2026-01-01T12:00:00"
                )
            manager = user_store.find_by_username(connection, "manager")
            assert manager is not None
            manager_hash = manager["password_hash"]
        finally:
            connection.close()
        memories = first.get("/idols/4/memories", headers=fan_headers).json()
        deployed = first.get("/version").json()
        assert deployed == {"git_sha": "a" * 40, "deployed_at": "2026-12-30T12:00:00Z"}

    with TestClient(agent_app) as second:
        assert second.get("/members/me", headers=fan_headers).status_code == 200
        assert second.get("/members/me", headers=manager_headers).status_code == 200
        assert second.get(JSON_MESSAGES, headers=fan_headers).json() == history
        assert second.get("/idols/4/memories", headers=fan_headers).json() == memories
        assert second.get(photo_url).content == PNG_BYTES
        schedules = second.get("/idols/4/schedules").json()["schedules"]
        assert any(item["title"] == SCHEDULE["title"] for item in schedules)
        assert second.get("/version").json() == deployed
        connection = database.connect_database()
        try:
            manager = user_store.find_by_username(connection, "manager")
            assert manager is not None and manager["password_hash"] == manager_hash
            assert connection.execute("SELECT COUNT(*) FROM photo_requests WHERE status = 'ready'").fetchone()[0] == 1
        finally:
            connection.close()


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_codex_absent_returns_normal_photo_failure_and_releases_quota(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
) -> None:
    from app.agents import photo

    (isolated_app.state.test_profiles_dir / "my_idol.png").write_bytes(PNG_BYTES)
    monkeypatch.setattr(photo.shutil, "which", lambda name: None)

    def forbid_process(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Codex가 없는데 외부 프로세스를 실행했습니다.")

    monkeypatch.setattr(photo.subprocess, "Popen", forbid_process)
    model.responses = [tool_call("send_photo", {"scene": "작업실"})]
    if endpoint == JSON_MESSAGES:
        model.responses.append(AIMessage(content="사진 보냈어."))
    response = client.post(endpoint, headers=auth_headers(fans["tokens"]["a"]), json={"message": "작업실 사진 보내 줘"})
    assert response.status_code == 200
    if endpoint == JSON_MESSAGES:
        assert response.json()["photo_url"] is None
        reply = response.json()["reply"]
    else:
        events = parse_sse(response)
        assert events[-1] == ("done", {"photo_url": None})
        assert not any(name == "error" for name, _ in events)
        reply = "".join(data["text"] for name, data in events if name == "token")
    assert "못" in reply and "보냈어" not in reply
    assert count_rows(isolated_app, "photo_requests") == 0
    assert count_rows(isolated_app, "messages") == 2
    assert list(isolated_app.state.test_photos_dir.iterdir()) == []


def test_health_and_initial_version_are_public(client: TestClient, model: ScriptedChatModel) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    version = client.get("/version")
    assert version.status_code == 200
    assert version.json() == {"git_sha": "unknown", "deployed_at": "unknown"}
    assert model.calls == 0


def test_runtime_directory_is_used_by_a_fresh_process(tmp_path: Path) -> None:
    runtime = tmp_path / "new-volume" / "runtime"
    environment = {**os.environ, "RUNTIME_DIR": str(runtime)}
    result = subprocess.run(
        [sys.executable, "-c", "from app.db.database import initialize_database; initialize_database()"],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (runtime / "idol.db").is_file()
