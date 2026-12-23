"""
Tests for operators/repurchase — 复购 / 老车主拆分算子（v3 · 手机号 + OneID 补充）

v3 口径要点：
  - 手机号哈希 lead_phone_md5 或 OneID buyer_one_id，任一在窗口前已完成购车即可
  - 共享手机号整号剔除仍优先；OneID 不解除共享手机号剔除法
  - 共享 OneID（窗口前已兑现历史中关联 ≥2 个 owner_identity_no）不作为补充证据
  - 仅计窗口前**已完成购车**（交付或开票早于 window_start）为复购
  - 四桶互斥且穷尽：prior_fulfilled / no_prior_history /
    shared_phone_excluded / unknown_identity
  - 不保留 prior_locker 宽松模式
"""

import json
import sys
from pathlib import Path

import pandas as pd

_WS_DIR = Path(__file__).resolve().parents[1].parent / "workspace"
_PRJ_DIR = _WS_DIR.parent
sys.path.insert(0, str(_WS_DIR))


def _ensure_shared_operators():
    """确保导入的是 operators canonical 实现。"""
    for _k in [k for k in list(sys.modules) if k == "operators" or k.startswith("operators.")]:
        del sys.modules[_k]
    from utils.paths import ensure_project_on_path
    ensure_project_on_path()


COLS = ["order_number", "series_group_logic", "lock_time",
        "delivery_date", "invoice_upload_time", "lead_phone_md5", "owner_identity_no",
        "buyer_one_id"]

P_A = "a" * 32   # 历史已兑现 → 复购
P_B = "b" * 32   # 历史仅锁单未兑现 → 首购（悬置不计）
P_C = "c" * 32   # 无历史 → 首购
P_D = "d" * 32   # 历史锁单、窗口后才兑现 → 该窗口下首购（PIT）
P_E = None       # 身份缺失 → unknown（OneID 也缺失时）
P_F = "e" * 32   # 历史仅交付（无开票）→ 复购
P_S = "f" * 32   # 共享号码：历史中关联 2 个身份证 → 剔除
P_G = "0123456789abcdef0123456789abcdef"  # 完全无历史

O_A = "oneid_a"
O_B = "oneid_b"
O_C = "oneid_c"
O_D = "oneid_d"
O_F = "oneid_f"
O_G = "oneid_g"
O_S = "oneid_shared"


