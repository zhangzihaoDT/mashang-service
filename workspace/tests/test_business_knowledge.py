"""Verify discovery against repository definitions, without dataset access."""
import json
import subprocess
import sys

import pytest

from workspace.utils import business_knowledge as kb


def cli(*args):
    proc = subprocess.run([sys.executable, kb.SCRIPT, *args, "--format", "json"],
                          cwd=kb.PROJECT_ROOT, capture_output=True, text=True)
    payload = json.loads(proc.stdout)
    assert (proc.returncode == 0) == (payload["status"] == "success")
    return payload


def test_namespaces_and_sources():
    rows = kb.lookup("all")
    assert {r["kind"] for r in rows} == {"entity", "metric", "rule", "methodology", "insight"}
    assert len({r["source"] for r in rows}) == len(rows)
    for row in rows:
        path, anchor = row["source"].split("#")
        text = (kb.PROJECT_ROOT / path).read_text(encoding="utf-8")
        if path == kb.PLAYBOOK:
            assert f"## {anchor}\n" in text
        elif path == kb.LAUNCH:
            assert (kb.PROJECT_ROOT / row["detail"]["script"]).is_file()
            assert row["boundary"]
        else:
            node = json.loads(text)
            for field in anchor.split("."):
                node = node[field]
            assert node


def test_ambiguous_family_and_generation():
    payload = cli("--query", "ls8")
    assert payload["warnings"]
    rows = payload["result"]["tables"][0]["rows"]
    assert {r["name"] for r in rows} == {"LS8 车系", "LS8 代际"}
    assert kb.lookup("entity", "LS8代际")[0]["detail"]["generation"] == "LS8"


@pytest.mark.parametrize("term,gen,power", [
    ("ls6m2", "CM2", "纯电"), ("LS6 T1", "CM2", "增程"), ("ls8 t1", "LS8Neo", "纯电"),
])
def test_exact_routes_keep_power(term, gen, power):
    row, = kb.lookup("entity", term)
    assert row["detail"]["generation"] == gen
    assert row["detail"]["power_type"] == power


def test_unknown_route_is_not_guessed():
    assert cli("--knowledge", "entity", "--query", "T1")["status"] == "error"


def test_knowledge_boundaries():
    row, = kb.lookup("insight", "CM0")
    assert row["detail"]["updated_source"] and row["detail"]["updated_at"]
    assert row["boundary"]
    assert "placeholder_ids" not in json.dumps(kb.lookup("rule", "销售监控"))
    derived, = kb.lookup("metric", "线索转锁单天数")
    assert "#derived_metrics." in derived["source"]
    assert len(kb.lookup("methodology")) >= 7


def test_conflict_rejected():
    b = json.loads((kb.PROJECT_ROOT / kb.BUSINESS).read_text())
    b["generation_terminology_mapping"]["LS8"].append("LS6 T1")
    with pytest.raises(ValueError, match="冲突"):
        list(kb.entities(b))
