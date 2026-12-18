#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""常驻定时器：预售/上市监控刷新 + 推送（标准库实现，无第三方依赖）。

调度（key day = 任一 active 代际的预售首日 start 或上市日 end）：

  Daily pipeline（每日 08:50）
    refresh_daily → dataset_validate → daily_observation_sync → monitor
    refresh_daily 通过 jobs.cli --job data_refresh_daily 受控刷新订单数据 + 下发线索
    （jobs.production → update_all_datasets.py --scope daily；不再直调 updater）；
    试驾 / 锁单归因等其余数据集走 make allupdate 或独立更新入口。
    按依赖成功顺序串行：任一上游失败即中止后续步骤；
    monitor 是最后一步，使用同一批次、同一时点数据（不再按钟点单独触发）。

  Event monitoring（key day 17:00–23:00 每小时 :00）
    refresh_order_data → monitor（jobs.cli --job data_refresh_order_data 刷新成功后执行）

监控默认推送全部 active 阶段代际（--phase presale,launch）；
可用 --phase presale（仅预售）或 --series CM3（限定代际）收窄。
canonical 入口 `make sales-scheduler` 默认 SERIES=CM3（仅监控 CM3）；
可用 SERIES=DM2 收窄到其它代际，或 SERIES= 恢复全部 active 代际。

启动方式：
    source .venv/bin/activate
    # 方式一：两个终端
    caffeinate -i
    python jobs/scheduling/sales_scheduler.py
    # 方式二：合并
    caffeinate -i python jobs/scheduling/sales_scheduler.py
    # 后台
    nohup caffeinate -i .venv/bin/python jobs/scheduling/sales_scheduler.py \\
        > .local/logs/scheduler/stdout.log 2>&1 &

配置热更新:
    business_definition.json 在每轮调度决策前重新读取（不需重启 Scheduler）；
    同一轮调度使用同一份配置快照。加载失败（JSON 非法 / 文件不可读 / 结构校验
    不通过）时记录 ERROR 并沿用最后一次有效配置（last-known-good）；
    若从未成功加载过则抛异常退出（fail-fast，不允许空配置静默运行）。

用法:
    python jobs/scheduling/sales_scheduler.py --once --dry-run   # 立即跑一轮监控后退出
    python jobs/scheduling/sales_scheduler.py --once --as-of 2026-09-10 --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
except ImportError:
    pass

from knowledge.rules.definitions import load_business_definition
from knowledge.rules.sales_phase import is_key_day  # noqa: E402
from jobs.refresh_gate import evaluate_refresh_receipt  # noqa: E402
LOG_DIR = REPO_ROOT / ".local/logs" / "scheduler"
FULL_REFRESH_TIME = (8, 50)
DEFAULT_KEY_HOURS = [17, 18, 19, 20, 21, 22, 23]

_STOP = False


def _key_hours(bdef: dict) -> list[int]:
    mon = (bdef.get("monitor") or {}).get("freshness") or {}
    hours = mon.get("key_day_hours") or DEFAULT_KEY_HOURS
    return sorted(int(h) for h in hours)


def validate_bdef(bdef) -> None:
    """最小结构校验：解析成功但结构残缺的配置不视为有效。不涉及业务规则。"""
    if not isinstance(bdef, dict):
        raise ValueError("business_definition 顶层必须是 JSON object")
    tp = bdef.get("time_periods")
    if not isinstance(tp, dict) or not tp:
        raise ValueError("business_definition.time_periods 缺失或为空")
    if not all(isinstance(v, dict) for v in tp.values()):
        raise ValueError("business_definition.time_periods 取值必须是 object")
    mon = bdef.get("monitor")
    if mon is not None and not isinstance(mon, dict):
        raise ValueError("business_definition.monitor 必须是 object")


class BusinessDefinitionLoader:
    """business_definition.json 热加载器：每轮读取，失败回退 last-known-good。

    load()   严格加载 + 校验，成功后更新 last-known-good，失败抛异常（启动 fail-fast）。
    reload() 每轮调度决策前调用；失败记录 ERROR 并返回最后一次有效配置；
             若从未成功加载过则抛异常（不静默使用空/残缺配置）。
    """

    def __init__(self, path=None):
        self._path = path
        self._last_good: dict | None = None

    @property
    def last_good(self) -> dict | None:
        return self._last_good

    def load(self) -> dict:
        bdef = load_business_definition(self._path)
        validate_bdef(bdef)
        self._last_good = bdef
        return bdef

    def reload(self, now: datetime | None = None) -> dict:
        try:
            return self.load()
        except Exception as exc:  # noqa: BLE001 —— 任何加载/校验失败都要兜底
            if self._last_good is None:
                raise
            log(f"ERROR business_definition 热更新失败，沿用最后一次有效配置: {exc}", now)
            return self._last_good


