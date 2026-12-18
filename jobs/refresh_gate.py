"""Shared decision gate for a refresh Job's structured receipt.

`jobs.cli` wraps a subprocess exit code; the business outcome lives in the
returned `summary_json` (success / no_new_data / failed / timeout /
verification_failed / busy). Scheduler and Workflow Jobs must read that
receipt instead of treating exit code 0 as unconditionally fresh data.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def _json_safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _safe_freshness(fresh: dict) -> dict:
    return {key: _json_safe(value) for key, value in fresh.items()}


def evaluate_refresh_receipt(
    payload: dict | None,
    *,
    now: datetime,
    bdef: dict | None = None,
    rc: int = 0,
) -> dict:
    """Return the gate decision derived from a jobs.cli result payload.

    Result keys:
      decision: "continue" | "blocked"
      status: inner refresh status (success/no_new_data/...)
      outer_status: jobs.cli wrapper status
      reason: human-readable decision reason
      freshness: normalized order_freshness.check() result for no_new_data
    """
    if not isinstance(payload, dict):
        return {
            "decision": "blocked", "status": None, "outer_status": None,
            "reason": "缺少可解析的 Job 回执，不能用退出码代替；阻断后续发布",
            "freshness": None,
        }
    outer = payload.get("status")
    summary = payload.get("summary_json")
    summary = summary if isinstance(summary, dict) else {}
    inner = summary.get("status")
    base = {"status": inner, "outer_status": outer, "freshness": None}

    if inner == "busy":
        return {
            **base, "decision": "blocked",
            "reason": "refresh job status=busy：已有生产写入在执行，本轮不重复执行；阻断后续发布",
        }
    if inner in {"failed", "timeout", "verification_failed"}:
        return {
            **base, "decision": "blocked",
            "reason": f"refresh job status={inner}；阻断后续发布",
        }
    if rc != 0:
        return {
            **base, "decision": "blocked",
            "reason": f"refresh job exit={rc} (outer={outer!r} inner={inner!r})；阻断后续发布",
        }
    if outer not in {"ok", "pending_review"}:
        return {
            **base, "decision": "blocked",
            "reason": f"refresh job 外层 status={outer!r} inner={inner!r}，阻断后续发布",
        }
    if inner == "success":
        return {
            **base, "decision": "continue",
            "reason": "refresh job status=success，质量门通过",
        }
    if inner == "no_new_data":
        try:
            from data.loaders import order_freshness

            fresh = order_freshness.check(now=now, bdef=bdef)
        except Exception as exc:  # noqa: BLE001 - unverifiable data must block publication
            return {
                **base, "decision": "blocked",
                "reason": f"refresh job status=no_new_data，新鲜度无法确认：{exc}；阻断后续发布",
            }
        if fresh.get("fresh"):
            return {
                **base, "decision": "continue",
                "reason": (
                    "refresh job status=no_new_data，数据仍新鲜 "
                    f"(refresh_source={fresh.get('refresh_source')}, "
                    f"age={fresh.get('refresh_age_minutes')})；继续"
                ),
                "freshness": _safe_freshness(fresh),
            }
        return {
            **base, "decision": "blocked",
            "reason": f"refresh job status=no_new_data，但数据不新鲜（{fresh.get('reason')}）；阻断后续发布",
            "freshness": _safe_freshness(fresh),
        }

    return {
        **base, "decision": "blocked",
        "reason": f"refresh job 回执 status={outer!r} inner={inner!r} 无法判定；阻断后续发布",
    }
