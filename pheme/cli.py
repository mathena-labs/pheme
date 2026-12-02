"""Command-line interface.

Defensive use only. Pheme reads public package metadata. It does not install
packages, and a finding is a warning about a name, not about a maintainer.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from pheme import __version__
from pheme.catalog import check_by_id, load_popular, load_slops
from pheme.check import run_check
from pheme.fixture import load_fixture
from pheme.http import HttpClient, HttpError, public_url
from pheme.models import parse_severity
from pheme.parse import Declared, parse_name_args, parse_names_file, parse_paths
from pheme.registries import Registry
from pheme.report import FORMATS, render, render_markdown, render_sarif
from pheme.watch import run_watch

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help=(
        "Hear a dangerous package name before you install it.\n\n"
        "Defensive use only. Pheme checks public PyPI and npm metadata for "
        "missing names, very new packages, low download counts, typosquats, "
        "and documented AI hallucinations (slopsquats). It does not install "
        "packages. A finding is a warning about a name, not about a maintainer."
    ),
)
corpus_app = typer.Typer(help="Show the curated lists Pheme ships with.", no_args_is_help=True)
app.add_typer(corpus_app, name="corpus")


def _emit(rendered: str, output_format: str) -> None:
    if output_format != "pretty" or not sys.stdout.isatty():
        typer.echo(rendered, nl=False)
        return
    console = Console()
    styles = {
        "CRITICAL": "bold red",
        "HIGH": "bold yellow",
        "MEDIUM": "cyan",
        "LOW": "dim",
        "INFO": "dim",
        "WARN": "bold yellow",
    }
    lines = rendered.splitlines()
    for index, line in enumerate(lines):
        style = None
        for prefix, candidate in styles.items():
            if line.startswith(prefix):
                style = candidate
                break
        console.print(
            line,
            style=style,
            highlight=False,
            markup=False,
            end="\n" if index < len(lines) - 1 or rendered.endswith("\n") else "",
        )


def _version(value: bool) -> None:
    if value:
        typer.echo(f"pheme {__version__}")
        raise typer.Exit()


def _open_client(fixture: Path | None, delay: float) -> tuple[HttpClient, datetime | None]:
    if fixture is not None:
        if not fixture.is_file():
            raise typer.BadParameter(f"fixture not found: {fixture}")
        try:
            return load_fixture(fixture)
        except (OSError, ValueError) as exc:
            raise typer.BadParameter(str(exc)) from exc
    return HttpClient(min_interval=delay), None


def _clock(pinned: datetime | None) -> datetime:
    if pinned is None:
        return datetime.now(UTC)
    if pinned.tzinfo is None:
        return pinned.replace(tzinfo=UTC)
    return pinned.astimezone(UTC)


def _write_reports(
    report,
    *,
    output_format: str,
    rendered: str,
    out: Path | None,
    no_write: bool,
    sarif: Path | None,
    markdown: Path | None,
) -> None:
    if out is not None:
        out.write_text(rendered, encoding="utf-8")
    if markdown is not None:
        markdown.write_text(render_markdown(report), encoding="utf-8")
    if sarif is not None:
        sarif.write_text(render_sarif(report), encoding="utf-8")
    if not no_write and output_format == "pretty" and out is None and markdown is None and sarif is None:
        Path("pheme-report.md").write_text(render_markdown(report), encoding="utf-8")
        Path("pheme.sarif").write_text(render_sarif(report), encoding="utf-8")
        typer.echo("Wrote pheme-report.md    pheme.sarif", err=True)


def _validate_format(output_format: str) -> None:
    if output_format not in FORMATS:
        allowed = ", ".join(FORMATS)
        raise ValueError(f"unknown format {output_format!r}; expected one of: {allowed}")


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", "-V", callback=_version, is_eager=True, help="Show the version and exit."),
    ] = False,
) -> None:
    """Pheme checks package names. It does not install them."""


@app.command()
def check(
    paths: Annotated[
        list[Path] | None,
        typer.Argument(help="Dependency file, directory, or names file."),
    ] = None,
    name: Annotated[
        list[str] | None,
        typer.Option("--name", "-n", help="A package name. Prefix with pypi: or npm:. Repeatable."),
    ] = None,
    ecosystem: Annotated[
        str,
        typer.Option("--ecosystem", help="For bare names in a list: pypi, npm, or both."),
    ] = "both",
    output_format: Annotated[
        str,
        typer.Option("--format", "-f", help="pretty, json, markdown, or sarif."),
    ] = "pretty",
    out: Annotated[
        Path | None,
        typer.Option("--out", "-o", help="Also write the selected format to this file."),
    ] = None,
    fail_on: Annotated[
        str,
        typer.Option("--fail-on", help="Exit 2 at this severity or above: critical, high, medium, low, info, none."),
    ] = "high",
    no_write: Annotated[
        bool,
        typer.Option("--no-write", help="Do not write pheme-report.md and pheme.sarif."),
    ] = False,
    sarif: Annotated[
        Path | None,
        typer.Option("--sarif", help="Also write a SARIF report to this path."),
    ] = None,
    markdown: Annotated[
        Path | None,
        typer.Option("--markdown", help="Also write a Markdown report to this path."),
    ] = None,
    max_age_days: Annotated[
        int,
        typer.Option("--max-age-days", help="Flag packages younger than this many days."),
    ] = 21,
    min_downloads: Annotated[
        int,
        typer.Option("--min-downloads", help="Flag packages below this many last-month downloads."),
    ] = 1000,
    delay: Annotated[
        float,
        typer.Option("--delay", help="Seconds to wait between live registry requests."),
    ] = 0.3,
    fixture: Annotated[
        Path | None,
        typer.Option("--fixture", help="Replay a JSON fixture instead of live registries."),
    ] = None,
    include_dev: Annotated[
        bool,
        typer.Option("--dev/--no-dev", help="Include dev and optional dependency tables."),
    ] = True,
) -> None:
    """Check dependency names for missing, new, quiet, and lookalike packages."""
    try:
        parse_severity(fail_on)
        _validate_format(output_format)
        if ecosystem not in {"pypi", "npm", "both"}:
            raise ValueError("ecosystem must be pypi, npm, or both")
        if max_age_days < 0 or min_downloads < 0:
            raise ValueError("thresholds must be zero or greater")
    except ValueError as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    declared, diagnostics = [], []
    chosen = list(paths or [])
    if not chosen and not name:
        chosen = [Path(".")]
    try:
        if chosen:
            declared, diagnostics = parse_paths(chosen, default_ecosystem=ecosystem, include_dev=include_dev)
        if name:
            extra, notes = parse_name_args(name, default_ecosystem=ecosystem)
            declared.extend(extra)
            diagnostics.extend(notes)
    except OSError as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if not declared:
        detail = diagnostics[0].message if diagnostics else "no package names found"
        typer.echo(f"pheme: {detail}", err=True)
        raise typer.Exit(code=1)
    file_count = len({item.path for item in declared if item.path})
    targets = [str(path) for path in chosen] or ["<names>"]
    try:
        client, pinned = _open_client(fixture, delay)
    except typer.BadParameter as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    with client:
        report = run_check(
            declared,
            diagnostics,
            Registry(client),
            targets=targets,
            file_count=file_count,
            now=_clock(pinned),
            max_age_days=max_age_days,
            min_downloads=min_downloads,
            fail_on=fail_on,
        )
    rendered = render(report, output_format)
    _emit(rendered, output_format)
    _write_reports(
        report,
        output_format=output_format,
        rendered=rendered,
        out=out,
        no_write=no_write,
        sarif=sarif,
        markdown=markdown,
    )
    raise typer.Exit(code=report.exit_code)


@app.command()
def watch(
    names_file: Annotated[
        Path | None,
        typer.Argument(help="A names file. Prefix lines with pypi: or npm:. Use --popular for the built-in list."),
    ] = None,
    name: Annotated[list[str] | None, typer.Option("--name", "-n", help="A name to watch. Repeatable.")] = None,
    popular: Annotated[bool, typer.Option("--popular", help="Watch the built-in popular package list.")] = False,
    ecosystem: Annotated[str, typer.Option("--ecosystem", help="For bare names: pypi, npm, or both.")] = "pypi",
    output_format: Annotated[
        str,
        typer.Option("--format", "-f", help="pretty, json, markdown, or sarif."),
    ] = "pretty",
    out: Annotated[
        Path | None,
        typer.Option("--out", "-o", help="Also write the selected format to this file."),
    ] = None,
    fail_on: Annotated[
        str,
        typer.Option("--fail-on", help="Exit 2 at this severity or above."),
    ] = "high",
    no_write: Annotated[
        bool,
        typer.Option("--no-write", help="Do not write pheme-report.md and pheme.sarif."),
    ] = False,
    sarif: Annotated[
        Path | None,
        typer.Option("--sarif", help="Also write a SARIF report to this path."),
    ] = None,
    markdown: Annotated[
        Path | None,
        typer.Option("--markdown", help="Also write a Markdown report to this path."),
    ] = None,
    state: Annotated[
        Path,
        typer.Option("--state", help="Where to remember lookalikes already seen."),
    ] = Path(".pheme/watch-state.json"),
    no_state: Annotated[
        bool,
        typer.Option("--no-state", help="Do not read or write the watch state."),
    ] = False,
    reset: Annotated[
        bool,
        typer.Option("--reset", help="Ignore an existing state file and write a new one."),
    ] = False,
    probe: Annotated[
        bool,
        typer.Option("--probe/--no-probe", help="Query a bounded set of lookalike names."),
    ] = True,
    max_probes: Annotated[
        int,
        typer.Option("--max-probes", help="Maximum lookalike names to query this run."),
    ] = 80,
    feed: Annotated[
        bool,
        typer.Option("--feed/--no-feed", help="Also read the short public new-package feeds."),
    ] = False,
    corpus: Annotated[
        bool,
        typer.Option("--corpus/--no-corpus", help="Alert when a documented hallucinated name shows up."),
    ] = True,
    max_age_days: Annotated[
        int,
        typer.Option("--max-age-days", help="Raise fresh registrations to critical."),
    ] = 21,
    delay: Annotated[
        float,
        typer.Option("--delay", help="Seconds between live registry requests."),
    ] = 0.3,
    fixture: Annotated[
        Path | None,
        typer.Option("--fixture", help="Replay a JSON fixture instead of live registries."),
    ] = None,
    webhook: Annotated[
        str | None,
        typer.Option("--webhook", help="POST the JSON report to this URL when the run finishes."),
    ] = None,
) -> None:
    """Watch names for lookalikes that were not in the local state file."""
    try:
        parse_severity(fail_on)
        _validate_format(output_format)
        if ecosystem not in {"pypi", "npm", "both"}:
            raise ValueError("ecosystem must be pypi, npm, or both")
        if max_probes < 0:
            raise ValueError("max probes must be zero or greater")
    except ValueError as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    declared = []
    targets: list[str] = []
    try:
        if names_file is not None:
            if not names_file.is_file():
                typer.echo(f"pheme: file not found: {names_file}", err=True)
                raise typer.Exit(code=1)
            found, notes = parse_names_file(names_file, default_ecosystem=ecosystem)
            declared.extend(found)
            targets.append(str(names_file))
            for note in notes:
                typer.echo(f"pheme: {note.path}: {note.message}", err=True)
        if name:
            found, notes = parse_name_args(name, default_ecosystem=ecosystem)
            declared.extend(found)
            targets.append("<names>")
            for note in notes:
                typer.echo(f"pheme: {note.message}", err=True)
        if popular:
            declared.extend(_popular_declared())
            targets.append("<popular>")
    except (OSError, ValueError) as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if not declared:
        typer.echo("pheme: pass a names file, --name, or --popular", err=True)
        raise typer.Exit(code=1)

    try:
        client, pinned = _open_client(fixture, delay)
    except typer.BadParameter as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    state_path = None if no_state else state
    if reset and state_path is not None and state_path.is_file():
        state_path.unlink()
    try:
        with client:
            report = run_watch(
                declared,
                Registry(client),
                targets=targets,
                now=_clock(pinned),
                max_age_days=max_age_days,
                fail_on=fail_on,
                state_path=state_path,
                probe=probe,
                max_probes=max_probes,
                use_feed=feed,
                include_corpus=corpus,
            )
            rendered = render(report, output_format)
            _emit(rendered, output_format)
            _write_reports(
                report,
                output_format=output_format,
                rendered=rendered,
                out=out,
                no_write=no_write,
                sarif=sarif,
                markdown=markdown,
            )
            if webhook:
                _post_webhook(client, webhook, report)
    except ValueError as exc:
        typer.echo(f"pheme: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    raise typer.Exit(code=report.exit_code)


def _post_webhook(client: HttpClient, webhook: str, report) -> None:
    try:
        result = client.post_json(webhook, report.model_dump(mode="json"))
    except HttpError as exc:
        typer.echo(f"pheme: webhook failed for {public_url(webhook)}: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if result.status >= 400:
        typer.echo(f"pheme: webhook {public_url(webhook)} returned {result.status}", err=True)
        raise typer.Exit(code=1)


def _popular_declared() -> list[Declared]:
    return [Declared(name=item.name, ecosystem=item.ecosystem, path="<popular>") for item in load_popular()]


@app.command()
def explain(
    rule_id: Annotated[str, typer.Argument(help="Check id, for example PHEME-TYPO-001.")],
) -> None:
    """Explain one check in plain language."""
    rule = check_by_id(rule_id)
    if rule is None:
        typer.echo(f"pheme: unknown check {rule_id}. The ids are in docs/checks.md.", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"{rule.id}  {rule.title}")
    typer.echo(f"Severity: {rule.severity.value}")
    typer.echo(f"Category: {rule.category}")
    typer.echo("")
    typer.echo(rule.summary)
    typer.echo("")
    typer.echo(f"Fix: {rule.fix}")


@corpus_app.command("list")
def corpus_list() -> None:
    """List the popular packages and the cited slopsquat names."""
    popular = load_popular()
    slops = load_slops()
    pypi = sum(1 for item in popular if item.ecosystem == "pypi")
    npm = sum(1 for item in popular if item.ecosystem == "npm")
    typer.echo(f"{len(popular)} popular packages ({pypi} PyPI, {npm} npm)")
    typer.echo(f"{len(slops)} slopsquat names")
    for entry in slops:
        source = entry.sources[0].title if entry.sources else "no source"
        typer.echo(f"{entry.ecosystem:<5} {entry.name:<28} intended {entry.intended}")
        typer.echo(f"      {source}")
