"""Workflow Job `monitor_sync` tests (run_job and monitor subprocess are fakes)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobs import monitor_sync


def _success_refresh():
    run_id = os.environ["MASHANG_JOB_RUN_ID"]
    now = datetime.now(timezone.utc)
    iso = now.isoformat()
    return {
        "job_id": "data_refresh_order_data",
        "status": "ok",
        "returncode": 0,
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary_json": {
            "status": "success",
            "job": "data-refresh-order-data",
            "run_id": run_id,
            "started_at": iso,
            "finished_at": iso,
            "outcome": "all_succeeded",
            "new_data": True,
            "changed_datasets": ["order_data"],
            "latest_data_time": "2026-11-05T09:00:00",
            "record_path": f"/tmp/{run_id}.json",
            "log_path": "/tmp/record.log",
        },
    }


def _monitor_contract(status="success"):
    return {
        "status": status,
        "script": "apps/sales_monitor/vehicle_sales_monitor.py",
        "scope": {"filters": {"series": "LS9M1", "phase": "launch"}},
        "result": {"summary": "active 1 个，成功 1，失败 0", "monitors": [{"generation": "LS9M1"}]},
        "artifacts": {},
        "followup_context": {},
        "warnings": [],
        "errors": [],
    }


def _fake_monitor_factory(captured, contract=None):
    def fake_run(cmd, **kwargs):
        captured.append(cmd)
        output_path = Path(cmd[cmd.index("--output") + 1])
        output_path.write_text(
            json.dumps(contract if contract is not None else _monitor_contract(), ensure_ascii=False),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return fake_run


def test_workflow_refresh_then_monitor(monkeypatch, capsys):
    called = []
    monkeypatch.setattr(monitor_sync, "run_job", lambda job_id, params: (
        called.append((job_id, params)) or _success_refresh()
    ))
    commands = []
    monkeypatch.setattr(monitor_sync.subprocess, "run", _fake_monitor_factory(commands))

    code = monitor_sync.main(["--series", "LS9M1", "--phase", "launch"])

    assert code == 0
    assert called == [("data_refresh_order_data", {})]
    cmd = commands[0]
    assert "--series" in cmd and cmd[cmd.index("--series") + 1] == "LS9M1"
    assert "--phase" in cmd and cmd[cmd.index("--phase") + 1] == "launch"
    assert "--force-phase" in cmd
    assert "--refresh-ts" in cmd
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "success"
    assert payload["script"] == "jobs/monitor_sync.py"
    assert payload["result"]["refresh"]["status"] == "success"
    assert payload["result"]["gate"]["decision"] == "continue"
    assert payload["result"]["monitors"][0]["generation"] == "LS9M1"


def test_workflow_blocks_monitor_on_failed_refresh(monkeypatch, capsys):
    def fake_refresh(job_id, params):
        refresh = _success_refresh()
        refresh["status"] = "failed"
        refresh["returncode"] = 1
        refresh["summary_json"]["status"] = "verification_failed"
        refresh["summary_json"]["error"] = "bad hash"
        return refresh

    monkeypatch.setattr(monitor_sync, "run_job", fake_refresh)
    called = []
    monkeypatch.setattr(monitor_sync.subprocess, "run", lambda *a, **k: called.append(a) or _fail())

    code = monitor_sync.main(["--series", "LS9M1", "--phase", "launch"])
    assert code == 1
    assert called == []
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"
    assert "verification_failed" in payload["errors"][0]["message"]
    assert payload["result"]["monitor"] is None


def _fail():
    raise AssertionError("monitor subprocess must not run after a blocked refresh")


def test_workflow_no_new_data_requires_freshness(monkeypatch, capsys):
    def fake_refresh(job_id, params):
        payload = _success_refresh()
        payload["summary_json"]["status"] = "no_new_data"
        return payload

    monkeypatch.setattr(monitor_sync, "run_job", fake_refresh)
    from data.loaders import order_freshness
    monkeypatch.setattr(order_freshness, "check", lambda **kwargs: {"fresh": True, "refresh_source": "mtime", "refresh_age_minutes": 1})
    commands = []
    monkeypatch.setattr(monitor_sync.subprocess, "run", _fake_monitor_factory(commands))
    assert monitor_sync.main(["--series", "LS9M1", "--phase", "launch"]) == 0
    assert len(commands) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["gate"]["status"] == "no_new_data"

    monkeypatch.setattr(order_freshness, "check", lambda **kwargs: {"fresh": False, "reason": "stale"})
    commands.clear()
    assert monitor_sync.main(["--series", "LS9M1", "--phase", "launch"]) == 1
    assert commands == []
    payload = json.loads(capsys.readouterr().out)
    assert "不新鲜" in payload["errors"][0]["message"]

    # 原 ALLOW_STALE 的显式授权语义仍保留：no_new_data + stale 只有显式
    # allow_stale=1 才可继续，否则上面已经阻断。
    commands.clear()
    assert monitor_sync.main([
        "--series", "LS9M1", "--phase", "launch", "--allow-stale", "1",
    ]) == 0
    assert len(commands) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["gate"]["allow_stale_override"] is True


def test_workflow_dry_run_keeps_preview_cards(monkeypatch, capsys):
    monkeypatch.setattr(monitor_sync, "run_job", lambda job_id, params: _success_refresh())
    card = {"msg_type": "interactive", "card": {"header": {"title": {"tag": "plain_text", "content": "preview"}}}}

    def fake_run(cmd, **kwargs):
        assert "--dry-run" in cmd
        output_path = Path(cmd[cmd.index("--output") + 1])
        output_path.write_text(json.dumps(_monitor_contract(), ensure_ascii=False), encoding="utf-8")
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(card, ensure_ascii=False) + "\n" + json.dumps(_monitor_contract(), ensure_ascii=False),
            stderr="",
        )

    monkeypatch.setattr(monitor_sync.subprocess, "run", fake_run)
    assert monitor_sync.main(["--series", "LS9M1", "--phase", "launch", "--dry-run", "1"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["cards"] == [card]


@pytest.mark.parametrize("status", ["failed", "timeout", "verification_failed", "busy"])
def test_allow_stale_never_waives_non_freshness_blocks(monkeypatch, capsys, status):
    """ALLOW_STALE 只豁免 no_new_data_stale；不能绕过失败/超时/校验失败/busy。"""
    def fake_refresh(job_id, params):
        refresh = _success_refresh()
        refresh["status"] = "failed"
        refresh["returncode"] = 1
        refresh["summary_json"]["status"] = status
        return refresh

    monkeypatch.setattr(monitor_sync, "run_job", fake_refresh)
    commands = []
    monkeypatch.setattr(monitor_sync.subprocess, "run", lambda *a, **k: commands.append(a) or _fail())
    assert monitor_sync.main([
        "--series", "LS9M1", "--phase", "launch", "--allow-stale", "1",
    ]) == 1
    assert commands == []
    payload = json.loads(capsys.readouterr().out)
    assert "allow_stale_override" not in payload["result"]["gate"]


def test_allow_stale_does_not_waive_receipt_identity_mismatch(monkeypatch, capsys):
    def fake_refresh(job_id, params):
        refresh = _success_refresh()
        refresh["job_id"] = "data_refresh_daily"
        return refresh

    monkeypatch.setattr(monitor_sync, "run_job", fake_refresh)
    monkeypatch.setattr(monitor_sync.subprocess, "run", lambda *a, **k: _fail())
    assert monitor_sync.main(["--allow-stale", "1", "--series", "LS9M1"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["gate"]["code"] == "receipt_identity_mismatch"


def test_monitor_command_flags():
    cmd = monitor_sync.monitor_command(
        series=None, phase="launch", dry_run=False, allow_stale=True,
        refresh_ts="2026-12-18T10:00:00", output_path=Path("/tmp/out.json"),
    )
    assert "--series" not in cmd
    assert "--force-phase" not in cmd
    assert "--allow-stale" in cmd
    assert "--output" in cmd
    assert "--dry-run" not in cmd
    assert cmd[-1] == "/tmp/out.json" or "--output" in cmd
