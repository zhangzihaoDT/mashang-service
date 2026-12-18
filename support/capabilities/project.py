#!/usr/bin/env python3
"""Generate and verify Agent host Skill projections from Canonical skills/.

This utility only manages symlinks for active Canonical Skills. It never writes
Skill content, creates arbitrary aliases, or edits external upstream projections.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
import re
import sys
import tempfile
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "support/capabilities/registry.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jobs import catalog as job_catalog  # noqa: E402
from jobs.catalog import render_matrix_section, validate_catalog  # noqa: E402


class ProjectionError(RuntimeError):
    pass


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProjectionError(f"duplicate key in capability registry: {key}")
        result[key] = value
    return result


def load_manifest() -> dict:
    data = json.loads(
        MANIFEST.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
    )
    if data.get("contract") != "mashang-service.capability-consumption":
        raise ProjectionError("unsupported capability registry contract")
    if data.get("schema_version") != 1:
        raise ProjectionError("unsupported capability registry schema_version")
    return data


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ProjectionError(f"missing YAML frontmatter: {path.relative_to(ROOT)}")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ProjectionError(f"unterminated YAML frontmatter: {path.relative_to(ROOT)}")
    try:
        import yaml
        data = yaml.safe_load(text[4:end])
    except ImportError as exc:
        raise ProjectionError("PyYAML is required to parse Canonical Skill frontmatter") from exc
    except Exception as exc:
        raise ProjectionError(f"invalid YAML frontmatter {path.relative_to(ROOT)}: {exc}") from exc
    if not isinstance(data, dict):
        raise ProjectionError(f"frontmatter must be a mapping: {path.relative_to(ROOT)}")
    return data


def _safe_repo_path(raw: str, *, must_exist: bool = True) -> Path:
    if not isinstance(raw, str) or not raw or Path(raw).is_absolute():
        raise ProjectionError(f"expected repository-relative path, got: {raw!r}")
    candidate = (ROOT / raw).resolve(strict=False)
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ProjectionError(f"path escapes repository: {raw}")
    if must_exist and not candidate.exists():
        raise ProjectionError(f"referenced repository path does not exist: {raw}")
    return candidate


def _skills(manifest: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    active: dict[str, dict] = {}
    retired: dict[str, dict] = {}
    seen: set[str] = set()
    for item in manifest.get("capabilities", []):
        if item.get("kind") != "skill":
            continue
        skill_path = _safe_repo_path(item.get("canonical", ""))
        archived = item.get("status") == "retired" and item["canonical"].startswith("docs/archive/skills/")
        if archived and any(item.get(key) for key in ("callables", "jobs", "tested", "smoke_argv")):
            raise ProjectionError(f"archived Skill has active references: {item['id']}")
        base = ROOT / "docs/archive/skills" / item["id"] / "skills" if archived else ROOT / "skills"
        if skill_path.name != "SKILL.md" or skill_path.parent.parent != base.resolve() or skill_path.parent.name != item["id"]:
            raise ProjectionError(f"Canonical Skill must be skills/<name>/SKILL.md: {item.get('canonical')}")
        canonical_name = skill_path.parent.name
        name = item.get("projection_name", canonical_name)
        if name != canonical_name:
            raise ProjectionError(f"projection_name must match Canonical directory: {item.get('canonical')}")
        if name in seen:
            raise ProjectionError(f"duplicate Skill capability id: {name}")
        seen.add(name)
        if archived:
            retired[name] = item
            continue
        fm = _frontmatter(skill_path)
        expected_frontmatter_name = item.get("frontmatter_name", name)
        if fm.get("name") != expected_frontmatter_name:
            raise ProjectionError(f"frontmatter name mismatch: {item['canonical']} declares {fm.get('name')!r}, expected {expected_frontmatter_name!r}")
        aliases = item.get("name_aliases", [])
        if fm.get("name") != name and fm.get("name") not in aliases:
            raise ProjectionError(f"{name} frontmatter alias must be explicitly declared when different")
        status = item.get("status")
        if status in {"retired", "unavailable"}:
            if fm.get("status") != status:
                raise ProjectionError(f"{name} registry status={status} must match SKILL frontmatter status")
            retired[name] = item
        elif status == "active":
            if fm.get("status") in {"retired", "unavailable"}:
                raise ProjectionError(f"{name} frontmatter is retired but registry says active")
            active[name] = item
        else:
            raise ProjectionError(f"invalid status for {name}: {status!r}")
        _validate_capability_paths(item, name)
    canonical_dirs = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
    omitted = canonical_dirs - set(active) - {n for n, v in retired.items() if v["canonical"].startswith("skills/")}
    unknown = seen - canonical_dirs - {n for n, v in retired.items() if v["canonical"].startswith("docs/archive/skills/")}
    if omitted or unknown:
        raise ProjectionError(f"registry/canonical Skill mismatch: missing={sorted(omitted)}, unknown={sorted(unknown)}")
    return active, retired


def _validate_capability_paths(item: dict, capability_id: str) -> None:
    for field in ("tested", "callables"):
        paths = item.get(field, [])
        if not isinstance(paths, list):
            raise ProjectionError(f"{capability_id}.{field} must be a list")
        for raw in paths:
            # Makefile targets, shell labels and a few virtual directories use a prefix notation.
            if raw.startswith("Makefile:"):
                target = raw.split(":", 1)[1]
                makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
                if not re.search(rf"(?m)^{re.escape(target)}:", makefile):
                    raise ProjectionError(f"{capability_id} references missing Make target {target}")
                continue
            if raw.startswith("Codex "):
                continue
            if raw.startswith("jobs/") and raw != "jobs/cli.py":
                _safe_repo_path(raw)
                continue
            _safe_repo_path(raw)
    for job in item.get("jobs", []):
        jobs_path = ROOT / "jobs/config/jobs_config.json"
        jobs = json.loads(jobs_path.read_text(encoding="utf-8"))["feature_jobs"]
        if job not in jobs:
            raise ProjectionError(f"{capability_id} references unregistered Job: {job}")
    for raw in item.get("callable_commands", []):
        if not isinstance(raw, str) or not raw.strip() or "\n" in raw:
            raise ProjectionError(f"{capability_id} has invalid callable_commands entry")
    for smoke in item.get("smoke_argv", []):
        if not isinstance(smoke, list) or not smoke or not all(isinstance(token, str) for token in smoke):
            raise ProjectionError(f"{capability_id}.smoke_argv entries must be argv arrays")
        forbidden = {"--send", "--generate", "--refresh", "--force", "data-refresh", "allupdate"}
        if any(token in forbidden for token in smoke):
            raise ProjectionError(f"{capability_id} smoke_argv includes a potentially mutating/external token")
    for dep in item.get("runtime_config", []):
        if isinstance(dep, str):
            if not dep.strip():
                raise ProjectionError(f"{capability_id} has invalid runtime_config entry")
            continue
        if not isinstance(dep, dict) or not dep.get("name") or not dep.get("availability") or not dep.get("verification"):
            raise ProjectionError(f"{capability_id} runtime_config entries must declare name, availability, verification")
    for raw in item.get("negative_test", []):
        test_path = raw.split("::", 1)[0]
        _safe_repo_path(test_path)
    contract = item.get("command_contract")
    if contract:
        command_file = _safe_repo_path(contract.get("file", ""))
        text = command_file.read_text(encoding="utf-8")
        for snippet in contract.get("must_contain", []):
            if snippet not in text:
                raise ProjectionError(f"{capability_id} command contract missing required snippet: {snippet}")


def projection_target(host: str, name: str) -> str:
    if host in {".dsh", ".opencode"}:
        return f"../../skills/{name}"
    raise ProjectionError(f"unsupported host: {host}")


def _owned_names(manifest: dict) -> tuple[str, str, set[str], dict[str, dict[str, str]]]:
    roots = manifest["projection"]["hosts"]
    allowed_external: dict[str, set[str]] = {".dsh": set(), ".opencode": set()}
    retired: dict[str, dict[str, str]] = {".dsh": {}, ".opencode": {}}
    for item in manifest["projection"].get("external_exceptions", []):
        host = "." + item["host"] if not item["host"].startswith(".") else item["host"]
        if host not in allowed_external:
            raise ProjectionError(f"external exception has unsupported host: {host}")
        allowed_external[host].add(item["name"])
    for item in manifest.get("capabilities", []):
        if item.get("kind") != "skill" or item.get("status") not in {"retired", "unavailable"}:
            continue
        skill_path = _safe_repo_path(item["canonical"])
        name = skill_path.parent.name
        for host in retired:
            retired[host][name] = f"../../skills/{name}"
    return roots["dsh"]["link_root"], roots["opencode"]["link_root"], allowed_external, retired


def generate(manifest: dict) -> list[str]:
    active, _ = _skills(manifest)
    dsh_root, opencode_root, external, retired_links = _owned_names(manifest)
    expected = set(active)
    changes: list[str] = []
    for host_root, host_name in ((dsh_root, ".dsh"), (opencode_root, ".opencode")):
        directory = ROOT / host_root
        directory.mkdir(parents=True, exist_ok=True)
        desired = expected | external[host_name]
        for name, old_target in retired_links[host_name].items():
            link = directory / name
            if not link.exists() and not link.is_symlink():
                continue
            if not link.is_symlink() or os.readlink(link) != old_target:
                raise ProjectionError(f"refusing to remove non-matching retired projection: {link}")
            link.unlink()
            changes.append(f"removed retired {host_root}/{name}")
        for name in sorted(expected):
            link = directory / name
            target = projection_target(host_name, name)
            if link.is_symlink() and os.readlink(link) == target:
                continue
            if link.exists() or link.is_symlink():
                if link.is_dir() and not link.is_symlink():
                    raise ProjectionError(f"refusing to replace non-symlink Skill directory: {link}")
                link.unlink()
            link.symlink_to(target, target_is_directory=True)
            changes.append(f"created {host_root}/{name} -> {target}")
        for entry in sorted(directory.iterdir()):
            if entry.name in desired or entry.name.startswith(".") or entry.name == "README.md":
                continue
            if entry.is_symlink():
                # Never remove a non-canonical external projection implicitly.
                raise ProjectionError(f"unregistered Skill projection at {entry}; add explicit external exception or remove manually")
            if entry.is_dir():
                continue
    return changes


def _verify_external(manifest: dict, host: str, directory: Path) -> list[str]:
    problems = []
    for item in manifest["projection"].get("external_exceptions", []):
        item_host = "." + item["host"] if not item["host"].startswith(".") else item["host"]
        if item_host != host:
            continue
        link = directory / item["name"]
        if not link.is_symlink():
            problems.append(f"missing external projection symlink: {link.relative_to(ROOT)}")
            continue
        actual = os.readlink(link)
        if actual != item["target"]:
            problems.append(f"external projection target mismatch: {link.relative_to(ROOT)} -> {actual}")
        # External checkout availability is workstation-dependent and recorded as
        # runtime-only; a missing sibling checkout is not a repository defect.
    return problems


def _run_smokes(manifest: dict) -> list[str]:
    problems: list[str] = []
    project_python = ROOT / ".venv/bin/python"
    python_command = str(project_python) if project_python.is_file() else sys.executable
    groups = (
        ("capabilities", manifest.get("capabilities", [])),
        ("agent_entries", manifest.get("agent_entries", [])),
    )
    for collection, items in groups:
        for item in items:
            for index, argv in enumerate(item.get("smoke_argv", [])):
                command = [python_command if token == "{python}" else token for token in argv]
                try:
                    completed = subprocess.run(
                        command,
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                except (OSError, subprocess.TimeoutExpired) as exc:
                    problems.append(f"{item.get('id')}[{index}] smoke failed to start: {exc}")
                    continue
                if completed.returncode != 0:
                    tail = (completed.stderr or completed.stdout or "").strip().splitlines()[-3:]
                    problems.append(
                        f"{item.get('id')}[{index}] smoke failed (rc={completed.returncode}): "
                        + " | ".join(tail)
                    )
    return problems


def verify(manifest: dict) -> list[str]:
    problems: list[str] = []
    try:
        active, retired = _skills(manifest)
    except ProjectionError as exc:
        return [str(exc)]
    for name, item in active.items():
        if not item.get("smoke_argv"):
            problems.append(f"{name}: active Skill has no non-mutating smoke_argv")
    for item in manifest.get("agent_entries", []):
        if item.get("kind") == "command" and not item.get("smoke_argv"):
            problems.append(f"{item.get('id')}: OpenCode command has no non-mutating smoke_argv")
    problems.extend(_run_smokes(manifest))
    dsh_root, opencode_root, external, retired_links = _owned_names(manifest)
    for host_name, host_root in ((".dsh", dsh_root), (".opencode", opencode_root)):
        directory = ROOT / host_root
        expected = set(active) | external[host_name]
        if not directory.is_dir():
            problems.append(f"missing host skill directory: {host_root}")
            continue
        for name in sorted(active):
            link = directory / name
            wanted = projection_target(host_name, name)
            if not link.is_symlink():
                problems.append(f"{host_root}/{name} must be a symlink to Canonical Skill")
            elif os.readlink(link) != wanted:
                problems.append(f"{host_root}/{name} target mismatch: {os.readlink(link)} != {wanted}")
            elif not link.resolve(strict=False).joinpath("SKILL.md").is_file():
                problems.append(f"{host_root}/{name} has no readable SKILL.md")
        for name in sorted(retired):
            path = directory / name
            if path.exists() or path.is_symlink():
                problems.append(f"retired Skill must not be projected: {host_root}/{name}")
        for name, old_target in retired_links[host_name].items():
            path = directory / name
            if path.exists() or path.is_symlink():
                actual = os.readlink(path) if path.is_symlink() else None
                problems.append(f"retired projection still present: {host_root}/{name} ({actual})")
            if name in active:
                problems.append(f"projection cannot be both active and retired: {host_root}/{name}")
            if name in external[host_name]:
                problems.append(f"projection cannot be both external and retired: {host_root}/{name}")
        for entry in sorted(directory.iterdir()):
            if entry.name in expected or entry.name in {"README.md", ".DS_Store"} or entry.name.startswith("."):
                continue
            if entry.is_symlink():
                problems.append(f"unregistered Skill projection: {entry.relative_to(ROOT)}")
        problems.extend(_verify_external(manifest, host_name, directory))
    problems.extend(_validate_agent_entries(manifest))
    problems.extend(_validate_verification_runs(manifest))
    problems.extend(_validate_efficiency_evidence(manifest))
    problems.extend(validate_catalog(_jobs_config()))
    return problems


def _jobs_config() -> dict:
    data = json.loads(
        (ROOT / "jobs/config/jobs_config.json").read_text(encoding="utf-8")
    )
    return data.get("feature_jobs", {})


def _capability_job_links(manifest: dict) -> dict[str, list[str]]:
    """Map each Job ID to the registered capabilities/agent entries that name it."""
    owners: dict[str, list[str]] = {}

    def add(job_id: str, owner: str) -> None:
        if job_id not in owners:
            owners[job_id] = []
        if owner not in owners[job_id]:
            owners[job_id].append(owner)

    for item in manifest.get("capabilities", []):
        for job_id in item.get("jobs", []):
            add(job_id, item.get("id", "?"))
    for item in manifest.get("agent_entries", []):
        for job_id in item.get("jobs", []):
            add(job_id, item.get("id", "?"))
    for family in manifest.get("capability_families", []):
        jobs = family.get("jobs", [])
        if isinstance(jobs, list):
            for job_id in jobs:
                add(job_id, family.get("id", "?"))
    return owners


def _validate_agent_entries(manifest: dict) -> list[str]:
    problems: list[str] = []
    jobs_source = ROOT / "jobs/config/jobs_config.json"
    all_jobs = set(json.loads(jobs_source.read_text(encoding="utf-8"))["feature_jobs"])
    # A Job is covered when any capability, agent entry or capability family
    # names it explicitly. The family wildcard is intentionally gone.
    family_jobs: set[str] = set()
    for item in manifest.get("capabilities", []):
        family_jobs.update(item.get("jobs", []))
    for item in manifest.get("agent_entries", []):
        family_jobs.update(item.get("jobs", []))

    def check_reference(raw: str, label: str) -> None:
        if not isinstance(raw, str) or not raw:
            problems.append(f"{label}: invalid reference {raw!r}")
            return
        if raw.startswith("Makefile:"):
            target = raw.split(":", 1)[1]
            if not re.search(rf"(?m)^{re.escape(target)}:", (ROOT / "Makefile").read_text(encoding="utf-8")):
                problems.append(f"{label}: missing Make target {target}")
            return
        if raw == "jobs-list" or raw.startswith("Codex "):
            return
        try:
            _safe_repo_path(raw)
        except ProjectionError as exc:
            problems.append(f"{label}: {exc}")

    for item in manifest.get("agent_entries", []):
        item_id = item.get("id", "?")
        try:
            _validate_capability_paths(item, item_id)
        except ProjectionError as exc:
            problems.append(str(exc))
        check_reference(item.get("canonical", ""), item_id)
        for raw in item.get("tested", []) + item.get("callables", []):
            check_reference(raw, item_id)

    for family in manifest.get("capability_families", []):
        family_id = family.get("id", "?")
        kind = family.get("kind")
        if kind == "production-family":
            for raw in family.get("implementation", []) + family.get("tested", []):
                check_reference(raw, family_id)
            for raw in family.get("discoverable_from", []):
                check_reference(raw, family_id)
            jobs = family.get("jobs", [])
            if jobs == "*registered*":
                family_jobs.update(all_jobs)
            elif isinstance(jobs, list):
                for job in jobs:
                    if job not in all_jobs:
                        problems.append(f"{family_id}: unregistered Job {job}")
                family_jobs.update(jobs)
            else:
                problems.append(f"{family_id}: jobs must be a list or '*registered*'")
        elif kind == "inventory-family":
            for field in ("inventory_source", "callable_targets_source"):
                raw = family.get(field)
                if raw:
                    check_reference(raw, family_id)
            for raw in family.get("discoverable_from", []):
                check_reference(raw, family_id)
        else:
            problems.append(f"unsupported capability family kind: {kind}")
        for dep in family.get("runtime_config", []):
            if not isinstance(dep, str) or not dep.strip():
                problems.append(f"{family_id}: invalid runtime_config entry")

    if family_jobs != all_jobs:
        problems.append(
            f"capability-family Job inventory drift: missing={sorted(all_jobs-family_jobs)}, "
            f"stale={sorted(family_jobs-all_jobs)}"
        )

    marketplace = ROOT / ".agents/plugins/marketplace.json"
    if not marketplace.is_file():
        problems.append("missing .agents/plugins/marketplace.json")
    else:
        data = json.loads(marketplace.read_text(encoding="utf-8"))
        sources = {
            plugin.get("name"): plugin.get("source", {}).get("path")
            for plugin in data.get("plugins", [])
        }
        for item in manifest.get("agent_entries", []):
            if item.get("kind") != "plugin":
                continue
            plugin_id = item["id"].removesuffix("-plugin")
            if plugin_id not in sources:
                problems.append(f"plugin {plugin_id} is missing from .agents marketplace")
            elif not (ROOT / sources[plugin_id]).is_dir():
                problems.append(f"plugin marketplace path missing: {sources[plugin_id]}")
    return problems


def _validate_verification_runs(manifest: dict) -> list[str]:
    problems: list[str] = []
    active_ids = {
        item["id"] for item in manifest.get("capabilities", [])
        if item.get("status") != "retired" and item.get("status") != "unavailable"
    }
    active_ids.update(item.get("id") for item in manifest.get("agent_entries", []))
    # Historical observations remain auditable, but cannot validate new runs.
    retired_on = {
        name: item["retired_on"]
        for item in manifest.get("capabilities", [])
        if item.get("status") == "retired" and item.get("retired_on")
        for name in [item["id"], *item.get("retired_commands", [])]
    }
    for run in manifest.get("verification_runs", []):
        label = f"verification run {run.get('session_id', '<missing>')}"
        if run.get("host") not in {"dsh", "opencode"}:
            problems.append(f"{label}: unsupported host {run.get('host')!r}")
        if run.get("status") != "passed":
            problems.append(f"{label}: status must be 'passed'")
        if not run.get("session_id"):
            problems.append(f"{label}: missing session_id")
        if not run.get("created_at"):
            problems.append(f"{label}: missing created_at")
        observed = run.get("observed_capabilities", [])
        callable_names = run.get("callable_smoked", [])
        if not isinstance(observed, list) or not isinstance(callable_names, list):
            problems.append(f"{label}: observed/callable lists are required")
            continue
        for name in observed + callable_names:
            day = str(run.get("created_at", ""))[:10]
            try:
                historical = name in retired_on and date.fromisoformat(day) < date.fromisoformat(retired_on[name])
            except ValueError:
                historical = False
            if name not in active_ids and not historical:
                problems.append(f"{label}: unknown or retired capability {name}")
        if not set(callable_names) <= set(observed):
            problems.append(f"{label}: callable_smoked must be a subset of observed_capabilities")
    return problems


def _verification_state(manifest: dict, name: str) -> str:
    """Require both hosts to observe a capability plus at least one safe callable smoke."""
    hosts: set[str] = set()
    callable_seen = False
    for run in manifest.get("verification_runs", []):
        if run.get("status") != "passed":
            continue
        observed = run.get("observed_capabilities", [])
        callable_names = run.get("callable_smoked", [])
        if name in observed or name in callable_names:
            hosts.add(run.get("host"))
        if name in callable_names:
            callable_seen = True
    if {"dsh", "opencode"} <= hosts and callable_seen:
        return "Yes"
    if hosts:
        return "Partial"
    return "No"


def _efficiency_evidence_for(manifest: dict, name: str) -> list[dict]:
    return [
        item for item in manifest.get("efficiency_evidence", [])
        if name in item.get("capabilities", [])
    ]


def _efficiency_state(manifest: dict, name: str) -> str:
    """Efficient is evidence-backed: only an accepted, gated benchmark earns Yes."""
    evidence = _efficiency_evidence_for(manifest, name)
    if any(item.get("status") == "passed" for item in evidence):
        return "Yes"
    if evidence:
        return "Partial"
    return "No"


def _validate_efficiency_evidence(manifest: dict) -> list[str]:
    problems: list[str] = []
    active_ids = {
        item["id"] for item in manifest.get("capabilities", [])
        if item.get("status") not in {"retired", "unavailable"}
    }
    active_ids.update(item.get("id") for item in manifest.get("agent_entries", []))
    seen: set[str] = set()
    for item in manifest.get("efficiency_evidence", []):
        label = f"efficiency evidence {item.get('id', '<missing>')}"
        evidence_id = item.get("id")
        if not evidence_id:
            problems.append(f"{label}: missing id")
        elif evidence_id in seen:
            problems.append(f"{label}: duplicate id")
        seen.add(evidence_id)
        if item.get("status") not in {"passed", "partial", "failed"}:
            problems.append(f"{label}: status must be passed, partial, or failed")
        capabilities = item.get("capabilities", [])
        if not isinstance(capabilities, list) or not capabilities:
            problems.append(f"{label}: capabilities must be a non-empty list")
        else:
            for name in capabilities:
                if name not in active_ids:
                    problems.append(f"{label}: unknown or retired capability {name}")
        if not item.get("scope"):
            problems.append(f"{label}: missing scope")
        if not item.get("recorded_at"):
            problems.append(f"{label}: missing recorded_at")
        for field in ("summary_path", "protocol_path"):
            try:
                _safe_repo_path(item.get(field, ""))
            except ProjectionError as exc:
                problems.append(f"{label}: {field}: {exc}")
        summary_path = item.get("summary_path")
        if item.get("status") == "passed" and isinstance(summary_path, str):
            try:
                summary = json.loads(_safe_repo_path(summary_path).read_text(encoding="utf-8"))
                acceptance = summary.get("acceptance") if isinstance(summary, dict) else None
                if not isinstance(acceptance, dict) or acceptance.get("meets_release_gate") is not True:
                    problems.append(f"{label}: passed evidence must have acceptance.meets_release_gate=true")
            except (OSError, json.JSONDecodeError) as exc:
                problems.append(f"{label}: unreadable summary: {exc}")
    return problems


def render_matrix(manifest: dict) -> str:
    active, retired = _skills(manifest)
    dsh_root, opencode_root, external, retired_links = _owned_names(manifest)
    lines = [
        "# Capability Consumption Matrix",
        "",
        "> 由 `support/capabilities/registry.json` 生成。`Yes` 表示仓内可证明，`Partial` 表示存在条件或未全覆盖；`Verified` 仅指两个宿主独立新 Session 实际发现并完成登记的无副作用调用 smoke，不等于生产业务结果或外部授权。`Efficient` 仅指已登记且通过验收门槛的效率基准证据，不等于没有基准的能力不值得使用；七维定义见 `docs/architecture/capability-maturity-v1.md`。",
        "",
        "| Capability | Implemented | Tested | Discoverable | Configured | Callable | Verified | Efficient | Evidence / boundary |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name in sorted(active):
        item=active[name]
        tested="Yes" if item.get("tested") else "No"
        callable_state="Yes" if item.get("callables") else "No"
        runtime_entries = item.get("runtime_config", [])
        unverified_runtime = any(
            isinstance(dep, dict) and dep.get("availability") in {
                "runtime-only", "runtime-only-secret", "runtime-only-optional",
                "external-admin", "external-checkout", "per-request-explicit",
            }
            for dep in runtime_entries
        )
        configured="Partial" if unverified_runtime else "Yes"
        discovery="OpenCode:Yes; DSH:Yes"
        verified = _verification_state(manifest, name)
        runtime_text = "; ".join(
            dep if isinstance(dep, str) else f"{dep['name']} [{dep['availability']}: {dep['verification']}]"
            for dep in runtime_entries
        ) or "none"
        evidence=f"Canonical `{item['canonical']}`; host links generated from manifest; runtime: {runtime_text}; side effect: {item.get('side_effect','unspecified')}"
        efficiency = _efficiency_state(manifest, name)
        for evidence_item in _efficiency_evidence_for(manifest, name):
            evidence += f"; efficiency: {evidence_item.get('id')} ({evidence_item.get('status')})"
        if item.get("verification_note"):
            evidence += "; note: " + item["verification_note"]
        if item.get("negative_test"):
            evidence += "; negative tests: " + ", ".join(item["negative_test"])
        lines.append(f"| `{name}` | Yes | {tested} | {discovery} | {configured} | {callable_state} | {verified} | {efficiency} | {evidence} |")
    for name in sorted(retired):
        evidence=retired[name].get("reason", "retired Canonical Skill; not projected")
        lines.append(f"| `{name}` (retired) | Historical | N/A | No | N/A | No | N/A | N/A | {evidence} |")
    jobs_count = len(json.loads(
        (ROOT / "jobs/config/jobs_config.json").read_text(encoding="utf-8")
    ).get("feature_jobs", {}))
    for item in manifest.get("agent_entries", []):
        kind = item.get("kind", "?")
        tested = "Yes" if item.get("tested") else "No"
        if kind == "plugin":
            discovery = "Codex marketplace"
            callable_state = "Yes"
            configured = "Partial"
            evidence = (
                "Installable via local Codex marketplace; "
                + "runtime: " + ", ".join(item.get("runtime_config", []))
                + "; no snapshot or credentials bundled."
            )
        elif kind == "command":
            discovery = "OpenCode command"
            callable_state = "Yes" if item.get("callable_commands") else "No"
            configured = "Partial" if item.get("runtime_config") else "Yes"
            evidence = (
                "OpenCode command contract; commands: "
                + "; ".join(item.get("callable_commands", []))
            )
        else:
            discovery = "unspecified"
            callable_state = "Partial"
            configured = "Partial"
            evidence = "unspecified Agent entry kind"
        verified = _verification_state(manifest, item.get("id"))
        efficiency = _efficiency_state(manifest, item.get("id"))
        lines.append(
            f"| `{item['id']}` | Yes | {tested} | {discovery} | {configured} | {callable_state} | {verified} | {efficiency} | {evidence} |"
        )
    for item in manifest.get("projection", {}).get("external_exceptions", []):
        lines.append(f"| `{item['name']}` upstream exception | External | External | {item['host']} only | Partial | Yes | No | No | {item['reason']} |")
    for family in manifest.get("capability_families", []):
        kind = family.get("kind")
        if kind == "production-family":
            jobs_marker = family.get("jobs", [])
            if jobs_marker == "*registered*":
                family_jobs = jobs_count
                job_evidence = f"All {jobs_count} Jobs checked against `jobs/config/jobs_config.json`"
            else:
                family_jobs = len(jobs_marker) if isinstance(jobs_marker, list) else 0
                job_evidence = f"{family_jobs} Jobs checked against `jobs/config/jobs_config.json`"
            lines.append(
                f"| `{family['id']}` production family | Yes | Partial | "
                f"{', '.join(family.get('discoverable_from', []))} | Partial | Yes | No | No | "
                f"{job_evidence}; broad family still needs per-entry Agent behavioral verification. |"
            )
        elif kind == "inventory-family":
            source = family.get("inventory_source", "")
            lines.append(
                f"| `{family['id']}` inventory family | Yes | Partial | "
                f"{', '.join(family.get('discoverable_from', []))} | Partial | Partial | No | No | "
                f"Inventory source `{source}`; not every entry is individually enrolled or behaviorally verified. |"
            )
        else:
            lines.append(
                f"| `{family['id']}` | Partial | Partial | Partial | Partial | Partial | No | No | "
                f"Unsupported family kind `{kind}`. |"
            )
    jobs_config = _jobs_config()
    if jobs_config:
        lines.append("")
        lines.append(render_matrix_section(jobs_config, _capability_job_links(manifest)))
    lines.extend([
        "",
        "## Inventory counts",
        "",
        f"- Canonical Skills: {len(active)}; active/projectable: {len(active)}; retired/unavailable: {len(retired)}.",
        f"- Host projections: `.dsh`: {len(active)} active Skills; `.opencode`: {len(active)} active Skills + {sum(len(v) for v in external.values())} explicit upstream exceptions.",
        f"- Non-Skill Agent entries: {len(manifest.get('agent_entries', []))}; production/inventory families: {len(manifest.get('capability_families', []))}; registered Jobs: {jobs_count}.",
        "- `Verified=Yes` requires both DSH and OpenCode independent new-Session evidence; `Partial` means one host or no safe callable smoke; `No` means no recorded evidence. It does not prove production data results or external authorization.",
        "- `Efficient=Yes` requires a registered, accepted efficiency benchmark with a quality-equivalent fresh-session control and all approved thresholds met; `Partial` means registered evidence did not pass all gates; `No` means no recorded efficiency evidence (not a claim of slowness); retired rows are `N/A`.",
        "",
    ])
    efficiency_evidence = manifest.get("efficiency_evidence", [])
    if efficiency_evidence:
        lines.extend(["## Efficiency benchmark evidence", ""])
        for item in efficiency_evidence:
            lines.append(
                f"- `{item.get('id')}` / {item.get('status')} / "
                f"{', '.join(item.get('capabilities', []))} / {item.get('recorded_at')}"
            )
            if item.get("scope"):
                lines.append(f"  - {item['scope']}")
            if item.get("summary_path"):
                lines.append(f"  - Summary: `{item['summary_path']}`")
        lines.append("")
    runs = manifest.get("verification_runs", [])
    if runs:
        lines.extend(["## Independent verification runs", ""])
        for run in runs:
            lines.append(
                f"- `{run.get('host')}` / `{run.get('session_id')}` / {run.get('created_at')} / "
                f"{run.get('status')} / observed {len(run.get('observed_capabilities', []))}; "
                f"safe callable {len(run.get('callable_smoked', []))}."
            )
            if run.get("notes"):
                lines.append(f"  - {run['notes']}")
        lines.append("")
    return "\n".join(lines)


def generate_matrix(manifest: dict) -> None:
    matrix = _safe_repo_path(manifest["matrix_path"], must_exist=False)
    matrix.parent.mkdir(parents=True, exist_ok=True)
    matrix.write_text(render_matrix(manifest), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify projections and manifest references; do not write")
    parser.add_argument("--generate", action="store_true", help="write active host symlinks and matrix")
    parser.add_argument("--write-matrix", action="store_true", help="write the generated matrix only")
    args=parser.parse_args(argv)
    try:
        manifest=load_manifest()
        if args.generate:
            for change in generate(manifest): print(change)
            generate_matrix(manifest)
            job_catalog.generate_catalog(_jobs_config(), ROOT / "docs/jobs/job_catalog.md")
            print(f"Job Catalog written: docs/jobs/job_catalog.md ({len(_jobs_config())} jobs)")
        elif args.write_matrix:
            generate_matrix(manifest)
            job_catalog.generate_catalog(_jobs_config(), ROOT / "docs/jobs/job_catalog.md")
        if args.check or not (args.generate or args.write_matrix):
            problems=verify(manifest)
            if problems:
                print("Capability projection check FAILED:", file=sys.stderr)
                for problem in problems: print(f"- {problem}",file=sys.stderr)
                return 1
            expected=render_matrix(manifest)
            matrix=ROOT / manifest["matrix_path"]
            if not matrix.is_file() or matrix.read_text(encoding="utf-8") != expected:
                print(f"generated capability matrix is stale: {manifest['matrix_path']}",file=sys.stderr)
                return 1
            expected_catalog = job_catalog.render_catalog(_jobs_config())
            catalog = ROOT / "docs/jobs/job_catalog.md"
            if not catalog.is_file() or catalog.read_text(encoding="utf-8") != expected_catalog:
                print(
                    "generated Job Catalog is stale: docs/jobs/job_catalog.md",
                    file=sys.stderr,
                )
                return 1
            print(f"Capability projection check passed: {len(_skills(manifest)[0])} canonical Skills, 2 hosts.")
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError, ProjectionError) as exc:
        print(f"Capability projection check failed: {exc}",file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
