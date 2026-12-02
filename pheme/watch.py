"""Watch names for lookalike registrations.

Probes are a bounded set of deletions, swaps, punctuation changes, and
homoglyphs. The optional feed reads the public PyPI new-package RSS (about
40 packages, often under an hour) and the public npm changes feed. Neither
feed is a full history, so a schedule should keep the probes.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from pheme import __version__
from pheme.catalog import load_checks, load_popular, load_slops
from pheme.models import (
    Diagnostic,
    Finding,
    Location,
    Report,
    Severity,
    meets_threshold,
    parse_severity,
)
from pheme.names import MIN_ANCHOR_LENGTH, closest_anchor, lookalike_candidates, normalize
from pheme.parse import Declared
from pheme.registries import Registry, RegistryError


def run_watch(
    declared: list[Declared],
    registry: Registry,
    *,
    targets: list[str],
    now: datetime,
    max_age_days: int,
    fail_on: str,
    state_path: Path | None,
    probe: bool,
    max_probes: int,
    use_feed: bool,
    include_corpus: bool,
) -> Report:
    threshold = parse_severity(fail_on)
    checks = load_checks()
    seen = _load_state(state_path)
    popular = load_popular()
    trusted = {(item.ecosystem, normalize(item.name, item.ecosystem)) for item in popular}
    slop_names = {
        (item.ecosystem, normalize(item.name, item.ecosystem)): item
        for item in load_slops()
    }
    anchors: dict[str, list[str]] = {"pypi": [], "npm": []}
    for item in declared:
        normalized = normalize(item.name, item.ecosystem)
        if len(normalized) >= MIN_ANCHOR_LENGTH:
            anchors[item.ecosystem].append(normalized)

    findings: list[Finding] = []
    diagnostics: list[Diagnostic] = []
    incomplete = False
    observed: set[tuple[str, str]] = set()

    if probe:
        for ecosystem, candidate, anchor in _select_probes(declared, trusted, max_probes):
            key = (ecosystem, candidate)
            if key in seen:
                continue
            try:
                record = registry.lookup(ecosystem, candidate, with_downloads=False)
            except RegistryError as exc:
                incomplete = True
                diagnostics.append(Diagnostic(path="<watch>", message=f"{candidate}: {exc}"))
                continue
            if not record.exists or key in trusted:
                continue
            observed.add(key)
            slop = slop_names.get(key) if include_corpus else None
            findings.append(
                _watch_finding(
                    checks,
                    name=candidate,
                    ecosystem=ecosystem,
                    anchor=anchor,
                    phrase=_phrase(candidate, anchor),
                    created=record.created,
                    now=now,
                    max_age_days=max_age_days,
                    via="a direct lookup of a lookalike",
                    slop_note=slop.note if slop else None,
                    intended=slop.intended if slop else None,
                )
            )

    if use_feed:
        ecosystems = sorted({item.ecosystem for item in declared})
        for ecosystem in ecosystems:
            try:
                recent = registry.recent_names(ecosystem)
            except RegistryError as exc:
                incomplete = True
                diagnostics.append(Diagnostic(path="<watch>", message=str(exc)))
                continue
            for raw in recent:
                normalized = normalize(raw, ecosystem)
                key = (ecosystem, normalized)
                if key in seen or key in trusted or _is_watched(normalized, declared, ecosystem):
                    continue
                slop = slop_names.get(key) if include_corpus else None
                match = closest_anchor(normalized, anchors[ecosystem])
                if slop is None and match is None:
                    continue
                try:
                    record = registry.lookup(ecosystem, normalized, with_downloads=False)
                except RegistryError as exc:
                    incomplete = True
                    diagnostics.append(Diagnostic(path="<watch>", message=f"{raw}: {exc}"))
                    continue
                if not record.exists:
                    continue
                observed.add(key)
                anchor = match[0] if match else normalized
                phrase = match[1] if match else "a documented hallucinated name"
                findings.append(
                    _watch_finding(
                        checks,
                        name=normalized,
                        ecosystem=ecosystem,
                        anchor=anchor,
                        phrase=phrase,
                        created=record.created,
                        now=now,
                        max_age_days=max_age_days,
                        via=f"the recent {_label(ecosystem)} feed",
                        slop_note=slop.note if slop else None,
                        intended=slop.intended if slop else None,
                    )
                )

    if state_path is not None:
        _save_state(state_path, seen | observed)

    findings = _dedupe_findings(findings)
    findings.sort(key=lambda item: (0 if item.severity == Severity.CRITICAL else 1, item.id, item.package or ""))
    failed = any(meets_threshold(item.severity, threshold) for item in findings)
    return Report(
        version=__version__,
        command="watch",
        targets=targets,
        findings=findings,
        diagnostics=diagnostics,
        fail_on=fail_on,
        failed=failed,
        incomplete=incomplete,
        watch_count=len(declared),
    )


def _select_probes(
    declared: list[Declared],
    trusted: set[tuple[str, str]],
    max_probes: int,
) -> list[tuple[str, str, str]]:
    pools: list[list[tuple[str, str, str]]] = []
    watched = {(item.ecosystem, normalize(item.name, item.ecosystem)) for item in declared}
    for item in declared:
        anchor = normalize(item.name, item.ecosystem)
        pool = []
        for candidate in lookalike_candidates(item.name, item.ecosystem):
            key = (item.ecosystem, candidate)
            if key in trusted or key in watched:
                continue
            pool.append((item.ecosystem, candidate, anchor))
        pools.append(pool)
    selected: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    indexes = [0] * len(pools)
    while len(selected) < max_probes:
        progressed = False
        for index, pool in enumerate(pools):
            cursor = indexes[index]
            while cursor < len(pool) and (pool[cursor][0], pool[cursor][1]) in seen:
                cursor += 1
            indexes[index] = cursor
            if cursor >= len(pool):
                continue
            ecosystem, candidate, anchor = pool[cursor]
            indexes[index] = cursor + 1
            seen.add((ecosystem, candidate))
            selected.append((ecosystem, candidate, anchor))
            progressed = True
            if len(selected) >= max_probes:
                break
        if not progressed:
            break
    return selected


def _phrase(candidate: str, anchor: str) -> str:
    from pheme.names import describe_near_miss

    return describe_near_miss(candidate, anchor) or f"a lookalike of {anchor}"


def _is_watched(normalized: str, declared: list[Declared], ecosystem: str) -> bool:
    return any(
        item.ecosystem == ecosystem and normalize(item.name, ecosystem) == normalized
        for item in declared
    )


def _watch_finding(
    checks,
    *,
    name: str,
    ecosystem: str,
    anchor: str,
    phrase: str,
    created: datetime | None,
    now: datetime,
    max_age_days: int,
    via: str,
    slop_note: str | None,
    intended: str | None,
) -> Finding:
    age = None if created is None else max(0, (now - created).days)
    fresh = age is not None and age < max_age_days
    corpus = slop_note is not None
    rule_id = "PHEME-WATCH-002" if corpus else "PHEME-WATCH-001"
    check = checks[rule_id]
    severity = Severity.CRITICAL if corpus or fresh else Severity.HIGH
    if corpus:
        headline = f"{name} is a documented hallucinated name"
        message = (
            f"{name} on {_label(ecosystem)} is in Pheme's slopsquat corpus and was not in the "
            f"watch state. {slop_note} "
            + (f"The documented project is {intended}. " if intended else "")
            + "This is a name warning, not a statement about the publisher."
        )
    else:
        headline = f"{name} is {phrase}"
        message = (
            f"{name} on {_label(ecosystem)} matches the watched name {anchor} ({phrase}). "
            "It was not in the watch state. Close names are a common typosquat shape. "
            "This is a warning about the name, not a statement about the publisher."
        )
    evidence = [f"Seen via {via}."]
    if created is not None:
        evidence.append(f"First published {created.date().isoformat()}.")
    return Finding(
        id=check.id,
        title=check.title,
        headline=headline,
        severity=severity,
        category=check.category,
        message=message,
        evidence=evidence,
        fix=check.fix,
        location=Location(path="<watch>"),
        package=name,
        ecosystem=ecosystem,
    )


def _dedupe_findings(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[Finding] = []
    for finding in findings:
        key = (finding.id, finding.ecosystem or "", finding.package or "")
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique


def _label(ecosystem: str) -> str:
    return "PyPI" if ecosystem == "pypi" else "npm"


def _load_state(path: Path | None) -> set[tuple[str, str]]:
    if path is None or not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"watch state {path} is not valid JSON") from exc
    seen: set[tuple[str, str]] = set()
    for item in data.get("seen", []):
        if isinstance(item, dict) and item.get("ecosystem") in {"pypi", "npm"} and item.get("name"):
            seen.add((item["ecosystem"], normalize(str(item["name"]), item["ecosystem"])))
    return seen


def _save_state(path: Path, seen: set[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "seen": [
            {"ecosystem": ecosystem, "name": name}
            for ecosystem, name in sorted(seen)
        ],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
