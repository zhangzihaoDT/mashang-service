import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

WORKSPACE = Path(__file__).resolve().parents[2].parent / "workspace"
REPO_ROOT = WORKSPACE.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(WORKSPACE))

from apps.user_profile_dashboard.build_dashboard import (  # noqa: E402
    build_payload,
    render_html,
)


def _orders():
    return pd.DataFrame(
        [
            {
                "series_group_logic": "LS8",
                "lock_time": "2026-04-16 12:00:00",
                "order_type": "用户车",
                "owner_gender": "女",
                "owner_age": 36,
                "license_city": "上海市",
            },
            {
                "series_group_logic": "LS8",
                "lock_time": "2026-04-16 12:00:00",
                "order_type": "用户车",
                "owner_gender": "女",
                "owner_age": 36,
                "license_city": "上海市",
            },
            {
                "series_group_logic": "LS8",
                "lock_time": "2026-04-17 12:00:00",
                "order_type": "用户车",
                "owner_gender": None,
                "owner_age": 63,
                "license_city": "火星市",
            },
            {
                "series_group_logic": "LS8Neo",
                "lock_time": "2026-11-05 12:00:00",
                "order_type": "用户车",
                "owner_gender": "男",
                "owner_age": None,
                "license_city": "杭州市",
            },
            {
                "series_group_logic": "CM3",
                "lock_time": "2026-09-22 12:00:00",
                "order_type": "用户车",
                "owner_gender": "男",
                "owner_age": 42,
                "license_city": "北京市",
            },
            {
                "series_group_logic": "CM3",
                "lock_time": "2026-09-23 12:00:00",
                "order_type": "员工",
                "owner_gender": "男",
                "owner_age": 42,
                "license_city": "北京市",
            },
        ]
    )


def _periods():
    return {
        "LS8": {"end": "2026-04-16"},
        "LS8Neo": {"end": "2026-11-05"},
        "CM3": {"end": "2026-09-23"},
    }


def test_payload_filters_user_cars_and_prelaunch_orders_and_encodes_minimal_fields():
    payload = build_payload(_orders(), _periods(), built_at="2026-12-08T10:00:00+08:00")

    assert payload["record_count"] == 3
    assert payload["source_order_count"] == 4
    assert payload["base_date"] == "2026-04-16"
    assert payload["max_date"] == "2026-11-05"
    assert payload["models"][0]["launch_date"] == "2026-04-16"
    assert payload["provinces"] == ["上海", "未知", "浙江"]
    assert payload["records"] == [
        [0, 0, 2, 36.0, 1, payload["provinces"].index("上海"), 2],
        [0, 1, 0, 63.0, 4, payload["provinces"].index("未知"), 1],
        [1, 203, 1, None, 2, payload["provinces"].index("浙江"), 1],
    ]


def test_html_is_self_contained_and_embeds_only_json_payload():
    payload = build_payload(_orders(), _periods(), built_at="2026-12-08T10:00:00+08:00")
    html = render_html(payload)
    data_start = html.index('<script type="application/json" id="profile-data">') + len(
        '<script type="application/json" id="profile-data">'
    )
    data_end = html.index("</script>", data_start)
    embedded = json.loads(html[data_start:data_end])

    assert embedded == payload
    assert 'type="date"' in html
    assert 'addEventListener("change",render)' in html
    assert "https://" not in html
    assert "order_number" not in html
    assert "未映射年龄段" in html
