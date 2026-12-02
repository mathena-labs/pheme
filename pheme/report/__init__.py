"""Render a report as text, Markdown, JSON, or SARIF."""

from __future__ import annotations

from pheme.models import Report
from pheme.report.json_report import render_json
from pheme.report.markdown import render_markdown
from pheme.report.pretty import render_pretty
from pheme.report.sarif import render_sarif

FORMATS = ("pretty", "json", "markdown", "sarif")


def render(report: Report, output_format: str) -> str:
    if output_format == "pretty":
        return render_pretty(report)
    if output_format == "json":
        return render_json(report)
    if output_format == "markdown":
        return render_markdown(report)
    if output_format == "sarif":
        return render_sarif(report)
    allowed = ", ".join(FORMATS)
    raise ValueError(f"unknown format {output_format!r}; expected one of: {allowed}")
