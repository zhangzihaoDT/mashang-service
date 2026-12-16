#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键更新 dataset 目录下的核心数据集（dataset update-all）。

数据集清单由 data/contracts/dataset_registry.py 统一维护（唯一 source of truth），
本脚本负责按 step 刷新，并在结束（无论成败）打印逐数据集结论：

- 本次是否更新 / 状态 / 行数 / 文件更新时间 / 数据最新时点
- 刷新结束后原子更新运行时登记表 `data/production/dataset_registry.json`

行为约定：
- 单个 step 失败不再中断全链路（continue-on-error），最终整体返回非 0。
- `--fail-fast` 可恢复「首个失败即停」的旧行为。
- `--status-only` 只读查看现状，不触发任何数据源/写操作。
- `--write-registry` 仅按当前文件状态写运行时登记表，不触发数据源刷新。
- `--scope full`（默认）刷新全部数据集；`--scope daily` 仅刷新订单数据 + 下发线索，
  供 Daily pipeline 使用（试驾数据 / 锁单归因只在 full 或独立更新时维护）。

覆盖数据集（见 registry）：
- order_data.parquet / config_attribute.parquet
- assign_data.csv / test_drive_data.csv / lock_attribution_data.parquet
- delivery_inventory.parquet / store_info.csv / store_daily_leads.csv
"""

from __future__ import annotations

import os
import sys
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from data.contracts.dataset_registry import (  # noqa: E402
    DATASETS,
    REGISTRY_SNAPSHOT_PATH,
    describe_all,
    format_report,
    write_registry_snapshot,
)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from connectors.tableau.tableau_export import load_env_file, select_tableau_mobile  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = REPO_ROOT / "data/production"
UPDATER_DIR = Path(__file__).resolve().parent


def run(cmd: list[str], cwd: Path, step_timeout: int | None = None) -> int:
    """执行子进程并返回退出码；不再因失败抛 SystemExit，便于 continue-on-error。

    超时返回 124（沿用 shell timeout 约定）。
    """
    kwargs: dict = {"cwd": str(cwd), "env": os.environ.copy()}
    if step_timeout is not None:
        kwargs["timeout"] = step_timeout
    try:
        p = subprocess.run(cmd, **kwargs)
    except subprocess.TimeoutExpired:
        print(f"❌ 子进程超时 ({step_timeout}s): {' '.join(str(x) for x in cmd[:3])}...")
        return 124
    return p.returncode


def _header(title: str) -> None:
    print("\n" + "=" * 80, flush=True)
    print(title, flush=True)
    print("=" * 80, flush=True)


DATASET_UPDATERS = {
    "order_data": "order_data_to_parquet",
    "assign_data": "assign_data_to_csv",
    "config_attribute": "order_config_to_parquet",
    "order_phone_map": "order_phone_map_to_parquet",
    "lock_attribution": "lock_attribution_data_to_parquet",
    "delivery_inventory": "delivery_inventory_to_parquet",
    "test_drive_data": "test_drive_data_to_csv",
}
TABLEAU_HS_DATASETS = ("order_data", "config_attribute", "lock_attribution", "delivery_inventory")


def _record_managed_step(journal: Path, dataset: str, returncode: int | None) -> None:
    step = {"dataset": dataset, "state": "running" if returncode is None else "finished", "returncode": returncode}
    if returncode is not None:
        path = next(spec.path for spec in DATASETS if spec.key == dataset)
        try:
            with path.open("rb") as stream:
                step["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError:
            step["sha256"] = None
    with journal.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(step) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def build_steps(args: argparse.Namespace, mobile: bool, scope: str = "full") -> list[dict]:
    """按 step 组织更新命令；cmd=None 表示跳过。

    scope:
    - full（默认）：全量数据集更新（订单 / 选配 / 订单手机号映射 / assign / test_drive / 锁单归因 / 交付-库存 / 门店 / 门店下发线索）。
    - daily：Daily pipeline 最小范围——仅订单数据 + 下发线索（assign）。
    """
    steps: list[dict] = []

    steps.append(
        {
            "id": "1",
            "title": "STEP 1: 更新订单数据 (order_data.parquet)",
            "cmd": [
                sys.executable,
                str(UPDATER_DIR / "order_data_to_parquet.py"),
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    assign_cmd = [
        sys.executable,
        str(UPDATER_DIR / "assign_data_to_csv.py"),
        "--timeout",
        str(int(args.timeout)),
        *(["--mobile"] if mobile else []),
    ]

    if scope == "daily":
        steps.append(
            {
                "id": "3",
                "title": "STEP 3: 更新下发线索 (assign_data.csv)",
                "cmd": assign_cmd,
            }
        )
        return steps

    steps.append(
        {
            "id": "2",
            "title": "STEP 2: 更新选配信息 (config_attribute.parquet)",
            "cmd": [
                sys.executable,
                str(UPDATER_DIR / "order_config_to_parquet.py"),
                "--force",
                "--incremental",
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    steps.append(
        {
            "id": "2",
            "title": "STEP 2: 更新订单-手机号映射 (order_phone_map.parquet)",
            "cmd": [
                sys.executable,
                str(UPDATER_DIR / "order_phone_map_to_parquet.py"),
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    steps.append(
        {
            "id": "3",
            "title": "STEP 3: 更新下发线索 (assign_data.csv)",
            "cmd": assign_cmd,
        }
    )

    steps.append(
        {
            "id": "3",
            "title": "STEP 3: 更新试驾数据 (test_drive_data.csv)",
            "cmd": [
                sys.executable,
                str(UPDATER_DIR / "test_drive_data_to_csv.py"),
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    lock_cmd = [
        sys.executable,
        str(UPDATER_DIR / "lock_attribution_data_to_parquet.py"),
        "--timeout",
        str(int(args.timeout)),
    ]
    if mobile:
        lock_cmd.append("--mobile")
    if args.lock_view:
        lock_cmd.extend(["--view", args.lock_view])
    steps.append(
        {
            "id": "3",
            "title": "STEP 3: 更新锁单归因 (lock_attribution_data.parquet)",
            "cmd": lock_cmd,
        }
    )

    steps.append(
        {
            "id": "4",
            "title": "STEP 4: 更新交付-库存数据 (delivery_inventory.parquet)",
            "cmd": [
                sys.executable,
                str(UPDATER_DIR / "delivery_inventory_to_parquet.py"),
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    steps.append(
        {
            "id": "5",
            "title": "STEP 5: 更新门店信息主数据 (store_info.csv)",
            "cmd": None
            if args.skip_store_info
            else [
                sys.executable,
                str(UPDATER_DIR / "store_info_to_csv.py"),
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    steps.append(
        {
            "id": "6",
            "title": "STEP 6: 增量更新每日下发线索（by门店）(store_daily_leads.csv)",
            "cmd": None
            if args.skip_store_leads
            else [
                sys.executable,
                str(UPDATER_DIR / "store_daily_leads_to_csv.py"),
                "--timeout",
                str(int(args.timeout)),
                *(["--mobile"] if mobile else []),
            ],
        }
    )

    if scope != "full":
        selected = TABLEAU_HS_DATASETS if scope == "tableau-hs" else (scope,)
        updaters = {DATASET_UPDATERS[key] for key in selected}
        return [step for step in steps if step["cmd"] and Path(step["cmd"][1]).stem in updaters]
    return steps


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="一键更新 dataset 下的核心数据集（dataset update-all）")
    parser.add_argument("--timeout", type=int, default=600, help="Tableau 导出超时（秒）")
    parser.add_argument("--step-timeout", type=int, default=None, help="每个步骤的总超时（秒），默认 timeout+1800")
    parser.add_argument("--mobile", action="store_true", help="使用移动端/非办公网络服务器地址导出")
    parser.add_argument(
        "--lock-view",
        default=None,
        help="锁单归因 Tableau 视图（不传则使用 lock_attribution_data_to_parquet.py 默认值）",
    )
    parser.add_argument(
        "--skip-store-info",
        action="store_true",
        help="跳过 STEP 5：门店信息主数据导出（store_info.csv）",
    )
    parser.add_argument(
        "--skip-store-leads",
        action="store_true",
        help="跳过 STEP 6：每日下发线索（by门店）增量更新（store_daily_leads.csv）",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="首个 step 失败即停止（默认 continue-on-error，跑完全部 step 再汇总）",
    )
    parser.add_argument(
        "--status-only",
        action="store_true",
        help="只读查看各数据集现状（行数 / 文件更新时间 / 数据最新时点），不触发更新",
    )
    parser.add_argument(
        "--write-registry",
        action="store_true",
        help="仅按当前文件状态写入运行时登记表，不刷新数据源",
    )
    parser.add_argument(
        "--scope",
        choices=["full", "daily", "tableau-hs", *DATASET_UPDATERS],
        default="full",
        help="full=全量数据集更新（默认）；daily=仅订单数据 + 下发线索（Daily pipeline 使用）；tableau-hs=订单、选配、锁单归因、交付库存；数据集 ID=只刷新对应数据集",
    )
    args = parser.parse_args(argv)

    if args.write_registry:
        write_registry_snapshot(
            scope="current_state",
            engine="data/updater/update_all_datasets.py --write-registry",
            refresh_ok=True,
        )
        print(f"📋 数据集登记表已更新: {REGISTRY_SNAPSHOT_PATH}", flush=True)
        return 0

    if args.status_only:
        print(format_report(describe_all(), status_only=True), flush=True)
        return 0

    journal_path = os.environ.pop("MASHANG_REFRESH_JOURNAL", "")
    journal = Path(journal_path) if journal_path else None
    step_timeout = args.step_timeout or (args.timeout + 1800)

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    load_env_file(REPO_ROOT / ".env")

    mobile = select_tableau_mobile(args.mobile)

    run_started = time.time()
    failed_steps: list[str] = []

    for step in build_steps(args, mobile, scope=args.scope):
        if step["cmd"] is None:
            _header(f"{step['title']} —— 跳过")
            continue
        _header(step["title"])
        if journal:
            dataset = next(key for key, script in DATASET_UPDATERS.items() if script == Path(step["cmd"][1]).stem)
            _record_managed_step(journal, dataset, None)
        rc = run(step["cmd"], cwd=REPO_ROOT, step_timeout=step_timeout)
        if journal:
            _record_managed_step(journal, dataset, rc)
        if rc != 0:
            failed_steps.append(step["id"])
            print(f"⚠️ {step['title']} 失败 (rc={rc})", flush=True)
            if args.fail_fast:
                print("⏹ --fail-fast：停止后续步骤", flush=True)
                break

    print("\n" + format_report(describe_all(), run_started=run_started, failed_steps=failed_steps), flush=True)

    snapshot_error: OSError | None = None
    try:
        write_registry_snapshot(
            run_started=run_started,
            scope=args.scope,
            failed_steps=failed_steps,
            refresh_ok=not failed_steps,
            engine="data/updater/update_all_datasets.py",
        )
        print(f"\n📋 数据集登记表已更新: {REGISTRY_SNAPSHOT_PATH}", flush=True)
    except OSError as exc:
        snapshot_error = exc
        print(f"\n⚠️ 数据集登记表写入失败: {exc}", flush=True)

    if failed_steps:
        print(f"\n❌ 失败 step: {', '.join(failed_steps)}", flush=True)
        return 1
    if snapshot_error:
        return 1
    print("\n✅ 全部 step 完成", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
