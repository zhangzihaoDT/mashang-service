"""Shared decision gate for a refresh Job's structured receipt.

`jobs.cli` wraps a subprocess exit code; the business outcome lives in the
returned `summary_json` (success / no_new_data / failed / timeout /
verification_failed / busy). Scheduler and Workflow Jobs must read that
receipt instead of treating exit code 0 as unconditionally fresh data.

Receipt hardening:
  - identity: the receiving caller asserts the expected Job and record job;
  - run id: the production record's run_id must match the calling attempt;
  - execution time: created_at / started_at / finished_at must be valid and
    belong to the calling attempt window.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
_CLOCK_SKEW = timedelta(seconds=5)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _safe_freshness(fresh: dict) -> dict:
    return {key: _json_safe(value) for key, value in fresh.items()}


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _blocked(code: str, reason: str, base: dict, freshness: dict | None = None) -> dict:
    return {
        **base, "decision": "blocked", "code": code,
        "reason": reason, "freshness": freshness,
    }


def _continue(code: str, reason: str, base: dict, freshness: dict | None = None) -> dict:
    return {
        **base, "decision": "continue", "code": code,
        "reason": reason, "freshness": freshness,
    }


def _validate_receipt_context(
    payload: dict,
    summary: dict,
    *,
    expected_job_id: str | None,
    expected_record_job: str | None,
    expected_run_id: str | None,
    attempt_started: datetime | None,
    attempt_finished: datetime | None,
) -> dict | None:
    """Return a blocked decision when receipt identity/time checks fail."""
    attempt_started = _as_utc(attempt_started)
    attempt_finished = _as_utc(attempt_finished)
    if expected_job_id is not None:
        if payload.get("job_id") != expected_job_id:
            return _blocked(
                "receipt_identity_mismatch",
                f"回执身份不匹配：期望 job_id={expected_job_id!r}，"
                f"实际 {payload.get('job_id')!r}；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        if expected_record_job is not None and summary.get("job") != expected_record_job:
            return _blocked(
                "receipt_record_identity_mismatch",
                f"回执记录身份不匹配：期望 job={expected_record_job!r}，"
                f"实际 {summary.get('job')!r}；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        run_id = summary.get("run_id")
        if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
            return _blocked(
                "receipt_run_id_invalid",
                f"回执缺少合法 run_id：{run_id!r}；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        if expected_run_id is not None and run_id != expected_run_id:
            return _blocked(
                "receipt_run_id_mismatch",
                f"回执 run_id 不匹配：期望 {expected_run_id!r}，实际 {run_id!r}；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        record_path = summary.get("record_path")
        if record_path and Path(str(record_path)).name != f"{run_id}.json":
            return _blocked(
                "receipt_record_path_mismatch",
                f"回执 record_path 与 run_id 不一致：{record_path!r} / {run_id!r}；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )

        created_at = _parse_time(payload.get("created_at"))
        started_at = _parse_time(summary.get("started_at"))
        finished_at = _parse_time(summary.get("finished_at"))
        if created_at is None:
            return _blocked(
                "receipt_time_invalid",
                "回执缺少可解析的 created_at，不能确认执行时间；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        if started_at is None or finished_at is None or finished_at < started_at:
            return _blocked(
                "receipt_execution_time_invalid",
                "回执 started_at / finished_at 缺失或顺序非法；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        if attempt_started is not None and created_at < attempt_started - _CLOCK_SKEW:
            return _blocked(
                "receipt_time_before_attempt",
                f"回执 created_at={created_at.isoformat()} 早于本轮执行窗口起点 "
                f"{attempt_started.isoformat()}；可能是旧回执，阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        if attempt_finished is not None and created_at > attempt_finished + _CLOCK_SKEW:
            return _blocked(
                "receipt_time_after_attempt",
                f"回执 created_at={created_at.isoformat()} 晚于本轮执行窗口终点 "
                f"{attempt_finished.isoformat()}；阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
        if created_at > finished_at + _CLOCK_SKEW:
            return _blocked(
                "receipt_time_inconsistent",
                "回执 created_at 晚于 finished_at；执行时间不一致，阻断后续发布",
                {"status": summary.get("status"), "outer_status": payload.get("status")},
            )
    return None


def evaluate_refresh_receipt(
    payload: dict | None,
    *,
    now: datetime,
    bdef: dict | None = None,
    rc: int = 0,
    expected_job_id: str | None = None,
    expected_record_job: str | None = None,
    expected_run_id: str | None = None,
    attempt_started: datetime | None = None,
    attempt_finished: datetime | None = None,
) -> dict:
    """Return the gate decision derived from a jobs.cli result payload.

    Result keys:
      decision: "continue" | "blocked"
      code: machine-readable decision code
      status: inner refresh status (success/no_new_data/...)
      outer_status: jobs.cli wrapper status
      reason: human-readable decision reason
      freshness: normalized order_freshness.check() result for no_new_data

    Passing expected_job_id enables the receipt hardening checks.  The
    scheduler and monitor_sync workflow Job always pass it.
    """
    if not isinstance(payload, dict):
        return {
            "decision": "blocked", "code": "receipt_missing",
            "status": None, "outer_status": None,
            "reason": "缺少可解析的 Job 回执，不能用退出码代替；阻断后续发布",
            "freshness": None,
        }
    outer = payload.get("status")
    summary = payload.get("summary_json")
    summary = summary if isinstance(summary, dict) else {}
    inner = summary.get("status")
    base = {"status": inner, "outer_status": outer, "freshness": None}

    receipt_problem = _validate_receipt_context(
        payload, summary,
        expected_job_id=expected_job_id,
        expected_record_job=expected_record_job,
        expected_run_id=expected_run_id,
        attempt_started=attempt_started,
        attempt_finished=attempt_finished,
    )
    if receipt_problem is not None:
        return receipt_problem

    if inner == "busy":
        return _blocked(
            "busy",
            "refresh job status=busy：已有生产写入在执行，本轮不重复执行；阻断后续发布",
            base,
        )
    if inner in {"failed", "timeout", "verification_failed"}:
        return _blocked(inner, f"refresh job status={inner}；阻断后续发布", base)
    if rc != 0:
        return _blocked(
            "rc_nonzero",
            f"refresh job exit={rc} (outer={outer!r} inner={inner!r})；阻断后续发布",
            base,
        )
    if outer not in {"ok", "pending_review"}:
        return _blocked(
            "outer_not_ok",
            f"refresh job 外层 status={outer!r} inner={inner!r}，阻断后续发布",
            base,
        )
    if inner == "success":
        return _continue("success", "refresh job status=success，质量门通过", base)
    if inner == "no_new_data":
        try:
            from data.loaders import order_freshness

            fresh = order_freshness.check(now=now, bdef=bdef)
        except Exception as exc:  # noqa: BLE001 - unverifiable data must block publication
            return _blocked(
                "no_new_data_unverifiable",
                f"refresh job status=no_new_data，新鲜度无法确认：{exc}；阻断后续发布",
                base,
            )
        if fresh.get("fresh"):
            return _continue(
                "no_new_data_fresh",
                "refresh job status=no_new_data，数据仍新鲜 "
                f"(refresh_source={fresh.get('refresh_source')}, "
                f"age={fresh.get('refresh_age_minutes')})；继续",
                base, _safe_freshness(fresh),
            )
        return _blocked(
            "no_new_data_stale",
            f"refresh job status=no_new_data，但数据不新鲜（{fresh.get('reason')}）；阻断后续发布",
            base, _safe_freshness(fresh),
        )

    return _blocked(
        "unknown_refresh_status",
        f"refresh job 回执 status={outer!r} inner={inner!r} 无法判定；阻断后续发布",
        base,
    )
