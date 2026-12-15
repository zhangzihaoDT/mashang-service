"""CPCA reporting periods, retail measures and displayed values."""
import math
from datetime import date
from decimal import Decimal

from data.loaders import cpca_briefing_loader as cpca
SECTIONS = dict(zip(cpca.SECTION_KEYS, ("最新区间", "当月累计", "当年累计"), strict=True))
METRICS = dict(zip(cpca.METRIC_KEYS, ("乘用车市场零售", "新能源市场零售"), strict=True))


def validate_period(period, cutoff):
    start = date.fromisoformat(period["start"])
    end = date.fromisoformat(period["end"])
    if end.isoformat() != cutoff or period["days"] != (end - start).days + 1 or start > end:
        raise ValueError("统计区间与期次或天数不一致")


def period_text(period, *, include_year=False):
    start = date.fromisoformat(period["start"])
    end = date.fromisoformat(period["end"])
    prefix = f"{start.year}年" if include_year or start.year != end.year else ""
    if start.year != end.year:
        return f"{prefix}{start.month}月{start.day}日至{end.year}年{end.month}月{end.day}日"
    if start.month != end.month:
        return f"{prefix}{start.month}月{start.day}日-{end.month}月{end.day}日"
    if start == end:
        return f"{prefix}{start.month}月{start.day}日"
    return f"{prefix}{start.month}月{start.day}-{end.day}日"


def number(metric, key):
    value = metric.get(key)
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
        raise ValueError(f"CPCA {key} 不是有限数值")
    return value


def display_metric(metric):
    value = number(metric, "value")
    yoy = number(metric, "yoy_pct")
    if value is None and yoy is None:
        return None
    value_text = None
    if value is not None:
        if value < 0 or metric.get("unit") != "万辆":
            raise ValueError("CPCA 销量或单位不符合简报契约")
        value_text = format(Decimal(str(value)), ",f")
        if "." not in value_text:
            value_text += ".0"
    if type(metric.get("estimated")) is not bool:
        raise ValueError("可用指标缺少有效的 estimated 标记")
    if yoy:
        yoy_text = format(Decimal(str(yoy)).normalize(), "+f") + "%"
        trend = "绿色向下箭头，数字为绿色" if yoy < 0 else "红色向上箭头，数字为红色"
    else:
        yoy_text = None if yoy is None else "0%"
        trend = None if yoy is None else "中性色数字，无箭头"
    return {
        "value": value,
        "value_text": value_text,
        "yoy_pct": yoy,
        "yoy_text": yoy_text,
        "trend": trend,
        "estimated": metric["estimated"],
        "basis": metric.get("basis"),
    }


def prepare_layout(edition, sections):
    first_week = sections["week"]["period"]["start"] == edition["edition"][:7] + "-01"
    rows = []
    for key, label in SECTIONS.items():
        if key not in sections or (first_week and key != "week"):
            continue
        section = sections[key]
        metrics = {}
        for metric_key, name in METRICS.items():
            raw = section["metrics"].get(metric_key)
            display = display_metric(raw) if raw is not None else None
            if display is not None:
                metrics[metric_key] = {"label": name, **display}
        if metrics:
            rows.append({
                "key": key, "label": label, "period": section["period"],
                "period_text": period_text(section["period"]), "metrics": metrics,
            })
    if not rows:
        raise ValueError("当前期无可绘制的零售指标")

    estimated = [
        f'{row["label"]}（{row["period_text"]}）' for row in rows
        if any(metric["estimated"] for metric in row["metrics"].values())
    ]
    date_strip = f'数据统计：{period_text(edition["period"], include_year=True)}'
    footer = ["数据来源：乘联会（CPCA）｜单位：万辆。"]
    if edition["report_status"] == "preliminary":
        date_strip += "（初步统计）"
        footer.append("注：本简报为初步统计数据。")
    if estimated:
        footer.append(f'{"、".join(estimated)}的估算销量和同比由相邻两期累计数据反推。')
    return {"date_strip": date_strip, "sections": rows, "footer": footer}