def due_actions(now: datetime, bdef: dict) -> list[str]:
    """返回当前分钟应执行的动作名列表（纯函数，便于测试）。"""
    hm = (now.hour, now.minute)
    key = is_key_day(bdef, now.date())
    actions: list[str] = []
    if hm == FULL_REFRESH_TIME:
        actions += ["refresh_daily", "dataset_validate", "daily_observation_sync", "monitor"]
    if now.minute == 0 and now.hour in _key_hours(bdef) and key:
        actions += ["refresh_order_data", "monitor"]
    return actions


def _log_path(now: datetime) -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    return LOG_DIR / f"{now:%Y-%m-%d}.log"


def log(msg: str, now: datetime | None = None) -> None:
    now = now or datetime.now()
    line = f"[{now:%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        with open(_log_path(now), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _run(cmd: list[str], label: str, dry_run: bool, now: datetime) -> int:
    if dry_run:
        log(f"[dry-run] {label}: {' '.join(cmd)}", now)
        return 0
    log(f"▶ {label}: {' '.join(cmd)}", now)
    with open(_log_path(now), "a", encoding="utf-8") as f:
        p = subprocess.run(cmd, cwd=str(REPO_ROOT), env=os.environ.copy(), stdout=f, stderr=subprocess.STDOUT)
    log(f"■ {label} exit={p.returncode}", now)
    return p.returncode


def _monitor_cmd(args, refresh_ts: datetime | None = None) -> list[str]:
    cmd = [sys.executable, str(REPO_ROOT / "apps/sales_monitor/vehicle_sales_monitor.py")]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.as_of:
        cmd += ["--as-of", args.as_of]
    if args.series:
        cmd += ["--series", args.series]
    if args.phase:
        cmd += ["--phase", args.phase]
    if refresh_ts is not None:
        cmd += ["--refresh-ts", refresh_ts.isoformat()]
    return cmd


REFRESH_JOBS = {
    "refresh_daily": "data_refresh_daily",
    "refresh_order_data": "data_refresh_order_data",
}


def _refresh_job_command(action: str, output_path: Path | None = None) -> list[str]:
    """Scheduler 的刷新动作只通过已登记的受控 Job 入口执行。"""
    cmd = [
        sys.executable,
        "-m",
        "jobs.cli",
        "--job",
        REFRESH_JOBS[action],
        "--format",
        "json",
    ]
    if output_path is not None:
        cmd += ["--output", str(output_path)]
    return cmd


def _refresh_job_payload(command: list[str]) -> dict | None:
    """Read the structured Job receipt written by `jobs.cli --output`."""
    if "--output" not in command:
        return None
    path = Path(command[command.index("--output") + 1])
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _judge_refresh_payload(
    payload: dict, now: datetime, bdef: dict | None, rc: int = 0, *,
    expected_job_id: str | None = None,
    expected_run_id: str | None = None,
    attempt_started: datetime | None = None,
    attempt_finished: datetime | None = None,
) -> int:
    """Map the Job receipt (not just its exit code) to the scheduler gate decision."""
    decision = evaluate_refresh_receipt(
        payload, now=now, bdef=bdef, rc=rc,
        expected_job_id=expected_job_id,
        expected_record_job=(
            expected_job_id.replace("_", "-") if expected_job_id else None
        ),
        expected_run_id=expected_run_id,
        attempt_started=attempt_started,
        attempt_finished=attempt_finished,
    )
    log(
        ("✓ " if decision["decision"] == "continue" else "✗ ") + decision["reason"],
        now,
    )
    return 0 if decision["decision"] == "continue" else 1


def _run_refresh_job(action: str, args, now: datetime, bdef: dict | None) -> int:
    """Run a registered refresh Job and gate on its structured receipt."""
    run_id = f"scheduler-{action}-{now:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:12]}"
    output_path = _log_path(now).with_name(f"{run_id}.job-result.json")
    previous_run_id = os.environ.get("MASHANG_JOB_RUN_ID")
    os.environ["MASHANG_JOB_RUN_ID"] = run_id
    attempt_started = datetime.now(timezone.utc)
    try:
        rc = _run(_refresh_job_command(action, output_path), action, args.dry_run, now)
    finally:
        if previous_run_id is None:
            os.environ.pop("MASHANG_JOB_RUN_ID", None)
        else:
            os.environ["MASHANG_JOB_RUN_ID"] = previous_run_id
    attempt_finished = datetime.now(timezone.utc)
    if args.dry_run:
        return 0
    payload = _refresh_job_payload(_refresh_job_command(action, output_path))
    if payload is None:
        log(f"✗ {action}: 缺少可解析的 Job 回执，不能用退出码代替；阻断后续发布", now)
        return 1
    return _judge_refresh_payload(
        payload, now, bdef, rc=rc,
        expected_job_id=REFRESH_JOBS[action],
        expected_run_id=run_id,
        attempt_started=attempt_started,
        attempt_finished=attempt_finished,
    )


