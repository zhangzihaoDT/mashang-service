"""Offline report checks using the same pinned runtime as PNG export."""

from hashlib import sha256

from .raster import RasterError, _self_check, check_runtime

INSPECT = """expected => {
  const errors = [];
  const preview = !!document.querySelector('.funnel-preview');
  const figures = [...document.querySelectorAll(preview ? '.frame' : 'figure')];
  if (figures.length !== expected) errors.push('figure count');
  if (document.scripts.length) errors.push('scripts');
  if (document.documentElement.scrollWidth > innerWidth) errors.push('page overflow');
  if ([...document.images].some(i => !i.complete || !i.naturalWidth)) errors.push('missing image');
  const ids = [...document.querySelectorAll('[id]')].map(e=>e.id);
  if (new Set(ids).size !== ids.length) errors.push('duplicate id');
  for (const [index,f] of figures.entries()) {
    if (!preview && (f.querySelectorAll('figcaption').length !== 1 ||
        f.querySelectorAll('svg,table,.dual-rank').length !== 1)) errors.push([index,'component count']);
    for (const el of f.querySelectorAll('.dual-cell,.dual-head,.dual-rank'))
      if (el.scrollWidth > el.clientWidth+1) errors.push([index,'ranking overflow']);
    const visible = [...f.querySelectorAll('svg')].filter(e=>e.clientWidth);
    if (preview && visible.length!==1) errors.push([index,'variant count']);
    const svg = visible[0];
    if (!svg) continue;
    const bounds = svg.getBoundingClientRect(), seen = [];
    if (bounds.width > f.clientWidth + 1) errors.push([index,'wide plot']);
    for (const node of svg.querySelectorAll('text')) {
      const b = node.getBoundingClientRect(), name = node.textContent;
      if (!b.width || !b.height) continue;
      if (node.previousElementSibling?.getAttribute('data-bar') === 'current' &&
          node.getAttribute('font-weight') === '700') {
        const bar = node.previousElementSibling.getBoundingClientRect();
        if (b.left < bar.left || b.right > bar.right || b.top < bar.top || b.bottom > bar.bottom)
          errors.push([index,'index outside bar',name]);
      }
      if (name === svg.querySelector('title').textContent && (!preview || seen.some(([v])=>v===name))) errors.push([index,'duplicate title']);
      if (b.left < bounds.left-1 || b.right > bounds.right+1 ||
          b.top < bounds.top-1 || b.bottom > bounds.bottom+1) errors.push([index,'clipped',name]);
      if (parseFloat(getComputedStyle(node).fontSize)*node.getScreenCTM().a < 11.99)
        errors.push([index,'small',name]);
      for (const [other,a] of seen)
        if (Math.min(a.right,b.right)-Math.max(a.left,b.left)>1 &&
            Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2)
          errors.push([index,'overlap',other,name]);
      seen.push([name,b]);
    }
  }
  return {width:innerWidth, figures:figures.length, errors};
}"""


def check_report(path, expected, build="distribution", *, capture=False):
    runtime = check_runtime()
    if build == "distribution":
        _self_check(path)
    from playwright.sync_api import sync_playwright, Error

    checks = []
    pixels = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(offline=True, java_script_enabled=False)
            requests = []
            page.on("request", lambda req: requests.append(req.url))
            page.goto(path.resolve().as_uri())
            page.evaluate("() => document.fonts.ready.then(() => true)")
            for width in (1440, 1200, 1040, 768, 390):
                page.set_viewport_size({"width": width, "height": 900})
                checks.append(page.evaluate(INSPECT, expected))
                if capture and width in (1440, 390):
                    for figure in page.locator("figure").all():
                        name = figure.locator("figcaption span").inner_text()
                        pixels[f"{width}/{name}"] = sha256(figure.screenshot()).hexdigest()
            browser.close()
    except Error as exc:
        raise RasterError("RENDER_FAILED", str(exc).splitlines()[0]) from exc
    if build == "distribution" and len(requests) != 1:
        raise RasterError("REPORT_EXTERNAL_RESOURCE", "distribution requested external resources")
    for result in checks:
        if result["errors"]:
            raise RasterError("REPORT_LAYOUT", str(result)[:1200])
    return {
        **({"pixels": pixels} if capture else {}),
        "runtime": runtime["chromium_version"],
        "requests": len(requests),
        "viewports": checks,
    }
