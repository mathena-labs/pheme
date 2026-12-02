"""CLI exit codes, explain, and offline fixtures."""

import json
from pathlib import Path

from pheme.cli import app
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
runner = CliRunner()


def test_version_explain_and_corpus_list():
    version = runner.invoke(app, ["--version"])
    assert version.exit_code == 0
    assert "pheme 0.1.0" in version.stdout
    listed = runner.invoke(app, ["corpus", "list"])
    assert listed.exit_code == 0
    assert "huggingface-cli" in listed.stdout
    assert "slopsquat names" in listed.stdout
    explained = runner.invoke(app, ["explain", "pheme-typo-001"])
    assert explained.exit_code == 0
    assert "PHEME-TYPO-001" in explained.stdout
    assert "Fix:" in explained.stdout
    missing = runner.invoke(app, ["explain", "PHEME-NOPE-999"])
    assert missing.exit_code == 1


def test_check_examples_exits_2_and_json_has_no_maintainer_fields():
    result = runner.invoke(
        app,
        [
            "check",
            str(ROOT / "examples"),
            "--fixture",
            str(ROOT / "examples" / "registry.json"),
            "--no-write",
            "--format",
            "json",
            "--fail-on",
            "high",
        ],
    )
    assert result.exit_code == 2
    payload = json.loads(result.stdout)
    ids = {finding["id"] for finding in payload["findings"]}
    assert ids == {
        "PHEME-SLOP-001",
        "PHEME-TYPO-001",
        "PHEME-MISSING-001",
        "PHEME-NEW-001",
        "PHEME-DOWNLOADS-001",
    }
    assert payload["failed"] is True
    blob = result.stdout.lower()
    assert '"author"' not in blob
    assert "malicious" not in blob
    assert "this maintainer" not in blob


def test_checked_in_sample_report_matches_the_fixture(monkeypatch):
    monkeypatch.chdir(ROOT)
    result = runner.invoke(
        app,
        [
            "check",
            "examples",
            "--fixture",
            "examples/registry.json",
            "--no-write",
            "--format",
            "markdown",
            "--fail-on",
            "high",
        ],
    )
    assert result.exit_code == 2
    checked_in = (ROOT / "examples" / "sample-report.md").read_text(encoding="utf-8")
    assert result.stdout == checked_in


def test_clean_popular_name_exits_0(tmp_path: Path):
    result = runner.invoke(
        app,
        [
            "check",
            "--name",
            "pypi:langchain",
            "--fixture",
            str(ROOT / "examples" / "registry.json"),
            "--no-write",
            "--fail-on",
            "high",
        ],
    )
    assert result.exit_code == 0
    assert "No findings." in result.stdout


def test_watch_examples_then_state_is_quiet(tmp_path: Path):
    state = tmp_path / "state.json"
    first = runner.invoke(
        app,
        [
            "watch",
            str(ROOT / "examples" / "names.txt"),
            "--fixture",
            str(ROOT / "examples" / "registry.json"),
            "--state",
            str(state),
            "--no-write",
        ],
    )
    assert first.exit_code == 2
    assert "PHEME-WATCH-001" in first.stdout
    assert "langchian" in first.stdout
    second = runner.invoke(
        app,
        [
            "watch",
            str(ROOT / "examples" / "names.txt"),
            "--fixture",
            str(ROOT / "examples" / "registry.json"),
            "--state",
            str(state),
            "--no-write",
        ],
    )
    assert second.exit_code == 0
    assert "No findings." in second.stdout


def test_missing_file_and_live_network_do_not_call_a_registry():
    missing = runner.invoke(app, ["check", "does-not-exist.txt", "--no-write"])
    assert missing.exit_code == 1
    blocked = runner.invoke(app, ["check", "--name", "pypi:langchain", "--no-write"])
    assert blocked.exit_code != 0
    assert "network is disabled" in (blocked.stdout + (blocked.stderr or "") + str(blocked.exception))


def test_webhook_failure_is_reported_without_leaking_a_query_token(tmp_path: Path):
    result = runner.invoke(
        app,
        [
            "watch",
            str(ROOT / "examples" / "names.txt"),
            "--fixture",
            str(ROOT / "examples" / "registry.json"),
            "--no-state",
            "--no-write",
            "--fail-on",
            "none",
            "--webhook",
            "https://example.test/hook?token=supersecret",
        ],
    )
    assert result.exit_code == 1
    combined = result.stdout + (result.stderr or "")
    assert "webhook" in combined.lower()
    assert "supersecret" not in combined
