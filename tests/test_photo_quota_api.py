from typing import Any

import pytest
from conftest import ScriptedChatModel, auth_headers, parse_sse
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from test_chat_api import PNG_BYTES, tool_call

TODAY = "2026-01-01"
YESTERDAY = "2025-12-31"
CASES = [
    pytest.param(2, TODAY, "a", True, {("a", TODAY): 3}, id="third_photo"),
    pytest.param(3, TODAY, "a", False, {("a", TODAY): 3}, id="fourth_photo"),
    pytest.param(3, TODAY, "b", True, {("a", TODAY): 3, ("b", TODAY): 1}, id="different_fan"),
    pytest.param(3, YESTERDAY, "a", True, {("a", YESTERDAY): 3, ("a", TODAY): 1}, id="next_day"),
]


@pytest.mark.parametrize("endpoint", ["/idols/4/messages", "/idols/4/messages/stream"], ids=["json", "sse"])
@pytest.mark.parametrize("seed_count,seed_day,actor,allowed,expected_usage", CASES)
def test_photo_quota_boundaries(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    isolated_app: Any,
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    seed_count: int,
    seed_day: str,
    actor: str,
    allowed: bool,
    expected_usage: dict[tuple[str, str], int],
) -> None:
    from app.agents import tools
    from app.db import database

    connection = database.connect_database()
    try:
        with connection:
            connection.executemany(
                """
                INSERT INTO photo_requests (member_id, idol_number, korea_day, filename, status)
                VALUES (?, ?, ?, ?, 'ready')
                """,
                [
                    (fans["member_ids"]["a"], idol_number, seed_day, f"previous-{index}.png")
                    for index, idol_number in enumerate((2, 3, 4)[:seed_count])
                ],
            )
    finally:
        connection.close()

    generated: list[str] = []
    photos_dir = isolated_app.state.test_photos_dir

    def fake_generation(profile: dict[str, Any], scene: str, filename: str) -> bool:
        generated.append(filename)
        (photos_dir / filename).write_bytes(PNG_BYTES)
        return True

    monkeypatch.setattr(tools, "generate_scene_photo", fake_generation)
    model.responses = [
        tool_call("send_photo", {"scene": "작업실"}),
        AIMessage(content="사진 보냈어."),
    ]
    response = client.post(
        endpoint,
        headers=auth_headers(fans["tokens"][actor]),
        json={"message": "작업실 사진 보내 줘"},
    )

    assert response.status_code == 200
    if endpoint.endswith("/stream"):
        events = parse_sse(response)
        assert events[0][0] == "status"
        assert events[0][1]["tool"] == "send_photo"
        assert events[-1][0] == "done"
        assert sum(name == "done" for name, _ in events) == 1
        assert not any(name == "error" for name, _ in events)
        photo_url = events[-1][1]["photo_url"]
        reply = "".join(data["text"] for name, data in events if name == "token")
    else:
        payload = response.json()
        photo_url = payload["photo_url"]
        reply = payload["reply"]

    assert len(generated) == int(allowed)
    assert len(list(photos_dir.glob("*.png"))) == int(allowed)
    if allowed:
        assert photo_url == f"/photos/{generated[0]}"
        assert client.get(photo_url).content == PNG_BYTES
    else:
        assert photo_url is None
        assert "세 장" in reply
        assert "내일" in reply
        assert reply != "사진 보냈어."

    history = client.get("/idols/4/messages", headers=auth_headers(fans["tokens"][actor])).json()["messages"]
    assert [row["speaker"] for row in history] == ["fan", "idol"]
    assert history[-1]["photo_url"] == photo_url
    assert history[-1]["content"] == reply

    connection = database.connect_database()
    try:
        rows = connection.execute(
            "SELECT member_id, korea_day, COUNT(*) AS count FROM photo_requests GROUP BY member_id, korea_day"
        ).fetchall()
        actual_usage = {(row["member_id"], row["korea_day"]): row["count"] for row in rows}
        assert actual_usage == {
            (fans["member_ids"][label], day): count for (label, day), count in expected_usage.items()
        }
        assert connection.execute("SELECT COUNT(*) FROM photo_requests WHERE status = 'pending'").fetchone()[0] == 0
    finally:
        connection.close()
