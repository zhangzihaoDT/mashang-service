#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""竞争 PK 正反向排名数据校验（只读）。

校验对象：`dataset/competition_pk_weekly.csv`（data_path.md 登记键「正反向对比」）。
该数据为外部 BI 周度手工导出，登记在 `dataset/updater/dataset_registry.py`（step_id=manual），
不参与 data-refresh；本脚本补它缺的深检：

  1. 表结构：7 列齐备、`series` 非空
  2. 数值口径：`PK次数` 去千分位后可解析且 > 0；正/反向排名为 >= 1 的整数
  3. 周标签：全角 `～` / 半角 `~` / 空格 / 缺年份（`2026-10-06～10-12`）统一解析为周起止日
  4. 重复键：`(series, 周起始日, 车系)` —— 数值冲突记 error，完全重复记 warning
  5. 周连续性：同一 series 相邻周起始日应相差 7 天；断档逐周列出
  6. 完整度：单个 series-周记录数低于 `--min-rows-per-week` 时告警（榜单截断）
  7. 新鲜度：最新周结束日距今超过 `--stale-days` 时告警

用法：
  python workspace/utility_scripts/validate_competition_pk.py
  python workspace/utility_scripts/validate_competition_pk.py --format json
  python workspace/utility_scripts/validate_competition_pk.py --as-of 2026-12-11 --stale-days 14
  python workspace/utility_scripts/validate_competition_pk.py --series LS6 --strict

退出码：0 = 无 error（warning 不影响）；1 = 存在 error 或 --strict 下存在 warning；2 = 文件缺失/不可读。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WS = _REPO_ROOT / "workspace"
if str(_WS) not in sys.path:
    sys.path.insert(0, str(_WS))

DEFAULT_CSV = _REPO_ROOT / "dataset" / "competition_pk_weekly.csv"
REQUIRED_COLUMNS = ("Week", "车系", "品牌", "PK次数", "PK正向排名", "PK反向排名", "series")
_WEEK_SEPARATORS = ("~", "～", "—", "–", "－")
_DETAIL_LIMIT = 20


# --------------------------------------------------------------------------- load


def _read_csv(path: Path) -> pd.DataFrame:
    last: Exception | None = None
    for enc in ("utf-8-sig", "utf-16", "gb18030", "gbk"):
        try:
            return pd.read_csv(path, encoding=enc)
        except Exception as exc:  # noqa: BLE001 - 逐编码回退
            last = exc
    raise RuntimeError(f"读取 CSV 失败: {path} (last_error={type(last).__name__}: {last})")


def _default_csv() -> Path:
    """优先走 data_path.md 登记（验证登记可用），回退到约定文件名。"""
    try:
        from utils.paths import resolve_data_path

        resolved = resolve_data_path("正反向对比")
        if resolved is not None:
            return resolved
    except Exception:  # noqa: BLE001 - 登记异常不应阻断校验
        pass
    return DEFAULT_CSV


# ---------------------------------------------------------------------- normalize


def parse_week(raw: object) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """解析周区间标签 → (周起始日, 周结束日)。

    兼容：``2026-10-26 ~ 2026-11-01`` / ``2026-10-06～10-12`` / 单个日期（视为 7 天周）。
    右侧缺年份时继承左侧年份，并处理跨年（``2025-12-29～01-04``）。
    """
    text = str(raw).strip()
    for sep in _WEEK_SEPARATORS:
        text = text.replace(sep, "~")
    text = re.sub(r"\s+", "", text)
    if not text or text.lower() in {"nan", "none"}:
        return None
    if "~" not in text:
        start = pd.to_datetime(text, errors="coerce")
        if pd.isna(start):
            return None
        return start, start + pd.Timedelta(days=6)
    left, right = (part.strip() for part in text.split("~", 1))
    start = pd.to_datetime(left, errors="coerce")
    if pd.isna(start):
        return None
    if re.fullmatch(r"\d{1,2}-\d{1,2}", right):
        # 右侧缺年份：继承左侧年份，跨年（2025-12-29～01-04）时顺延一年
        end = pd.to_datetime(f"{start.year}-{right}", errors="coerce")
        if pd.isna(end) or end < start:
            end = pd.to_datetime(f"{start.year + 1}-{right}", errors="coerce")
    else:
        end = pd.to_datetime(right, errors="coerce")
    if pd.isna(end):
        return None
    return start, end


