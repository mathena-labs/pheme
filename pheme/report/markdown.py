"""Markdown report for pull requests and email."""

from __future__ import annotations

from pheme.models import Report

_ORDER = ("critical", "high", "medium", "low", "info")


def render_markdown(report: Report) -> str:
    counts = report.counts()
    nonzero = [f"{counts[name]} {name}" for name in _ORDER if counts[name]]
    summary = ", ".join(nonzero) if nonzero else "none"
    targets = ", ".join(report.targets) if report.targets else "."
    lines = [
        "# Pheme report",
        "",
        f"Command: {report.command}",
        f"Target: {targets}",
        f"Findings: {summary}",
        "",
        (
            "Pheme is a defensive watch-and-warn tool. It reads public registry metadata and "
            "does not install packages. A finding is a warning about a name. It is not a claim "
            "that a maintainer did anything wrong."
        ),
        "",
    ]
    if not report.findings:
        lines.append("No findings.")
        lines.append("")
    for finding in report.findings:
        severity = finding.severity.value.upper()
        lines.append(f"## {severity}  {finding.id}  {finding.title}")
        lines.append("")
        lines.append(finding.message)
        lines.append("")
        if finding.evidence:
            lines.append(f"Evidence: {' '.join(finding.evidence)}")
            lines.append("")
        lines.append(f"Fix: {finding.fix}")
        lines.append("")
        location = f"`{finding.location.path}`"
        if finding.location.line:
            location += f" line {finding.location.line}"
        lines.append(f"Location: {location}")
        lines.append("")
    if report.diagnostics:
        lines.append("## Diagnostics")
        lines.append("")
        for item in report.diagnostics:
            lines.append(f"- `{item.path}`: {item.message}")
        lines.append("")
    if report.incomplete:
        gate = "incomplete"
    elif report.failed:
        gate = "fail"
    else:
        gate = "pass"
    lines.append(f"Gate: {gate} (--fail-on {report.fail_on})")
    lines.append("")
    return "\n".join(lines)
