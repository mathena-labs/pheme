"""Serve registry fixtures through the same HTTP client the live tool uses.

A fixture never opens a socket. Unknown hosts return 599 so a typo in a URL
fails the run instead of looking like a missing package.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

from pheme.http import HttpClient
from pheme.names import normalize

_PYPI = "pypi.org"
_STATS = "pypistats.org"
_NPM = "registry.npmjs.org"
_NPM_DOWNLOADS = "api.npmjs.org"
_NPM_CHANGES = "replicate.npmjs.com"


def load_fixture(path: Path) -> tuple[HttpClient, datetime | None]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a JSON object")
    as_of = _as_of(data.get("as_of"))
    transport = httpx.MockTransport(lambda request: respond(request, data))
    client = HttpClient(transport=transport, min_interval=0, max_retries=0, sleeper=lambda _s: None)
    return client, as_of


def respond(request: httpx.Request, data: dict) -> httpx.Response:
    parsed = urlparse(str(request.url))
    host = parsed.hostname or ""
    path = unquote(parsed.path)
    if host == _PYPI and path.startswith("/pypi/") and path.endswith("/json"):
        name = path[len("/pypi/") : -len("/json")]
        return _package(data, "pypi", name)
    if host == _STATS and path.startswith("/api/packages/") and path.endswith("/recent"):
        name = path[len("/api/packages/") : -len("/recent")]
        return _downloads(data, "pypi", name)
    if host == _NPM and path not in {"", "/"}:
        return _package(data, "npm", path.lstrip("/"))
    if host == _NPM_DOWNLOADS and path.startswith("/downloads/point/last-month/"):
        name = path[len("/downloads/point/last-month/") :]
        return _downloads(data, "npm", name)
    if host == _PYPI and path == "/rss/packages.xml":
        return httpx.Response(200, text=_rss(data.get("feeds", {}).get("pypi", [])))
    if host == _NPM_CHANGES and path in {"/_changes", "/registry/_changes"}:
        return httpx.Response(200, json={"results": _changes(data.get("feeds", {}).get("npm", []))})
    return httpx.Response(599, json={"message": f"fixture has no stub for {host}{path}"})


def _as_of(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _entry(data: dict, ecosystem: str, name: str) -> dict | None:
    table = data.get(ecosystem)
    if not isinstance(table, dict):
        return None
    normalized = normalize(name, ecosystem)
    for key, value in table.items():
        if normalize(str(key), ecosystem) == normalized and isinstance(value, dict):
            return value
    return None


def _package(data: dict, ecosystem: str, name: str) -> httpx.Response:
    entry = _entry(data, ecosystem, name)
    if entry is None:
        return httpx.Response(404, json={"message": "Not Found"})
    created = entry.get("created")
    version = entry.get("version") or "0.0.0"
    if ecosystem == "pypi":
        body = {
            "info": {"version": version, "summary": entry.get("summary") or ""},
            "releases": {version: [{"upload_time_iso_8601": created}]} if created else {},
        }
        return httpx.Response(200, json=body)
    body = {
        "name": name,
        "dist-tags": {"latest": version},
        "time": {"created": created} if created else {},
    }
    return httpx.Response(200, json=body)


def _downloads(data: dict, ecosystem: str, name: str) -> httpx.Response:
    entry = _entry(data, ecosystem, name)
    if entry is None or "downloads_last_month" not in entry:
        return httpx.Response(404, json={"message": "Not Found"})
    count = entry.get("downloads_last_month")
    if ecosystem == "pypi":
        return httpx.Response(
            200,
            json={"data": {"last_day": 0, "last_week": 0, "last_month": count}, "package": name},
        )
    return httpx.Response(200, json={"downloads": count, "package": name})


def _rss(names: object) -> str:
    items = []
    for name in names if isinstance(names, list) else []:
        items.append(
            "<item>"
            f"<title>{name} added to PyPI</title>"
            f"<link>https://pypi.org/project/{name}/</link>"
            "</item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<rss version=\"2.0\"><channel><title>PyPI newest packages</title>"
        + "".join(items)
        + "</channel></rss>"
    )


def _changes(names: object) -> list[dict]:
    results = []
    for index, name in enumerate(names if isinstance(names, list) else [], start=1):
        results.append({"seq": index, "id": name, "changes": [{"rev": "1"}]})
    return results
