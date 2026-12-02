"""Terminal report. Plain text so it stays readable in logs and in CI."""

from __future__ import annotations

from pheme.models import Report

BANNER = "Defensive use only. Public registry metadata; no packages are installed."


def render_pretty(report: Report) -> str:
    lines = [_header(report), BANNER, ""]
    if report.command == "check" and not report.packages and not report.findings:
        lines.append("No package names found.")
    elif not report.findings:
        lines.append("No findings.")
    for finding in report.findings:
        severity = finding.severity.value.upper()
        lines.append(f"{severity:<9} {finding.id}  {finding.headline}")
        detail = finding.evidence[0] if finding.evidence else finding.message
        for wrapped in _wrap(detail, 88):
            lines.append(f"           {wrapped}")
    if report.diagnostics:
        lines.append("")
        for item in report.diagnostics:
            lines.append(f"WARN      {item.path}: {item.message}")
    lines.append("")
    lines.append(_footer(report))
    return "\n".join(lines) + "\n"


def _header(report: Report) -> str:
    findings = _plural(len(report.findings), "finding")
    if report.command == "watch":
        return f"Pheme {report.version}    watching {_plural(report.watch_count, 'name')}    {findings}"
    files = _plural(report.file_count, "file")
    packages = _plural(len(report.packages), "package")
    return f"Pheme {report.version}    {files}    {packages}    {findings}"


def _footer(report: Report) -> str:
    if report.incomplete:
        return f"exit 1  (incomplete lookup; --fail-on {report.fail_on})"
    code = 2 if report.failed else 0
    return f"exit {code}  (--fail-on {report.fail_on})"


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    if not words:
        return [text]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if len(trial) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    lines.append(current)
    return lines


def _plural(count: int, word: str) -> str:
    suffix = "" if count == 1 else "s"
    return f"{count} {word}{suffix}"
