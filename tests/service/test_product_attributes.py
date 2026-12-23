"""产品属性解析回归：product_name → 代际 → 版本 → 动力。

治理目标：
  - LS8/LS8Neo 的动力类型优先由 product_version_series 决定，允许已批准裸名；
  - 其他车系按车系 + 明确规格匹配，无明确依据返回「未知」，不得默认纯电；
  - 新增纯电版本（如 93 RWD / NEO 103 Max+）只改版本字典；
  - 字典未覆盖的版本必须显式「未知」并告警，不得静默归类；
  - 电池容量不复用版本编号（52/66/93/103 不等于实测 kWh）。
"""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

_WS_DIR = Path(__file__).resolve().parents[1].parent / "workspace"
_PRJ_DIR = _WS_DIR.parent
_BUSINESS_DEF = _PRJ_DIR / "knowledge/rules/business_definition.json"

sys.path.insert(0, str(_PRJ_DIR))

from operators.product_attributes import (  # noqa: E402
    KWH_NOT_CONFIRMED,
    NO_SEAT,
    UNCLASSIFIED,
    UNKNOWN,
    resolve_product_attributes,
    resolve_product_route_terminology,
)
from operators.series_group_logic import apply_series_group_logic  # noqa: E402


def _bdef() -> dict:
    return json.loads(_BUSINESS_DEF.read_text(encoding="utf-8"))


def _resolve(names, bdef=None):
    bdef = bdef or _bdef()
    df = pd.DataFrame({"product_name": names})
    df = apply_series_group_logic(df, bdef)
    return resolve_product_attributes(df, bdef)


def test_power_type_comes_from_version_dictionary():
    names = [
        "智己LS8 52 Max+ 科技旗舰大五座",
        "智己LS8 52 Lite 奢享大六座",
        "智己LS8 66 Ultra 奢享大六座",
        "LS8 93 RWD 5座",
        "智己LS8 NEO 93 Max+",
        "智己LS8 NEO 103 Max+",
    ]
    a = _resolve(names)
    assert a.version.tolist() == [
        "52 Max+", "52 Lite", "66 Ultra", "93 RWD", "NEO93 Max+", "NEO103 Max+"
    ]
    assert a.power_type.tolist() == ["增程", "增程", "增程", "纯电", "纯电", "纯电"]
    assert a.warnings == []


def test_93_rwd_is_bev_not_reengineered_by_52_66_heuristic():
    """历史模糊规则下 93 RWD 因「无 52/66」被误判纯电属巧合；现在由版本字典显式声明。"""
    bdef = _bdef()
    a = _resolve(["LS8 93 RWD 5座"], bdef)
    assert a.power_type.tolist() == ["纯电"]
    # 即使把版本串改成纯数字，判定仍以字典为准，不看电量段
    stripped = json.loads(json.dumps(bdef))
    stripped["product_version_series"]["series"]["LS8"]["93 RWD"]["power_type"] = "未知"
    assert _resolve(["LS8 93 RWD 5座"], stripped).power_type.tolist() == ["未知"]


def test_only_approved_neo_bare_name_gets_power():
    a = _resolve(["智己LS8", "智己LS8 NEO", "智己LS8 新版本 5座"])
    assert a.version.tolist()[:2] == [UNCLASSIFIED, UNCLASSIFIED]
    assert a.power_type.tolist() == [UNKNOWN, "纯电", UNKNOWN]
    assert a.warnings, "未登记版本必须告警，不得静默归类"
    assert any("product_version_series" in w for w in a.warnings)


def test_unknown_new_version_warning_is_actionable():
    """新增版本若不登记，动力必须是未知——避免新名字悄悄改变增程/纯电拆分。"""
    bdef = _bdef()
    patched = json.loads(json.dumps(bdef))
    patched["product_version_logic"]["LS8"]["52 Max Ultra"] = {
        "priority": 3,
        "condition": "product_name LIKE '%LS8%' AND product_name LIKE '%52MaxUltra%'",
    }
    a = _resolve(["智己LS8 52 Max Ultra 五座"], patched)
    assert a.version.tolist() == ["52 Max Ultra"]
    assert a.power_type.tolist() == [UNKNOWN]
    assert any("52 Max Ultra" in w for w in a.warnings)


def test_seats_and_battery_are_independent():
    a = _resolve(
        [
            "智己LS8 52 Max+ 科技旗舰大五座",
            "智己LS8 52 Max+ 奢享大六座",
            "智己LS8 52 Max+",
            "智己LS8 NEO 93 Max+",
        ]
    )
    assert a.seat_count.tolist() == ["五座", "六座", NO_SEAT, NO_SEAT]
    # 版本编号（52/93/103）不自动写入电池容量
    assert set(a.battery_kwh) == {KWH_NOT_CONFIRMED}