def _to_number(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.replace("，", "", regex=False).str.strip(),
        errors="coerce",
    )


def normalize(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    """派生标准列；返回 (frame, warnings, errors)。"""
    warnings: list[str] = []
    errors: list[str] = []
    df = frame.copy()

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        errors.append(f"缺少必需列: {missing}（实际列: {list(df.columns)}）")
        return df, warnings, errors
    extra = [c for c in df.columns if c not in REQUIRED_COLUMNS]
    if extra:
        warnings.append(f"存在未登记列: {extra}（分析脚本不依赖，确认是否口径扩展）")

    df["series"] = df["series"].astype("string").str.strip().str.upper()
    blank_series = int(df["series"].isna().sum() + (df["series"] == "").sum())
    if blank_series:
        errors.append(f"series 为空的行: {blank_series}")

    df["车系"] = df["车系"].astype("string").str.strip()
    blank_model = int(df["车系"].isna().sum() + (df["车系"] == "").sum())
    if blank_model:
        errors.append(f"车系（竞品）为空的行: {blank_model}")

    parsed = df["Week"].map(parse_week)
    bad_week = parsed.isna()
    if bad_week.any():
        samples = df.loc[bad_week, "Week"].astype(str).head(5).tolist()
        errors.append(f"Week 无法解析: {int(bad_week.sum())} 行，样例 {samples}")
    df["week_start"] = parsed.map(lambda x: x[0] if x else pd.NaT)
    df["week_end"] = parsed.map(lambda x: x[1] if x else pd.NaT)

    lengths = (df["week_end"] - df["week_start"]).dt.days
    off_length = df[lengths.notna() & (lengths != 6)]
    if len(off_length):
        samples = off_length["Week"].astype(str).head(3).tolist()
        warnings.append(f"周区间长度不是 6 天（含首尾）: {len(off_length)} 行，样例 {samples}")

    df["pk_count"] = _to_number(df["PK次数"])
    bad_pk = df["pk_count"].isna()
    if bad_pk.any():
        samples = df.loc[bad_pk, "PK次数"].astype(str).head(5).tolist()
        errors.append(f"PK次数 无法解析为数值: {int(bad_pk.sum())} 行，样例 {samples}")
    non_positive = (df["pk_count"] <= 0).fillna(False)
    if non_positive.any():
        warnings.append(f"PK次数 <= 0: {int(non_positive.sum())} 行（确认是否为真实 0 与导出占位）")

    for col, alias in (("PK正向排名", "pos_rank"), ("PK反向排名", "neg_rank")):
        df[alias] = _to_number(df[col])
        bad = df[alias].isna()
        if bad.any():
            samples = df.loc[bad, col].astype(str).head(5).tolist()
            errors.append(f"{col} 无法解析为数值: {int(bad.sum())} 行，样例 {samples}")
        below_one = (df[alias] < 1).fillna(False)
        if below_one.any():
            errors.append(f"{col} < 1: {int(below_one.sum())} 行（排名应 >= 1）")
        non_int = (df[alias] % 1 != 0).fillna(False)
        if non_int.any():
            warnings.append(f"{col} 存在非整数: {int(non_int.sum())} 行")

    return df, warnings, errors


# ------------------------------------------------------------------------- analyze


def _pairs(missing: list[pd.Timestamp]) -> list[tuple[str, str]]:
    """把缺失周压缩成连续区间列表。"""
    if not missing:
        return []
    out: list[tuple[str, str]] = []
    start = prev = missing[0]
    for ts in missing[1:]:
        if (ts - prev).days == 7:
            prev = ts
            continue
        out.append((start.date().isoformat(), prev.date().isoformat()))
        start = prev = ts
    out.append((start.date().isoformat(), prev.date().isoformat()))
    return out


def analyze(
    frame: pd.DataFrame,
    *,
    as_of: date,
    stale_days: int,
    min_rows_per_week: int,
    series_filter: list[str] | None = None,
) -> dict:
    df, warnings, errors = normalize(frame)
    if errors and any("缺少必需列" in e for e in errors):
        return {
            "status": "error",
            "rows": int(len(frame)),
            "warnings": warnings,
            "errors": errors,
            "result": {},
        }

    if series_filter:
        wanted = {s.upper() for s in series_filter}
        df = df[df["series"].isin(wanted)]
        if df.empty:
            errors.append(f"所选车系 {sorted(wanted)} 在数据中不存在")

    valid = df.dropna(subset=["week_start"]).copy()

    # --- 重复键（内容不同 → error；完全重复 → warning）
    keys = ["series", "week_start", "车系"]
    dup_conflicts: list[dict] = []
    dup_identical = 0
    for key, group in valid.groupby(keys, dropna=False):
        if len(group) < 2:
            continue
        comparing = group[["pk_count", "pos_rank", "neg_rank"]].astype(object)
        if comparing.nunique(dropna=False).max() > 1:
            dup_conflicts.append(
                {
                    "series": key[0],
                    "week": pd.Timestamp(key[1]).date().isoformat(),
                    "车系": key[2],
                    "rows": group[["PK次数", "PK正向排名", "PK反向排名"]].to_dict("records"),
                }
            )
        else:
            dup_identical += 1
    if dup_conflicts:
        errors.append(
            f"同一 (series, 周, 车系) 出现数值冲突的重复行: {len(dup_conflicts)} 组，"
            "PK次数 汇总会重复累加，需确认保留哪条"
        )
    if dup_identical:
        warnings.append(f"完全重复行: {dup_identical} 组（去重后不影响数值）")

    # --- 周标签一致性
    label_conflicts: list[dict] = []
    for (series, start), group in valid.groupby(["series", "week_start"]):
        labels = sorted(group["Week"].astype(str).unique())
        if len(labels) > 1:
            label_conflicts.append(
                {"series": series, "week": pd.Timestamp(start).date().isoformat(), "labels": labels}
            )
    if label_conflicts:
        warnings.append(
            f"同一周存在多种标签写法: {len(label_conflicts)} 处（脚本已归一化，人工核对导出模板）"
        )

    # --- 周连续性与车系覆盖
    series_stats: list[dict] = []
    missing_weeks: list[dict] = []
    all_starts: set[pd.Timestamp] = set()
    for series, group in valid.groupby("series"):
        starts = sorted(group["week_start"].unique())
        all_starts.update(starts)
        gaps: list[pd.Timestamp] = []
        for prev, cur in zip(starts, starts[1:]):
            step = (pd.Timestamp(cur) - pd.Timestamp(prev)).days
            if step <= 8:
                # 6/7/8 天为正常周步长或跨周边界不齐（如 02-22~03-01），不算断档
                continue
            cursor = pd.Timestamp(prev) + pd.Timedelta(days=7)
            while (pd.Timestamp(cur) - cursor).days >= 7:
                gaps.append(cursor)
                cursor += pd.Timedelta(days=7)
        if gaps:
            missing_weeks.append(
                {
                    "series": series,
                    "between": [
                        pd.Timestamp(starts[0]).date().isoformat(),
                        pd.Timestamp(starts[-1]).date().isoformat(),
                    ],
                    "count": len(gaps),
                    "missing": [ts.date().isoformat() for ts in gaps],
                }
            )
        series_stats.append(
            {
                "series": series,
                "rows": int(len(group)),
                "weeks": len(starts),
                "first_week": pd.Timestamp(starts[0]).date().isoformat() if starts else None,
                "last_week": pd.Timestamp(starts[-1]).date().isoformat() if starts else None,
                "max_pk": int(group["pk_count"].max()) if group["pk_count"].notna().any() else None,
            }
        )
    if missing_weeks:
        total = sum(item["count"] for item in missing_weeks)
        errors_or_warnings = f"周断档: 共 {total} 个周缺失（按 7 天步长推断）"
        warnings.append(errors_or_warnings)

    # --- 单周榜单截断
    short_weeks: list[dict] = []
    counts = valid.groupby(["series", "week_start"]).size()
    for (series, start), n in counts.items():
        if n < min_rows_per_week:
            short_weeks.append(
                {"series": series, "week": pd.Timestamp(start).date().isoformat(), "rows": int(n)}
            )
    if short_weeks:
        warnings.append(
            f"单周竞品记录数 < {min_rows_per_week}: {len(short_weeks)} 个 series-周（榜单可能被截断）"
        )

    # --- 新鲜度
    last_week_end = valid["week_end"].max()
    as_of_ts = pd.Timestamp(as_of)
    stale_days_actual = int((as_of_ts - pd.Timestamp(last_week_end)).days) if pd.notna(last_week_end) else None
    is_stale = stale_days_actual is not None and stale_days_actual > stale_days
    if is_stale:
        warnings.append(
            f"数据陈旧: 最新周结束 {pd.Timestamp(last_week_end).date()}，距基准日 {as_of} 已 "
            f"{stale_days_actual} 天（门槛 {stale_days} 天）；PK 结论需标注截止周"
        )

    status = "error" if errors else ("partial_success" if warnings else "success")
    return {
        "status": status,
        "rows": int(len(frame)),
        "result": {
            "rows_checked": int(len(valid)),
            "series_count": int(valid["series"].nunique()),
            "weeks": len(all_starts),
            "first_week": min(all_starts).date().isoformat() if all_starts else None,
            "last_week": max(all_starts).date().isoformat() if all_starts else None,
            "last_week_end": pd.Timestamp(last_week_end).date().isoformat() if pd.notna(last_week_end) else None,
            "as_of": as_of.isoformat(),
            "stale_days": stale_days_actual,
            "stale_days_threshold": stale_days,
            "is_stale": bool(is_stale),
            "series": sorted(series_stats, key=lambda x: x["series"]),
            "checks": {
                "duplicate_conflicts": len(dup_conflicts),
                "duplicate_identical": dup_identical,
                "week_label_conflicts": len(label_conflicts),
                "missing_weeks": sum(item["count"] for item in missing_weeks),
                "short_weeks": len(short_weeks),
            },
            "duplicates": dup_conflicts,
            "week_label_conflicts": label_conflicts,
            "missing_weeks": missing_weeks,
            "short_weeks": short_weeks,
        },
        "warnings": warnings,
        "errors": errors,
    }


# -------------------------------------------------------------------------- render


def _clip(items: list, limit: int = _DETAIL_LIMIT) -> str:
    if not items:
        return ""
    shown = "\n".join(f"    - {item}" for item in items[:limit])
    hidden = len(items) - limit
    return shown + (f"\n    … 其余 {hidden} 项省略" if hidden > 0 else "")


def render_terminal(report: dict) -> str:
    result = report.get("result") or {}
    scope = report.get("scope") or {}
    checks = result.get("checks") or {}
    lines = ["[Summary]"]
    if result:
        lines.append(
            f"  {result.get('series_count')} 个车系 / {result.get('weeks')} 周 / "
            f"{report.get('rows'):,} 行；{result.get('first_week')} → {result.get('last_week')}；"
            f"{len(report['errors'])} error / {len(report['warnings'])} warning"
        )
    else:
        lines.append(f"  校验未能执行：{len(report['errors'])} error")

    lines += ["", "[Scope]", f"  数据源: {scope.get('data_source')}", f"  基准日: {scope.get('as_of')}"]
    lines.append(f"  新鲜度门槛: 最新周结束日 + {scope.get('stale_days_threshold')} 天")
    lines.append(f"  单周最少竞品数: {scope.get('min_rows_per_week')}")
    if scope.get("series"):
        lines.append(f"  车系过滤: {', '.join(scope['series'])}")

    if result.get("series"):
        lines += ["", "[Result] 车系覆盖", "  series  周数  行数  首周        末周        单周最大PK"]
        for item in result["series"]:
            lines.append(
                f"  {item['series']:<7}{item['weeks']:>4}{item['rows']:>6}  "
                f"{item['first_week']}  {item['last_week']}  {item['max_pk']}"
            )
        lines += [
            "",
            "  质量计数: "
            f"重复冲突 {checks.get('duplicate_conflicts', 0)} / 完全重复 {checks.get('duplicate_identical', 0)} / "
            f"标签不一致 {checks.get('week_label_conflicts', 0)} / 周断档 {checks.get('missing_weeks', 0)} / "
            f"截断周 {checks.get('short_weeks', 0)}",
        ]
        lines.append(
            f"  新鲜度: 最新周结束 {result.get('last_week_end')}，距今 {result.get('stale_days')} 天"
            f"（{'陈旧' if result.get('is_stale') else '在门槛内'}）"
        )

    if report["errors"]:
        lines += ["", "[Error]", _clip(report["errors"])]
    if report["warnings"]:
        lines += ["", "[Warning]", _clip(report["warnings"])]

    dup_rows = [
        f"{d['series']} {d['week']} {d['车系']}: "
        + " | ".join(
            f"PK={r['PK次数']} 正={r['PK正向排名']} 反={r['PK反向排名']}" for r in d["rows"]
        )
        for d in (result.get("duplicates") or [])
    ]
    if dup_rows:
        lines += ["", "[重复冲突明细]", _clip(dup_rows)]

    gaps = [
        f"{g['series']} 缺 {g['count']} 周: {', '.join(g['missing'])}"
        for g in (result.get("missing_weeks") or [])
    ]
    if gaps:
        lines += ["", "[周断档]", _clip(gaps)]

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="竞争 PK 正反向排名数据校验（只读）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--csv", type=Path, default=None, help="覆盖数据文件路径（默认走 data_path.md 登记）")
    parser.add_argument("--as-of", default=None, help="新鲜度基准日 YYYY-MM-DD，默认今天")
    parser.add_argument("--stale-days", type=int, default=14, help="最新周结束日允许的滞后天数，默认 14")
    parser.add_argument("--min-rows-per-week", type=int, default=5, help="单周最少竞品记录数，默认 5")
    parser.add_argument("--series", nargs="+", default=None, help="仅校验指定车系（如 LS6 LS8）")
    parser.add_argument("--format", choices=("terminal", "json"), default="terminal")
    parser.add_argument("--json", action="store_true", help="等价于 --format json")
    parser.add_argument("--strict", action="store_true", help="warning 也视为失败（退出码 1）")
    args = parser.parse_args(argv)

    as_of_arg = args.as_of
    if as_of_arg:
        try:
            as_of = pd.Timestamp(as_of_arg).date()
        except (ValueError, TypeError):
            parser.error(f"--as-of 不是合法日期: {as_of_arg!r}")
    else:
        as_of = date.today()
    path = args.csv or _default_csv()
    fmt = "json" if args.json else args.format

    report: dict = {
        "status": "error",
        "script": "workspace/utility_scripts/validate_competition_pk.py",
        "scope": {
            "data_source": str(path),
            "as_of": as_of.isoformat(),
            "stale_days_threshold": args.stale_days,
            "min_rows_per_week": args.min_rows_per_week,
            "series": [s.upper() for s in (args.series or [])] or None,
            "registry_key": "正反向对比",
        },
        "result": {},
        "warnings": [],
        "errors": [],
    }

    if not path.exists():
        report["errors"].append(f"数据文件不存在: {path}")
        if fmt == "json":
            print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        else:
            print(render_terminal(report))
        return 2

    try:
        frame = _read_csv(path)
    except Exception as exc:  # noqa: BLE001 - 读取失败按数据问题上报
        report["errors"].append(f"读取失败: {type(exc).__name__}: {exc}")
        if fmt == "json":
            print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        else:
            print(render_terminal(report))
        return 2

    report.update(
        analyze(
            frame,
            as_of=as_of,
            stale_days=args.stale_days,
            min_rows_per_week=args.min_rows_per_week,
            series_filter=args.series,
        )
    )

    if fmt == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    else:
        print(render_terminal(report))

    if report["errors"]:
        return 1
    if args.strict and report["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
