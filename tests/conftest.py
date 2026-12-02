"""Fail any test that constructs a live HTTP client."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def forbid_live_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHEME_FORBID_NETWORK", "1")
