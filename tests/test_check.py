"""Check decisions against a fixture clock and a mock registry."""

import json
from datetime import UTC, datetime
from pathlib import Path

from pheme.check import run_check
from pheme.fixture import load_fixture
from pheme.parse import Declared
from pheme.registries import Registry

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 2, tzinfo=UTC)


def _check(names: list[tuple[str, str]], **kwargs):
    client, _pinned = load_fixture(ROOT / "examples" / "registry.json")
    declared = [
        Declared(name=name, ecosystem=eco, path="demo.txt", line=index)
        for index, (eco, name) in enumerate(names, start=1)
    ]
    report = run_check(
        declared,
        [],
        Registry(client),
        targets=["demo.txt"],
        file_count=1,
        now=kwargs.get("now", NOW),
        max_age_days=kwargs.get("max_age_days", 21),
        min_downloads=kwargs.get("min_downloads", 1000),
        fail_on=kwargs.get("fail_on", "high"),
    )
    return report


def _ids(report, package: str) -> set[str]:
    return {finding.id for finding in report.findings if finding.package == package}


def test_examples_cover_each_check_without_accusing_a_maintainer():
    report = _check(
        [
            ("pypi", "langchain"),
            ("pypi", "langchaib"),
            ("pypi", "huggingface-cli"),
            ("pypi", "totally-missing-ai-helper"),
            ("npm", "openai"),
            ("npm", "openi"),
            ("npm", "react-codeshift"),
        ]
    )
    assert _ids(report, "langchain") == set()
    assert _ids(report, "openai") == set()
    assert _ids(report, "huggingface-cli") == {"PHEME-SLOP-001"}
    assert _ids(report, "totally-missing-ai-helper") == {"PHEME-MISSING-001"}
    assert _ids(report, "langchaib") == {"PHEME-TYPO-001", "PHEME-NEW-001", "PHEME-DOWNLOADS-001"}
    assert _ids(report, "openi") == {"PHEME-TYPO-001", "PHEME-NEW-001", "PHEME-DOWNLOADS-001"}
    assert _ids(report, "react-codeshift") == {"PHEME-SLOP-001", "PHEME-DOWNLOADS-001"}
    assert report.failed is True
    for finding in report.findings:
        assert "\n" not in finding.message
        assert "\n" not in finding.fix
    blob = json.dumps(report.model_dump(mode="json"))
    for banned in ("malicious", "attacker", "Should Not Appear"):
        assert banned not in blob
    slop = next(finding for finding in report.findings if finding.package == "huggingface-cli")
    assert slop.severity.value == "critical"
    assert "huggingface_hub" in slop.message
    assert "socket.dev" in slop.evidence[0]
    typo = next(
        finding
        for finding in report.findings
        if finding.id == "PHEME-TYPO-001" and finding.package == "langchaib"
    )
    assert typo.severity.value == "critical"
    assert "1 edit from langchain" in typo.headline


def test_old_quiet_near_miss_stays_high_and_a_missing_typo_is_not_critical(tmp_path: Path):
    fixture = {
        "as_of": "2026-12-02T00:00:00Z",
        "pypi": {
            "langchaib": {
                "version": "1.2.3",
                "created": "2020-01-01T00:00:00Z",
                "downloads_last_month": 50000,
            }
        },
        "npm": {},
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    client, _pinned = load_fixture(path)
    declared = [
        Declared(name="langchaib", ecosystem="pypi", path="req.txt", line=1),
        Declared(name="langchian", ecosystem="pypi", path="req.txt", line=2),
    ]
    report = run_check(
        declared,
        [],
        Registry(client),
        targets=["req.txt"],
        file_count=1,
        now=NOW,
        max_age_days=21,
        min_downloads=1000,
        fail_on="none",
    )
    by_name = {finding.package: finding for finding in report.findings if finding.id == "PHEME-TYPO-001"}
    assert by_name["langchaib"].severity.value == "high"
    assert by_name["langchian"].severity.value == "high"
    assert report.failed is False
    assert any(finding.id == "PHEME-MISSING-001" and finding.package == "langchian" for finding in report.findings)


def test_slopsquat_that_is_not_registered_is_high_not_critical():
    report = _check([("pypi", "mpl-toolkits")])
    slop = next(finding for finding in report.findings if finding.id == "PHEME-SLOP-001")
    assert slop.severity.value == "high"
    assert any(finding.id == "PHEME-MISSING-001" for finding in report.findings)
    assert "matplotlib" in slop.message
    assert "arxiv.org" in slop.evidence[0]
