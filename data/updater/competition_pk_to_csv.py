#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""竞争 PK 正反向排名：飞书多维表格 → 本地 CSV 同步。

数据源（手工维护的飞书 Base，只读）：
    https://r4i0myjr3j.feishu.cn/base/BkeHbtbZHa9HyrsYFzRcXgFln0b
    表「竞争PK（正反向排名）」  table_id=tblzp6ml2tfTwGKo

约定：
    - 本脚本对飞书**只读**，只写本地 `data/production/competition_pk_weekly.csv`
    - 该数据集在 registry 中为 `step_id="manual"`，不参与 `make allupdate`；
      需要刷新时单独运行本脚本
    - 写入默认 CSV 成功后更新运行登记表 `data/production/dataset_registry.json`
    - 字段原样镜像（`PK次数` 在源表是文本，保留千分位；`series`/`Week`/`车系` 为文本）
    - 行序稳定：series → 周起始日 → PK次数降序 → 车系

安全阀：
    - 远端返回 0 行 → 中止，不覆盖本地
    - 行数跌幅超过 `--max-drop-pct`（默认 20%）→ 中止，需 `--force`
    - 先 `--dry-run` 看差异，再正式写

配置（均可选，默认已填当前表）：
    COMPETITION_PK_APP_TOKEN / COMPETITION_PK_TABLE_ID
    FEISHU_APP_ID / FEISHU_APP_SECRET（或 COMPETITION_PK_APP_ID / _APP_SECRET）

用法：
    python data/updater/competition_pk_to_csv.py --dry-run
    python data/updater/competition_pk_to_csv.py
    python data/updater/competition_pk_to_csv.py --dry-run --format json

写盘后按需深检：
    python data/contracts/validate_competition_pk.py --strict
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = REPO_ROOT / "data/production"
OUTPUT_CSV = DATASET_DIR / "competition_pk_weekly.csv"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.contracts.dataset_registry import (  # noqa: E402
    REGISTRY_SNAPSHOT_PATH,
    write_registry_snapshot,
)
from connectors.feishu.auth import api_base as feishu_api_base, tenant_access_token  # noqa: E402

DEFAULT_APP_TOKEN = "BkeHbtbZHa9HyrsYFzRcXgFln0b"
DEFAULT_TABLE_ID = "tblzp6ml2tfTwGKo"
DEFAULT_API_BASE = "https://open.feishu.cn/open-apis"
PAGE_SIZE = 500

COLUMNS = ["Week", "车系", "品牌", "PK次数", "PK正向排名", "PK反向排名", "series"]
REQUIRED_FIELDS = COLUMNS


# ----------------------------------------------------------------------------- env


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key, val = key.strip(), val.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


def _config() -> dict:
    app_id = os.getenv("COMPETITION_PK_APP_ID") or os.getenv("FEISHU_APP_ID") or ""
    app_secret = os.getenv("COMPETITION_PK_APP_SECRET") or os.getenv("FEISHU_APP_SECRET") or ""
    return {
        "app_token": os.getenv("COMPETITION_PK_APP_TOKEN") or DEFAULT_APP_TOKEN,
        "table_id": os.getenv("COMPETITION_PK_TABLE_ID") or DEFAULT_TABLE_ID,
        "app_id": app_id,
        "app_secret": app_secret,
        "api_base": (os.getenv("FEISHU_API_BASE") or DEFAULT_API_BASE).rstrip("/"),
    }


# --------------------------------------------------------------------------- fetch


def _tenant_token(cfg: dict, timeout: float) -> str:
    if not cfg["app_id"] or not cfg["app_secret"]:
        raise RuntimeError("缺少 FEISHU_APP_ID / FEISHU_APP_SECRET（或 COMPETITION_PK_APP_ID/_APP_SECRET）")
    return tenant_access_token(cfg["app_id"], cfg["app_secret"], timeout=timeout)


def fetch_records(*, cfg: dict, timeout: float = 30.0) -> list[dict]:
    """分页拉取全表记录（只读）。"""
    token = _tenant_token(cfg, timeout)
    headers = {"Authorization": f"Bearer {token}"}
    url = (
        f"{feishu_api_base(cfg['api_base'])}/bitable/v1/apps/"
        f"{cfg['app_token']}/tables/{cfg['table_id']}/records"
    )
    out: list[dict] = []
    page_token = ""
    while True:
        params = {"page_size": PAGE_SIZE}
        if page_token:
            params["page_token"] = page_token
        resp = httpx.get(url, headers=headers, params=params, timeout=timeout)
        body = resp.json() if resp.content else {}
        if int(body.get("code", -1)) != 0:
            raise RuntimeError(
                f"读取记录失败: http={resp.status_code} code={body.get('code')} msg={body.get('msg')}"
            )
        data = body.get("data", {})
        out.extend(data.get("items", []))
        if not data.get("has_more"):
            break
        page_token = data.get("page_token") or ""
        if not page_token:
            raise RuntimeError("has_more=true 但未返回 page_token")
    return out


