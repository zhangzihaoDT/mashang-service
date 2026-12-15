"""Store identity, roster matching and rankings within a dealer group."""
from __future__ import annotations

from typing import Any


def _norm(s: Any) -> str:
    import re
    return re.sub(r"[\s（）()]+", "", str(s or ""))


def _longest_common_substring(a: str, b: str) -> int:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


def _zhuli_count(df) -> int:
    return int(df["域账号"].nunique())


def resolve_zhuli(store_name: str, info: dict | None, zhuli) -> dict:
    """解析门店的近期主理：独立主理 / 无独立主理（回落关联车城店）。

    返回 {own: bool, count: int|None, store_kind: str, parent_store: str|None,
          parent_count: int|None}
    """
    empty = {"own": False, "count": None, "store_kind": "", "parent_store": None, "parent_count": None}
    if zhuli is None or zhuli.empty:
        return dict(empty)
    if "在职状态" in zhuli.columns:
        zhuli = zhuli[zhuli["在职状态"] == "在职"]

    name = _norm(store_name)
    z = zhuli.assign(_n=zhuli["门店"].map(_norm))
    # 1) 直接命中（简称/全名互为子串）
    hit = z[z["_n"].map(lambda s: bool(s) and (s in name or name in s))]
    if not hit.empty:
        matched = hit.iloc[0]["门店"]
        sub = z[z["门店"] == matched]
        return {
            "own": True,
            "count": _zhuli_count(sub),
            "store_kind": str(sub.iloc[0].get("门店类型", "") or ""),
            "parent_store": None,
            "parent_count": None,
        }

    # 2) 无独立主理 → 回落同主体同城市的「车城店」
    if not info:
        return dict(empty)
    bloc = info.get("bloc_name") or ""
    city = (info.get("city_name") or "").replace("市", "")
    cand = z[z["经销商主体"] == bloc]
    if city:
        same = cand[cand["城市"].str.replace("市", "", regex=False) == city]
        cand = same if not same.empty else cand
    cand = cand[cand["门店类型"] == "车城店"]
    if cand.empty:
        return dict(empty)
    target = info.get("dealer_name_fc") or store_name
    scored = cand.assign(_s=cand["门店"].map(lambda s: _longest_common_substring(target, s)))
    parent = scored.sort_values("_s", ascending=False).iloc[0]
    pname = parent["门店"]
    psub = z[z["门店"] == pname]
    return {
        "own": False,
        "count": None,
        "store_kind": "",
        "parent_store": str(pname),
        "parent_count": _zhuli_count(psub),
    }


def match_order_store(store_name: str, info: dict | None, order_store_names: list[str],
                      parent_store: str | None = None) -> tuple[str | None, bool]:
    """把门店匹配到订单侧 store_name；匹配不到时回落关联车城店。

    返回 (order_store_name, is_fallback)。
    """
    cands = [store_name, (info or {}).get("dealer_name_fc") or ""]
    for c in cands:
        cn = _norm(c)
        if not cn:
            continue
        best, best_len = None, 0
        for n in order_store_names:
            nn = _norm(n)
            if cn in nn or nn in cn:
                if len(nn) > best_len:
                    best, best_len = n, len(nn)
        if best:
            return best, False
    if parent_store:
        pn = _norm(parent_store)
        for n in order_store_names:
            if pn and (pn in _norm(n) or _norm(n) in pn):
                return n, True
    return None, False


def _bloc_rank(values: dict[str, int], target: str, target_count: int,
               n_stores: int | None = None) -> tuple[int, int]:
    """返回 (排名, 分母)。

    分母统一为「该主体全部在营门店数」(n_stores)；排名 = 1 + 数值高于本店的门店数
    （窗口内无数据的门店按 0 计，不额外占位）。
    """
    rank = 1 + sum(1 for v in values.values() if v > target_count)
    n = int(n_stores) if n_stores else max(len(values), rank)
    return rank, n


def _level(rank: int, n: int) -> str:
    if n <= 1:
        return "—"
    p = 1 - (rank - 1) / (n - 1)
    if p >= 0.75:
        return "头部"
    if p >= 0.25:
        return "中位"
    return "尾部"
