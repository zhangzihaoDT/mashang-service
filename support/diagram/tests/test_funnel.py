import re
from xml.etree import ElementTree as ET

import pytest

from support.diagram.registry import render_chart
from support.diagram.tests.visual_review import sample, edge, contrast, C


@pytest.mark.parametrize(
    "key,labels", [("d6", ["87.2%", "64.3%", "49.2%", "25.1%"]), ("d7", ["87.4%", "59.9%", "49.2%", "24.7%"])]
)
def test_reference(key, labels):
    spec = sample(key)
    root = ET.fromstring(render_chart(**spec))
    assert [n.text for n in root.findall("{*}text") if n.get("font-size") == "19"] == labels
    assert spec["source_note"] in [n.text for n in root.findall("{*}text")]
    embedded = ET.fromstring(render_chart(**dict(spec, mode="embedded")))
    assert spec["title"] not in [n.text for n in embedded.findall("{*}text")]
    assert contrast(C["text.inverse"], C["series.current"]) >= 3


@pytest.mark.parametrize("payload", [sample("d6"), sample("d7"), edge()])
def test_geometry(payload):
    svg = render_chart(**payload)
    assert not re.search(r"nan|infinity|https?://(?!www.w3.org)", svg, re.I)
    root = ET.fromstring(svg)
    ids = [e.get("id") for e in root.iter() if e.get("id")]
    assert len(set(ids)) == len(ids)
    bars = root.findall("{*}rect[@data-bar]")
    widths = {float(e.get("width")) for e in bars if e.get("data-bar") == "baseline_bg"}
    assert len(widths) == 1
    base = widths.pop()
    center = float(bars[0].get("x")) + base / 2
    for bar in bars:
        assert float(bar.get("x")) + float(bar.get("width")) / 2 == pytest.approx(center)
        assert float(bar.get("width")) <= 0.44 * (1040 - 32) + 1e-8
    actual = [float(e.get("width")) for e in bars if e.get("data-bar") == "current"]
    expected = [base * a / b for b, a in zip(*(r["values"] for r in payload["series"])) if b and a is not None]
    assert actual == pytest.approx(expected)
    if len(expected) > 4:
        assert actual[1] == pytest.approx(2.4 * base)
        assert actual[2] == pytest.approx(0.001 * base)
        assert svg.count(">—</text>") == 10
        assert ">0%</text>" in svg and "↓100.0%" in svg
