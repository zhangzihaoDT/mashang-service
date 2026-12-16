"""Vehicle Analytics 逐月聚合、页面渲染与发布包契约测试。"""

from __future__ import annotations

import json

import pandas as pd
import pytest

from apps.vehicle_analytics.build import render_html, write_manifest
from apps.vehicle_analytics.data import (
    RETAIL_ORDER_TYPE,
    _scope_month_rows,
    build_catalog,
    build_payload,
    family_groups,
    latest_complete_month,
    load_business_definition,
    month_label,
    resolve_series,
    text_color_for,
    tint_color,
)
from connectors.static_web_publishing.publishing_service import validate_static_site
from operators.orders.monthly_lock import DEFAULT_ORDER_PATH

MINIMAL_PAYLOAD = {
    "meta": {"month": "2026-11", "danger": "</script><b>x</b>"},
    "scopes": {"all:full": {"totals": {"2026-11": 1}, "months": {"2026-11": []}}},
}


def test_scope_month_rows_filters_scope_and_order_mode() -> None:
    month_items = [
        ("A", RETAIL_ORDER_TYPE, 3),
        ("A", "试驾车", 2),
        ("B", RETAIL_ORDER_TYPE, 5),
    ]
    product_index = {"A": 0, "B": 1}

    assert _scope_month_rows(month_items, {"A"}, product_index, "retail") == [[0, 3]]
    assert _scope_month_rows(month_items, {"A", "B"}, product_index, "full") == [[0, 5], [1, 5]]


def test_family_groups_reverse_generation_order_and_fallback() -> None:
    bd = {
        "model_series_mapping": {"LS6": ["CM0", "CM1", "CM2", "CM3"]},
        "series_group_logic": {key: {} for key in ("CM0", "CM1", "CM2", "CM3", "LS7")},
    }

    assert resolve_series(bd) == ["CM0", "CM1", "CM2", "CM3", "LS7"]
    assert resolve_series(bd, ["LS6"]) == ["CM0", "CM1", "CM2", "CM3"]
    assert family_groups(bd, resolve_series(bd)) == [
        ("LS6", ["CM3", "CM2", "CM1", "CM0"]),
        ("LS7", ["LS7"]),
    ]


def test_resolve_series_rejects_unknown_family() -> None:
    bd = {"model_series_mapping": {"LS6": ["CM3"]}, "series_group_logic": {"CM3": {}}}
    with pytest.raises(SystemExit):
        resolve_series(bd, ["LS9"])


def test_build_catalog_orders_generations_newest_first() -> None:
    bd = {
        "model_series_mapping": {"LS6": ["CM0", "CM1", "CM2", "CM3"]},
        "series_group_logic": {key: {} for key in ("CM0", "CM1", "CM2", "CM3")},
    }
    families, generations = build_catalog(bd, resolve_series(bd))

    assert families["LS6"]["color"] == "#174A7C"
    assert generations["CM3"]["order"] == 0
    assert generations["CM0"]["order"] == 3
    assert generations["CM3"]["color"] != generations["CM0"]["color"]
    assert generations["CM3"]["text_color"] == "#FFFFFF"


def test_month_label_and_latest_complete_month() -> None:
    assert month_label("2026-11") == "2026年11月"
    assert latest_complete_month(pd.Timestamp("2026-12-09")) == "2026-11"
    assert latest_complete_month(pd.Timestamp("2026-01-15")) == "2025-12"


def test_text_color_and_tint() -> None:
    assert text_color_for("#D79A36") == "#06213D"
    assert text_color_for("#174A7C") == "#FFFFFF"
    assert tint_color("#000000", 0.5) == "#808080"


def test_render_html_embeds_escaped_payload() -> None:
    html = render_html(MINIMAL_PAYLOAD)

    assert "__DATA__" not in html
    assert "__STYLES__" not in html
    assert "__SCRIPTS__" not in html
    assert "window.__VEHICLE_ANALYTICS__ = {" in html
    # 数据中的 < / > 被转义，不会提前闭合 script。
    assert html.count("</script>") == 2
    assert "\\u003c/script\\u003e" in html


def test_written_package_passes_static_publish_check(tmp_path) -> None:
    index = tmp_path / "index.html"
    index.write_text(render_html(MINIMAL_PAYLOAD), encoding="utf-8")
    write_manifest(tmp_path, index)

    root, files = validate_static_site(tmp_path)
    assert root == tmp_path.resolve()
    assert {path.name for path in files} == {"index.html", "static-site-manifest.json"}

    manifest = json.loads((tmp_path / "static-site-manifest.json").read_text())
    assert manifest["entrypoint"] == "index.html"
    assert manifest["data_contract"] == []


@pytest.mark.skipif(not DEFAULT_ORDER_PATH.is_file(), reason="本机无订单数据集")
def test_build_payload_real_months_invariants() -> None:
    bd = load_business_definition()
    payload = build_payload("2026-10", "2026-11", bd)

    meta = payload["meta"]
    assert meta["months"] == ["2026-10", "2026-11"]
    assert meta["default"]["order"] == "retail"
    assert meta["default"]["start"] == meta["latest_complete_month"]
    keys = set(payload["scopes"])
    assert keys == {"all:retail", "all:full", "core:retail", "core:full"}

    catalog = payload["catalog"]
    product_count = len(catalog["products"])
    for index, product in enumerate(catalog["products"]):
        generation = catalog["generations"][product["generation"]]
        assert generation["family"] in catalog["families"]
    for scope in payload["scopes"].values():
        for month in meta["months"]:
            rows = scope["months"][month]
            assert all(0 <= row[0] < product_count for row in rows)
            assert sum(row[1] for row in rows) == scope["totals"][month]
    for month in meta["months"]:
        assert (
            payload["scopes"]["all:retail"]["totals"][month]
            <= payload["scopes"]["all:full"]["totals"][month]
        )
        assert (
            payload["scopes"]["core:full"]["totals"][month]
            <= payload["scopes"]["all:full"]["totals"][month]
        )

    for series_key, by_month in payload["order_types_by_series"].items():
        for month in meta["months"]:
            assert sum(by_month[month].values()) >= payload["scopes"][f"{series_key}:retail"]["totals"][month]
