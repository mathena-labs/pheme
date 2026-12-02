"""The HTTP client is mockable, paced, and refuses a live socket in tests."""

import httpx
import pytest
from pheme.http import USER_AGENT, HttpClient


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_live_client_is_refused():
    with pytest.raises(RuntimeError, match="PHEME_FORBID_NETWORK"):
        HttpClient()


def test_user_agent_and_spacing_between_calls():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, json={"ok": True})

    clock = Clock()
    client = HttpClient(
        transport=httpx.MockTransport(handler),
        min_interval=0.3,
        sleeper=clock.sleep,
        clock=clock,
    )
    assert client.get("https://pypi.org/pypi/langchain/json").status == 200
    assert client.get("https://pypi.org/pypi/openai/json").status == 200
    assert seen == [USER_AGENT, USER_AGENT]
    assert clock.slept == [0.3]


def test_retry_after_is_honored_and_query_strings_are_not_errors():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"ok": True})

    clock = Clock()
    client = HttpClient(
        transport=httpx.MockTransport(handler),
        min_interval=0.3,
        max_retries=2,
        sleeper=clock.sleep,
        clock=clock,
    )
    result = client.get("https://example.test/hook?token=secret")
    assert result.status == 200
    assert calls["n"] == 2
    assert clock.slept == [2.0]
    assert "token" not in result.url
    assert "secret" not in result.url
