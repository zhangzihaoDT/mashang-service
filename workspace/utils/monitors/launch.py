"""Monitor presentation and compatibility exports."""
from datetime import datetime

from operators.orders.launch import *  # noqa: F403
from operators.orders.launch import _is_real_lock, _is_limited, _norm_product_name


def build_card(metrics: dict, show_notes: bool = True) -> dict:
    generation = metrics["generation"]
    label = metrics.get("label") or generation
    peak_hour_str = f"{metrics['peak_hour']:02d}:00" if metrics["peak_hour"] is not None else "NA"

    lines = [f"**{label} 上市锁单监控（{metrics['as_of_date']}）**"]

    lines += ["", f"车型：**{label}（{generation}）**"]
    lock_count = metrics["cumulative_lock_count"]
    fill_ratio = metrics.get("order_type_filled_ratio")

    def _user_car_note(count: int, user_car_count: int) -> str:
        # 新上市代际 order_type 尚未回填（锁单初期为空属正常业务状态），
        # 此时严格「用户车」子计数恒为 0，降级为「未回填」标注，不做误导性展示。
        if not count:
            return ""
        if fill_ratio is not None and fill_ratio < ORDER_TYPE_FILL_SUPPRESS_RATIO:
            return "（order_type 未回填）"
        return f"（用户车 {user_car_count:,}）"

    lines.append(
        f"当日锁单：**{metrics.get('daily_lock_count', 0):,}**"
        f"{_user_car_note(metrics.get('daily_lock_count', 0), metrics.get('daily_user_car_lock_count', 0))}"
    )
    lines.append(f"上市至今累计锁单：**{lock_count:,}**{_user_car_note(lock_count, metrics['cumulative_user_car_lock_count'])}")
    lines.append(
        f"　小订转大定：**{metrics['cumulative_intention_conv']:,}**/{metrics['presale_retained']:,}（转大定/留存小订）"
    )
    pool_total = metrics.get("presale_pool_total") or 0
    pool_refunded = metrics.get("presale_refunded") or 0
    pool_refunded_pct = (pool_refunded / pool_total * 100) if pool_total else 0.0
    lines.append(
        f"　已退订：**{pool_refunded:,}**/{pool_total:,}（退订/小订池 {pool_refunded_pct:.1f}%）"
    )
    lines.append(f"　直接锁单数：**{metrics['cumulative_direct_lock']:,}**")

    kept_by_product = metrics.get("retention_kept_by_product") or []
    limited_items = [i for i in kept_by_product if i.get("limited")]
    if kept_by_product and limited_items:
        # 仅当该代际确有高定限量版（如 DM2 的 Jimmy Choo）时才做限量/非限量二分
        kept_limited = metrics.get("retention_kept_limited") or 0
        kept_non_limited = metrics.get("retention_kept_non_limited") or 0
        lines.append(f"留存锁单分类：限定 **{kept_limited:,}** ｜ 非限定 **{kept_non_limited:,}**")
        for tag, items in (
            ("限定", limited_items),
            ("非限定", [i for i in kept_by_product if not i.get("limited")]),
        ):
            for item in items:
                lines.append(f"　· {tag}：{item['product_name']}：{item['count']:,}（{item['share']}%）")
    elif kept_by_product:
        lines.append("留存锁单明细：")
        for item in kept_by_product:
            lines.append(f"　· {item['product_name']}：{item['count']:,}（{item['share']}%）")
    else:
        lines.append("留存锁单明细：暂无留存锁单")

    lines.append(
        f"上市至今累计：**{metrics['retention']:,}**，峰值小时 **{metrics['peak_count']:,}**（{peak_hour_str}）"
    )
    lines.append(f"上市至今累计留存锁单（退款审批时间为空）：**{metrics['retention_kept']:,}**")

    compare_str = " / ".join(
        f"{k}（{v:,}）" if v is not None else f"{k}（无数据）" for k, v in metrics["compare"].items()
    )
    lines.append(f"历史对比：**{compare_str}**")

    lines += ["", f"上市日：{metrics['launch']}"]
    lines.append(f"观察时间：{metrics['obs']}")

    if show_notes:
        lines.append("口径：当日锁单 = 观察当日（自然日）新增锁单，上市日从开放时刻起算；上市至今累计锁单 = 开放时刻起至观察时间的锁单累计（目标开放时刻 = 上市日当天首个转大定，无则上市日 00:00）；均按 order_number 去重并排除测试单；历史对比 = 各代际自上市日开放时刻起算相同时长")
        if metrics.get("test_orders_excluded"):
            lines.append(f"已剔除测试单：{metrics['test_orders_excluded']} 笔（总部主理店 + 假身份号）")
        lines.append("数据源：dataset/order_data.parquet + knowledge/rules/business_definition.json")

    if metrics["as_of_date"] != metrics["run_date"]:
        lines.append(f"（数据未覆盖运行日 {metrics['run_date']}，锁单数以 {metrics['as_of_date']} 计）")

    body_md = "\n".join(lines)
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📈 {label} 上市锁单监控（{metrics['as_of_date']}）"},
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
