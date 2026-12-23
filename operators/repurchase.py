"""
复购 / 老车主拆分 — Shared Operator（v3 · 手机号 + OneID 补充，唯一正式口径）

本算子度量的是「同一手机号或同一 OneID 在窗口前已有人完成购车」，即
「同号复购 + 同 OneID 补充」。手机号和 OneID 都是统计身份，不等同于
车主身份（可能被家庭成员共用、门店代填或变更持有者）。
详见 `knowledge/metrics/metric_definitions.md` 的「复购口径 v3」。

窗口内订单必须且只能落入以下**四桶（互斥且穷尽）**：
    prior_fulfilled        —— 手机号窗口前已完成购车，或非共享手机号且同 OneID 窗口前完成购车（复购）✅
    no_prior_history       —— 无已完成购车记录（首购）
    shared_phone_excluded  —— 共享手机号，整号剔除（不计入分母）
    unknown_identity       —— 手机号与 OneID 均缺失/无效（计入分母，不计入分子）

恒等式：
    sum(四桶) == target_orders
    target_orders - shared_phone_excluded == valid_base
    repeat / valid_base == repeat_rate

「窗口前已完成购车」＝ 历史锁单（lock_time < window_start）
且 min(delivery_date, invoice_upload_time) < window_start。

共享手机号：历史中（仅窗口前**已兑现**订单）与 ≥2 个不同 `owner_identity_no`
关联的手机号。**严格 PIT**：判定不得使用任何窗口开始后的信息。

OneID 补充（v3 新增）：
- 默认字段 `buyer_one_id`；非空去空白后作为补充身份。
- 手机号命中 OR （非共享手机号 且 同 OneID 命中窗口前已兑现历史）→ `prior_fulfilled`。
- 共享手机号整号剔除仍优先，OneID 不解除 v2 的共享手机号剔除。
- 同一 OneID 在窗口前已兑现历史中关联 ≥2 个不同 owner_identity_no，视为
  共享 OneID，不作为补充证据（但不影响手机号本身能判定的复购）。
- 若 DataFrame 未提供 OneID 列，则 OneID 全部视为缺失（`oneid_available=false`），
  结果退化为 v2 手机号口径；正式汇报不得把这种结果当成已覆盖 OneID。

订单类型：调用方应传入已过滤为零售（order_type == '用户车'）的 df。
算子不内部读取 order_phone_map.parquet 或 OneID 映射文件——JOIN 由调用方完成并
保证 order_number 唯一。

入口：
    split_repurchase(df, window_start, window_end, series=None)
    run_repurchase_operator(df, window_start, window_end, series=None)
"""

from __future__ import annotations

import pandas as pd

# v3 版本标识；v2 手机号口径保留为历史口径
VERSION = "v3_phone_oneid_supplement"

# v3 仅此一种行为；保留常量以兼容既有 import
MODE_FULFILLED = "fulfilled_repurchase"
VALID_MODES = (MODE_FULFILLED,)

BUCKET_PRIOR_FULFILLED = "prior_fulfilled"
BUCKET_NO_PRIOR_HISTORY = "no_prior_history"
BUCKET_SHARED_EXCLUDED = "shared_phone_excluded"
BUCKET_UNKNOWN_IDENTITY = "unknown_identity"

BUCKETS = (
    BUCKET_PRIOR_FULFILLED,
    BUCKET_NO_PRIOR_HISTORY,
    BUCKET_SHARED_EXCLUDED,
    BUCKET_UNKNOWN_IDENTITY,
)

REQUIRED_IDENTITY_COL = "lead_phone_md5"
ONEID_COL = "buyer_one_id"
OWNER_ID_COL = "owner_identity_no"

_PHONE_HEX_RE = r"[0-9a-f]{32}"
_OWNER_ID_RE = r"\d{17}[\dXx]"


def _coerce_dt(df: pd.DataFrame, cols: list[str]) -> None:
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")


def _norm_phone(series: pd.Series) -> pd.Series:
    """手机号哈希归一：去空白、小写；合法形态为 32 位十六进制，否则置 NA。"""
    s = series.astype("string").str.strip().str.lower()
    valid = s.str.fullmatch(_PHONE_HEX_RE, na=False)
    return s.where(valid, pd.NA)


def _norm_oneid(series: pd.Series) -> pd.Series:
    """OneID 归一：去首尾空白，非空字符串为有效值，否则置 NA。"""
    s = series.astype("string").str.strip()
    return s.where(s.notna() & s.ne(""), pd.NA)


