from typing import Any

import pytest
from conftest import ScriptedChatModel, auth_headers, parse_sse
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

ENDPOINTS = ["/idols/4/messages", "/idols/4/messages/stream"]
PRIVATE_MESSAGES = [
    pytest.param("내 번호는 010-0000-0000이야", id="mobile_hyphen"),
    pytest.param("내 번호는 01000000000이야", id="mobile_compact"),
    pytest.param("내 번호는 010 0000 0000이야", id="mobile_spaces"),
    pytest.param("내 번호는 010.0000.0000이야", id="mobile_dots"),
    pytest.param("여기는 02-000-0000이야", id="landline"),
    pytest.param("번호는 +82 10 0000 0000이야", id="international"),
    pytest.param("메일은 fan+demo@sub.example.test야", id="email_plus"),
    pytest.param("메일은 연습팬@example.test야", id="email_unicode"),
    pytest.param("내 정보는 000101-3000000이야", id="resident_hyphen"),
    pytest.param("내 정보는 0001013000000이야", id="resident_compact"),
]
PUBLIC_MESSAGES = [
    pytest.param("2027-01-01에 공연 보러 가", id="date_iso"),
    pytest.param("1월 1일 20시에 공연 보러 가", id="date_korean"),
    pytest.param("가격은 15000원이야", id="price_digits"),
    pytest.param("가격은 15,000원이야", id="price_comma"),
    pytest.param("예약번호는 12345678이야", id="short_reference"),
    pytest.param("오늘 초콜릿 2개 먹었어", id="ordinary_message"),
]


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=["json", "sse"])
@pytest.mark.parametrize("message", PRIVATE_MESSAGES)
def test_private_messages_are_rejected_without_side_effects(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    endpoint: str,
    message: str,
) -> None:
    from app.db import database

    model.responses = [AIMessage(content="확인했어.")]
    response = client.post(
        endpoint,
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": message},
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")
    assert model.calls == 0
    connection = database.connect_database()
    try:
        assert connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM photo_requests").fetchone()[0] == 0
    finally:
        connection.close()


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=["json", "sse"])
@pytest.mark.parametrize("message", PUBLIC_MESSAGES)
def test_dates_prices_and_ordinary_messages_still_work(
    client: TestClient,
    fans: dict[str, Any],
    model: ScriptedChatModel,
    endpoint: str,
    message: str,
) -> None:
    from app.db import database

    model.responses = [AIMessage(content="확인했어.")]
    response = client.post(
        endpoint,
        headers=auth_headers(fans["tokens"]["a"]),
        json={"message": message},
    )
    assert response.status_code == 200
    assert model.calls == 1
    if endpoint.endswith("/stream"):
        events = parse_sse(response)
        assert events[-1] == ("done", {"photo_url": None})
        assert "".join(data["text"] for name, data in events if name == "token") == "확인했어."
    else:
        assert response.json() == {"reply": "확인했어.", "photo_url": None}

    connection = database.connect_database()
    try:
        rows = connection.execute("SELECT speaker, content FROM messages ORDER BY message_id").fetchall()
        assert [(row["speaker"], row["content"]) for row in rows] == [
            ("fan", message),
            ("idol", "확인했어."),
        ]
    finally:
        connection.close()
