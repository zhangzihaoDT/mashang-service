"""Static consumption contract for project-owned diagram capabilities."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _skill_text() -> str:
    return (ROOT / "skills/mashang-diagram/SKILL.md").read_text(encoding="utf-8")


def _diagram_entry() -> dict:
    registry = json.loads(
        (ROOT / "support/capabilities/registry.json").read_text(encoding="utf-8")
    )
    return next(item for item in registry["capabilities"] if item["id"] == "mashang-diagram")


def test_project_owned_types_are_routed_before_upstream_fallback():
    text = _skill_text()
    comparison_line = text.index("Comparison Line")
    ranked_bar = text.index("Ranked Bar")
    trend_line = text.index("Trend Line")
    diverging_bar = text.index("Diverging Bar")
    upstream_fallback = text.index("其他任何类型")
    assert comparison_line < upstream_fallback
    assert ranked_bar < upstream_fallback
    assert trend_line < upstream_fallback
    assert diverging_bar < upstream_fallback
    assert "support.diagram.compare_line" in text
    assert "support.diagram.dumbbell" in text
    assert "support.diagram.contract_chart" in text
    assert "support.diagram.trend_line" in text
    assert "support.diagram.diverging_bar" in text
    assert "--missing-series error" in text


def test_declared_callables_and_smokes_exist():
    entry = _diagram_entry()
    assert "support/diagram/compare_line.py" in entry["callables"]
    assert "support/diagram/dumbbell.py" in entry["callables"]
    assert "support/diagram/ranked_bar.py" in entry["callables"]
    assert "support/diagram/trend_line.py" in entry["callables"]
    assert "support/diagram/diverging_bar.py" in entry["callables"]
    assert "support/diagram/contract_chart.py" in entry["callables"]
    assert "support/diagram/raster.py" in entry["callables"]
    assert any("compare_line" in " ".join(map(str, argv)) for argv in entry["smoke_argv"])
    assert any("trend_line" in " ".join(map(str, argv)) for argv in entry["smoke_argv"])
    assert any("diverging_bar" in " ".join(map(str, argv)) for argv in entry["smoke_argv"])
    for callable_path in entry["callables"]:
        assert (ROOT / callable_path).is_file(), callable_path


def test_dsh_global_upstream_dependency_is_declared():
    text = json.dumps(_diagram_entry(), ensure_ascii=False)
    assert "DSH global diagram-design" in text
    assert "runtime-only-external" in text


def test_v1_efficiency_evidence_is_not_extended_to_new_chart_types():
    registry = json.loads(
        (ROOT / "support/capabilities/registry.json").read_text(encoding="utf-8")
    )
    evidence = next(
        item for item in registry["efficiency_evidence"]
        if item["id"] == "agent-efficiency-v1-phase1-2026-12-17"
    )
    assert evidence["not_evidence_for_chart_types"] == ["trend_line", "diverging_bar"]
    assert "not evidence for" in evidence["scope"]
    assert "Trend Line" in evidence["scope"] and "Diverging Bar" in evidence["scope"]