def test_confirmed_battery_kwh_is_used_when_declared():
    bdef = _bdef()
    patched = json.loads(json.dumps(bdef))
    patched["product_version_series"]["series"]["LS8"]["93 RWD"]["battery_kwh"] = 93
    a = _resolve(["LS8 93 RWD 5座"], patched)
    assert a.battery_kwh.tolist() == ["93kwh"]


def test_neo_generation_inherits_ls8_family_version_table():
    """LS8Neo 是 LS8 族代际组，共用版本表，无需重复登记。"""
    bdef = _bdef()
    assert "LS8Neo" not in bdef["product_version_series"]["series"]
    assert "LS8Neo" in bdef["model_series_mapping"]["LS8"]
    a = _resolve(["智己LS8 NEO 93 Max+", "智己LS8 NEO 103 Max+"], bdef)
    assert a.generation.tolist() == ["LS8Neo", "LS8Neo"]
    assert a.power_type.tolist() == ["纯电", "纯电"]


def test_non_ls8_series_use_series_specs_and_unknown_without_evidence():
    """非 LS8 车系按明确规格判定；无规格纯电版本、裸名不得默认纯电。"""
    a = _resolve(
        [
            "全新一代智己LS6 52 Max",   # CM3 增程
            "LS6 103 Max 上汽一亿台限定版",  # CM2 纯电明确规格
            "LS6 M1 100AWD Max",        # CM0 纯电明确规格
            "LS6 M3 92 RWD",            # CM3 纯电明确规格
            "全新L6 100AWD 空悬",         # DM1 纯电明确规格
            "全新一代智己LS6 Ultra",      # CM3 审批清单 → 纯电
            "智己L6",                    # 裸名 → 审批清单 → 纯电
        ]
    )
    assert a.generation.tolist() == ["CM3", "CM2", "CM0", "CM3", "DM1", "CM3", "DM0"]
    assert a.power_type.tolist() == ["增程", "纯电", "纯电", "纯电", "纯电", "纯电", "纯电"]


def test_ls9_hyper_is_explicitly_erev():
    """LS9 Hyper（含全新 LS9 Hyper）明确登记为增程，不再落纯电。"""
    a = _resolve(
        ["智己LS9 Hyper", "全新智己LS9 Hyper", "智己LS9 66 Hyper"]
    )
    assert a.power_type.tolist() == ["增程", "增程", "增程"]


def test_unspecified_inventory_import_is_unknown():
    """无规格库存导入没有明确规格，不得由旧兜底判成纯电。"""
    a = _resolve(
        [
            "全新智己L6 库存导入",
            "新一代智己LS6 库存导入",
            "智己LS8 库存导入",
            "LS9 库存导入",
            "智己LS9库存导入",
        ]
    )
    assert a.power_type.tolist() == ["未知"] * 5


def test_specs_are_series_scoped_and_token_bounded():
    """规格必须属于本车系；数字按完整数字段匹配，不做 52/66 子串匹配。"""
    a = _resolve(
        [
            "LS6 52 Max",
            "LS6 66周年纪念版",   # 66 后面紧跟中文词，不算电池规格
            "LS6 152 Max",        # 52 不是独立数字段
            "LS7 52 Max",         # 52 不属于 LS7
        ]
    )
    assert a.power_type.tolist() == ["增程", "未知", "未知", "未知"]


def test_product_type_logic_has_series_specs_and_no_pure_fallback():
    """product_type_logic 改为按车系的明确规格，不再有 NOT LIKE 52/66 的兜底。"""
    bdef = _bdef()
    logic = bdef["product_type_logic"]
    assert set(logic) == {"LS6", "L6", "LS9"}
    assert {"52", "66"} <= set(logic["LS6"]["增程"])
    assert {"76", "83", "92", "100", "103"} <= set(logic["LS6"]["纯电"])
    assert {"75", "76", "93", "100"} <= set(logic["L6"]["纯电"])
    assert "Hyper" in logic["LS9"]["增程"]
    assert "NOT LIKE" not in json.dumps(logic)


@pytest.mark.parametrize(
    "token,expected",
    [
        ("LS6 M2", {"series": "LS6", "generation": "CM2", "power_type": "纯电"}),
        ("ls6m2", {"series": "LS6", "generation": "CM2", "power_type": "纯电"}),
        ("LS6 T1", {"series": "LS6", "generation": "CM2", "power_type": "增程"}),
        ("LS8 M0", {"series": "LS8", "generation": "LS8", "power_type": "增程"}),
        ("LS8 T1", {"series": "LS8", "generation": "LS8Neo", "power_type": "纯电"}),
    ],
)
def test_product_route_terminology_returns_generation_and_power_filter(token, expected):
    assert resolve_product_route_terminology(_bdef(), token) == expected


