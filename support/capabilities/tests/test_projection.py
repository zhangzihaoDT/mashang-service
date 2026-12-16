"""Projection generator and checker regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from support.capabilities import project


def _root(tmp_path):
    (tmp_path / "skills" / "alpha").mkdir(parents=True)
    (tmp_path / "jobs/config").mkdir(parents=True)
    (tmp_path / ".agents/plugins").mkdir(parents=True)
    (tmp_path / "docs/architecture").mkdir(parents=True)
    (tmp_path / "skills/alpha/SKILL.md").write_text(
        "---\nname: alpha\ndescription: test\n---\n\n# alpha\n", encoding="utf-8"
    )
    (tmp_path / "jobs/config/jobs_config.json").write_text(
        json.dumps({"feature_jobs": {}}), encoding="utf-8"
    )
    (tmp_path / ".agents/plugins/marketplace.json").write_text(
        json.dumps({"plugins": []}), encoding="utf-8"
    )
    manifest = {
        "schema_version": 1,
        "contract": "mashang-service.capability-consumption",
        "matrix_path": "docs/architecture/capability-consumption-matrix.md",
        "projection": {
            "hosts": {
                "dsh": {"link_root": ".dsh/skills"},
                "opencode": {"link_root": ".opencode/skills"},
            },
            "external_exceptions": [],
        },
        "capabilities": [
            {
                "id": "alpha",
                "kind": "skill",
                "status": "active",
                "canonical": "skills/alpha/SKILL.md",
                "tested": [],
                "callables": [],
                "jobs": [],
                "smoke_argv": [["{python}", "--version"]],
                "runtime_config": [],
                "side_effect": "read-only",
            }
        ],
        "capability_families": [],
        "agent_entries": [],
        "verification_runs": [],
    }
    (tmp_path / "registry.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def test_generate_then_verify_and_detect_missing_projection(tmp_path, monkeypatch):
    manifest = _root(tmp_path)
    monkeypatch.setattr(project, "ROOT", tmp_path)
    monkeypatch.setattr(project, "MANIFEST", tmp_path / "registry.json")

    changes = project.generate(manifest)
    assert any(".dsh/skills/alpha" in change for change in changes)
    project.generate_matrix(manifest)
    assert project.verify(manifest) == []
    assert (tmp_path / "docs/architecture/capability-consumption-matrix.md").is_file()

    (tmp_path / ".opencode/skills/alpha").unlink()
    problems = project.verify(manifest)
    assert any(".opencode/skills/alpha" in problem for problem in problems)


def test_duplicate_manifest_keys_are_rejected(tmp_path, monkeypatch):
    manifest = _root(tmp_path)
    text = json.dumps(manifest).replace(
        '"schema_version": 1,', '"schema_version": 1, "schema_version": 1,', 1
    )
    (tmp_path / "registry.json").write_text(text, encoding="utf-8")
    monkeypatch.setattr(project, "MANIFEST", tmp_path / "registry.json")

    with pytest.raises(project.ProjectionError, match="duplicate key"):
        project.load_manifest()


def test_verification_requires_both_hosts_and_a_safe_smoke():
    manifest = {"verification_runs": [
        {
            "host": "dsh",
            "status": "passed",
            "observed_capabilities": ["alpha"],
            "callable_smoked": ["alpha"],
        }
    ]}
    assert project._verification_state(manifest, "alpha") == "Partial"
    manifest["verification_runs"].append(
        {
            "host": "opencode",
            "status": "passed",
            "observed_capabilities": ["alpha"],
            "callable_smoked": [],
        }
    )
    assert project._verification_state(manifest, "alpha") == "Yes"


def test_verification_runs_validate_host_session_and_capability_ids():
    manifest = {
        "capabilities": [{"id": "alpha", "status": "active"}],
        "agent_entries": [],
        "verification_runs": [
            {
                "host": "dsh",
                "status": "passed",
                "session_id": "session-test",
                "created_at": "2026-12-16T00:00:00+08:00",
                "observed_capabilities": ["alpha"],
                "callable_smoked": ["missing"],
            }
        ],
    }
    assert project._validate_verification_runs(manifest)


def test_retired_skill_is_removed_from_projection(tmp_path, monkeypatch):
    manifest = _root(tmp_path)
    monkeypatch.setattr(project, "ROOT", tmp_path)
    monkeypatch.setattr(project, "MANIFEST", tmp_path / "registry.json")
    project.generate(manifest)

    skill = tmp_path / "skills/alpha/SKILL.md"
    original = skill.read_text(encoding="utf-8")
    skill.write_text(original.replace("description: test", "description: test\nstatus: retired"), encoding="utf-8")
    manifest["capabilities"][0]["status"] = "retired"
    (tmp_path / "registry.json").write_text(json.dumps(manifest), encoding="utf-8")

    changes = project.generate(manifest)
    assert any("removed retired .opencode/skills/alpha" in change for change in changes)
    assert not (tmp_path / ".opencode/skills/alpha").exists()
    assert not (tmp_path / ".dsh/skills/alpha").exists()
