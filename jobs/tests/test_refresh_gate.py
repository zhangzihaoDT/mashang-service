"""Receipt gate hardening: identity, run id, execution time, ALLOW_STALE scope."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jobs.refresh_gate import evaluate_refresh_receipt


def _payload():
    now = datetime.now(timezone.utc)
    iso = now.isoformat()
    return {
        "job_id": "data_refresh_order_data",
        "status": "ok",
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary_json": {
            "job": "data-refresh-order-data",
            "run_id": "scheduler-refresh_order_data-20261218T090000-abcdef123456",
            "status": "success",
            "started_at": iso,
            "finished_at": iso,
            "record_path": "/tmp/scheduler-refresh_order_data-20261218T090000-abcdef123456.json",
        },
    }


def _eval(payload, **kwargs):
    now = datetime.now(timezone.utc)
    kwargs.setdefault("now", now)
    kwargs.setdefault("expected_job_id", "data_refresh_order_data")
    kwargs.setdefault("expected_record_job", "data-refresh-order-data")
    kwargs.setdefault(
        "expected_run_id", "scheduler-refresh_order_data-20261218T090000-abcdef123456"
    )
    kwargs.setdefault("attempt_started", now - timedelta(seconds=30))
    kwargs.setdefault("attempt_finished", now + timedelta(seconds=30))
    return evaluate_refresh_receipt(payload, **kwargs)


def test_valid_hardened_receipt_continues():
    assert _eval(_payload())["decision"] == "continue"


def test_receipt_identity_and_run_id_mismatch_block():
    payload = _payload()
    payload["job_id"] = "data_refresh_daily"
    assert _eval(payload)["code"] == "receipt_identity_mismatch"

    payload = _payload()
    payload["summary_json"]["job"] = "data-refresh-daily"
    assert _eval(payload)["code"] == "receipt_record_identity_mismatch"

    payload = _payload()
    payload["summary_json"]["run_id"] = "some-other-run"
    assert _eval(payload)["code"] == "receipt_run_id_mismatch"

    payload = _payload()
    payload["summary_json"].pop("run_id")
    assert _eval(payload)["code"] == "receipt_run_id_invalid"

    payload = _payload()
    payload["summary_json"]["record_path"] = "/tmp/other.json"
    assert _eval(payload)["code"] == "receipt_record_path_mismatch"


def test_receipt_execution_time_must_be_valid_and_in_attempt_window():
    payload = _payload()
    payload["summary_json"]["finished_at"] = "not-a-time"
    assert _eval(payload)["code"] == "receipt_execution_time_invalid"

    payload = _payload()
    payload["created_at"] = "not-a-time"
    assert _eval(payload)["code"] == "receipt_time_invalid"

    payload = _payload()
    old = datetime.now(timezone.utc) - timedelta(minutes=10)
    payload["created_at"] = old.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert _eval(payload)["code"] == "receipt_time_before_attempt"

    payload = _payload()
    future = datetime.now(timezone.utc) + timedelta(minutes=10)
    payload["created_at"] = future.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert _eval(payload)["code"] == "receipt_time_after_attempt"


def test_no_new_data_codes_distinguish_stale_from_other_blocks(monkeypatch):
    from data.loaders import order_freshness

    payload = _payload()
    payload["summary_json"]["status"] = "no_new_data"

    monkeypatch.setattr(order_freshness, "check", lambda **kwargs: {"fresh": False, "reason": "stale"})
    decision = _eval(payload)
    assert decision["decision"] == "blocked"
    assert decision["code"] == "no_new_data_stale"

    monkeypatch.setattr(order_freshness, "check", lambda **kwargs: {"fresh": True, "refresh_source": "mtime"})
    assert _eval(payload)["code"] == "no_new_data_fresh"

    # Identity/environment failures have distinct codes; ALLOW_STALE may only
    # match no_new_data_stale and cannot waive these.
    payload["job_id"] = "data_refresh_daily"
    assert _eval(payload)["code"] == "receipt_identity_mismatch"


def test_missing_payload_is_receipt_missing():
    decision = evaluate_refresh_receipt(None, now=datetime.now(timezone.utc))
    assert decision["decision"] == "blocked"
    assert decision["code"] == "receipt_missing"
