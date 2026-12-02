"""Check declared names against public registry metadata and the local corpus."""

from __future__ import annotations

from datetime import UTC, datetime

from pheme import __version__
from pheme.catalog import SlopEntry, load_checks, load_popular, load_slops
from pheme.models import (
    Diagnostic,
    Finding,
    Location,
    PackageSummary,
    Report,
    Severity,
    meets_threshold,
    parse_severity,
)
from pheme.names import MIN_ANCHOR_LENGTH, closest_anchor, normalize
from pheme.parse import Declared
from pheme.registries import PackageRecord, Registry, RegistryError


def run_check(
    declared: list[Declared],
    diagnostics: list[Diagnostic],
    registry: Registry,
    *,
    targets: list[str],
    file_count: int,
    now: datetime,
    max_age_days: int,
    min_downloads: int,
    fail_on: str,
) -> Report:
    threshold = parse_severity(fail_on)
    checks = load_checks()
    popular = load_popular()
    slops = load_slops()
    trusted = {_key(item.ecosystem, item.name) for item in popular}
    anchors: dict[str, list[str]] = {"pypi": [], "npm": []}
    general: set[tuple[str, str]] = set()
    for item in popular:
        # Trusted neighbors stay in the trusted set and are not anchors.
        if item.tier == "trusted":
            continue
        normalized = normalize(item.name, item.ecosystem)
        if len(normalized) >= MIN_ANCHOR_LENGTH:
            anchors[item.ecosystem].append(normalized)
            if item.tier == "general":
                general.add((item.ecosystem, normalized))
    slop_index = {_key(item.ecosystem, item.name): item for item in slops}

    findings: list[Finding] = []
    packages: list[PackageSummary] = []
    incomplete = False
    notes = list(diagnostics)

    for item in declared:
        normalized = normalize(item.name, item.ecosystem)
        location = Location(path=item.path or "<names>", line=item.line)
        try:
            record = registry.lookup(item.ecosystem, normalized, with_downloads=True)
        except RegistryError as exc:
            incomplete = True
            notes.append(Diagnostic(path=location.path, message=f"{item.name}: {exc}"))
            packages.append(
                PackageSummary(name=item.name, ecosystem=item.ecosystem, path=item.path, exists=None)
            )
            continue
        packages.append(_summary(item, record))
        is_trusted = (item.ecosystem, normalized) in trusted
        slop = slop_index.get((item.ecosystem, normalized))
        if slop is not None and not is_trusted:
            findings.append(_slop_finding(checks, item, location, record, slop))
        phrase = None if is_trusted else closest_anchor(normalized, anchors[item.ecosystem])
        if not record.exists:
            findings.append(_simple(checks, "PHEME-MISSING-001", item, location, _missing(item)))
            if phrase is not None:
                anchor, text = phrase
                findings.append(
                    _typo_finding(checks, item, location, anchor, text, False, False)
                )
            continue
        age = _age_days(record.created, now)
        is_new = age is not None and age < max_age_days
        few = record.downloads_known and record.downloads_last_month is not None and (
            record.downloads_last_month < min_downloads
        )
        if phrase is not None:
            anchor, text = phrase
            # npm publishes a "<version>-security" placeholder after a package is removed.
            holding = (
                item.ecosystem == "npm"
                and isinstance(record.version, str)
                and record.version.endswith("-security")
            )
            quiet = is_new or few or not record.downloads_known
            suspicious = quiet or holding
            finding = _typo_finding(
                checks,
                item,
                location,
                anchor,
                text,
                record.exists,
                suspicious,
                holding_only=holding and not quiet,
            )
            # An established near-miss of a general package is a medium warning.
            # New, quiet, and security-holding names stay critical.
            if (item.ecosystem, anchor) in general and not suspicious:
                finding = finding.model_copy(update={"severity": Severity.MEDIUM})
            if holding:
                finding = finding.model_copy(
                    update={
                        "evidence": [
                            *finding.evidence,
                            f"The registry's latest version is {record.version}, an npm "
                            "security-holding placeholder: the original package was removed.",
                        ]
                    }
                )
            findings.append(finding)
        if is_trusted:
            continue
        if record.created is None:
            notes.append(
                Diagnostic(
                    path=location.path,
                    message=f"{item.name}: registry did not report a first-publish time",
                )
            )
        elif is_new:
            findings.append(
                _simple(
                    checks,
                    "PHEME-NEW-001",
                    item,
                    location,
                    _new(item, record, age or 0, max_age_days),
                )
            )
        if not record.downloads_known:
            notes.append(
                Diagnostic(
                    path=location.path,
                    message=f"{item.name}: download count was not available; that check was skipped",
                )
            )
        elif few:
            findings.append(
                _simple(
                    checks,
                    "PHEME-DOWNLOADS-001",
                    item,
                    location,
                    _downloads(item, record.downloads_last_month or 0, min_downloads),
                )
            )

    findings.sort(key=_sort_key)
    failed = any(meets_threshold(finding.severity, threshold) for finding in findings)
    return Report(
        version=__version__,
        command="check",
        targets=targets,
        packages=packages,
        findings=findings,
        diagnostics=notes,
        fail_on=fail_on,
        failed=failed,
        incomplete=incomplete,
        file_count=file_count,
    )


def _key(ecosystem: str, name: str) -> tuple[str, str]:
    return ecosystem, normalize(name, ecosystem)