def _window_df():
    """构造 v3 测试数据（窗口 2026-08-28 ~ 2026-09-06，series=DM2）。

    历史（窗口前）：
      H1 P_A/O_A 2024-05 锁, 2024-06 交付/开票     → P_A/O_A 已完成购车
      H2 P_B/O_B 2025-05 锁, 未交付未开票          → P_B/O_B 未完成
      H3 P_D/O_D 2025-05 锁, 2026-09-15 交付       → 晚于窗口，不算
      H4 P_F/O_F 2024-06 锁, 2024-07 交付（无开票） → P_F/O_F 已完成购车
      H5 P_S/O_S 2024-03 锁, 2024-04 交付, 身份证 X ┐ 共享手机号 & 共享 OneID
      H6 P_S/O_S 2024-03 锁, 2024-04 交付, 身份证 Y ┘ 两个不同身份证

    窗口基线不含 OneID 独特新增：所有窗口 OneID 与手机号证据同向。
    """
    start = pd.Timestamp("2026-08-28")
    end = pd.Timestamp("2026-09-06")
    X = "310101199001010001"
    Y = "310101199001010002"
    hist = pd.DataFrame([
        ("H1", "DM0", pd.Timestamp("2024-05-01"), pd.Timestamp("2024-06-01"),
         pd.Timestamp("2024-06-01"), P_A, "310101199001011234", O_A),
        ("H2", "DM1", pd.Timestamp("2025-05-20"), pd.NaT, pd.NaT,
         P_B, "310101199201011235", O_B),
        ("H3", "DM1", pd.Timestamp("2025-05-21"), pd.Timestamp("2026-09-15"),
         pd.Timestamp("2026-09-15"), P_D, "310101199301011237", O_D),
        ("H4", "DM0", pd.Timestamp("2024-06-01"), pd.Timestamp("2024-07-01"),
         pd.NaT, P_F, "310101199401011238", O_F),
        ("H5", "DM0", pd.Timestamp("2024-03-01"), pd.Timestamp("2024-04-01"),
         pd.Timestamp("2024-04-01"), P_S, X, O_S),
        ("H6", "DM0", pd.Timestamp("2024-03-02"), pd.Timestamp("2024-04-02"),
         pd.Timestamp("2024-04-02"), P_S, Y, O_S),
    ], columns=COLS)
    window = pd.DataFrame([
        ("W1", "DM2", pd.Timestamp("2026-08-29"), pd.NaT, pd.NaT,
         P_A, "310101199001011234", O_A),
        ("W2", "DM2", pd.Timestamp("2026-08-30"), pd.NaT, pd.NaT,
         P_B, "310101199201011235", O_B),
        ("W3", "DM2", pd.Timestamp("2026-08-31"), pd.NaT, pd.NaT,
         P_C, "310101199501011236", O_C),
        ("W4", "DM2", pd.Timestamp("2026-09-01"), pd.NaT, pd.NaT,
         P_D, "310101199301011237", O_D),
        ("W5", "DM2", pd.Timestamp("2026-09-02"), pd.NaT, pd.NaT,
         P_E, "310101199501011239", None),
        ("W6", "DM2", pd.Timestamp("2026-09-03"), pd.NaT, pd.NaT,
         P_F, "310101199401011238", O_F),
        ("W7", "DM2", pd.Timestamp("2026-09-04"), pd.NaT, pd.NaT,
         P_S, "310101199601011240", O_S),
        ("W8", "DM2", pd.Timestamp("2026-09-05"), pd.NaT, pd.NaT,
         P_G, "310101199701011241", O_G),
    ], columns=COLS)
    df = pd.concat([hist, window], ignore_index=True)
    return df, start, end


def _set_oneid(df, order_number, value):
    out = df.copy()
    out.loc[out["order_number"].eq(order_number), "buyer_one_id"] = value
    return out


def test_registry_entries():
    reg = json.loads((_PRJ_DIR / "operators" / "registry.json").read_text())
    assert "repurchase" in reg["operators"]
    assert "repurchase" in reg["intent_map"]
    assert reg["intent_map"]["repurchase"]["operator"] == "repurchase"


def test_catalog_entry():
    catalog = json.loads((_PRJ_DIR / "operators" / "operator_catalog.json").read_text())
    titles = [e.get("title") for e in catalog]
    assert any("复购" in (t or "") for t in titles)


def test_importable():
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase, run_repurchase_operator
    assert callable(split_repurchase)
    assert callable(run_repurchase_operator)


def test_v3_four_buckets_mutually_exclusive_and_exhaustive():
    """v3：四桶互斥且穷尽，且和等于 target_orders。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(df, start, end, series="DM2")
    assert "error" not in r, r

    b = r["buckets"]
    assert b == {
        "prior_fulfilled": 2,        # W1(P_A), W6(P_F 仅交付)
        "no_prior_history": 4,       # W2(悬置), W3(无历史), W4(PIT 未来兑现), W8(无历史)
        "shared_phone_excluded": 1,  # W7(P_S 共享号码)
        "unknown_identity": 1,       # W5(手机号与 OneID 均缺失)
    }, b

    assert sum(b.values()) == r["report"]["target_orders"] == 8
    assert r["checks"]["buckets_sum_equals_target"] is True
    assert r["checks"]["valid_base_identity"] is True


def test_v3_report_fields_and_identities():
    """v3 必披露字段 + 恒等式 target - excluded == valid_base。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(df, start, end, series="DM2")
    rep = r["report"]
    assert set(rep) == {
        "target_orders", "excluded_shared_phone_orders", "valid_base",
        "repeat_orders", "phone_missing_orders", "oneid_missing_orders",
        "identity_missing_orders", "oneid_added_repeat_orders", "repeat_rate",
    }
    assert rep["target_orders"] == 8
    assert rep["excluded_shared_phone_orders"] == 1
    assert rep["valid_base"] == 7
    assert rep["repeat_orders"] == 2
    assert rep["phone_missing_orders"] == 1
    assert rep["oneid_missing_orders"] == 1
    assert rep["identity_missing_orders"] == 1
    assert rep["oneid_added_repeat_orders"] == 0
    assert rep["valid_base"] == rep["target_orders"] - rep["excluded_shared_phone_orders"]
    assert rep["repeat_rate"] == round(2 / 7, 4)
    assert r["version"] == "v3_phone_oneid_supplement"
    assert r["scope"]["oneid_available"] is True


