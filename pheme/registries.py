"""Public PyPI and npm metadata. No installs, no private feeds.

Publisher and maintainer fields are ignored on purpose.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote, unquote, urlparse

from pheme.http import HttpClient, HttpError
from pheme.names import normalize

PYPI_JSON = "https://pypi.org/pypi/{name}/json"
PYPI_STATS = "https://pypistats.org/api/packages/{name}/recent"
PYPI_FEED = "https://pypi.org/rss/packages.xml"
NPM_JSON = "https://registry.npmjs.org/{name}"
NPM_DOWNLOADS = "https://api.npmjs.org/downloads/point/last-month/{name}"
NPM_CHANGES = "https://replicate.npmjs.com/_changes?descending=true&limit={limit}"


class RegistryError(Exception):
    """A registry request failed. The message has no response body."""


@dataclass
class PackageRecord:
    ecosystem: str
    name: str
    exists: bool
    version: str | None = None
    created: datetime | None = None
    downloads_last_month: int | None = None
    downloads_known: bool = False


class Registry:
    def __init__(self, http: HttpClient) -> None:
        self.http = http
        self._packages: dict[tuple[str, str, bool], PackageRecord] = {}

    def lookup(self, ecosystem: str, name: str, *, with_downloads: bool = True) -> PackageRecord:
        normalized = normalize(name, ecosystem)
        key = (ecosystem, normalized, with_downloads)
        cached = self._packages.get(key)
        if cached is not None:
            return cached
        try:
            if ecosystem == "pypi":
                record = self._pypi(normalized, with_downloads)
            elif ecosystem == "npm":
                record = self._npm(normalized, with_downloads)
            else:
                raise RegistryError(f"unknown ecosystem {ecosystem}")
        except HttpError as exc:
            raise RegistryError(str(exc)) from exc
        self._packages[key] = record
        return record

    def recent_names(self, ecosystem: str, *, limit: int = 100) -> list[str]:
        try:
            if ecosystem == "pypi":
                result = self.http.get(PYPI_FEED)
                if result.status != 200:
                    raise RegistryError(f"PyPI new-package feed returned {result.status}")
                return _pypi_feed_names(result.text())
            if ecosystem == "npm":
                result = self.http.get(NPM_CHANGES.format(limit=limit))
                if result.status != 200:
                    raise RegistryError(f"npm changes feed returned {result.status}")
                payload = result.json()
                return _npm_change_names(payload)
            raise RegistryError(f"unknown ecosystem {ecosystem}")
        except HttpError as exc:
            raise RegistryError(str(exc)) from exc

    def _pypi(self, name: str, with_downloads: bool) -> PackageRecord:
        result = self.http.get(PYPI_JSON.format(name=quote(name, safe="")))
        if result.status == 404:
            return PackageRecord(ecosystem="pypi", name=name, exists=False)
        if result.status != 200:
            raise RegistryError(f"PyPI returned {result.status} for {name}")
        payload = result.json()
        if not isinstance(payload, dict):
            raise RegistryError(f"PyPI returned an unexpected document for {name}")
        info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
        version = info.get("version") if isinstance(info.get("version"), str) else None
        created = _earliest_pypi(payload.get("releases"))
        downloads: int | None = None
        known = False
        if with_downloads:
            downloads, known = self._pypi_downloads(name)
        return PackageRecord(
            ecosystem="pypi",
            name=name,
            exists=True,
            version=version,
            created=created,
            downloads_last_month=downloads,
            downloads_known=known,
        )

    def _pypi_downloads(self, name: str) -> tuple[int | None, bool]:
        result = self.http.get(PYPI_STATS.format(name=quote(name, safe="")))
        if result.status == 404:
            return None, False
        if result.status != 200:
            return None, False
        payload = result.json()
        if not isinstance(payload, dict):
            return None, False
        data = payload.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("last_month"), int):
            return None, False
        return data["last_month"], True

    def _npm(self, name: str, with_downloads: bool) -> PackageRecord:
        result = self.http.get(NPM_JSON.format(name=quote(name, safe="")))
        if result.status == 404:
            return PackageRecord(ecosystem="npm", name=name, exists=False)
        if result.status != 200:
            raise RegistryError(f"npm returned {result.status} for {name}")
        payload = result.json()
        if not isinstance(payload, dict):
            raise RegistryError(f"npm returned an unexpected document for {name}")
        dist = payload.get("dist-tags") if isinstance(payload.get("dist-tags"), dict) else {}
        version = dist.get("latest") if isinstance(dist.get("latest"), str) else None
        created = _npm_created(payload.get("time"))
        downloads: int | None = None
        known = False
        if with_downloads:
            downloads, known = self._npm_downloads(name)
        return PackageRecord(
            ecosystem="npm",
            name=name,
            exists=True,
            version=version,
            created=created,
            downloads_last_month=downloads,
            downloads_known=known,
        )

    def _npm_downloads(self, name: str) -> tuple[int | None, bool]:
        result = self.http.get(NPM_DOWNLOADS.format(name=quote(name, safe="")))
        if result.status != 200:
            return None, False
        payload = result.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("downloads"), int):
            return None, False
        return payload["downloads"], True


def _earliest_pypi(releases: object) -> datetime | None:
    if not isinstance(releases, dict):
        return None
    stamps: list[datetime] = []
    for files in releases.values():
        if not isinstance(files, list):
            continue
        for item in files:
            if not isinstance(item, dict):
                continue
            stamp = _parse_time(item.get("upload_time_iso_8601"))
            if stamp is not None:
                stamps.append(stamp)
    return min(stamps) if stamps else None


def _npm_created(times: object) -> datetime | None:
    if not isinstance(times, dict):
        return None
    return _parse_time(times.get("created"))


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _pypi_feed_names(xml_text: str) -> list[str]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise RegistryError("PyPI new-package feed was not valid XML") from exc
    names: list[str] = []
    for item in root.iter("item"):
        link = item.findtext("link") or ""
        parsed = urlparse(link)
        parts = [unquote(part) for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0] == "project":
            names.append(parts[1])
            continue
        title = (item.findtext("title") or "").removesuffix(" added to PyPI").strip()
        if title:
            names.append(title)
    return names


def _npm_change_names(payload: object) -> list[str]:
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise RegistryError("npm changes feed was not a changes document")
    names: list[str] = []
    for item in payload["results"]:
        if not isinstance(item, dict):
            continue
        name = item.get("id")
        if isinstance(name, str) and name and not name.startswith("_"):
            names.append(name)
    return names
