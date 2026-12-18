#!/usr/bin/env python3
"""Derive the Job Catalog and its documentation from jobs_config.json.

`jobs/config/jobs_config.json` is the single source of truth for Job discovery:
this module does not invent another list. It only projects the declared jobs
into a machine-readable list/contract and generated Markdown documents.

Usage:
    python -m jobs.catalog --generate   # write docs/jobs/job_catalog.md
    python -m jobs.catalog --check      # validate metadata + generated file freshness
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "jobs/config/jobs_config.json"
CATALOG_PATH = ROOT / "docs/jobs/job_catalog.md"

CATALOG_FIELDS = (
    "category",
    "intent",
    "side_effect",
    "authorization",
    "applicable_when",
    "not_applicable_when",
    "input_contract",
    "output_contract",
)
SIDE_EFFECTS = (
    "read-only",
    "production-write",
    "model-generation-on-render",
    "production-write+external-notify",
)
REQUIRED_PARAM = "required"


class CatalogError(ValueError):
    """The Job Catalog metadata is incomplete or inconsistent."""


def load_feature_jobs(path: Path = CONFIG_PATH) -> dict[str, dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    jobs = data.get("feature_jobs")
    if not isinstance(jobs, dict):
        raise CatalogError("jobs_config.json 缺少 feature_jobs 对象")
    return jobs


def required_params(job: dict) -> list[str]:
    params = job.get("params") or {}
    return [name for name, meta in params.items() if isinstance(meta, dict) and meta.get(REQUIRED_PARAM)]


def optional_params(job: dict) -> list[str]:
    return [name for name in (job.get("params") or {}) if name not in required_params(job)]


def brief_job(job_id: str, job: dict) -> dict:
    """Compact entry for `jobs.cli --list --format json`."""
    return {
        "job_id": job_id,
        "label": job.get("label", ""),
        "category": job.get("category", ""),
        "intent": job.get("intent", ""),
        "side_effect": job.get("side_effect", ""),
        "required_params": required_params(job),
        "timeout_seconds": job.get("timeout_seconds"),
    }


def describe_job(job_id: str, job: dict) -> dict:
    """Full per-Job execution contract for `jobs.cli --describe JOB_ID`."""
    return {
        "schema_version": 1,
        "job_id": job_id,
        "label": job.get("label", ""),
        "module": job.get("module", ""),
        "category": job.get("category", ""),
        "intent": job.get("intent", ""),
        "side_effect": job.get("side_effect", ""),
        "authorization": job.get("authorization", ""),
        "applicable_when": job.get("applicable_when", []),
        "not_applicable_when": job.get("not_applicable_when", []),
        "params": job.get("params") or {},
        "required_params": required_params(job),
        "optional_params": optional_params(job),
        "input_contract": job.get("input_contract", ""),
        "output_contract": job.get("output_contract", ""),
        "timeout_seconds": job.get("timeout_seconds"),
        "summary": job.get("summary"),
        "argv_template": job.get("argv_template", []),
        "cwd": job.get("cwd", "{repo_root}"),
    }


def _as_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return []


def validate_catalog(jobs: dict[str, dict] | None = None) -> list[str]:
    """Return a list of missing/invalid metadata problems for every Job."""
    if jobs is None:
        jobs = load_feature_jobs()
    problems: list[str] = []
    for job_id, job in jobs.items():
        label = f"jobs_config feature_jobs.{job_id}"
        for field in CATALOG_FIELDS:
            if field not in job:
                problems.append(f"{label}: missing {field}")
        for field in ("category", "intent", "side_effect", "authorization", "input_contract", "output_contract"):
            if field in job and not str(job.get(field) or "").strip():
                problems.append(f"{label}: empty {field}")
        if job.get("side_effect") and job["side_effect"] not in SIDE_EFFECTS:
            problems.append(f"{label}: unsupported side_effect {job.get('side_effect')!r}")
        for field in ("applicable_when", "not_applicable_when"):
            if field in job and not _as_list(job.get(field)):
                problems.append(f"{label}: {field} must be a non-empty list or string")
        timeout = job.get("timeout_seconds")
        if not isinstance(timeout, int) or timeout <= 0:
            problems.append(f"{label}: timeout_seconds must be a positive integer")
        params = job.get("params")
        if not isinstance(params, dict):
            problems.append(f"{label}: params must be an object")
        elif not isinstance(job.get("argv_template"), list) or not job["argv_template"]:
            problems.append(f"{label}: argv_template must be a non-empty list")
    return problems


def _md(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _join_sentences(value: Any) -> str:
    return "；".join(item.rstrip("。；") for item in _as_list(value))


def _param_line(name: str, meta: dict) -> str:
    parts = [f"`{name}`", str(meta.get("type", "str"))]
    if meta.get("required"):
        parts.append("必填")
    if "default" in meta:
        parts.append(f"默认 `{meta['default']}`")
    if "pattern" in meta:
        parts.append(f"pattern `{meta['pattern']}`")
    return " — ".join(parts[:1]) + "（" + "，".join(parts[1:]) + "）"


def contract_text(job_id: str, job: dict) -> str:
    """Human-readable single-Job contract (used by `--describe`)."""
    params = job.get("params") or {}
    lines = [
        f"Job: {job_id}",
        f"label: {job.get('label', '')}",
        f"category: {job.get('category', '')}",
        f"intent: {job.get('intent', '')}",
        f"side_effect: {job.get('side_effect', '')}",
        f"authorization: {job.get('authorization', '')}",
        f"timeout_seconds: {job.get('timeout_seconds')}",
        "applicable_when:",
    ]
    lines.extend(f"  - {item}" for item in _as_list(job.get("applicable_when")))
    lines.append("not_applicable_when:")
    lines.extend(f"  - {item}" for item in _as_list(job.get("not_applicable_when")))
    lines.append("params:")
    if params:
        for name, meta in params.items():
            lines.append(f"  - {_param_line(name, meta)}")
    else:
        lines.append("  - (none)")
    lines.extend(
        [
            f"input_contract: {job.get('input_contract', '')}",
            f"output_contract: {job.get('output_contract', '')}",
            f"cwd: {job.get('cwd', '{repo_root}')}",
            "argv_template: " + " ".join(str(token) for token in job.get("argv_template", [])),
        ]
    )
    return "\n".join(lines)


def _catalog_header() -> list[str]:
    return [
        "# Job Catalog",
        "",
        "> 本文件由 `python -m jobs.catalog --generate` 从 "
        "`jobs/config/jobs_config.json` 生成，请勿手工编辑。",
        "> 结构化发现：`python -m jobs.cli --list --format json`；"
        "单项执行契约：`python -m jobs.cli --describe JOB_ID --format json`。",
        "",
        "## 先直接、再发现",
        "",
        "1. Skill 的已知任务路由已经给出 Job（如 Query ID → `auto-*`）：直接按参数调用，"
        "**不要**先 `--list`、`--describe` 或读 README。",
        "2. 只有参数、副作用或输出契约不确定时，运行一次 "
        "`python -m jobs.cli --describe JOB_ID --format json`。",
        "3. 仍不知道用哪个 Job 时，才运行 `python -m jobs.cli --list --format json` 或阅读本目录。",
        "",
    ]


def render_catalog(jobs: dict[str, dict]) -> str:
    """Render the complete generated Job Catalog Markdown document."""
    lines = _catalog_header()
    lines.extend(
        [
            "## 路由规则",
            "",
            "| 类别 | Job | 何时使用 | 何时不用 |",
            "|---|---|---|---|",
        ]
    )
    for job_id, job in jobs.items():
        lines.append(
            "| {category} | `{job_id}` | {when} | {not_when} |".format(
                category=_md(job.get("category", "")),
                job_id=job_id,
                when=_md(_join_sentences(job.get("applicable_when"))),
                not_when=_md(_join_sentences(job.get("not_applicable_when"))),
            )
        )
    lines.extend(
        [
            "",
            "## 总表",
            "",
            "| Job ID | 名称 | 类别 | 意图 | 副作用 | 必填参数 | 超时(秒) |",
            "|---|---|---|---|---|---|---:|",
        ]
    )
    for job_id, job in jobs.items():
        lines.append(
            "| `{job_id}` | {label} | {category} | {intent} | `{side}` | {req} | {timeout} |".format(
                job_id=job_id,
                label=_md(job.get("label", "")),
                category=_md(job.get("category", "")),
                intent=_md(job.get("intent", "")),
                side=job.get("side_effect", ""),
                req=", ".join(f"`{name}`" for name in required_params(job)) or "—",
                timeout=job.get("timeout_seconds"),
            )
        )
    lines.extend(["", "## 逐项执行契约", ""])
    for job_id, job in jobs.items():
        lines.extend(
            [
                f"### `{job_id}` · {job.get('label', '')}",
                "",
                f"- **类别**：{job.get('category', '')}",
                f"- **意图**：{job.get('intent', '')}",
                f"- **副作用**：`{job.get('side_effect', '')}`",
                f"- **授权**：{job.get('authorization', '')}",
                f"- **超时**：{job.get('timeout_seconds')} 秒",
                "- **适用**：" + _join_sentences(job.get("applicable_when")),
                "- **不适用**：" + _join_sentences(job.get("not_applicable_when")),
                "- **参数**：",
            ]
        )
        params = job.get("params") or {}
        if params:
            for name, meta in params.items():
                lines.append("  - " + _param_line(name, meta))
        else:
            lines.append("  - （无）")
        lines.extend(
            [
                f"- **输入契约**：{job.get('input_contract', '')}",
                f"- **输出契约**：{job.get('output_contract', '')}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_matrix_section(jobs: dict[str, dict], capability_links: dict[str, list[str]] | None = None) -> str:
    """Render the Job Catalog section appended to the Capability Consumption Matrix."""
    capability_links = capability_links or {}
    lines = [
        "## Job Catalog",
        "",
        "> 由 `jobs/config/jobs_config.json` 自动生成；逐项契约见 "
        "`docs/jobs/job_catalog.md`（`python -m jobs.cli --describe JOB_ID --format json`）。",
        "",
        "| Job ID | 类别 | 意图 | 副作用 | 必填参数 | 能力 |",
        "|---|---|---|---|---|---|",
    ]
    for job_id, job in jobs.items():
        links = capability_links.get(job_id, [])
        lines.append(
            "| `{job_id}` | {category} | {intent} | `{side}` | {req} | {links} |".format(
                job_id=job_id,
                category=_md(job.get("category", "")),
                intent=_md(job.get("intent", "")),
                side=job.get("side_effect", ""),
                req=", ".join(f"`{name}`" for name in required_params(job)) or "—",
                links=", ".join(f"`{name}`" for name in links) or "—",
            )
        )
    return "\n".join(lines)


def generate_catalog(jobs: dict[str, dict] | None = None, path: Path = CATALOG_PATH) -> None:
    if jobs is None:
        jobs = load_feature_jobs()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_catalog(jobs), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--generate", action="store_true", help="write the generated Job Catalog Markdown")
    group.add_argument("--check", action="store_true", help="validate metadata and generated catalog freshness")
    args = parser.parse_args(argv)

    try:
        jobs = load_feature_jobs()
        problems = validate_catalog(jobs)
        if problems:
            print("Job Catalog check FAILED:", file=sys.stderr)
            for problem in problems:
                print(f"- {problem}", file=sys.stderr)
            return 1
        if args.generate:
            generate_catalog(jobs)
            print(f"Job Catalog written: {CATALOG_PATH.relative_to(ROOT)} ({len(jobs)} jobs)")
            return 0
        expected = render_catalog(jobs)
        if not CATALOG_PATH.is_file() or CATALOG_PATH.read_text(encoding="utf-8") != expected:
            print(
                f"generated Job Catalog is stale: {CATALOG_PATH.relative_to(ROOT)}; "
                "run python -m jobs.catalog --generate",
                file=sys.stderr,
            )
            return 1
        print(f"Job Catalog check passed: {len(jobs)} jobs")
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Job Catalog check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
