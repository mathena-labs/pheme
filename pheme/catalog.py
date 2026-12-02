"""Load the curated package list, the cited slopsquat corpus, and check text."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator

from pheme.models import Severity


def _one_line(value: str) -> str:
    return " ".join(value.split())


class Check(BaseModel):
    id: str
    title: str
    severity: Severity
    category: str
    summary: str
    fix: str

    @field_validator("title", "summary", "fix")
    @classmethod
    def collapse_space(cls, value: str) -> str:
        return _one_line(value)


class Source(BaseModel):
    title: str
    url: str


class SlopEntry(BaseModel):
    name: str
    ecosystem: str
    intended: str
    note: str
    sources: list[Source] = Field(default_factory=list)

    @field_validator("note", "intended")
    @classmethod
    def collapse_space(cls, value: str) -> str:
        return _one_line(value)


class PopularPackage(BaseModel):
    name: str
    ecosystem: str
    tier: Literal["ai", "general", "trusted"] = "ai"


def corpus_dir() -> Path:
    """Prefer data bundled in the wheel, then the repo checkout."""
    here = Path(__file__).resolve().parent
    candidates = [here / "data", here.parent / "corpus"]
    for candidate in candidates:
        if (candidate / "checks.yml").is_file():
            return candidate
    searched = ", ".join(str(path) for path in candidates)
    raise FileNotFoundError(f"Pheme corpus not found. Looked in: {searched}")


def _load(name: str) -> dict:
    path = corpus_dir() / name
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must be a mapping")
    return data


@lru_cache(maxsize=1)
def load_checks() -> dict[str, Check]:
    raw = _load("checks.yml")
    checks = [Check.model_validate(item) for item in raw.get("checks", [])]
    return {item.id: item for item in checks}


@lru_cache(maxsize=1)
def load_slops() -> tuple[SlopEntry, ...]:
    raw = _load("slopsquat.yml")
    return tuple(SlopEntry.model_validate(item) for item in raw.get("entries", []))


@lru_cache(maxsize=1)
def load_popular() -> tuple[PopularPackage, ...]:
    raw = _load("popular.yml")
    return tuple(PopularPackage.model_validate(item) for item in raw.get("packages", []))


def check_by_id(rule_id: str) -> Check | None:
    checks = load_checks()
    found = checks.get(rule_id) or checks.get(rule_id.upper())
    if found is not None:
        return found
    folded = rule_id.upper()
    for key, item in checks.items():
        if key.upper() == folded:
            return item
    return None
