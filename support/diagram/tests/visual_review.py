"""Run from the repository root with python -m support.diagram.tests.visual_review."""

import base64
import json
from pathlib import Path

from xml.etree import ElementTree as ET

from support.diagram.theme import P2_COLORS as C, P2_TYPE, SERIES, DEFAULT_THEME as T, p2_css
from support.diagram.spec import ChartSpec, number
from support.diagram.renderers.research import Canvas, funnel
from support.diagram.quality import INSPECT
from support.diagram.raster import check_runtime

ROOT = Path("outputs/diagram/v2-p2")
FIX = Path(__file__).parent / "fixtures"


def sample(day):
    return json.loads((FIX / f"funnel_{day}.json").read_text())


def edge():
    s = sample("d6")
    s.update(
        title="极值与缺失 · 共用比例尺",
        categories=[
            "超过基期",
            "超过两倍",
            "极小比例",
            "零基期",
            "基期和本期均为零",
            "本期为零",
            "缺失本期",
            "缺失基期",
            "跨多个运营区域的超长中文业务环节名称示例",
        ],
    )
    s["series"][0]["values"] = [100, 100, 1000, 0, 0, 25, 30, None, 40]
    s["series"][1]["values"] = [125, 240, 1, 10, 0, 0, None, 40, 22]
    return s


def contrast(fg, bg):
    def lum(color):
        rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(
            w * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
            for w, v in zip((0.2126, 0.7152, 0.0722), rgb)
        )

    a, b = sorted([lum(fg), lum(bg)])
    return (b + 0.05) / (a + 0.05)


def graphic(s, width, uid):
    c = Canvas(ChartSpec.parse(s))
    c.width = width
    funnel(c)
    svg = c.finish().replace("rr-", f"rr-{uid}-{width}-")
    ET.fromstring(svg)
    return svg


def chart(s, uid):
    return '<section class="frame">' + "".join(graphic(s, w, uid) for w in (1040, 960, 704, 332)) + "</section>"


