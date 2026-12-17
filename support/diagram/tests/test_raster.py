"""Fixed raster runtime checks and failure semantics."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pytest

from support.diagram import raster
from support.diagram import ranked_bar
from support.diagram.schemas import RankedBarChart, RankedBarSeries
from support.diagram.renderers.bar import render_ranked_bar_html


def test_runtime_manifest_is_pinned_and_never_uses_system_chrome():
    spec = raster.load_runtime_contract()
    assert spec["playwright_version"] == "1.60.0"
    assert spec["chromium_revision"] == "1223"
    assert spec["font_family"] == "Noto Sans CJK SC"
    source = Path(raster.__file__).read_text(encoding="utf-8")
    assert "/Applications/Google Chrome.app" not in source
    assert "playwright install" not in source


def test_missing_or_wrong_runtime_is_typed(monkeypatch):
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "0.0.0")
    with pytest.raises(raster.RasterError) as exc:
        raster.check_runtime()
    assert exc.value.code == "RENDER_RUNTIME_UNAVAILABLE"


def test_self_check_failure_has_no_png(tmp_path, monkeypatch):
    monkeypatch.setattr(raster, "check_runtime", lambda: {"runtime": "stub"})
    html = tmp_path / "bad.html"
    html.write_text("<html><body>no accessible figure</body></html>", encoding="utf-8")
    png = tmp_path / "out.png"
    with pytest.raises(raster.RasterError) as exc:
        raster.rasterize_html(html, png)
    assert exc.value.code == "RENDER_SELF_CHECK_FAILED"
    assert not png.exists()


def test_real_chromium_rasterizes_ranked_bar(tmp_path):
    try:
        raster.check_runtime()
    except raster.RasterError as exc:
        pytest.skip(f"pinned raster runtime unavailable: {exc.code}")
    chart = RankedBarChart(
        title="测试排行",
        categories=["A", "B"],
        series=[RankedBarSeries(name="销量", values=[3, 1])],
        source_note="fixture",
    ).validate()
    html = tmp_path / "chart.html"
    html.write_text(render_ranked_bar_html(chart), encoding="utf-8")
    png = tmp_path / "chart.png"
    result = raster.rasterize_html(html, png)
    assert png.is_file()
    assert result["width"] > 0 and result["height"] > 0
    assert result["sha256"]
    assert result["runtime"]["playwright"] == "1.60.0"
