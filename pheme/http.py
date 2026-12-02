"""Polite HTTP. Every call goes through this client so tests can pass a transport.

Live use waits between requests, identifies itself, and backs off on 429 and 5xx.
Set PHEME_FORBID_NETWORK=1 to refuse a client that has no mock transport.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx

from pheme import __version__

RETRY_STATUSES = {429, 500, 502, 503, 504}
USER_AGENT = f"pheme/{__version__} (+https://github.com/mathena-labs/pheme)"


class HttpError(Exception):
    """The registry could not be read after retries."""


def public_url(url: str) -> str:
    """Drop query strings so a webhook token in a URL is not logged."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


@dataclass
class HttpResult:
    status: int
    url: str
    headers: dict[str, str]
    content: bytes

    def json(self) -> object | None:
        if not self.content:
            return None
        import json

        try:
            return json.loads(self.content)
        except json.JSONDecodeError:
            return None

    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class HttpClient:
    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        min_interval: float = 0.3,
        max_retries: int = 2,
        timeout: float = 20.0,
        sleeper: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
        user_agent: str = USER_AGENT,
    ) -> None:
        if transport is None and os.environ.get("PHEME_FORBID_NETWORK") == "1":
            raise RuntimeError(
                "network is disabled (PHEME_FORBID_NETWORK=1) and no mock transport was provided"
            )
        self.min_interval = max(0.0, min_interval)
        self.max_retries = max(0, max_retries)
        self._sleeper = sleeper or time.sleep
        self._clock = clock or time.monotonic
        self._last: float | None = None
        self._client = httpx.Client(
            transport=transport,
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": user_agent,
                "Accept": "application/json, application/xml, text/xml;q=0.9, */*;q=0.8",
            },
        )

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get(self, url: str) -> HttpResult:
        return self._send("GET", url, None)

    def post_json(self, url: str, payload: object) -> HttpResult:
        return self._send("POST", url, payload)

    def _send(self, method: str, url: str, payload: object | None) -> HttpResult:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._pace()
            try:
                response = self._client.request(method, url, json=payload)
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    break
                self._sleeper(self._backoff(attempt))
                continue
            if response.status_code in RETRY_STATUSES and attempt < self.max_retries:
                self._sleeper(self._retry_delay(response, attempt))
                continue
            return HttpResult(
                status=response.status_code,
                url=public_url(str(response.url)),
                headers={key.lower(): value for key, value in response.headers.items()},
                content=response.content,
            )
        target = public_url(url)
        detail = type(last_error).__name__ if last_error else "retry budget exhausted"
        raise HttpError(f"request failed for {target} ({detail})")

    def _pace(self) -> None:
        now = self._clock()
        if self._last is not None and self.min_interval:
            wait = self.min_interval - (now - self._last)
            if wait > 0:
                self._sleeper(wait)
                now = self._clock()
        self._last = now

    def _retry_delay(self, response: httpx.Response, attempt: int) -> float:
        header = response.headers.get("Retry-After", "").strip()
        if header.isdigit():
            return min(int(header), 30)
        return self._backoff(attempt)

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(8.0, 0.5 * (2**attempt))
