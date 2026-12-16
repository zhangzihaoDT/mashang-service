"""Render presale and waiting cards from computed metrics."""
from datetime import datetime

import pandas as pd


def _elapsed_label(metrics: dict) -> str:
    """对标时长展示：<1h 用分钟，避免 round(0.03h,1)=0.0 的误导。"""
    minutes = metrics.get("elapsed_minutes", 0)
    if minutes < 60:
        return f"{minutes} 分钟"
    return f"{metrics.get('elapsed_hours', 0)} 小时"


def build_waiting_card(metrics: dict) -> dict:
    """数据尚未更新到预售开放时刻时的等待提示卡（不渲染 0 指标）。"""
    label = metrics.get("label") or metrics["generation"]
    open_str = f"{metrics.get('open_hour', 20):02d}:{metrics.get('open_minute', 0):02d}"
    obs_raw = metrics.get("obs")
    obs_str = pd.Timestamp(obs_raw).strftime("%Y-%m-%d %H:%M") if obs_raw else "—"
    lines = [
        f"**⏳ {label} 预售监控（{metrics['today']}）**",
        "",
        "数据源尚未更新到预售开放时刻，本次暂不推送指标。",
        f"开放时刻：{open_str}",
        f"数据最新：{obs_str}",
        "",
        "待数据源更新后，下个整点自动重发。",
    ]
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"⏳ {label} 预售监控（{metrics['today']}）"},
                "template": "grey",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}},
                {
                    "tag": "note",
                    "elements": [{"tag": "plain_text", "content": f"统计时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"}],
                },
            ],
        },
    }


def build_card(metrics: dict, show_notes: bool = False) -> dict:
    label = metrics.get("label") or metrics["generation"]
    open_h = metrics.get("open_hour", 20)
    open_m = metrics.get("open_minute", 0)
    open_str = f"{open_h:02d}:{open_m:02d}"
    peak_hour_str = f"{metrics['peak_hour']:02d}:00" if metrics["peak_hour"] is not None else "NA"

    cum = metrics.get("cum", 0)
    today_count = metrics.get("today_count", 0)
    retention = metrics.get("retention", 0)
    retention_users = metrics.get("retention_users", 0)
    peak_count = metrics.get("peak_count", 0)
    next_hour = metrics.get("next_hour_count", 0)
    start_day_retained = metrics.get("start_day_retained", 0)
    launch_day_retention = metrics.get("launch_day_retention", 0)
    launch_day_total = metrics.get("launch_day_total", 0)

    lines = [
        f"**{label} 预售指标（{metrics['today']}）**",
        "",
        f"当日小订：**{today_count:,}**（当日新增）",
        f"预售小订：**{cum:,}**（预售至今累计）",
    ]
    lines.append(f"　累计留存订单：**{retention:,}**（唯一订单用户 {retention_users:,}）")
    lines.append(f"峰值小时：**{peak_count:,}**（{peak_hour_str}）｜峰值后 1h **{next_hour:,}**")
    lines.append(f"开放后 24h 累计留存：**{start_day_retained:,}**")
    lines.append(f"发布会当日留存：**{launch_day_retention:,}**（小订 {launch_day_total:,}）")

    kept_by_product = metrics.get("retention_by_product") or []
    if kept_by_product:
        limited_items = [i for i in kept_by_product if i.get("limited")]
        if limited_items:
            normal_items = [i for i in kept_by_product if not i.get("limited")]
            limited_total = sum(i["count"] for i in limited_items)
            normal_total = sum(i["count"] for i in normal_items)
            lines.append(f"留存分类：限量版 **{limited_total:,}** ｜ 非限量 **{normal_total:,}**")
            for tag, items in (("限量版", limited_items), ("非限量", normal_items)):
                for item in items:
                    lines.append(f"　· {tag}：{item['product_name']}：{item['count']:,}（{item['share']}%）")
        else:
            lines.append("留存明细：")
            for item in kept_by_product:
                lines.append(f"　· {item['product_name']}：{item['count']:,}（{item['share']}%）")
    else:
        lines.append("留存明细：暂无留存订单")

    region_items = metrics.get("retention_by_region") or []
    if region_items:
        parts = [f"{i['region_name']} {i['share']}%" for i in region_items[:5]]
        if len(region_items) > 5:
            parts.append("…")
        no_region = metrics.get("retention_no_region") or 0
        if no_region > 0 and retention:
            parts.append(f"无大区 {round(no_region / retention * 100, 1)}%")
        lines.append(f"分大区：{'｜'.join(parts)}")
    else:
        lines.append("分大区：暂无留存订单")

    # 历史对比：剔除 0 单代际（如 CM0/DM0/DM1 无同期数据），避免噪声占位
    compare_items = [
        (k, v) for k, v in metrics["compare"].items()
        if v is not None and v != 0
    ]
    compare_str = " / ".join(f"{k}（{v:,}）" for k, v in compare_items) or "暂无同期数据"
    lines.append(f"历史对比（自开放起同期留存，相同时长）：**{compare_str}**")

    if metrics.get("series_end"):
        presale_line = f"预售期：{metrics.get('series_start', '—')} ~ {metrics.get('series_end', '—')}"
    else:
        presale_line = (
            f"预售期：{metrics.get('series_start', '—')} 起"
            f"（上市日未确认，按 start+{metrics.get('open_ended_window_days', 3)} 天兜底输出）"
        )
    lines += ["", presale_line]
    obs_raw = metrics.get("obs")
    obs_str = pd.Timestamp(obs_raw).strftime("%Y-%m-%d %H:%M") if obs_raw else "—"
    lines.append(f"观察时间：{obs_str}")

    if show_notes:
        lines.append(f"口径：自开放时刻（{open_str}）起算，不含预售日白天零星订单；小订 = 当日未退意向金订单；留存 = 意向金未退（退订晚于观测截止视为留存）")
        lines.append(f"N=0 发布会当日留存：开放 {open_str} 至当日 24:00 内支付且未退（退订晚于当日 24:00 视为留存）")
        lines.append(f"对标：各代际自开放时刻起与目标相同时长（{_elapsed_label(metrics)}）内的留存小订")
        if metrics.get("test_orders_excluded"):
            lines.append(f"已剔除测试单：{metrics['test_orders_excluded']} 笔（总部主理店 + 假身份号）")
        lines.append("数据源：data/production/order_data.parquet + knowledge/rules/business_definition.json")

    body_md = "\n".join(lines)
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📊 {label} 预售小订监控（{metrics['today']}）"},
                "template": "blue",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": body_md}},
                {
                    "tag": "note",
                    "elements": [{"tag": "plain_text", "content": f"统计时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"}],
                },
            ],
        },
    }