def test_v3_oneid_supplement_adds_repeat():
    """v3 或逻辑：手机号无历史，但同一 OneID 窗口前已兑现 → 复购。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    # W3 手机号 P_C 无历史；OneID 改为 H1 的 O_A → 由 OneID 补为复购。
    r = split_repurchase(_set_oneid(df, "W3", O_A), start, end, series="DM2")
    assert r["buckets"] == {
        "prior_fulfilled": 3,
        "no_prior_history": 3,
        "shared_phone_excluded": 1,
        "unknown_identity": 1,
    }
    assert r["report"]["oneid_added_repeat_orders"] == 1
    assert r["summary"]["oneid_added"] == 1
    assert r["report"]["repeat_rate"] == round(3 / 7, 4)


def test_v3_phone_repeat_kept_when_oneid_missing():
    """或逻辑：手机号命中已有复购，即使 OneID 缺失也不能被抹掉。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(_set_oneid(df, "W1", None), start, end, series="DM2")
    assert r["buckets"]["prior_fulfilled"] == 2
    assert r["report"]["oneid_added_repeat_orders"] == 0
    assert r["report"]["oneid_missing_orders"] == 2


def test_v3_phone_missing_oneid_prior_is_repeat():
    """手机号缺失但 OneID 有效且命中 → 复购，不再落入 unknown。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(_set_oneid(df, "W5", O_A), start, end, series="DM2")
    assert r["buckets"] == {
        "prior_fulfilled": 3,
        "no_prior_history": 4,
        "shared_phone_excluded": 1,
        "unknown_identity": 0,
    }
    assert r["report"]["phone_missing_orders"] == 1
    assert r["report"]["identity_missing_orders"] == 0
    assert r["report"]["oneid_added_repeat_orders"] == 1


def test_v3_shared_phone_not_rescued_by_oneid():
    """严格口径：共享手机号整号剔除优先，OneID 命中也不能翻案。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(_set_oneid(df, "W7", O_A), start, end, series="DM2")
    assert r["buckets"]["shared_phone_excluded"] == 1
    assert r["buckets"]["prior_fulfilled"] == 2
    assert r["report"]["oneid_added_repeat_orders"] == 0


def test_v3_shared_oneid_not_supplement_evidence():
    """共享 OneID（历史关联两个 owner_identity_no）不作为补充证据。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    # W3 原手机号无历史；改成共享 OneID O_S，不能计复购。
    r = split_repurchase(_set_oneid(df, "W3", O_S), start, end, series="DM2")
    assert r["buckets"]["prior_fulfilled"] == 2
    assert r["buckets"]["no_prior_history"] == 4
    assert r["summary"]["shared_oneids"] >= 1


def test_v3_oneid_requires_prior_fulfilled_pit():
    """OneID 的窗口前历史也须已兑现；窗口后才交付的 H3 不能让 W4 变复购。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    df2 = df.copy()
    df2["buyer_one_id"] = None
    df2.loc[df2["order_number"].eq("W4"), "buyer_one_id"] = O_D
    r = split_repurchase(df2, start, end, series="DM2")
    assert r["buckets"]["prior_fulfilled"] == 2  # 仅 W1/W6 的手机号复购，W4 不算
    assert r["report"]["oneid_added_repeat_orders"] == 0