def _summary(item: Declared, record: PackageRecord) -> PackageSummary:
    created = record.created.date().isoformat() if record.created else None
    return PackageSummary(
        name=item.name,
        ecosystem=item.ecosystem,
        path=item.path,
        exists=record.exists,
        version=record.version,
        created=created,
        downloads_last_month=record.downloads_last_month if record.downloads_known else None,
    )


def _age_days(created: datetime | None, now: datetime) -> int | None:
    if created is None:
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return max(0, (now - created).days)


def _label(ecosystem: str) -> str:
    return "PyPI" if ecosystem == "pypi" else "npm"


def _missing(item: Declared) -> tuple[str, str, list[str]]:
    label = _label(item.ecosystem)
    headline = f"{item.name} is not on {label}"
    message = (
        f"{item.name} is not published on {label}. A name that is not there yet is how a "
        "hallucinated dependency starts: whoever registers it later controls what an install "
        "of that name runs."
    )
    evidence = [f"{label} lookup returned 404 for {item.name}."]
    return headline, message, evidence


def _new(item: Declared, record: PackageRecord, age: int, max_age_days: int) -> tuple[str, str, list[str]]:
    when = "today" if age == 0 else ("1 day ago" if age == 1 else f"{age} days ago")
    stamp = record.created.date().isoformat() if record.created else "unknown"
    headline = f"{item.name} was first published {when}"
    message = (
        f"{item.name} on {_label(item.ecosystem)} was first published on {stamp} ({when}). "
        f"Pheme treats packages newer than {max_age_days} days as suspiciously new. "
        "A very new package has little history."
    )
    evidence = [f"First upload {stamp}. Threshold: newer than {max_age_days} days."]
    return headline, message, evidence


def _downloads(item: Declared, count: int, minimum: int) -> tuple[str, str, list[str]]:
    source = "pypistats.org" if item.ecosystem == "pypi" else "the npm downloads API"
    headline = f"{item.name} has {count} downloads in the last month"
    message = (
        f"{item.name} reports {count} downloads in the last month on {source}. "
        f"The threshold is {minimum}. A very small public download count is a reason to look "
        "closer. It is not a reputation score, and it says nothing about the maintainer."
    )
    evidence = [f"Last-month downloads: {count}. Threshold: below {minimum}."]
    return headline, message, evidence


def _typo_finding(
    checks,
    item,
    location,
    anchor,
    phrase,
    exists: bool,
    suspicious: bool,
    *,
    holding_only: bool = False,
) -> Finding:
    check = checks["PHEME-TYPO-001"]
    severity = Severity.CRITICAL if exists and suspicious else Severity.HIGH
    headline = f"{item.name} is {phrase}"
    if exists and holding_only:
        extra = (
            "It is on the registry as an npm security-holding placeholder. "
            "That version is what npm publishes after the previous package is removed."
        )
    elif exists and suspicious:
        extra = "It is on the registry, and it is new or barely downloaded."
    elif not exists:
        extra = "It is not on the registry today."
    else:
        extra = "It is on the registry and already has some history. Confirm the name anyway."
    message = (
        f"{item.name} is {phrase}. Close names are a common typosquat shape. "
        f"Confirm you meant {anchor} before you install. {extra} "
        "This is a warning about the name, not a statement about whoever publishes it."
    )
    return Finding(
        id=check.id,
        title=check.title,
        headline=headline,
        severity=severity,
        category=check.category,
        message=message,
        evidence=[f"Compared with {anchor} ({phrase})."],
        fix=check.fix,
        location=location,
        package=item.name,
        ecosystem=item.ecosystem,
    )


def _slop_finding(checks, item, location, record: PackageRecord, slop: SlopEntry) -> Finding:
    check = checks["PHEME-SLOP-001"]
    present = (
        "The name is on the registry today, so an install would receive whatever is published there now."
        if record.exists
        else "The name is not on the registry today."
    )
    source = slop.sources[0]
    also = ""
    if len(slop.sources) > 1:
        also = " Also: " + "; ".join(item.title for item in slop.sources[1:]) + "."
    message = (
        f"{item.name} is in Pheme's slopsquat corpus. {slop.note} "
        f"The project those write-ups say was usually meant is {slop.intended}. {present} "
        "A corpus hit means verify the name. It does not mean the current publisher did anything wrong."
    )
    return Finding(
        id=check.id,
        title=check.title,
        headline=f"{item.name} is a documented hallucinated name",
        severity=Severity.CRITICAL if record.exists else Severity.HIGH,
        category=check.category,
        message=message,
        evidence=[f"Source: {source.title} ({source.url}).{also}"],
        fix=f"{check.fix} The documented project is {slop.intended}.",
        location=location,
        package=item.name,
        ecosystem=item.ecosystem,
    )


def _simple(checks, rule_id: str, item, location, parts) -> Finding:
    check = checks[rule_id]
    headline, message, evidence = parts
    return Finding(
        id=check.id,
        title=check.title,
        headline=headline,
        severity=check.severity,
        category=check.category,
        message=message,
        evidence=evidence,
        fix=check.fix,
        location=location,
        package=item.name,
        ecosystem=item.ecosystem,
    )


def _sort_key(finding: Finding) -> tuple:
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}[finding.severity.value]
    return (rank, finding.id, finding.ecosystem or "", finding.package or "", finding.location.path)