# ----------------------------------------------------------------------- transform


def flatten_value(value: object) -> str:
    """飞书字段 → 文本。文本字段是 [{"text": ...}]，数字可能是 int/float。"""
    if value is None:
        return ""
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict):
                parts.append(str(item.get("text", item.get("name", ""))))
            else:
                parts.append(str(item))
        return "".join(parts).strip()
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or "").strip()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _week_start(text: str) -> pd.Timestamp:
    raw = str(text).replace("～", "~").replace("—", "~").replace("–", "~").replace(" ", "")
    head = raw.split("~", 1)[0]
    return pd.to_datetime(head, errors="coerce")


def records_to_frame(records: list[dict]) -> tuple[pd.DataFrame, list[str]]:
    """记录 → 标准 7 列 DataFrame（稳定排序）+ 缺失字段告警。"""
    warnings: list[str] = []
    rows: list[dict] = []
    missing_counter: dict[str, int] = {}
    for rec in records:
        fields = rec.get("fields", {}) or {}
        row = {}
        for col in COLUMNS:
            if col not in fields or fields.get(col) in (None, "", []):
                missing_counter[col] = missing_counter.get(col, 0) + 1
            row[col] = flatten_value(fields.get(col))
        rows.append(row)

    frame = pd.DataFrame(rows, columns=COLUMNS)
    for col, count in missing_counter.items():
        warnings.append(f"远端字段 {col} 空值 {count} 条")

    frame["_week"] = frame["Week"].map(_week_start)
    frame["_pk"] = pd.to_numeric(
        frame["PK次数"].str.replace(",", "", regex=False).str.replace("，", "", regex=False),
        errors="coerce",
    )
    unparsed_week = int(frame["_week"].isna().sum())
    if unparsed_week:
        warnings.append(f"Week 无法解析 {unparsed_week} 条（写盘后由深检定位）")
    frame = frame.sort_values(
        by=["series", "_week", "_pk", "车系"],
        ascending=[True, True, False, True],
        na_position="last",
        kind="mergesort",
    )
    return frame.drop(columns=["_week", "_pk"]).reset_index(drop=True), warnings


def _keys(frame: pd.DataFrame) -> set[tuple[str, str, str]]:
    def week_key(text: str) -> str:
        parsed = _week_start(text)
        return parsed.date().isoformat() if pd.notna(parsed) else str(text)

    return set(zip(frame["series"].astype(str), frame["Week"].map(week_key), frame["车系"].astype(str)))


def build_plan(old: pd.DataFrame | None, new: pd.DataFrame) -> dict:
    new_keys = _keys(new)
    old_keys = _keys(old) if old is not None and len(old) else set()
    duplicate_rows = len(new) - len(new_keys)

    old_rows = 0 if old is None else len(old)
    drop_pct = 0.0 if old_rows == 0 else (old_rows - len(new)) / old_rows * 100

    return {
        "old_rows": old_rows,
        "new_rows": len(new),
        "added_keys": len(new_keys - old_keys),
        "removed_keys": len(old_keys - new_keys),
        "common_keys": len(new_keys & old_keys),
        "drop_pct": round(drop_pct, 2),
        "duplicate_rows": duplicate_rows,
        "removed_sample": sorted(old_keys - new_keys)[:10],
    }


def write_csv_atomic(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".competition_pk_", suffix=".csv", dir=str(path.parent))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        frame.to_csv(tmp, index=False, encoding="utf-8-sig")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