def _norm_owner_id(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip()
    return s.where(s.str.fullmatch(_OWNER_ID_RE, na=False), pd.NA)


def _shared_identity_ids(
    fulfilled_hist: pd.DataFrame,
    identity_col: str,
    owner_id_col: str,
) -> set:
    """窗口前已兑现历史中，关联 ≥2 个不同 owner_identity_no 的身份集合。"""
    if owner_id_col not in fulfilled_hist.columns or fulfilled_hist.empty:
        return set()
    pair = pd.DataFrame(
        {
            "identity": fulfilled_hist[identity_col].values,
            "owner": _norm_owner_id(fulfilled_hist[owner_id_col]).values,
        }
    ).dropna()
    if pair.empty:
        return set()
    per_identity = pair.drop_duplicates().groupby("identity")["owner"].nunique()
    return set(per_identity[per_identity > 1].index)


def split_repurchase(
    df: pd.DataFrame,
    window_start,
    window_end,
    *,
    mode: str = MODE_FULFILLED,
    identity_col: str = REQUIRED_IDENTITY_COL,
    oneid_col: str | None = ONEID_COL,
    lock_col: str = "lock_time",
    delivery_col: str = "delivery_date",
    invoice_col: str = "invoice_upload_time",
    owner_id_col: str = OWNER_ID_COL,
    series: str | None = None,
    series_col: str = "series_group_logic",
    exact_window: bool = False,
) -> dict:
    """复购 / 首购四桶拆分（v3 / 手机号 + OneID 补充）。

    df      —— 订单数据，须含 identity_col（默认 lead_phone_md5）；建议同时含
               oneid_col（默认 buyer_one_id）。调用方负责 JOIN order_phone_map、
               OneID 映射与零售过滤，并保证 order_number 唯一。
    window  —— [window_start, window_end) 左闭右开。exact_window=True 时保留时分秒，历史兑现截止同步使用该时刻。
    series  —— 若指定，仅把该 series_group_logic 的订单作为「窗口订单」评估；
               历史不按 series 过滤（老车主可能来自任何既往代际）。
    """
    if df is None or df.empty:
        return {"n": 0, "error": "no_data", "message": "无可用数据。"}
    if mode not in VALID_MODES:
        return {
            "error": "invalid_mode",
            "message": f"v3 仅支持 mode={VALID_MODES}（prior_locker 已移除），收到: {mode}",
        }

    work = df.copy()
    _coerce_dt(work, [lock_col, delivery_col, invoice_col])

    if lock_col not in work.columns or identity_col not in work.columns:
        return {
            "error": "missing_columns",
            "message": f"缺少必需列: {lock_col} 或 {identity_col}"
                       f"（phone JOIN 应在上游调用方完成）",
        }

    start, end = pd.Timestamp(window_start), pd.Timestamp(window_end)
    if not exact_window:
        start, end = start.normalize(), end.normalize()
    if end <= start:
        return {"error": "invalid_window", "message": "window_end 必须晚于 window_start"}

    work["__phone"] = _norm_phone(work[identity_col])
    oneid_available = oneid_col is not None and oneid_col in work.columns
    if oneid_available:
        work["__oneid"] = _norm_oneid(work[oneid_col])
    else:
        work["__oneid"] = pd.Series(pd.NA, index=work.index, dtype="string")

    # ---- 目标窗口订单 ----
    target = work[work[lock_col].notna()
                  & (work[lock_col] >= start) & (work[lock_col] < end)].copy()
    if series is not None and series_col in target.columns:
        target = target[target[series_col].astype(str).eq(str(series))]
    target = target.drop_duplicates(subset=["order_number"])
    n = int(len(target))

    # ---- 窗口前历史（任意代际，不做 series 过滤）----
    hist = work[work[lock_col].notna() & (work[lock_col] < start)].copy()
    hist_at = hist[[delivery_col, invoice_col]].min(axis=1)
    fulfilled_hist = hist[hist_at.notna() & (hist_at < start)]

    # 已完成购车的手机号 / OneID
    repeat_phones = set(fulfilled_hist["__phone"].dropna().unique())
    repeat_oneids = set(fulfilled_hist["__oneid"].dropna().unique())

    # 共享手机号 / 共享 OneID（严格 PIT：仅用窗口前已兑现历史判定）
    shared_phones = _shared_identity_ids(
        fulfilled_hist, "__phone", owner_id_col
    )
    shared_oneids = _shared_identity_ids(
        fulfilled_hist, "__oneid", owner_id_col
    )

    # ---- 四桶（互斥且穷尽）：v3 = phone OR (not shared phone AND oneid) ----
    ph = target["__phone"]
    oid = target["__oneid"]
    is_shared = ph.isin(shared_phones)
    is_unknown = ph.isna() & oid.isna()
    phone_prior = ph.isin(repeat_phones) & ph.notna()
    oneid_prior = oid.isin(repeat_oneids) & ~oid.isin(shared_oneids) & oid.notna()
    is_repeat = ~is_shared & (phone_prior | oneid_prior)
    is_first = ~is_shared & ~is_unknown & ~is_repeat

    n_prior_fulfilled = int(is_repeat.sum())
    n_no_prior = int(is_first.sum())
    n_shared = int(is_shared.sum())
    n_unknown = int(is_unknown.sum())
    n_phone_missing = int((~is_shared & ph.isna()).sum())
    n_oneid_missing = int((~is_shared & oid.isna()).sum())
    n_phone_baseline_repeat = int((phone_prior & ~is_shared).sum())
    n_oneid_added = n_prior_fulfilled - n_phone_baseline_repeat

    valid_base = n - n_shared
    repeat_rate = round(n_prior_fulfilled / valid_base, 4) if valid_base else None
    known = n_prior_fulfilled + n_no_prior + n_unknown

    return {
        "type": "repurchase",
        "version": VERSION,
        "mode": mode,
        "window_start": start.isoformat() if exact_window and start != start.normalize() else start.strftime("%Y-%m-%d"),
        "window_end": end.isoformat() if exact_window and end != end.normalize() else end.strftime("%Y-%m-%d"),
        "series": series,
        "scope": {
            "identity_col": identity_col,
            "oneid_col": oneid_col,
            "oneid_available": oneid_available,
            "identity_semantics": "手机号 / OneID 统计身份（同号复购 + 同 OneID 补充），不等同于车主身份",
            "oneid_supplement_rule": "prior_fulfilled = phone_prior OR (NOT shared_phone AND oneid_prior)",
            "oneid_shared_rule": "窗口前已兑现历史中与 ≥2 个不同 owner_identity_no 关联的 OneID 不作为补充证据",
            "fulfilled_by": [delivery_col, invoice_col],
            "history_cutoff": "lock_time < window_start；兑现事件亦须早于 window_start",
            "shared_phone_rule": "窗口前已兑现历史中与 ≥2 个不同 owner_identity_no "
                                 "关联的手机号整号剔除",
            "shared_phone_pit": "仅使用 window_start 之前已兑现的历史判定，不使用未来信息",
            "bucket_definition":
                "互斥且穷尽：prior_fulfilled / no_prior_history / "
                "shared_phone_excluded / unknown_identity",
        },
        "buckets": {
            BUCKET_PRIOR_FULFILLED: n_prior_fulfilled,
            BUCKET_NO_PRIOR_HISTORY: n_no_prior,
            BUCKET_SHARED_EXCLUDED: n_shared,
            BUCKET_UNKNOWN_IDENTITY: n_unknown,
        },
        # v3 必披露字段：保留 v2 的 6 项，并补 OneID 覆盖与增量
        "report": {
            "target_orders": n,
            "excluded_shared_phone_orders": n_shared,
            "valid_base": valid_base,
            "repeat_orders": n_prior_fulfilled,
            "phone_missing_orders": n_phone_missing,
            "oneid_missing_orders": n_oneid_missing,
            "identity_missing_orders": n_unknown,
            "oneid_added_repeat_orders": n_oneid_added,
            "repeat_rate": repeat_rate,
        },
        "summary": {
            "n": n,
            "repeat": n_prior_fulfilled,
            "suspended": 0,  # v3 不细分退订/悬置
            "first": n_no_prior,
            "unknown": n_unknown,
            "known": known,
            "repeat_rate": repeat_rate,
            "known_pct": round((1 - n_unknown / n) * 100, 1) if n else 0.0,
            "valid_base": valid_base,
            "excluded_shared": n_shared,
            "shared_phones": len(shared_phones),
            "shared_oneids": len(shared_oneids),
            "oneid_added": n_oneid_added,
        },
        "checks": {
            "buckets_sum_equals_target":
                (n_prior_fulfilled + n_no_prior + n_shared + n_unknown) == n,
            "valid_base_identity": (n - n_shared) == valid_base,
        },
    }


def run_repurchase_operator(
    df: pd.DataFrame,
    window_start: str,
    window_end: str,
    *,
    mode: str = MODE_FULFILLED,
    oneid_col: str | None = ONEID_COL,
    series: str | None = None,
    series_col: str = "series_group_logic",
    exact_window: bool = False,
) -> dict:
    """算子层入口（registry 调用）。window_start/end 传 ISO 日期字符串。"""
    try:
        start, end = pd.Timestamp(window_start), pd.Timestamp(window_end)
    except Exception:
        return {"type": "repurchase", "error": "invalid_window",
                "message": f"window 格式错误: {window_start} ~ {window_end}"}
    return split_repurchase(
        df, start, end, mode=mode, oneid_col=oneid_col, series=series,
        series_col=series_col, exact_window=exact_window,
    )
