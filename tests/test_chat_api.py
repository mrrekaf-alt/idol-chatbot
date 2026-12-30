from __future__ import annotations

import base64
from typing import Any

import pytest
from conftest import ScriptedChatModel, auth_headers, parse_sse
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/SAAAAABJRU5ErkJggg=="
)
JSON_MESSAGES = "/idols/4/messages"
SSE_MESSAGES = "/idols/4/messages/stream"


def tool_call(name: str, args: dict[str, Any]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": f"test-{name}-call"}],
    )


def read_rows(isolated_app: Any, member_id: int, idol_number: int = 4) -> list[dict[str, Any]]:
    from app.db import database

    connection = database.connect_database()
    try:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT speaker, content, photo_url
                FROM messages
                WHERE member_id = ? AND idol_number = ?
                ORDER BY message_id
                """,
                (member_id, idol_number),
            ).fetchall()
        ]
    finally:
        connection.close()


def count_rows(isolated_app: Any, table: str) -> int:
    from app.db import database

    connection = database.connect_database()
    try:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        connection.close()


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_authentication_rejections_never_call_model(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
) -> None:
    headers_to_try = [
        auth_headers(None),
        auth_headers("wrong-token"),
        auth_headers(fans["expired_token"]),
    ]
    for headers in headers_to_try:
        response = client.post(endpoint, headers=headers, json={"message": "민수야 안녕"})
        assert response.status_code == 401
        assert response.headers["content-type"].startswith("application/json")

    assert model.calls == 0
    assert count_rows(isolated_app, "messages") == 0
    assert count_rows(isolated_app, "photo_requests") == 0


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_unknown_idol_rejection_never_calls_model(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
) -> None:
    response = client.post(
        endpoint.replace("/idols/4/", "/idols/9999/"),
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": "민수야 안녕"},
    )

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert model.calls == 0
    assert count_rows(isolated_app, "messages") == 0
    assert count_rows(isolated_app, "photo_requests") == 0


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_invalid_message_rejections_never_call_model(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
) -> None:
    for body in ({"message": ""}, {"message": "   "}, {"message": "\t\n"}, {}):
        response = client.post(
            endpoint,
            headers=auth_headers(fans["tokens"]["a"]),
            json=body,
        )
        assert response.status_code == 422
        assert response.headers["content-type"].startswith("application/json")

    assert model.calls == 0
    assert count_rows(isolated_app, "messages") == 0
    assert count_rows(isolated_app, "photo_requests") == 0


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_greeting_is_saved_and_history_is_private(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
) -> None:
    from app.db import database

    model.responses = [AIMessage(content="안녕.")]
    response = client.post(
        endpoint,
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": "민수야 안녕"},
    )
    assert response.status_code == 200

    if endpoint == JSON_MESSAGES:
        payload = response.json()
        assert payload == {"reply": "안녕.", "photo_url": None}
    else:
        events = parse_sse(response)
        assert [name for name, _ in events] == ["token", "done"]
        assert "".join(data["text"] for name, data in events if name == "token") == "안녕."
        assert events[-1] == ("done", {"photo_url": None})

    own_history = client.get(
        JSON_MESSAGES,
        headers=auth_headers(fans["tokens"]["a"]),
    ).json()["messages"]
    other_history = client.get(
        JSON_MESSAGES,
        headers=auth_headers(fans["tokens"]["b"]),
    ).json()["messages"]
    assert [item["speaker"] for item in own_history] == ["fan", "idol"]
    assert [item["content"] for item in own_history] == ["민수야 안녕", "안녕."]
    assert other_history == []
    assert read_rows(isolated_app, fans["member_ids"]["a"]) == [
        {"speaker": "fan", "content": "민수야 안녕", "photo_url": None},
        {"speaker": "idol", "content": "안녕.", "photo_url": None},
    ]

    connection = database.connect_database()
    try:
        assert connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 2
    finally:
        connection.close()


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_photo_response_saves_file_and_is_private(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents import tools

    photo_dir = isolated_app.state.test_photos_dir

    def generate_photo(profile: dict[str, Any], scene: str, filename: str) -> bool:
        (photo_dir / filename).write_bytes(PNG_BYTES)
        return True

    monkeypatch.setattr(tools, "generate_scene_photo", generate_photo)
    model.responses = [
        tool_call("send_photo", {"scene": "작업실"}),
        AIMessage(content="사진 보냈어."),
    ]
    response = client.post(
        endpoint,
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": "작업실 사진 보내 줘"},
    )
    assert response.status_code == 200

    if endpoint == JSON_MESSAGES:
        payload = response.json()
        assert payload["reply"] == "사진 보냈어."
        reply = payload["reply"]
        photo_url = payload["photo_url"]
    else:
        events = parse_sse(response)
        assert [name for name, _ in events] == ["status", "token", "done"]
        assert events[0][1]["tool"] == "send_photo"
        reply = "".join(data["text"] for name, data in events if name == "token")
        assert reply == "사진 보냈어."
        photo_url = events[-1][1]["photo_url"]

    assert photo_url and photo_url.startswith("/photos/")
    assert photo_url not in reply
    assert (photo_dir / photo_url.removeprefix("/photos/")).read_bytes() == PNG_BYTES
    assert client.get(photo_url).status_code == 200

    own_history = client.get(
        JSON_MESSAGES,
        headers=auth_headers(fans["tokens"]["a"]),
    ).json()["messages"]
    other_history = client.get(
        JSON_MESSAGES,
        headers=auth_headers(fans["tokens"]["b"]),
    ).json()["messages"]
    assert [item["speaker"] for item in own_history] == ["fan", "idol"]
    assert own_history[-1]["photo_url"] == photo_url
    assert other_history == []
    assert read_rows(isolated_app, fans["member_ids"]["a"])[-1]["photo_url"] == photo_url


@pytest.mark.parametrize("failure", ["model", "tool", "second_save"])
def test_stream_failure_emits_error_and_rolls_back_messages(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if failure == "model":
        model.responses = [AIMessage(content="unused")]
        model.fail_after_partial = True
        message = "민수야 안녕"
    elif failure == "tool":
        from app.db import schedule_store

        def fail_schedule_lookup(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
            raise RuntimeError("private schedule failure detail")

        monkeypatch.setattr(schedule_store, "find_upcoming_schedules", fail_schedule_lookup)
        model.responses = [tool_call("find_upcoming_schedules", {"kind": ""})]
        message = "다음 라이브 언제야?"
    else:
        from app.db import message_store

        original_add_message = message_store.add_message
        add_count = 0

        def fail_second_message(*args: Any, **kwargs: Any) -> int:
            nonlocal add_count
            add_count += 1
            if add_count == 2:
                raise RuntimeError("private save failure detail")
            return original_add_message(*args, **kwargs)

        monkeypatch.setattr(message_store, "add_message", fail_second_message)
        model.responses = [AIMessage(content="안녕.")]
        message = "민수야 안녕"

    response = client.post(
        SSE_MESSAGES,
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": message},
    )
    events = parse_sse(response)

    assert response.status_code == 200
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "stream_failed"
    assert sum(name == "error" for name, _ in events) == 1
    assert not any(name == "done" for name, _ in events)
    assert "private" not in str(events[-1][1])
    assert count_rows(isolated_app, "messages") == 0


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
@pytest.mark.parametrize("failure", ["generator_false", "tool_skipped"])
def test_photo_failure_is_truthful_and_releases_reservation(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents import tools

    generator_calls = 0

    def fail_generation(profile: dict[str, Any], scene: str, filename: str) -> bool:
        nonlocal generator_calls
        generator_calls += 1
        return False

    monkeypatch.setattr(tools, "generate_scene_photo", fail_generation)
    if failure == "generator_false":
        responses = [tool_call("send_photo", {"scene": "작업실"})]
        if endpoint == JSON_MESSAGES:
            responses.append(AIMessage(content="사진 보냈어."))
    else:
        responses = [AIMessage(content="사진 보냈어.")]
    model.responses = responses

    response = client.post(
        endpoint,
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": "작업실 사진 보내 줘"},
    )
    assert response.status_code == 200

    if endpoint == JSON_MESSAGES:
        payload = response.json()
        assert payload["photo_url"] is None
        assert "못" in payload["reply"]
        assert "보냈어" not in payload["reply"]
    else:
        events = parse_sse(response)
        assert events[-1] == ("done", {"photo_url": None})
        assert not any(name == "error" for name, _ in events)
        reply = "".join(data["text"] for name, data in events if name == "token")
        assert "못" in reply
        assert "보냈어" not in reply

    expected_generator_calls = 1 if failure == "generator_false" else 0
    assert generator_calls == expected_generator_calls
    assert count_rows(isolated_app, "photo_requests") == 0
    assert len(read_rows(isolated_app, fans["member_ids"]["a"])) == 2


@pytest.mark.parametrize("endpoint", [JSON_MESSAGES, SSE_MESSAGES])
def test_autograph_reuses_fixed_asset_without_model_or_photo_quota(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    endpoint: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents import tools
    from app.db import database, photo_store

    profile_path = isolated_app.state.test_profiles_dir / "4_autograph.png"
    profile_path.write_bytes(PNG_BYTES)
    today = "2026-01-01"
    connection = database.connect_database()
    try:
        with connection:
            connection.executemany(
                """
                INSERT INTO photo_requests (member_id, idol_number, korea_day, filename, status)
                VALUES (?, ?, ?, ?, 'ready')
                """,
                [(fans["member_ids"]["a"], idol_number, today, f"used-{idol_number}.png") for idol_number in (4, 3, 2)],
            )
    finally:
        connection.close()

    generator_calls: list[str] = []
    reserve_calls: list[str] = []

    def forbidden_generator(profile: dict[str, Any], scene: str, filename: str) -> bool:
        generator_calls.append(filename)
        raise AssertionError("사인 요청이 사진 생성기를 호출했습니다.")

    def forbidden_reservation(*args: Any, **kwargs: Any) -> int | None:
        reserve_calls.append("called")
        raise AssertionError("사인 요청이 사진 한도를 예약했습니다.")

    monkeypatch.setattr(tools, "generate_scene_photo", forbidden_generator)
    monkeypatch.setattr(photo_store, "reserve_photo", forbidden_reservation)

    for phrase in ("사인해줘", "싸인해 줘", "서명 부탁해"):
        response = client.post(
            endpoint,
            headers=auth_headers(fans["tokens"]["a"]),
            json={"message": phrase},
        )
        assert response.status_code == 200
        if endpoint == JSON_MESSAGES:
            payload = response.json()
            assert payload["photo_url"] == "/profiles/4_autograph.png"
        else:
            events = parse_sse(response)
            assert [name for name, _ in events] == ["status", "token", "done"]
            assert events[0][1]["tool"] == "send_autograph"
            assert events[-1] == ("done", {"photo_url": "/profiles/4_autograph.png"})

    image_response = client.get("/profiles/4_autograph.png")
    assert image_response.status_code == 200
    assert image_response.content == PNG_BYTES
    assert model.calls == 0
    assert generator_calls == []
    assert reserve_calls == []

    history = client.get(
        JSON_MESSAGES,
        headers=auth_headers(fans["tokens"]["a"]),
    ).json()["messages"]
    idol_messages = [item for item in history if item["speaker"] == "idol"]
    assert len(idol_messages) == 3
    assert {item["photo_url"] for item in idol_messages} == {"/profiles/4_autograph.png"}

    connection = database.connect_database()
    try:
        usage = connection.execute(
            "SELECT COUNT(*) FROM photo_requests WHERE member_id = ? AND korea_day = ?",
            (fans["member_ids"]["a"], today),
        ).fetchone()[0]
    finally:
        connection.close()
    assert usage == 3