def test_product_route_terminology_is_exact_and_rejects_bad_configuration():
    bdef = _bdef()
    assert resolve_product_route_terminology(bdef, "LS6") is None
    assert resolve_product_route_terminology(bdef, "LS6 T10") is None

    conflict = json.loads(json.dumps(bdef))
    conflict["product_route_terminology_mapping"]["LS6T1"] = {
        "series": "LS6",
        "generation": "CM2",
        "power_type": "纯电",
    }
    with pytest.raises(ValueError, match="别名归一化后重复"):
        resolve_product_route_terminology(conflict, "LS6 T1")


def test_quick_lock_ratio_uses_shared_resolver():
    """quick_lock_ratio 的动力判定必须走 shared 版本字典，不再硬编码 52/66。"""
    import importlib.util

    path = _WS_DIR / "research_scripts" / "quick_lock_ratio.py"
    src = path.read_text(encoding="utf-8")
    assert "product_type_of" in src
    assert 'any(num in s for num in ["52", "66"])' not in src

    spec = importlib.util.spec_from_file_location("qlr_mod", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    bdef = _bdef()
    assert mod.product_type_of("LS8 93 RWD 5座", bdef) == "纯电"
    assert mod.product_type_of("智己LS8 NEO 103 Max+", bdef) == "纯电"
    assert mod.product_type_of("智己LS8 52 Max+ 科技旗舰大五座", bdef) == "增程"
    # 裸名不再被「无 52/66 ⇒ 纯电」兜底成纯电
    assert mod.product_type_of("智己LS8", bdef) == "未知"
    assert mod.product_type_of(None, bdef) == "未知"


def test_approved_power_scope():
    names = ["智己L6", "L7 Pro", "LS7 Elite AWD", "智己LS6", "全新智己LS6",
             "全新一代智己LS6", "智己LS8 NEO", "智己LS9", "全新智己LS9"]
    a = _resolve(names)
    assert a.power_type.tolist() == ["纯电"] * 7 + ["增程"] * 2
    assert a.version.iloc[6] == UNCLASSIFIED
    assert a.battery_kwh.iloc[6] == KWH_NOT_CONFIRMED
    assert not a.warnings
    cm2 = ["新一代智己LS6 " + v for v in ("Pro", "Max", "Max+", "Pro Max", "Ultra")]
    assert _resolve(cm2).power_type.tolist() == ["纯电"] * 5
    other = ["新一代智己LS6", "新一代智己LS6 Max 特别版", "LS8 103 RWD 5座",
             "智己LS8 NEO 未登记", "智己L6 新商品", "LS6 52 76 Max"]
    assert _resolve(other).power_type.tolist() == [UNKNOWN] * len(other)


def test_approved_power_respects_specs_and_series():
    bdef = _bdef()
    bdef["product_type_logic"]["LS6"]["增程"].append("ProMax")
    name = "新一代智己LS6 Pro Max"
    assert _resolve([name], bdef).power_type.iloc[0] == "增程"
    bdef["product_type_logic"]["LS6"]["纯电"].append("ProMax")
    assert _resolve([name], bdef).power_type.iloc[0] == UNKNOWN
    frame = pd.DataFrame({"product_name": ["智己L6", "智己L6"], "series": ["LS9", "L6"]})
    assert resolve_product_attributes(frame, _bdef()).power_type.tolist() == [UNKNOWN, "纯电"]


def test_delivered_inventory_requires_order_evidence():
    frame = pd.DataFrame({
        "order_number": list("abcdefghijk"),
        "series": ["L6", "LS9", "LS9", "LS6", "LS8", "LS8", "LS8", "LS8", "LS8", "LS8", "LS8"],
        "product_name": ["全新智己L6 库存导入", "智己LS9库存导入", "LS9 库存导入",
                         "新一代智己LS6 库存导入", "LS8 103 RWD 5座"] + ["智己LS8 库存导入"] * 6,
        "delivery_date": ["2026-01-01"] * 10 + [None],
    })
    config = pd.DataFrame({
        "Order Number": list("bcdeffgghijk"),
        "Attribute": "动力电池",
        "attribute_code": "OP-Battery",
        "value_code": ["52", "66", "52", "52", "52", "52", "52", "66", "52", "52", "52", "52"],
    })
    config["value"] = config["value_code"] + "度电池"
    config.loc[config["Order Number"].eq("h"), "value"] = "66度电池"
    config.loc[config["Order Number"].eq("i"), "attribute_code"] = "other"
    config.loc[config["Order Number"].eq("j"), "Attribute"] = "other"
    result = resolve_product_attributes(frame, _bdef(), config=config)
    assert result.power_type.tolist() == ["纯电", "增程", "增程", UNKNOWN, UNKNOWN, "增程"] + [UNKNOWN] * 5
    assert result.battery_kwh.eq(KWH_NOT_CONFIRMED).all()
    assert resolve_product_attributes(frame, _bdef()).power_type.tolist() == ["纯电"] + [UNKNOWN] * 10
    frame["delivery_date"] = None
    assert resolve_product_attributes(frame, _bdef(), config=config).power_type.eq(UNKNOWN).all()
