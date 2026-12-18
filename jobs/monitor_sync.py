#!/usr/bin/env python3
"""Workflow Job: refresh order_data through its Job, then run the sales monitor.

This replaces the former `make monitor-sync` shell pipeline. The refresh still
goes through the registered `data_refresh_order_data` Job (write lock, before/after
verification, run record); the receipt gate decides whether the monitor may run.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from jobs.adapter import run_job  # noqa: E402
from jobs.refresh_gate import evaluate_refresh_receipt  # noqa: E402
from jobs.result_contract import build_error_contract  # noqa: E402
from knowledge.rules.definitions import load_business_definition  # noqa: E402

SCRIPT = "jobs/monitor_sync.py"
REFRESH_JOB = "data_refresh_order_data"
MONITOR = REPO_ROOT / "apps/sales_monitor/vehicle_sales_monitor.py"
MONITOR_TIMEOUT = 600


def _boolean_flag(value: str) -> bool:
    if value not in {"0", "1"}:
        raise argparse.ArgumentTypeError("须为 0 或 1")
    return value == "1"


def monitor_command(
    *,
    series: str | None,
    phase: str | None,
    dry_run: bool,
    allow_stale: bool,
    refresh_ts: str | None,
    output_path: Path | None = None,
) -> list[str]:
    cmd = [sys.executable, str(MONITOR), "--format", "json"]
    if series:
        cmd += ["--series", series]
    if phase:
        cmd += ["--phase", phase]
    if series and phase:
        cmd += ["--force-phase"]
    if dry_run:
        cmd += ["--dry-run"]
    if allow_stale:
        cmd += ["--allow-stale"]
    if refresh_ts:
        cmd += ["--refresh-ts", refresh_ts]
    if output_path is not None:
        cmd += ["--output", str(output_path)]
    return cmd


def _parse_json_stream(text: str) -> list:
    """Decode the JSON objects printed by the monitor (cards + contract)."""
    decoder = json.JSONDecoder()
    items = []
    index = 0
    length = len(text)
    while index < length:
        while index < length and text[index].isspace():
            index += 1
        if index >= length:
            break
        try:
            item, end = decoder.raw_decode(text, index)
        except ValueError:
            break
        items.append(item)
        index = end
    return items


def _refresh_view(refresh: dict) -> dict:
    summary = refresh.get("summary_json")
    summary = summary if isinstance(summary, dict) else {}
    return {
        "job_id": REFRESH_JOB,
        "run_id": summary.get("run_id"),
        "outer_status": refresh.get("status"),
        "returncode": refresh.get("returncode"),
        "status": summary.get("status"),
        "outcome": summary.get("outcome"),
        "new_data": summary.get("new_data"),
        "changed_datasets": summary.get("changed_datasets"),
        "latest_data_time": summary.get("latest_data_time"),
        "record_path": summary.get("record_path"),
        "log_path": summary.get("log_path"),
        "error": refresh.get("error") or summary.get("error"),
    }


def _blocked_contract(reason: str, refresh: dict, decision: dict, cmd: str) -> dict:
    contract = build_error_contract(SCRIPT, cmd, reason)
    contract["result"] = {
        "refresh": _refresh_view(refresh),
        "gate": decision,
        "monitor": None,
    }
    return contract


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", default="")
    parser.add_argument("--phase", default="")
    parser.add_argument("--dry-run", type=_boolean_flag, default=False)
    parser.add_argument("--allow-stale", type=_boolean_flag, default=False)
    parser.add_argument("--refresh-ts", default="")
    args = parser.parse_args(argv)
    cmd = " ".join(shlex.quote(item) for item in [sys.executable, *sys.argv])

    series = args.series or None
    phase = args.phase or None
    run_id = f"monitor-sync-{datetime.now():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:12]}"
    previous_run_id = os.environ.get("MASHANG_JOB_RUN_ID")
    os.environ["MASHANG_JOB_RUN_ID"] = run_id
    attempt_started = datetime.now(timezone.utc)
    try:
        refresh = run_job(REFRESH_JOB, {})
    finally:
        if previous_run_id is None:
            os.environ.pop("MASHANG_JOB_RUN_ID", None)
        else:
            os.environ["MASHANG_JOB_RUN_ID"] = previous_run_id
    attempt_finished = datetime.now(timezone.utc)
    rc = refresh.get("returncode")
    bdef = load_business_definition()
    decision = evaluate_refresh_receipt(
        refresh, now=datetime.now(), bdef=bdef,
        rc=rc if isinstance(rc, int) else 1,
        expected_job_id=REFRESH_JOB,
        expected_record_job=REFRESH_JOB.replace("_", "-"),
        expected_run_id=run_id,
        attempt_started=attempt_started,
        attempt_finished=attempt_finished,
    )
    if decision["decision"] != "continue":
        # ALLOW_STALE is only an explicit override for the no_new_data freshness
        # gate (code=no_new_data_stale). It must never bypass bad identity,
        # a bad run id, invalid timing, failed/timeout/busy or missing receipts.
        if args.allow_stale and decision.get("code") == "no_new_data_stale":
            decision = {
                **decision, "decision": "continue",
                "reason": decision["reason"] + "（allow_stale=1 明确允许继续）",
                "allow_stale_override": True,
            }
        else:
            contract = _blocked_contract(decision["reason"], refresh, decision, cmd)
            print(json.dumps(contract, ensure_ascii=False))
            return 1

    refresh_ts = args.refresh_ts or datetime.now().isoformat(timespec="seconds")
    with tempfile.TemporaryDirectory() as directory:
        output_path = Path(directory) / "monitor-result.json"
        monitor_argv = monitor_command(
            series=series, phase=phase, dry_run=args.dry_run,
            allow_stale=args.allow_stale, refresh_ts=refresh_ts,
            output_path=output_path,
        )
        try:
            completed = subprocess.run(
                monitor_argv, cwd=str(REPO_ROOT), capture_output=True, text=True,
                timeout=MONITOR_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            return _emit_blocked(
                f"monitor timeout ({MONITOR_TIMEOUT}s)", refresh, decision, cmd
            )
        try:
            monitor_contract = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return _emit_blocked(
                f"monitor 未产出可解析的 Result Contract: {exc} "
                f"(exit={completed.returncode}, stderr={completed.stderr[-500:]})",
                refresh, decision, cmd,
            )

    if not isinstance(monitor_contract, dict) or "status" not in monitor_contract:
        return _emit_blocked("monitor Result Contract 缺 status", refresh, decision, cmd)

    # Preserve the monitor contract's standard fields; attach the refresh receipt
    # and (for DRY=1) the preview cards printed separately by the monitor.
    contract = dict(monitor_contract)
    contract["script"] = SCRIPT
    contract["command"] = cmd
    result = dict(monitor_contract.get("result") or {})
    result["refresh"] = _refresh_view(refresh)
    result["gate"] = decision
    cards = [
        item for item in _parse_json_stream(completed.stdout)
        if isinstance(item, dict) and item != monitor_contract and "msg_type" in item
    ]
    if cards:
        result["cards"] = cards
    contract["result"] = result
    print(json.dumps(contract, ensure_ascii=False))
    return 0 if contract.get("status") != "error" else 1


def _emit_blocked(reason: str, refresh: dict, decision: dict, cmd: str) -> int:
    print(json.dumps(_blocked_contract(reason, refresh, decision, cmd), ensure_ascii=False))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
