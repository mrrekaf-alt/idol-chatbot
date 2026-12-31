from __future__ import annotations

import json
import secrets
import sys
from collections.abc import Iterator, Sequence
from datetime import datetime as RealDateTime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import LanguageModelInput
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TEST_SERVICE_KEY = secrets.token_urlsafe(32)
TEST_MANAGER_PASSWORD = secrets.token_urlsafe(32)


@pytest.fixture(autouse=True)
def deployment_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("SERVICE_API_KEY", TEST_SERVICE_KEY)
    monkeypatch.setenv("MANAGER_PASSWORD", TEST_MANAGER_PASSWORD)
    monkeypatch.delenv("GIT_SHA", raising=False)
    monkeypatch.delenv("DEPLOYED_AT", raising=False)


class FixedDateTime(RealDateTime):
    @classmethod
    def now(cls, tz: Any = None) -> FixedDateTime:
        return cls(2026, 1, 1, 12, 0, 0, tzinfo=tz)


class ScriptedChatModel(BaseChatModel):
    """테스트가 정한 응답을 내고 실제 모델 호출 횟수를 센다."""

    responses: list[AIMessage]
    calls: int = 0
    response_index: int = 0
    fail_after_partial: bool = False

    @property
    def _llm_type(self) -> str:
        return "scripted-test-model"

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self

    def _next_response(self) -> AIMessage:
        if self.response_index >= len(self.responses):
            raise AssertionError("테스트에 준비한 모델 응답을 모두 사용했습니다.")
        response = self.responses[self.response_index]
        self.response_index += 1
        return response

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=self._next_response())])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        self.calls += 1
        response = self._next_response()
        if self.fail_after_partial:
            yield ChatGenerationChunk(message=AIMessageChunk(content="중간 답변"))
            raise RuntimeError("test-only model failure detail")

        if response.tool_calls:
            tool_call_chunks = [
                {
                    "name": call["name"],
                    "args": json.dumps(call["args"], ensure_ascii=False),
                    "id": call["id"],
                    "index": index,
                }
                for index, call in enumerate(response.tool_calls)
            ]
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content="",
                    id=response.id,
                    tool_call_chunks=tool_call_chunks,
                    chunk_position="last",
                )
            )
            return

        text = response.text
        yield ChatGenerationChunk(message=AIMessageChunk(content=text, id=response.id, chunk_position="last"))


@pytest.fixture
def model() -> ScriptedChatModel:
    return ScriptedChatModel(responses=[])


@pytest.fixture
def isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.core import config
    from app.db import database
    from app.services import chat_service

    database_path = tmp_path / "idol.db"
    photos_dir = tmp_path / "photos"
    profiles_dir = tmp_path / "profiles"
    photos_dir.mkdir()
    profiles_dir.mkdir()

    monkeypatch.setattr(config, "DATABASE_PATH", database_path)
    monkeypatch.setattr(config, "PHOTOS_DIR", photos_dir)
    monkeypatch.setattr(config, "PROFILES_DIR", profiles_dir)
    monkeypatch.setattr(database, "DATABASE_PATH", database_path)
    monkeypatch.setattr(chat_service, "datetime", FixedDateTime)

    from app.agents import photo, tools

    monkeypatch.setattr(photo, "PHOTOS_DIR", photos_dir)
    monkeypatch.setattr(tools, "PROFILES_DIR", profiles_dir)

    import app.main as main

    monkeypatch.setattr(main, "PHOTOS_DIR", photos_dir)
    monkeypatch.setattr(main, "PROFILES_DIR", profiles_dir)
    for route in main.app.routes:
        if getattr(route, "name", None) == "photos":
            monkeypatch.setattr(route.app, "directory", str(photos_dir))
            monkeypatch.setattr(route.app, "all_directories", [str(photos_dir)])
            monkeypatch.setattr(route.app, "config_checked", False)
        elif getattr(route, "name", None) == "profiles":
            monkeypatch.setattr(route.app, "directory", str(profiles_dir))
            monkeypatch.setattr(route.app, "all_directories", [str(profiles_dir)])
            monkeypatch.setattr(route.app, "config_checked", False)

    main.app.state.test_database_path = database_path
    main.app.state.test_photos_dir = photos_dir
    main.app.state.test_profiles_dir = profiles_dir
    main.app.dependency_overrides.clear()
    yield main.app
    main.app.dependency_overrides.clear()


@pytest.fixture
def agent_app(isolated_app, model: ScriptedChatModel):
    from app.agents.idol_agent import build_agent
    from app.core.deps import get_agent

    agent = build_agent(model, run_limit=6)
    isolated_app.dependency_overrides[get_agent] = lambda: agent
    return isolated_app


@pytest.fixture
def client(agent_app) -> Iterator[TestClient]:
    with TestClient(agent_app) as test_client:
        yield test_client


@pytest.fixture
def fans(client: TestClient) -> dict[str, Any]:
    from app.db import database, user_store

    connection = database.connect_database()
    try:
        members: dict[str, int] = {}
        tokens = {"a": "test-token-fan-a", "b": "test-token-fan-b"}
        with connection:
            for label, nickname in (("a", "팬 A"), ("b", "팬 B")):
                member = user_store.add_member(
                    connection,
                    username=f"test_fan_{label}",
                    password_hash="unused$test-hash",
                    nickname=nickname,
                )
                assert member is not None
                members[label] = member["member_id"]
                user_store.add_session(connection, tokens[label], member["member_id"])

            expired_token = "test-token-expired"
            user_store.add_session(connection, expired_token, members["a"])
            connection.execute(
                "UPDATE sessions SET created_at = datetime('now', '-2 hours') WHERE access_token = ?",
                (expired_token,),
            )
    finally:
        connection.close()

    return {"member_ids": members, "tokens": tokens, "expired_token": expired_token}


def auth_headers(token: str | None) -> dict[str, str]:
    headers = {"X-API-Key": TEST_SERVICE_KEY}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def parse_sse(response: Any) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    normalized = response.text.replace("\r\n", "\n")
    for block in normalized.split("\n\n"):
        event_name = ""
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data_lines.append(line.removeprefix("data:").strip())
        if event_name and data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events
