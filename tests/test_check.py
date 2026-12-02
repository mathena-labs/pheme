"""Check decisions against a fixture clock and a mock registry."""

import json
from datetime import UTC, datetime
from pathlib import Path

from pheme.catalog import load_popular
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


def _healthy(version: str = "1.2.3", downloads: int = 100_000) -> dict:
    return {
        "version": version,
        "created": "2020-01-01T00:00:00Z",
        "downloads_last_month": downloads,
    }


def _check_fixture(tmp_path: Path, names: list[tuple[str, str]], pypi: dict, npm: dict, **kwargs):
    path = tmp_path / "registry.json"
    path.write_text(
        json.dumps({"as_of": "2026-12-02T00:00:00Z", "pypi": pypi, "npm": npm}),
        encoding="utf-8",
    )
    client, _pinned = load_fixture(path)
    declared = [
        Declared(name=name, ecosystem=eco, path="demo.txt", line=index)
        for index, (eco, name) in enumerate(names, start=1)
    ]
    return run_check(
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


def _typo(report, package: str):
    return next(
        finding
        for finding in report.findings
        if finding.id == "PHEME-TYPO-001" and finding.package == package
    )


def test_classic_typosquats_of_general_packages_are_flagged():
    report = _check([("pypi", "reqeusts"), ("npm", "expresss"), ("npm", "lodahs"), ("pypi", "colourama")])
    expected = {
        "reqeusts": "requests",
        "expresss": "express",
        "lodahs": "lodash",
        "colourama": "colorama",
    }
    for name, anchor in expected.items():
        assert "PHEME-TYPO-001" in _ids(report, name), name
        assert "PHEME-MISSING-001" in _ids(report, name), name
        typo = _typo(report, name)
        assert typo.severity.value == "high"
        assert f"1 edit from {anchor}" in typo.headline
    assert report.failed is True


def test_established_general_typo_is_medium_and_does_not_fail_the_high_gate(tmp_path: Path):
    report = _check_fixture(
        tmp_path,
        [("pypi", "reqeusts"), ("npm", "expresss"), ("pypi", "colourama")],
        {
            "reqeusts": _healthy(version="2.0.0-security", downloads=80_000),
            "colourama": _healthy(downloads=40_000),
        },
        {"expresss": _healthy(version="4.18.2", downloads=3300)},
    )
    for name, anchor in (("reqeusts", "requests"), ("expresss", "express"), ("colourama", "colorama")):
        typo = _typo(report, name)
        assert typo.severity.value == "medium", name
        assert f"1 edit from {anchor}" in typo.headline
        assert "already has some history" in typo.message
        assert "security-holding" not in " ".join(typo.evidence)
        assert _ids(report, name) == {"PHEME-TYPO-001"}
    assert report.failed is False
    blob = json.dumps(report.model_dump(mode="json"))
    assert "malicious" not in blob
    assert "attacker" not in blob


def test_new_general_typo_stays_critical(tmp_path: Path):
    report = _check_fixture(
        tmp_path,
        [("npm", "expresss")],
        {},
        {
            "expresss": {
                "version": "0.0.1",
                "created": "2026-11-20T00:00:00Z",
                "downloads_last_month": 3,
            }
        },
    )
    typo = _typo(report, "expresss")
    assert typo.severity.value == "critical"
    assert "1 edit from express" in typo.headline
    assert "barely downloaded" in typo.message
    assert _ids(report, "expresss") == {"PHEME-TYPO-001", "PHEME-NEW-001", "PHEME-DOWNLOADS-001"}
    assert report.failed is True


def test_npm_security_holding_typo_is_critical_even_with_history(tmp_path: Path):
    report = _check_fixture(
        tmp_path,
        [("npm", "lodahs")],
        {},
        {"lodahs": _healthy(version="0.0.1-security", downloads=4000)},
    )
    typo = _typo(report, "lodahs")
    assert typo.severity.value == "critical"
    assert "1 edit from lodash" in typo.headline
    assert "security-holding" in typo.message
    assert "barely downloaded" not in typo.message
    assert any("0.0.1-security" in line and "security-holding" in line for line in typo.evidence)
    assert _ids(report, "lodahs") == {"PHEME-TYPO-001"}
    assert report.failed is True
    blob = json.dumps(report.model_dump(mode="json"))
    assert "malicious" not in blob
    assert "attacker" not in blob


def test_real_neighbors_and_curated_packages_are_not_flagged(tmp_path: Path):
    neighbors = [
        ("pypi", "psycopg"),
        ("pypi", "grequests"),
        ("pypi", "niquests"),
        ("pypi", "pyaml"),
        ("pypi", "unicorn"),
        ("pypi", "boto"),
        ("pypi", "jinja"),
        ("npm", "preact"),
        ("npm", "requests"),
        ("npm", "chai"),
        ("npm", "tslint"),
    ]
    curated = [(item.ecosystem, item.name) for item in load_popular()]
    names = curated + [item for item in neighbors if item not in curated]
    pypi = {name: _healthy() for eco, name in names if eco == "pypi"}
    npm = {name: _healthy() for eco, name in names if eco == "npm"}
    report = _check_fixture(tmp_path, names, pypi, npm)
    assert report.findings == []
    assert report.failed is False
    by_key = {(item.ecosystem, item.name): item.tier for item in load_popular()}
    for ecosystem, name in neighbors:
        assert by_key[(ecosystem, name)] == "trusted"
