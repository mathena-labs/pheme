"""SARIF 2.1.0 output for GitHub code scanning."""

from __future__ import annotations

import json

from pheme import __version__
from pheme.catalog import load_checks
from pheme.models import Finding, Report, Severity

_LEVEL = {
    Severity.CRITICAL: "error",
    Severity.HIGH: "error",
    Severity.MEDIUM: "warning",
    Severity.LOW: "note",
    Severity.INFO: "note",
}


def render_sarif(report: Report) -> str:
    rules = []
    for rule in load_checks().values():
        rules.append(
            {
                "id": rule.id,
                "name": rule.id.replace("-", ""),
                "shortDescription": {"text": rule.title},
                "fullDescription": {"text": rule.summary},
                "help": {"text": f"{rule.summary} Fix: {rule.fix}"},
                "defaultConfiguration": {"level": _LEVEL[rule.severity]},
                "properties": {
                    "category": rule.category,
                    "severity": rule.severity.value,
                    "tags": ["security", "pheme", rule.category],
                },
            }
        )
    document = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Pheme",
                        "version": __version__,
                        "informationUri": "https://github.com/mathena-labs/pheme",
                        "rules": rules,
                    }
                },
                "results": [_result(finding) for finding in report.findings],
            }
        ],
    }
    return json.dumps(document, indent=2) + "\n"


def _result(finding: Finding) -> dict:
    location: dict = {"physicalLocation": {"artifactLocation": {"uri": finding.location.path}}}
    if finding.location.line:
        location["physicalLocation"]["region"] = {"startLine": finding.location.line}
    return {
        "ruleId": finding.id,
        "level": _LEVEL[finding.severity],
        "message": {"text": finding.message},
        "locations": [location],
        "properties": {
            "severity": finding.severity.value,
            "package": finding.package,
            "ecosystem": finding.ecosystem,
        },
    }