def test_v3_invalid_phone_with_valid_oneid_not_unknown():
    """手机号无效但 OneID 有效：不再算 unknown（与 v2 定义的重要区别）。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    df.loc[df["order_number"] == "W3", "lead_phone_md5"] = "not-a-hash"
    r = split_repurchase(df, start, end, series="DM2")
    assert r["buckets"]["unknown_identity"] == 1
    assert r["buckets"]["no_prior_history"] == 4
    assert r["report"]["phone_missing_orders"] == 2


def test_v3_missing_oneid_column_degrades_explicitly():
    """未提供 OneID 列：oneid_available=false，明确退化为手机号口径。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(df.drop(columns=["buyer_one_id"]), start, end, series="DM2")
    assert r["scope"]["oneid_available"] is False
    assert r["report"]["oneid_missing_orders"] == 7
    assert r["report"]["oneid_added_repeat_orders"] == 0
    assert r["buckets"]["prior_fulfilled"] == 2


def test_v3_prior_locker_removed():
    """旧宽松 mode=prior_locker 已移除，调用应返回错误。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(df, start, end, series="DM2", mode="prior_locker")
    assert r.get("error") == "invalid_mode"


def test_v3_shared_phone_pit_no_lookahead():
    """共享号码判定严格 PIT：窗口后才出现的第二个身份证不得导致剔除。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    # 给 P_G 增加一条「窗口前锁单但窗口后才兑现」的历史：不应影响共享判定
    future = pd.DataFrame([
        ("F1", "DM0", pd.Timestamp("2026-08-01"), pd.Timestamp("2026-09-01"),
         pd.Timestamp("2026-09-01"), P_G, "310101199901019999", O_G),
    ], columns=COLS)
    df2 = pd.concat([df, future], ignore_index=True)
    r = split_repurchase(df2, start, end, series="DM2")
    assert r["buckets"]["shared_phone_excluded"] == 1  # 仍只有 P_S
    assert r["buckets"]["no_prior_history"] == 4


def test_v3_fulfilled_by_delivery_or_invoice():
    """交付或开票任一发生且早于窗口，即算已完成购车。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(df, start, end, series="DM2")
    # W1 靠开票+交付；W6 的历史只有交付（无开票）→ 仍计复购
    assert r["buckets"]["prior_fulfilled"] == 2


def test_v3_pit_no_lookahead_into_window():
    """PIT：窗口前锁单、窗口后才兑现 → 该窗口下不算复购；更晚窗口再评估才算。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, _ = _window_df()
    r1 = split_repurchase(df, start, pd.Timestamp("2026-09-06"), series="DM2")
    assert r1["buckets"]["prior_fulfilled"] == 2

    late = pd.DataFrame([
        ("W9", "DM2", pd.Timestamp("2026-09-17"), pd.NaT, pd.NaT, P_D,
         "310101199301011237", O_D),
    ], columns=COLS)
    df2 = pd.concat([df, late], ignore_index=True)
    r2 = split_repurchase(df2, pd.Timestamp("2026-09-16"), pd.Timestamp("2026-09-26"),
                          series="DM2")
    assert r2["buckets"]["prior_fulfilled"] == 1  # W9
    assert r2["summary"]["repeat"] == 1


def test_v3_missing_identity_column_errors():
    """缺少手机号列时明确报错（JOIN 应在调用方完成）。"""
    _ensure_shared_operators()
    from operators.repurchase import split_repurchase

    df, start, end = _window_df()
    r = split_repurchase(df.drop(columns=["lead_phone_md5"]), start, end, series="DM2")
    assert r.get("error") == "missing_columns"


def test_run_operator_entrypoint():
    """run_repurchase_operator 通过 ISO 字符串调用，等价 split。"""
    _ensure_shared_operators()
    from operators.repurchase import run_repurchase_operator

    df, start, end = _window_df()
    r = run_repurchase_operator(df, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"),
                                series="DM2")
    assert r["summary"]["repeat"] == 2
    assert r["mode"] == "fulfilled_repurchase"
    assert r["version"] == "v3_phone_oneid_supplement"
    assert r["report"]["valid_base"] == 7