def _dispatch(
    action: str, args, now: datetime, refresh_ts: datetime | None = None,
    bdef: dict | None = None,
) -> int:
    """按动作名执行对应子进程，返回 exit code。"""
    if action in REFRESH_JOBS:
        # 不再直接调用 updater；锁、前后核验和运行记录由 jobs.production 负责。
        return _run_refresh_job(action, args, now, bdef)
    if action == "dataset_validate":
        return _run([sys.executable, str(REPO_ROOT / "data/contracts/dataset_validate.py")],
                    "dataset_validate", args.dry_run, now)
    if action == "daily_observation_sync":
        return _run([sys.executable, str(REPO_ROOT / "apps/sales_monitor/skills_order_observation_daily.py")],
                    "daily_observation_sync", args.dry_run, now)
    if action == "monitor":
        return _run(_monitor_cmd(args, refresh_ts), "monitor", args.dry_run, now)
    return 0


REFRESH_ACTIONS = ("refresh_daily", "refresh_order_data")
GATE_ACTIONS = ("refresh_daily", "dataset_validate", "daily_observation_sync", "refresh_order_data")


def process_batch(now: datetime, bdef: dict, args, fired: set[str]) -> None:
    """按序执行当前时刻 due_actions 的整批动作；任一上游失败即中止该批后续步骤。

    本轮刷新动作成功后记录完成时刻，透传给 monitor 作新鲜度门控依据。
    """
    chain_ok = True
    refresh_ts: datetime | None = None
    for action in due_actions(now, bdef):
        token = f"{now:%Y-%m-%d} {action} {now.hour}:{now.minute}"
        if token in fired:
            continue
        fired.add(token)
        if not chain_ok:
            log(f"跳过 {action}：上游步骤失败，本轮 batch 中止", now)
            continue
        rc = _dispatch(action, args, now, refresh_ts=refresh_ts, bdef=bdef)
        if action in GATE_ACTIONS:
            chain_ok = rc == 0
        if action in REFRESH_ACTIONS and rc == 0:
            refresh_ts = datetime.now()


def run_once(args, bdef: dict) -> int:
    now = datetime.now()
    log("--once：执行一轮完整链路（刷新 + 监控）", now)
    rc = _dispatch("refresh_order_data", args, now, bdef=bdef)
    if rc != 0:
        log("刷新失败，freshness gate 跳过 monitor：不用陈旧数据生成监控", now)
        return rc
    _run(_monitor_cmd(args, datetime.now()), "monitor", args.dry_run, now)
    return 0


def run_tick(now: datetime, loader: BusinessDefinitionLoader, args, fired: set[str]) -> None:
    """单轮调度决策：先重读配置快照，再执行本轮 due 动作。

    同一轮内 is_key_day / key_day_hours / dispatch 共用同一份 bdef 快照。
    """
    bdef = loader.reload(now)
    process_batch(now, bdef, args, fired)


def run_loop(args, loader: BusinessDefinitionLoader) -> int:
    log("调度器启动", datetime.now())
    bdef0 = loader.last_good or {}
    log(f"  DailyPipeline={FULL_REFRESH_TIME}（刷新订单+下发线索→校验→同步→监控）  KeyDay={_key_hours(bdef0)}时整   monitor_phase={args.phase}", datetime.now())
    fired: set[str] = set()
    last_minute: tuple[int, int] | None = None

    while not _STOP:
        now = datetime.now()
        minute_key = (now.hour, now.minute)
        if minute_key != last_minute:
            last_minute = minute_key
            # 每分钟重置一次去重集合（按动作名 + 当日）
            fired = {k for k in fired if k.startswith(f"{now:%Y-%m-%d} ")}
            run_tick(now, loader, args, fired)
        time.sleep(5)

    log("调度器停止", datetime.now())
    return 0


def _handle_signal(signum, frame):  # noqa: ARG001
    global _STOP
    _STOP = True


def main() -> int:
    parser = argparse.ArgumentParser(description="预售/上市监控常驻调度器")
    parser.add_argument("--once", action="store_true", help="立即执行一轮监控后退出（便于测试）")
    parser.add_argument("--dry-run", action="store_true", help="不真正刷新/发送，只打印/写日志")
    parser.add_argument("--as-of", default=None, help="传给监控的统计基准日 YYYY-MM-DD")
    parser.add_argument("--series", default=None, help="过滤代际，逗号分隔")
    parser.add_argument("--phase", default="presale,launch", help="过滤阶段 presale/launch（默认 presale,launch）")
    args = parser.parse_args()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    loader = BusinessDefinitionLoader()
    try:
        bdef = loader.load()  # 首次加载失败 → fail-fast
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR business_definition 首次加载失败: {exc}", file=sys.stderr)
        return 2
    if args.once:
        return run_once(args, bdef)
    return run_loop(args, loader)


if __name__ == "__main__":
    raise SystemExit(main())
