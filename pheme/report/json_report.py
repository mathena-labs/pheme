"""JSON report for scripts."""

from __future__ import annotations

import json

from pheme.models import Report


def render_json(report: Report) -> str:
    return json.dumps(report.model_dump(mode="json"), indent=2) + "\n"
