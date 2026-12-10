import importlib.util
from datetime import datetime
from pathlib import Path

import pandas as pd


_SCRIPT = Path(__file__).resolve().parents[1] / "business_scripts" / "atp_price_report.py"
_SPEC = importlib.util.spec_from_file_location("atp_price_report_details", _SCRIPT)
_ATP = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_ATP)


def test_monthly_model_details_follow_business_series_generation_mapping(monkeypatch):
    rows = pd.DataFrame([
        {"series_group_logic": "LS8", "product_type": "增程"},
        {"series_group_logic": "LS8Neo", "product_type": "纯电"},
        {"series_group_logic": "LS8Neo", "product_type": "纯电"},
        {"series_group_logic": "CM3", "product_type": "纯电"},
        {"series_group_logic": "CM2", "product_type": "纯电"},
        {"series_group_logic": "CM2", "product_type": "增程"},
        {"series_group_logic": "LS9", "product_type": "增程"},
    ])
    calls = []

    def fake_atp_operator(segment, start, end):
        calls.append((len(segment), start, end))
        return {"total_orders": len(segment), "avg_price": len(segment) * 1000}

    monkeypatch.setattr(_ATP, "run_atp_operator", fake_atp_operator)
    bdef = {
        "model_series_mapping": {
            "LS8": ["LS8", "LS8Neo"],
            "LS6": ["CM0", "CM1", "CM2", "CM3"],
            "LS9": ["LS9", "LS9M1"],
        },
        "time_periods": {
            "LS8": {"end": "2026-04-16"},
            "LS8Neo": {"end": "2026-11-05"},
            "CM0": {"end": "2023-10-12"},
            "CM1": {"end": "2024-09-26"},
            "CM2": {"end": "2025-09-10"},
            "CM3": {"end": "2026-09-23"},
            "LS9": {"end": "2025-11-12"},
            "LS9M1": {"end": "2026-12-17"},
        },
        "generation_terminology_mapping": {
            "LS8": ["LS8 M0", "LS8M0"],
            "LS8Neo": ["LS8 T1", "LS8T1"],
        },
        "product_route_terminology_mapping": {
            "LS6 M2": {"series": "LS6", "generation": "CM2", "power_type": "纯电"},
            "LS6 T1": {"series": "LS6", "generation": "CM2", "power_type": "增程"},
        },
    }

    details = _ATP._build_monthly_model_details(rows, "2026-11-01", "2026-12-01", bdef)

    assert [
        (row["series"], row["generation"], row["depth"], row["vehicle_count"])
        for row in details
    ] == [
        ("LS8", "LS8Neo", 0, 2),
        ("LS8", "LS8", 0, 1),
        ("LS6", "CM3", 0, 1),
        ("LS6", "CM2", 0, 2),
        ("LS6", "CM2", 1, 1),
        ("LS6", "CM2", 1, 1),
        ("LS6", "CM1", 0, 0),
        ("LS6", "CM0", 0, 0),
        ("LS9", "LS9M1", 0, 0),
        ("LS9", "LS9", 0, 1),
    ]
    assert [row["display_generation"] for row in details[:2]] == ["LS8T1", "LS8M0"]
    assert [row["display_generation"] for row in details[3:6]] == [
        "CM2",
        "M2（纯电）",
        "T1（增程）",
    ]
    assert all(start == "2026-11-01" and end == "2026-12-01" for _, start, end in calls)


def test_monthly_html_places_model_detail_table_below_main_table(tmp_path):
    output = tmp_path / "atp_2026-11.html"
    _ATP._render_html(
        output,
        "2026-11",
        datetime(2026, 11, 1),
        datetime(2026, 11, 30),
        items=[],
        monthly_model_details=[
            {"series": "LS8", "generation": "LS8", "display_generation": "LS8M0",
             "vehicle_count": 12, "avg_atp": 223456.0},
            {"series": "LS8", "generation": "LS8Neo", "display_generation": "LS8T1",
             "vehicle_count": 8, "avg_atp": 245678.0},
            {"series": "LS6", "generation": "CM3", "display_generation": "CM3",
             "depth": 0, "vehicle_count": 34, "avg_atp": 198765.0},
            {"series": "LS6", "generation": "CM2", "display_generation": "CM2",
             "depth": 0, "vehicle_count": 405, "avg_atp": 182758.0},
            {"series": "LS6", "generation": "CM2", "display_generation": "M2（纯电）",
             "depth": 1, "vehicle_count": 55, "avg_atp": 199614.0},
            {"series": "LS6", "generation": "CM2", "display_generation": "T1（增程）",
             "depth": 1, "vehicle_count": 350, "avg_atp": 180109.0},
            {"series": "LS9", "generation": "LS9", "display_generation": "LS9",
             "depth": 0, "vehicle_count": 6, "avg_atp": 301234.0},
        ],
    )

    html = output.read_text(encoding="utf-8")
    assert html.index("车型分组") < html.index("重点车系代际当月销量与 ATP")
    assert "↪ LS8T1" in html
    assert "↪ LS8M0" in html
    assert "↪ CM2" in html
    assert "↳ M2（纯电）" in html
    assert "↳ T1（增程）" in html
    assert "route-label" in html
    assert "245,678" in html
    assert "../../templates/report_style.css" in html