def page(title, body):
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{{p2_css()};color:var(--text-primary);margin:0;background:white}}
main{{max-width:1040px;margin:auto;padding:20px 12px 48px}}h1,h2{{color:var(--brand-primary)}}h2{{margin-top:48px;border-top:1px solid var(--grid-default);padding-top:24px}}
p{{line-height:1.7}}.frame{{container-type:inline-size}}svg,img{{display:block;margin:auto}}.frame svg{{display:none}}
@container (width >= 1040px){{svg[width="1040"]{{display:block}}}}
@container (960px <= width < 1040px){{svg[width="960"]{{display:block}}}}
@container (704px <= width < 960px){{svg[width="704"]{{display:block}}}}
@container (width < 704px){{svg[width="332"]{{display:block}}}}
img{{max-width:100%}}.palette{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}}
.swatch{{border-top:30px solid var(--tone);padding-top:6px;font-size:14px}}
small{{color:var(--text-secondary)}}.preview{{overflow:auto}}.preview img{{max-width:none;width:332px;margin:0}}
</style><main class="funnel-preview">{body}</main></html>"""


def palette():
    old = {
        "series.current": SERIES["current"],
        "series.baseline": SERIES["baseline"],
        "text.primary": T.ink_strong,
        "text.secondary": T.muted,
        "brand.primary": T.ink,
        "grid.default": T.rule,
    }
    roles = [
        "本期",
        "基期",
        "100% 背景",
        "主文字",
        "次级文字",
        "条内反白",
        "网格",
        "画布",
        "品牌章节",
        "上升",
        "下降",
        "持平",
        "完整",
        "部分",
        "失败",
        "不可用",
    ]
    text = '<div class="palette">'
    for (key, v), role in zip(C.items(), roles):
        prior = old.get(key, "未定义" if key == "series.baseline_bg" else v)
        text += f'<div class="swatch" style="--tone:{v}">{role} · {key}<br><small><i style="background:{prior if prior != "未定义" else "transparent"}">　</i> 旧 {prior}</small><br>候选 {v}</div>'
    return text + "</div>"


def generate():
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "screenshots").mkdir(exist_ok=True)
    datasets = {"funnel-d6": sample("d6"), "funnel-d7": sample("d7"), "edge-cases": edge()}
    for key, s in datasets.items():
        (ROOT / f"{key}.html").write_text(page(s["title"], chart(s, key)))
    before = base64.b64encode((FIX / "funnel_current.svg").read_bytes()).decode()
    body = (
        "<small>RACCOON RESEARCH　 /　 DIAGRAM V2.0-P2</small><h1>居中漏斗 · 视觉验收候选</h1><h2>01　颜色体系</h2>"
        + palette()
    )
    for fg, bg in [
        ("text.primary", "background.default"),
        ("text.secondary", "background.default"),
        ("text.inverse", "series.current"),
        ("text.primary", "series.baseline_bg"),
    ]:
        body += f'<p style="background:{C[bg]};color:{C[fg]};font-size:19px;font-weight:700;padding:10px">{fg} / {bg}　{contrast(C[fg], C[bg]):.2f} ∶ 1</p>'
    body += "<h2>02　字体与数字</h2>"
    for k, (size, weight) in P2_TYPE.items():
        body += f'<p style="font-size:{size}px;font-weight:{weight}">{k}　{size}px / {weight}　上市累计锁单　4,124　87.2%</p>'
    body += "　".join(
        number(v, u, p, change=ch)
        for v, u, p, ch in [
            (4124, "", 0, False),
            (20.28, "%", 1, False),
            (5.87, "%", 1, True),
            (-75.29, "%", 1, True),
            (3.2, "pp", 1, True),
            (4.52, "天", 1, False),
            (None, "", 1, False),
            (0, "", 0, False),
        ]
    )
    body += (
        f'<h2>03　同一组 D6 数据 · 改造前后</h2><h3>A　Reference</h3><p>未取得用户原始截图，参考图缺失。</p><h3>B　Current · 改造前快照</h3><img alt="原组件" src="data:image/svg+xml;base64,{before}"><h3>C　Candidate · 居中归一化</h3>'
        + chart(sample("d6"), "after")
    )
    body += (
        "<h2>04　业务样本</h2><p>本轮固定回归样本。D7 试驾量使用指定的 12,275 次。</p>"
        + chart(sample("d6"), "six")
        + chart(sample("d7"), "seven")
    )
    body += (
        "<h2>05　边界场景</h2>"
        + chart(edge(), "edge")
        + "<h2>06　响应式预览</h2><p>1440、1040、768、390 px 视口分别采用 1040、960、704、332 px 画布。下方为手机排版。</p>"
        + '<section class="frame" style="width:332px;margin:auto">' + graphic(sample("d6"), 332, "phone") + "</section>"
    )
    (ROOT / "visual-review.html").write_text(page("视觉候选 · V2.0-P2", body))


def verify():
    from playwright.sync_api import sync_playwright

    result = {"runtime": check_runtime()["chromium_version"], "checks": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        tab = browser.new_page(offline=True, java_script_enabled=False)
        requests = []
        tab.on("request", lambda r: requests.append(r.url))
        for key in ("funnel-d6", "funnel-d7", "edge-cases", "visual-review"):
            tab.goto((ROOT / f"{key}.html").resolve().as_uri())
            tab.evaluate("() => document.fonts.ready.then(()=>true)")
            for width in (1440, 1040, 768, 390):
                tab.set_viewport_size(dict(width=width, height=960))
                check = tab.evaluate(INSPECT, 5 if key == "visual-review" else 1)
                check["page"] = key
                result["checks"].append(check)
                if key != "visual-review":
                    tab.locator("main").screenshot(path=str(ROOT / f"screenshots/{key}-{width}.png"))
        browser.close()
    result["contrast"] = {
        fg + "/" + bg: round(contrast(C[fg], C[bg]), 3)
        for fg, bg in [
            ("text.primary", "background.default"),
            ("text.secondary", "background.default"),
            ("text.inverse", "series.current"),
            ("text.primary", "series.baseline_bg"),
        ]
    }
    result["requests"] = len(requests)
    result["passed"] = len(requests) == 4 and not any(c["errors"] for c in result["checks"])
    (ROOT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print([c for c in result["checks"] if c["errors"]][:2], len(requests))
    assert result["passed"]


if __name__ == "__main__":
    generate()
    verify()
