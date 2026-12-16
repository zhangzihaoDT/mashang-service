"""
series_group_logic 显式优先级 + DM2 归类回归测试

背景：l6_m2_presale_metrics_to_feishu.py 曾因 first-match + 顺序隐含优先级，
把 L6 M2 / Jimmy Choo 订单错分到 DM0/DM1（DM2 全 0）。根因是共享分组机制
依赖规则书写顺序，且两套执行器语义不一致（shared 为 last-match-wins，
workspace 为 first-match-wins）。

修复：knowledge/rules/business_definition.json 的 series_group_logic 改为
{priority, condition} 对象，priority 是纯优先级（precedence，3/2/1 档），
族内越具体/越新代际优先命中；执行器按 priority 降序 + 书写顺序平局，
取首个命中（first-match-wins）。DM2 规则已收紧（M2 分支需含 L6 锚点）。
本测试断言两套执行器（operators 与 l6_m2 脚本）结果一致，
且 M2 / Jimmy Choo 一律归 DM2，旧 L6 / LS6 代际分类不回退。
"""

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

_WS_DIR = Path(__file__).resolve().parents[1].parent / "workspace"
_PRJ_DIR = _WS_DIR.parent
_BUSINESS_DEF = _PRJ_DIR / "knowledge/rules/business_definition.json"
if str(_WS_DIR) not in sys.path:
    sys.path.insert(0, str(_WS_DIR))


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, _PRJ_DIR / rel_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载模块: {rel_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module", autouse=True)
def _executors():
    return {
        "shared": _load_module("shared_sgl", "operators/series_group_logic.py"),
        "monitors": _load_module("monitors_sgl", "apps/sales_monitor/vehicle_sales_monitor.py"),
    }


def _bdef() -> dict:
    return json.loads(_BUSINESS_DEF.read_text(encoding="utf-8"))


# (product_name, 期望分组)
CASES = [
    # —— L6 M2 / Jimmy Choo / 全新一代 → 必须归 DM2 ——
    ("L6 M2 Pro Max", "DM2"),
    ("L6 M2 Max", "DM2"),
    ("L6 M2 Ultra", "DM2"),
    ("智己L6 M2", "DM2"),
    ("全新一代智己L6", "DM2"),
    ("全新一代智己L6 Max", "DM2"),
    ("全新一代智己L6 Pro Max", "DM2"),
    ("全新一代 智己  L6 Pro Max", "DM2"),
    ("全新一代智己L6 Ultra", "DM2"),
    ("全新一代 智己  L6 Prof. JimmyChoo 高定限量版（93kWh）", "DM2"),
    ("全新一代 智己  L6 Prof. JimmyChoo 高定限量版（76kWh）", "DM2"),
    ("全新一代智己L6 Prof.Jimmy Choo 高定限量版 超长续航版", "DM2"),
    ("Prof.Jimmy Choo 高定限量版 标准续航版", "DM2"),
    # —— 旧 L6 代际不回退 ——
    ("全新智己L6", "DM1"),
    ("全新智己L6 Ultra", "DM1"),
    ("智己L6 Max", "DM0"),
    # —— LS6 代际 ——
    ("全新智己LS6 Max", "CM1"),
    ("智己LS6 Max", "CM0"),
    ("新一代智己LS6 Max", "CM2"),
    ("上汽一亿台限定版智己LS6", "CM2"),
    # —— LS6 CM3（M3 工程代号 + 全新一代市场命名）——
    ("LS6 M3 92 RWD", "CM3"),
    ("LS6 M3 76RWD", "CM3"),
    ("全新一代智己LS6", "CM3"),
    ("全新一代智己LS6 Max", "CM3"),
    ("全新一代智己LS6 Pro Max", "CM3"),
    ("全新一代智己LS6 Ultra", "CM3"),
    # —— 独立车系 ——
    ("智己LS9", "LS9"),
    ("智己LS9 52 Ultra", "LS9"),
    ("智己LS9 66 Ultra 线控版", "LS9"),
    ("智己LS9 Hyper", "LS9"),
    ("智己LS8", "LS8"),
    ("智己LS7", "LS7"),
    ("智己L7", "L7"),
    # —— LS9 M1（全新 LS9，市场命名「全新LS9 xx Ultra」）——
    ("全新LS9 66 Ultra", "LS9M1"),
    ("全新LS9 52 Ultra", "LS9M1"),
    ("全新 LS9 66 Ultra", "LS9M1"),
    ("全新LS9", "LS9M1"),
    # —— 兜底 ——
    ("智己LS6 M2", "CM0"),  # 收紧验证：M2 但非 L6 家族 → 不进 DM2
    ("比亚迪海豹", "其他"),
]


def test_dm2_precedence_higher_than_broad_rules():
    """priority 是纯 precedence：族内 DM2>DM1>DM0、CM2>CM1>CM0，跨车系不要求大小。"""
    sgl = _bdef()["series_group_logic"]

    def prio(g: str) -> int:
        rule = sgl[g]
        assert isinstance(rule, dict), f"{g} 应为 {{priority, condition}} 对象格式"
        return int(rule["priority"])

    assert prio("DM2") > prio("DM1") > prio("DM0")
    assert prio("CM3") > prio("CM2") > prio("CM1") > prio("CM0")
    assert prio("DM0") == prio("CM0") == prio("LS8") > 0
    # LS9 家族：LS9M1（全新 LS9）必须高于 LS9 宽规则
    assert prio("LS9M1") > prio("LS9") > 0
    assert prio("其他") == 0


def test_shared_operator_classification(_executors):
    df = pd.DataFrame({"product_name": [c for c, _ in CASES]})
    out = _executors["shared"].apply_series_group_logic(df, _bdef())
    assert out["series_group_logic"].tolist() == [g for _, g in CASES]


def test_monitors_classification_consistent_with_shared(_executors):
    """监控层 series_group 入口应与 shared operator 分类完全一致。"""
    bdef = _bdef()
    df = pd.DataFrame({"product_name": [c for c, _ in CASES]})
    out = _executors["monitors"].apply_series_group_logic(df, bdef)
    assert out["series_group_logic"].tolist() == [g for _, g in CASES]

    shared_df = pd.DataFrame({"product_name": [c for c, _ in CASES]})
    shared_out = _executors["shared"].apply_series_group_logic(shared_df, bdef)
    assert out["series_group_logic"].equals(shared_out["series_group_logic"])


def test_m2_orders_never_fall_into_dm0_dm1(_executors):
    """真实数据断言：含 M2/Jimmy 的 product_name 在共享执行器下全部归 DM2。"""
    dataset = _PRJ_DIR / "data/production" / "order_data.parquet"
    if not dataset.exists():
        pytest.skip("data/production/order_data.parquet 不存在（CI 跳过真实数据断言）")
    df = pd.read_parquet(dataset, columns=["product_name"])
    out = _executors["shared"].apply_series_group_logic(df, _bdef())
    m2_mask = df["product_name"].fillna("").astype(str).str.contains("M2|Jimmy", case=False, regex=True)
    assert m2_mask.any(), "数据集中应存在 M2/Jimmy 订单"
    groups = out.loc[m2_mask, "series_group_logic"].unique().tolist()
    assert groups == ["DM2"], f"M2/Jimmy 订单被错分到 {groups}"


# CM3 目标样本：M3 工程代号 + 全新一代市场命名，均应归 CM3
CM3_CASES = [
    "全新一代智己LS6",
    "全新一代智己LS6 Max",
    "全新一代智己LS6 Pro Max",
    "全新一代智己LS6 Ultra",
    "LS6 M3 76RWD",
    "LS6 M3 92 RWD",
]


def test_cm3_recognizes_m3_and_new_generation(_executors):
    """CM3 规则应同时覆盖 M3 工程代号与全新一代智己LS6 市场命名。"""
    df = pd.DataFrame({"product_name": CM3_CASES})
    out = _executors["shared"].apply_series_group_logic(df, _bdef())
    assert out["series_group_logic"].tolist() == ["CM3"] * len(CM3_CASES), out.to_dict("records")


# 空白变体：规则 token（CM3=「全新一代智己LS6」）无空格，product_name 带空格时不应掉到 CM2/CM1
CM3_WS_CASES = [
    "全新一代 智己LS6",
    "全新一代智己 LS6",
    "全新一代 智己 LS6",
    "全新一代智己LS6  Max",
    " 全新一代智己LS6 Ultra ",
]


def test_cm3_whitespace_insensitive(_executors):
    """CM3 分类与 product_name 内空白无关（空格/多空格/首尾空格均可）。"""
    df = pd.DataFrame({"product_name": CM3_WS_CASES})
    out = _executors["shared"].apply_series_group_logic(df, _bdef())
    assert out["series_group_logic"].tolist() == ["CM3"] * len(CM3_WS_CASES), out.to_dict("records")


def test_monitors_whitespace_insensitive(_executors):
    """监控层入口与 shared 一致地做空白归一化。"""
    df = pd.DataFrame({"product_name": CM3_WS_CASES})
    out = _executors["monitors"].apply_series_group_logic(df, _bdef())
    assert out["series_group_logic"].tolist() == ["CM3"] * len(CM3_WS_CASES), out.to_dict("records")


def test_whitespace_normalization_preserves_spaced_rule_token(_executors):
    """规则 token 自身含空格（DM2 的 'Jimmy Choo'）在归一化后仍能匹配。"""
    df = pd.DataFrame(
        {"product_name": ["全新一代 智己 L6 Prof. Jimmy Choo 高定限量版（76kWh）"]}
    )
    out = _executors["shared"].apply_series_group_logic(df, _bdef())
    assert out["series_group_logic"].tolist() == ["DM2"]


def test_eval_expr_whitespace_insensitive(_executors):
    """底层匹配：token 与 product_name 均按去空白比较。"""
    shared = _executors["shared"]
    hit = shared._eval_series_group_logic_expr(
        pd.Series(["AB C", "A BC", "ABC", "XYZ"]),
        "product_name LIKE '%ABC%'",
    )
    assert hit.tolist() == [True, True, True, False]


def test_whitespace_insensitive_not_like(_executors):
    """NOT LIKE 分支同样按去空白匹配。"""
    shared = _executors["shared"]
    hit = shared._eval_series_group_logic_expr(
        pd.Series(["A B C", "XY Z"]),
        "product_name NOT LIKE '%ABC%'",
    )
    assert hit.tolist() == [False, True]
