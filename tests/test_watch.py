"""Watch state, probe budget, and the optional public feeds."""

import json
from pathlib import Path

from pheme.fixture import load_fixture
from pheme.parse import Declared, parse_names_file
from pheme.registries import Registry
from pheme.watch import run_watch

ROOT = Path(__file__).resolve().parents[1]


def _watch(tmp_path: Path, *, state: Path | None, **kwargs):
    client, pinned = load_fixture(ROOT / "examples" / "registry.json")
    declared, _notes = parse_names_file(ROOT / "examples" / "names.txt", default_ecosystem="pypi")
    assert pinned is not None
    return run_watch(
        declared,
        Registry(client),
        targets=["names.txt"],
        now=pinned,
        max_age_days=21,
        fail_on=kwargs.get("fail_on", "high"),
        state_path=state,
        probe=kwargs.get("probe", True),
        max_probes=kwargs.get("max_probes", 80),
        use_feed=kwargs.get("use_feed", False),
        include_corpus=kwargs.get("include_corpus", True),
    )


def test_first_run_reports_lookalikes_and_second_run_is_quiet(tmp_path: Path):
    state = tmp_path / "watch-state.json"
    first = _watch(tmp_path, state=state)
    assert first.failed is True
    found = {finding.package for finding in first.findings}
    assert found == {"langchian", "openi"}
    assert all(finding.id == "PHEME-WATCH-001" for finding in first.findings)
    assert all(finding.severity.value == "critical" for finding in first.findings)
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert {item["name"] for item in saved["seen"]} == {"langchian", "openi"}

    second = _watch(tmp_path, state=state)
    assert second.findings == []
    assert second.failed is False
    assert second.exit_code == 0


def test_probe_budget_is_shared_across_names(tmp_path: Path):
    calls: list[str] = []
    client, pinned = load_fixture(ROOT / "examples" / "registry.json")
    original = client.get

    def wrapped(url: str):
        calls.append(url)
        return original(url)

    client.get = wrapped  # type: ignore[method-assign]
    declared, _notes = parse_names_file(ROOT / "examples" / "names.txt", default_ecosystem="pypi")
    assert pinned is not None
    run_watch(
        declared,
        Registry(client),
        targets=["names.txt"],
        now=pinned,
        max_age_days=21,
        fail_on="none",
        state_path=None,
        probe=True,
        max_probes=2,
        use_feed=False,
        include_corpus=True,
    )
    assert len(calls) == 2
    probed = [url.split("/")[-2] for url in calls]
    assert len(set(probed)) == 2
    assert "langchain" not in probed
    assert "openai" not in probed


def test_feed_catches_a_substitution_and_a_corpus_name(tmp_path: Path):
    client, pinned = load_fixture(ROOT / "examples" / "registry.json")
    declared, _notes = parse_names_file(ROOT / "examples" / "names.txt", default_ecosystem="pypi")
    assert pinned is not None
    report = run_watch(
        declared,
        Registry(client),
        targets=["names.txt"],
        now=pinned,
        max_age_days=21,
        fail_on="high",
        state_path=None,
        probe=False,
        max_probes=0,
        use_feed=True,
        include_corpus=True,
    )
    by_id = {finding.package: finding.id for finding in report.findings}
    assert by_id["langchaib"] == "PHEME-WATCH-001"
    assert "unrelated-widget" not in by_id
    assert "react-codeshift" not in by_id


def test_feed_reports_a_corpus_name_for_the_watched_ecosystem():
    client, pinned = load_fixture(ROOT / "examples" / "registry.json")
    assert pinned is not None
    report = run_watch(
        [Declared(name="openai", ecosystem="npm", path="names.txt")],
        Registry(client),
        targets=["names.txt"],
        now=pinned,
        max_age_days=21,
        fail_on="high",
        state_path=None,
        probe=False,
        max_probes=0,
        use_feed=True,
        include_corpus=True,
    )
    corpus = [finding for finding in report.findings if finding.package == "react-codeshift"]
    assert len(corpus) == 1
    assert corpus[0].id == "PHEME-WATCH-002"
    assert corpus[0].severity.value == "critical"
    assert "jscodeshift" in corpus[0].message