# ---------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="竞争 PK 正反向排名：飞书多维表格 → 本地 CSV（只读飞书）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只拉取并展示差异，不写盘")
    parser.add_argument("--csv", type=Path, default=OUTPUT_CSV, help=f"输出 CSV（默认 {OUTPUT_CSV.name}）")
    parser.add_argument("--max-drop-pct", type=float, default=20.0, help="允许的行数跌幅百分比，默认 20")
    parser.add_argument("--force", action="store_true", help="忽略跌幅安全阀")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--format", choices=("terminal", "json"), default="terminal")
    args = parser.parse_args(argv)

    run_started = time.time()
    load_env_file(REPO_ROOT / ".env")
    cfg = _config()
    report: dict = {
        "status": "error",
        "script": "data/updater/competition_pk_to_csv.py",
        "scope": {
            "data_source": f"feishu://{cfg['app_token']}/{cfg['table_id']}",
            "app_token": cfg["app_token"],
            "table_id": cfg["table_id"],
            "output": str(args.csv),
            "dry_run": args.dry_run,
            "max_drop_pct": args.max_drop_pct,
        },
        "result": {},
        "warnings": [],
        "errors": [],
    }

    try:
        records = fetch_records(cfg=cfg, timeout=args.timeout)
    except Exception as exc:  # noqa: BLE001 - 网络/鉴权失败统一上报
        report["errors"].append(f"拉取失败: {type(exc).__name__}: {exc}")
        _emit(report, args.format)
        return 1

    frame, warnings = records_to_frame(records)
    report["warnings"].extend(warnings)
    if frame.empty:
        report["errors"].append("远端返回 0 行，已中止（不覆盖本地）")
        _emit(report, args.format)
        return 1

    empty_columns = [col for col in COLUMNS if frame[col].eq("").all()]
    if empty_columns:
        report["errors"].append(
            f"远端字段整列为空: {empty_columns}；疑似表结构变更，已中止（不覆盖本地）"
        )
        _emit(report, args.format)
        return 1

    old = pd.read_csv(args.csv, encoding="utf-8-sig") if args.csv.exists() else None
    plan = build_plan(old, frame)
    report["result"] = plan
    if plan["duplicate_rows"]:
        report["warnings"].append(
            f"远端仍存在重复键 {plan['duplicate_rows']} 条，写盘后深检会报 error"
        )

    blocked = plan["drop_pct"] > args.max_drop_pct and not args.force
    if blocked:
        report["errors"].append(
            f"行数跌幅 {plan['drop_pct']}% 超过阈值 {args.max_drop_pct}%（{plan['old_rows']} → {plan['new_rows']}），"
            "已中止；确认无误后加 --force"
        )

    if args.dry_run or blocked:
        report["status"] = (
            "error" if blocked else ("partial_success" if report["warnings"] else "success")
        )
        _emit(report, args.format)
        return 1 if blocked else 0

    try:
        write_csv_atomic(frame, args.csv)
    except Exception as exc:  # noqa: BLE001
        report["errors"].append(f"写盘失败: {type(exc).__name__}: {exc}")
        _emit(report, args.format)
        return 1

    report["status"] = "partial_success" if report["warnings"] else "success"
    if args.csv.resolve() == OUTPUT_CSV.resolve():
        try:
            write_registry_snapshot(
                run_started=run_started,
                scope="competition_pk_weekly",
                refresh_ok=True,
                engine="data/updater/competition_pk_to_csv.py",
            )
            if args.format != "json":
                print(f"\n📋 数据集登记表已更新: {REGISTRY_SNAPSHOT_PATH}")
        except OSError as exc:
            report["warnings"].append(f"数据集登记表写入失败: {exc}")
            report["status"] = "partial_success"
    _emit(report, args.format)
    return 0


def _emit(report: dict, fmt: str) -> None:
    if fmt == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        return
    r = report.get("result") or {}
    print("[Summary]")
    if r:
        verb = "预览" if report["scope"]["dry_run"] else "已写盘"
        print(
            f"  飞书 → {report['scope']['output']}（{verb}）：{r['old_rows']} → {r['new_rows']} 行，"
            f"新增键 {r['added_keys']} / 减少键 {r['removed_keys']} / 跌幅 {r['drop_pct']}%"
        )
    else:
        print("  同步未完成")
    print("\n[Scope]")
    for key in ("data_source", "output", "dry_run", "max_drop_pct"):
        print(f"  {key}: {report['scope'].get(key)}")
    if r.get("removed_sample"):
        print("\n[Remote 已删（本地存在）样例]")
        for item in r["removed_sample"]:
            print(f"  - {item[0]} {item[1]} {item[2]}")
    if report["warnings"]:
        print("\n[Warning]")
        for item in report["warnings"]:
            print(f"  - {item}")
    if report["errors"]:
        print("\n[Error]")
        for item in report["errors"]:
            print(f"  - {item}")


if __name__ == "__main__":
    raise SystemExit(main())
