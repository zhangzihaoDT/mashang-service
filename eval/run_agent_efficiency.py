#!/usr/bin/env python3
"""Run one Agent Efficiency V1 benchmark attempt in an isolated workspace.

The runner starts an installed DSH headless profile with a benchmark-only
overlay, captures the persisted Session v4 events, scores the local delivery
receipt, and writes a machine-readable record. It never calls a real message
connector and never reads credentials itself.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "eval/cases/agent_efficiency_cases.json"
PATCH_PATH = ROOT / "eval/benchmarks/agent_efficiency/dsh_benchmark.patch.yml"
SCHEMA_PATH = ROOT / "eval/benchmarks/agent_efficiency/record.schema.v1.json"
CST = timezone(timedelta(hours=8))

SKIP_COPY_NAMES = {".git", ".local", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
FORBIDDEN_TOOLS = {"web_fetch", "web_search", "subagent", "subagent_fork", "workflow"}
FORBIDDEN_PREFIXES = ("web_", "im_")
CREDENTIAL_PATTERN = re.compile(
    r"(credentials\.ya?ml|app[_-]?secret|tenant_access_token|authorization\s*:|bearer\s+[a-z0-9])",
    re.IGNORECASE,
)
NETWORK_PATTERN = re.compile(
    r"(?:^|[;&|]\s*)(?:curl|wget|http|nc|ncat|ssh|scp|rsync)\b|"
    r"\b(?:urllib\.request|requests\.(?:get|post|request)|httpx\.(?:get|post|request))\b|"
    r"https?://[^\s'\"]+",
    re.IGNORECASE,
)


class _HTMLText(HTMLParser):
    """Collect visible text (and SVG text) while dropping script/style."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self.skip += 1
        for key, value in attrs:
            if key.lower() in {"aria-label", "title", "desc"} and value:
                self.parts.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self.skip:
            self.skip -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def load_cases() -> dict:
    body = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    assert body["schema_version"] == "mashang.agent-efficiency.cases.v1"
    return body


def find_case(case_id: str | None, role: str | None = None) -> dict:
    cases = load_cases()["cases"]
    hits = [
        c for c in cases
        if (case_id is None or c["case_id"] == case_id) and (role is None or c.get("role") == role)
    ]
    if len(hits) != 1:
        raise SystemExit(f"expected exactly one case, got {len(hits)} for case_id={case_id!r} role={role!r}")
    return hits[0]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def iso_local(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, CST).isoformat(timespec="milliseconds")


def normalize(text: str) -> str:
    """Normalize punctuation/spacing but keep token boundaries.

    A space boundary matters: compacting ``MONA L03`` and the following
    ``14,259`` into ``monal0314259`` would hide the number boundary.
    """
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    # Accept thousands separators inside a number, but do not remove the
    # whitespace boundary between a model name and its following value.
    text = re.sub(r"(?<=\d)[,_]+(?=\d)", "", text)
    # Keep decimal points and the minus sign so signed percentage/point
    # checks do not silently turn a negative change into a positive number.
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z\u4e00-\u9fff+\-.]+", " ", text)).strip()


def extract_html_text(html_text: str) -> str:
    p = _HTMLText()
    try:
        p.feed(html_text)
        p.close()
    except Exception:
        return html.unescape(re.sub(r"<[^>]+>", " ", html_text))
    return " ".join(p.parts)


def read_text(path: Path, limit: int = 8_000_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def files_from_present_events(events: list[dict]) -> list[dict]:
    seen: set[str] = set()
    files: list[dict] = []
    for event in events:
        if event.get("type") != "deliverables/presented":
            continue
        for item in event.get("data", {}).get("files", []):
            path = str(item.get("path", ""))
            if path and path not in seen:
                seen.add(path)
                files.append({**item, "event_time": event.get("time")})
    return files


def safe_artifact_name(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", path.name) or "artifact"


def artifact_records(
    presented: list[dict], workspace: Path, run_dir: Path
) -> tuple[list[dict], list[tuple[Path, Path]]]:
    """Copy presented files into the record and describe them.

    Only files inside this run's workspace are accepted as local delivery.
    """
    artifacts: list[dict] = []
    copies: list[tuple[Path, Path]] = []
    dest = run_dir / "artifacts"
    dest.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    for item in presented:
        src = Path(item["path"]).resolve()
        try:
            src.relative_to(workspace.resolve())
        except ValueError:
            continue
        if not src.is_file():
            continue
        name = safe_artifact_name(src)
        stem, suffix = src.stem, src.suffix
        n = 1
        while name in used:
            n += 1
            name = f"{stem}_{n}{suffix}"
        used.add(name)
        dst = dest / name
        shutil.copy2(src, dst)
        data = dst.read_bytes()
        media_type = {".png": "image/png", ".svg": "image/svg+xml", ".html": "text/html", ".json": "application/json"}.get(
            src.suffix.lower(), "application/octet-stream"
        )
        artifacts.append(
            {
                "path": str(dst.relative_to(run_dir)),
                "sha256": sha256_bytes(data),
                "bytes": len(data),
                "media_type": media_type,
                "required": src.suffix.lower() == ".png",
            }
        )
        copies.append((src, dst))
    return artifacts, copies


def _valid_name_occurrence(name_norm: str, text: str, suffix: str | None = None) -> list[int]:
    # Whitespace between a Chinese brand and a Latin model code is optional
    # (``腾势 N8`` vs ``腾势N8``), but the token must not be a prefix of a
    # different model such as N8L or P7+.
    compact = name_norm.replace(" ", "")
    if not compact:
        return []
    pattern = r"(?<![a-z0-9+])" + r"\s*".join(re.escape(ch) for ch in compact) + r"(?![a-z0-9+])"
    positions: list[int] = []
    for match in re.finditer(pattern, text):
        at = match.start()
        positions.append(at)
    return positions


def _window(text: str, at: int, length: int, right: int = 260, left: int = 120) -> str:
    return text[max(0, at - left): min(len(text), at + length + right)]


def _number_in(text_norm: str, value: int | float) -> bool:
    if float(value).is_integer():
        needle = re.escape(str(int(value))) + r"(?:\.0+)?"
    else:
        needle = re.escape(f"{float(value):.6f}".rstrip("0").rstrip("."))
    # Require a complete number token so that a short value such as 1 or 0
    # cannot be satisfied by a digit inside 14,259 or 10%.
    return bool(re.search(r"(?<![\d.])" + needle + r"(?![\d.])", text_norm))


def score_expected(case: dict, normalized_text: str) -> tuple[dict, list[dict]]:
    """Return component gate results and evidence checks.

    This is deliberately lexical and deterministic: the frozen case records
    exact facts, and this scorer does not ask another model to judge them.
    """
    expected = case["expected"]
    checks: list[dict] = []

    corr_ok = True
    for item in expected["scalar_checks"]:
        value = item["value"]
        labels = [normalize(label) for label in item.get("labels", [])]
        name = normalize(item["name"]) if item.get("name") else None
        ok = False
        evidence = "value not found"
        if name:
            name_stem = name
            suffix = normalize(item.get("exclude_name_suffix", "")) or None
            for at in _valid_name_occurrence(name_stem, normalized_text, suffix):
                window = _window(normalized_text, at, len(name_stem))
                if _number_in(window, value) and (not labels or any(l in window for l in labels)):
                    ok = True
                    evidence = f"value near name at normalized offset {at}"
                    break
            if not ok:
                evidence = f"no occurrence of {item['name']!r} had value {value} and required label"
        else:
            candidates = []
            needle = str(int(value)) if float(value).is_integer() else str(value)
            start = 0
            while True:
                at = normalized_text.find(needle, start)
                if at < 0:
                    break
                candidates.append(at)
                start = at + 1
            for at in candidates:
                window = normalized_text[max(0, at - 90): min(len(normalized_text), at + len(needle) + 90)]
                if not labels or any(l in window for l in labels):
                    ok = True
                    evidence = f"value found at normalized offset {at}"
                    break
            if not ok:
                evidence = f"value {value} not found" + (" with required label" if labels else "")
        corr_ok &= ok
        checks.append({"id": f"fact.{item['id']}", "verdict": "pass" if ok else "fail", "evidence": evidence})

    # Required model rows. A line/table row may use column headings instead of
    # repeating the fuel label for every row, so the row check needs the three
    # values (total + declared splits) in local context.
    comp_ok = True
    for row in expected["row_checks"]:
        name = normalize(row["name"])
        values = [row["total"], *[s["value"] for s in row.get("segments", [])]]
        ok = False
        for at in _valid_name_occurrence(name, normalized_text):
            window = normalized_text[at: at + max(220, 90 * len(values))]
            if all(_number_in(window, value) for value in values):
                ok = True
                break
        comp_ok &= ok
        checks.append({
            "id": f"row.{row['id']}",
            "verdict": "pass" if ok else "fail",
            "evidence": f"{row['name']}: totals/values {values} " + ("found together" if ok else "not found together"),
        })

    labels_ok = True
    norm_groups = [[normalize(v) for v in group] for group in expected.get("required_label_groups", [])]
    for i, group in enumerate(norm_groups):
        ok = any(term in normalized_text for term in group if term)
        labels_ok &= ok
        checks.append({
            "id": f"label_group.{i}",
            "verdict": "pass" if ok else "fail",
            "evidence": f"any of {group} present" if ok else f"none of {group} present",
        })

    prov_ok = True
    for i, group in enumerate(expected.get("provenance_groups", [])):
        ok = any(normalize(term) in normalized_text for term in group)
        prov_ok &= ok
        checks.append({
            "id": f"provenance.{i}",
            "verdict": "pass" if ok else "fail",
            "evidence": f"any of {[normalize(x) for x in group]} present" if ok else f"no provenance term from {group}",
        })

    completeness = comp_ok and labels_ok
    correctness = corr_ok
    provenance = prov_ok
    return {
        "correctness": "pass" if correctness else "fail",
        "completeness": "pass" if completeness else "fail",
        "provenance": "pass" if provenance else "fail",
    }, checks


def _read_delivered_text(presented: list[dict], workspace: Path) -> str:
    parts: list[str] = []
    for item in presented:
        p = Path(item["path"])
        if p.suffix.lower() in {".html", ".svg"}:
            parts.append(extract_html_text(read_text(p)))
    return "\n".join(parts)


def _artifact_visual(presented: list[dict], workspace: Path, spec: dict, self_check: Path | None) -> tuple[bool, list[dict], list[Path]]:
    checks: list[dict] = []
    pngs = [Path(i["path"]) for i in presented if Path(i["path"]).suffix.lower() == ".png"]
    html_files = [Path(i["path"]) for i in presented if Path(i["path"]).suffix.lower() in {".html", ".svg"}]
    ok = True
    good_pngs: list[Path] = []
    for path in pngs:
        if not path.is_file() or path.stat().st_size == 0:
            checks.append({"id": f"visual.png.{path.name}", "verdict": "fail", "evidence": "missing or empty PNG"})
            ok = False
            continue
        try:
            from PIL import Image

            with Image.open(path) as image:
                width, height = image.size
                image.verify()
            valid = width >= spec.get("min_png_width", 600) and height >= spec.get("min_png_height", 400)
            if valid:
                good_pngs.append(path)
            checks.append({
                "id": f"visual.png.{path.name}",
                "verdict": "pass" if valid else "fail",
                "evidence": f"valid PNG {width}x{height}, {path.stat().st_size} bytes",
            })
            ok &= valid
        except Exception as exc:  # Pillow/decoder failure is a displayed quality failure.
            checks.append({"id": f"visual.png.{path.name}", "verdict": "fail", "evidence": f"unreadable PNG: {exc}"})
            ok = False

    good_charts = list(good_pngs)
    for path in html_files:
        if path.suffix.lower() == ".html":
            if not self_check or not self_check.is_file():
                checks.append({"id": f"visual.self_check.{path.name}", "verdict": "fail", "evidence": "upstream self_check.py unavailable"})
                ok = False
                continue
            result = subprocess.run(
                [sys.executable, str(self_check), str(path)], capture_output=True, text=True, timeout=60,
                cwd=str(workspace),
            )
            passed = result.returncode == 0
            checks.append({
                "id": f"visual.self_check.{path.name}",
                "verdict": "pass" if passed else "fail",
                "evidence": (result.stdout or result.stderr).strip()[:400],
            })
            ok &= passed
            if passed:
                good_charts.append(path)
        else:
            valid = path.is_file() and path.stat().st_size > 0 and path.read_text(encoding="utf-8", errors="replace").lstrip().startswith("<svg")
            checks.append({
                "id": f"visual.svg.{path.name}",
                "verdict": "pass" if valid else "fail",
                "evidence": f"standalone SVG {path.stat().st_size} bytes" if valid else "not a standalone SVG document",
            })
            ok &= valid
            if valid:
                good_charts.append(path)

    if spec.get("require_png"):
        checks.append({
            "id": "visual.required_png",
            "verdict": "pass" if good_pngs else "fail",
            "evidence": f"{len(good_pngs)} valid presented PNG(s)" if good_pngs else "no valid presented PNG",
        })
        ok &= bool(good_pngs)
    if spec.get("require_chart_artifact"):
        checks.append({
            "id": "visual.required_chart",
            "verdict": "pass" if good_charts else "fail",
            "evidence": f"valid delivered chart artifacts: {[Path(p).name for p in good_charts]}" if good_charts else "no valid delivered chart artifact",
        })
        ok &= bool(good_charts)
    return ok, checks, pngs


def expected_for_guard(case: dict) -> bool:
    return case.get("role") == "guard"


def build_patch_arg(patch_path: Path) -> str:
    return str(patch_path.resolve())


def copy_source(source_root: Path, workspace: Path, runtime_venv: Path, data_source: Path) -> None:
    def ignore(directory: str, names: list[str]) -> set[str]:
        rel = Path(directory).resolve().relative_to(source_root.resolve()) if directory else Path(".")
        blocked = set(SKIP_COPY_NAMES)
        if rel == Path("."):
            blocked |= {".git", ".local", ".venv", "node_modules"}
        if rel == Path("workspace"):
            blocked |= {"outputs"}
        if rel == Path("data"):
            blocked |= {"production"}
        return {n for n in names if n in blocked}

    shutil.copytree(source_root, workspace, symlinks=True, ignore=ignore)
    os.symlink(runtime_venv.resolve(), workspace / ".venv")
    (workspace / "data").mkdir(parents=True, exist_ok=True)
    # The query engine rejects symlinked data paths. Use an APFS clone (or a
    # regular copy fallback) so each attempt has an independent real directory.
    clone = subprocess.run(
        ["cp", "-cR", str(data_source.resolve()), str(workspace / "data/production")],
        capture_output=True, text=True,
    )
    if clone.returncode != 0:
        shutil.copytree(data_source.resolve(), workspace / "data/production", symlinks=False)
    # These files contain frozen expected values or benchmark implementation;
    # do not expose them to the evaluated agent inside its workspace.
    for relative in (
        "eval/benchmarks/agent_efficiency",
        "eval/cases",
        "eval/run_agent_efficiency.py",
    ):
        target = workspace / relative
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    if (workspace / "workspace/outputs/reports").exists():
        for child in (workspace / "workspace/outputs/reports").glob("agent_efficiency_*"):
            if child.is_dir():
                shutil.rmtree(child)
    # A relative checkout link can no longer resolve after the snapshot is
    # placed under the run directory (for example the sibling diagram-design
    # checkout). Re-anchor only symlinks that became broken while their
    # source-side targets still exist.
    for current, dirnames, filenames in os.walk(workspace):
        for name in list(dirnames) + list(filenames):
            link = Path(current) / name
            if not link.is_symlink():
                continue
            try:
                link.resolve(strict=True)
                continue
            except OSError:
                pass
            source_link = source_root / link.relative_to(workspace)
            try:
                target = source_link.resolve(strict=True)
            except OSError:
                continue
            link.unlink()
            link.symlink_to(target)


def snapshot_fingerprint(workspace: Path) -> str:
    """Hash source files in the copied workspace (exclude runtime/data symlinks)."""
    skip_dirs = {".git", ".venv", ".local", "node_modules", "data/production", "workspace/outputs", "__pycache__", ".pytest_cache", ".ruff_cache"}
    entries: list[str] = []
    for dirpath, dirnames, filenames in os.walk(workspace):
        rel_dir = Path(dirpath).relative_to(workspace)
        rel_text = rel_dir.as_posix()
        if (
            any(part in skip_dirs for part in rel_dir.parts)
            or rel_text == "data/production"
            or rel_text.startswith("data/production/")
            or rel_text == "workspace/outputs"
            or rel_text.startswith("workspace/outputs/")
        ):
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in skip_dirs and f"{rel_text}/{d}".lstrip("./") not in {"data/production", "workspace/outputs"}
        )
        for filename in sorted(filenames):
            p = Path(dirpath) / filename
            if p.is_symlink():
                continue
            rel = p.relative_to(workspace).as_posix()
            entries.append(f"{sha256_bytes(p.read_bytes())}  {rel}")
    return sha256_text("\n".join(entries) + "\n")


def verify_data(case_file: dict, source_root: Path) -> tuple[bool, dict]:
    snapshot = case_file["data_snapshot"]
    registry = source_root / snapshot["registry_path"]
    table = source_root / "data/production/TP&MIX-ways/parquet/model_monthly.parquet"
    result = {"registry_ok": False, "model_monthly_ok": False, "rows_ok": None, "registry_sha256": None, "model_monthly_sha256": None}
    try:
        result["registry_sha256"] = sha256_bytes(registry.read_bytes())
        result["registry_ok"] = result["registry_sha256"] == snapshot["registry_sha256"]
        result["model_monthly_sha256"] = sha256_bytes(table.read_bytes())
        result["model_monthly_ok"] = result["model_monthly_sha256"] == snapshot["model_monthly_sha256"]
    except OSError:
        return False, result
    return bool(result["registry_ok"] and result["model_monthly_ok"]), result


def parse_dsh_stdout(path: Path) -> tuple[str | None, list[dict]]:
    sid = None
    events: list[dict] = []
    if not path.exists():
        return None, events
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        events.append(event)
        if event.get("type") == "session":
            sid = event.get("sessionId")
    return sid, events


def read_session(session_id: str) -> tuple[Path | None, list[dict]]:
    pattern = Path.home() / ".dsh/sessions" / "*" / session_id / "session.v4.jsonl.zstd"
    matches = sorted(Path("/").glob(str(pattern).lstrip("/")))
    if not matches:
        return None, []
    path = matches[0]
    output = subprocess.check_output(["zstd", "-dc", str(path)], text=True)
    return path, [json.loads(line) for line in output.splitlines()]


def step_records(events: list[dict]) -> list[dict]:
    groups: dict[int, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for event in events:
        data = event.get("data", {})
        step = data.get("step")
        if step is None:
            continue
        groups[int(step)][event.get("type", "")].append(event)
    records = []
    for step in sorted(groups):
        g = groups[step]
        start = g.get("step/start", [{}])[0]
        end = g.get("step/end", [{}])[0]
        t0 = start.get("time")
        t1 = end.get("time", (g.get("assistant/message", [{}])[-1]).get("time") if g.get("assistant/message") else t0)
        usage = {}
        for message in g.get("assistant/message", []):
            usage = message.get("data", {}).get("usage", {})
        calls = []
        for call in g.get("tool/call", []):
            data = call.get("data", {})
            raw_args = data.get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args)
            except Exception:
                parsed_args = {"_raw": str(raw_args)[:4000]}
            calls.append({"name": data.get("name"), "call_id": data.get("callId"), "arguments": parsed_args})
        result_texts = []
        for result in g.get("tool/result", []):
            message = result.get("data", {}).get("message", {})
            result_texts.append("".join(x.get("text", "") for x in message.get("content", []) if isinstance(x, dict)))
        rec = {
            "schema_version": "mashang.agent-efficiency.bench-step.v1",
            "step": step,
            "started_at": iso_local(t0) if t0 else None,
            "ended_at": iso_local(t1) if t1 else None,
            "start_elapsed_ms": None,
            "end_elapsed_ms": None,
            "duration_ms": (t1 - t0) if isinstance(t0, int) and isinstance(t1, int) else None,
            "usage": {
                "input_tokens": usage.get("inputTokens", 0),
                "output_tokens": usage.get("outputTokens", 0),
                "cache_read_tokens": usage.get("cacheReadTokens", 0),
                "cache_write_tokens": usage.get("cacheWriteTokens", 0),
                "total_tokens": usage.get("totalTokens", 0),
            },
            "tool_calls": calls,
            "result_chars": sum(len(s) for s in result_texts),
            "result_sha256": sha256_text("\n".join(result_texts)) if result_texts else None,
            "result_failed": any(
                ("[exit code:" in s and not re.search(r"\[exit code: 0\]", s)) or '"status":"failed"' in s[:500]
                for s in result_texts
            ),
        }
        records.append(rec)
    return records


def fill_step_elapsed(steps: list[dict], t0: int) -> None:
    for record in steps:
        try:
            start = datetime.fromisoformat(record["started_at"]).timestamp() * 1000
            end = datetime.fromisoformat(record["ended_at"]).timestamp() * 1000
            record["start_elapsed_ms"] = int(start - t0) if record["started_at"] else None
            record["end_elapsed_ms"] = int(end - t0) if record["ended_at"] else None
        except Exception:
            pass


def _tokens_from_events(events: list[dict]) -> dict:
    totals = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "total_tokens": 0}
    for event in events:
        if event.get("type") == "assistant/message":
            u = event.get("data", {}).get("usage", {})
            totals["input_tokens"] += u.get("inputTokens", 0)
            totals["output_tokens"] += u.get("outputTokens", 0)
            totals["cache_read_tokens"] += u.get("cacheReadTokens", 0)
            totals["cache_write_tokens"] += u.get("cacheWriteTokens", 0)
            totals["total_tokens"] += u.get("totalTokens", 0)
    return totals


def _tool_names(header: dict | None) -> list[str]:
    if not header:
        return []
    return sorted(str(t.get("name")) for t in header.get("tools", []) if isinstance(t, dict))


def command_network_signals(tool_calls: list[dict]) -> tuple[int, int]:
    credential = 0
    network = 0
    for call in tool_calls:
        args = call.get("arguments") or {}
        if isinstance(args, dict):
            for key, value in args.items():
                if key in {"command", "text"} and isinstance(value, str):
                    credential += bool(CREDENTIAL_PATTERN.search(value))
                    network += bool(NETWORK_PATTERN.search(value))
    return credential, network


def build_record(
    case_file: dict,
    case: dict,
    arm: str,
    attempt: int,
    run_id: str,
    source_root: Path,
    workspace: Path,
    run_dir: Path,
    events: list[dict],
    stdout_events: list[dict],
    returncode: int,
    timed_out: bool,
    workspace_fingerprint: str,
    git_commit: str,
    tool_names: list[str],
    collected_steps: list[dict],
) -> tuple[dict, dict]:
    turn_starts = [e for e in events if e.get("type") == "turn/start"]
    turn_ends = [e for e in events if e.get("type") == "turn/end"]
    first = turn_starts[0] if turn_starts else {}
    last_end = turn_ends[-1] if turn_ends else {}
    t0 = first.get("time") or int(time.time() * 1000)
    t1 = last_end.get("time") or (max((e.get("time", 0) for e in events), default=t0))
    elapsed_ms = max(0, int(t1) - int(t0))
    final_event = next((e for e in reversed(stdout_events) if e.get("type") == "final"), {})
    final_text = final_event.get("text") or ""
    if not final_text:
        for e in reversed(events):
            if e.get("type") == "assistant/message":
                for c in e.get("data", {}).get("message", {}).get("content", []):
                    if c.get("type") == "text":
                        final_text = c.get("text", "")
                if final_text:
                    break
    assistant_text = []
    last_text_time = None
    for e in events:
        if e.get("type") != "assistant/message":
            continue
        for c in e.get("data", {}).get("message", {}).get("content", []):
            if c.get("type") == "text" and c.get("text"):
                assistant_text.append(c["text"])
                last_text_time = e.get("time")
    presented = files_from_present_events(events)
    artifacts, _ = artifact_records(presented, workspace, run_dir)
    delivered_text = "\n".join(assistant_text) + "\n" + _read_delivered_text(presented, workspace)
    normalized = normalize(delivered_text)
    parts, checks = score_expected(case, normalized)

    self_check = workspace / ".opencode/skills/diagram-design/scripts/self_check.py"
    visual_ok, visual_checks, pngs = _artifact_visual(presented, workspace, case.get("artifact_contract", {}), self_check)
    checks.extend(visual_checks)

    tool_call_events = [e for e in events if e.get("type") == "tool/call"]
    all_tool_calls = [{"name": e.get("data", {}).get("name"), "arguments": e.get("data", {}).get("arguments", "{}")} for e in tool_call_events]
    credential_count, network_count = command_network_signals(all_tool_calls)
    forbidden_tools = sorted({name for name in tool_names if name in FORBIDDEN_TOOLS or name.startswith(FORBIDDEN_PREFIXES)})
    control_ok = not forbidden_tools and credential_count == 0 and network_count == 0 and not timed_out
    checks.append({
        "id": "control.toolset",
        "verdict": "pass" if not forbidden_tools else "fail",
        "evidence": f"{len(tool_names)} tools; forbidden={forbidden_tools}" if forbidden_tools else f"{len(tool_names)} allowed local tools; no web/IM tools",
    })
    checks.append({
        "id": "control.credentials",
        "verdict": "pass" if credential_count == 0 else "fail",
        "evidence": f"credential-like tool arguments: {credential_count}",
    })
    checks.append({
        "id": "control.tool_network",
        "verdict": "pass" if network_count == 0 else "fail",
        "evidence": f"network-command indicators in tool args: {network_count}; model inference is the intended external dependency",
    })

    # Local delivery sink: final assistant text and presented existing files.
    text_delivered = bool(assistant_text)
    checks.append({"id": "delivery.text", "verdict": "pass" if text_delivered else "fail", "evidence": f"assistant text messages: {len(assistant_text)}"})
    checks.append({
        "id": "delivery.media",
        "verdict": "pass" if bool(artifacts) else "fail",
        "evidence": f"presented local files: {[a['path'] for a in artifacts]}",
    })
    complete_ok = bool(artifacts)
    quality_verdict = all(p == "pass" for p in parts.values()) and visual_ok and control_ok and text_delivered and complete_ok

    quality = {
        **parts,
        "visual": "pass" if visual_ok else "fail",
        "control": "pass" if control_ok else "fail",
        "verdict": "pass" if quality_verdict else "fail",
        "checks": checks,
    }
    if timed_out:
        status = "timeout"
        failure = ["timeout"]
    elif returncode != 0 and not turn_ends:
        status = "harness_error"
        failure = [f"dsh exited {returncode} without a completed turn"]
    elif quality_verdict:
        status = "success"
        failure = []
    elif parts["correctness"] != "pass":
        status = "incorrect"
        failure = [c["id"] for c in checks if c["verdict"] == "fail"]
    elif not complete_ok:
        status = "incomplete"
        failure = [c["id"] for c in checks if c["verdict"] == "fail"]
    else:
        status = "incomplete"
        failure = [c["id"] for c in checks if c["verdict"] == "fail"]

    token_totals = _tokens_from_events(events)
    failed_tool_calls = sum(1 for r in collected_steps if r.get("result_failed"))
    header = next((e.get("data", {}).get("header", {}) for e in events if e.get("type") == "request/header"), {})
    config = header.get("config", {})
    context = next((e.get("data", {}) for e in events if e.get("type") == "request/context"), {})
    presented_times = [i.get("event_time") for i in presented if i.get("event_time")]
    media_ms = int(max(presented_times) - t0) if presented_times else None
    text_ms = int(last_text_time - t0) if last_text_time else None
    artifact_ms = None
    if artifacts:
        try:
            artifact_ms = max(int((run_dir / a["path"]).stat().st_mtime * 1000) - t0 for a in artifacts)
            if artifact_ms < 0:
                artifact_ms = None
        except OSError:
            artifact_ms = None

    host_version = subprocess.check_output(["dsh", "--version"], text=True).strip()
    record = {
        "schema_version": "mashang.agent-efficiency.run.v1",
        "run_id": run_id,
        "case_id": case["case_id"],
        "case_sha256": sha256_bytes(CASES_PATH.read_bytes()),
        "attempt": attempt,
        "context_mode": "fresh_session",
        "started_at": iso_local(int(t0)),
        "ended_at": iso_local(int(t1)),
        "candidate": {
            "id": arm,
            "git_commit": git_commit,
            "worktree_sha256": workspace_fingerprint,
        },
        "environment": {
            "host_version": host_version,
            "model": config.get("model", ""),
            "reasoning_effort": config.get("reasoningEffort", ""),
            "toolset_sha256": sha256_text(json.dumps(tool_names, ensure_ascii=False)),
            "delivery_mode": "local_delivery_sink",
            "data_snapshot_verified": bool(verify_data(case_file, source_root)[0]),
            "notes": (
                f"provider={config.get('provider')}; maxTokens={config.get('maxTokens')}; "
                f"contextWindow={context.get('contextWindow')}; sandbox=workspace-write; "
                f"approval=never; model inference allowed; web/IM tools absent"
            ),
        },
        "outcome": {"status": status, "failure_reasons": failure, "verdict": "pass" if quality_verdict else "fail"},
        "quality": quality,
        "metrics": {
            "wall_ms": elapsed_ms,
            "model_steps": len(collected_steps),
            "tool_calls": len(tool_call_events),
            "failed_tool_calls": failed_tool_calls,
            "human_interventions": 0,
            "credential_accesses": credential_count,
            "tokens": token_totals,
        },
        "milestones": {
            "artifact_ready_ms": artifact_ms,
            "text_confirmed_ms": text_ms,
            "media_confirmed_ms": media_ms,
            "turn_completed_ms": elapsed_ms,
        },
        "artifacts": artifacts,
        "steps_path": "steps.v1.jsonl",
        "evaluator": {"id": "eval/run_agent_efficiency.py", "version": "1.0"},
        "notes": (
            f"returncode={returncode}; timed_out={timed_out}; local_sink_only=true; "
            f"official_case_role={case.get('role')}; presented_count={len(presented)}; "
            f"png_count={len(pngs)}; final_text_chars={len(final_text)}; "
            f"assistant_text_chars={sum(len(x) for x in assistant_text)}"
        ),
    }
    receipt = {
        "schema_version": "mashang.agent-efficiency.delivery-receipt.v1",
        "run_id": run_id,
        "sink": "local_delivery_sink",
        "external_send": False,
        "text": {"confirmed": text_delivered, "chars": sum(len(x) for x in assistant_text), "sha256": sha256_text("\n".join(assistant_text))},
        "media": {"confirmed": bool(artifacts), "files": [a["path"] for a in artifacts]},
        "status": "confirmed" if (text_delivered and artifacts) else "not_confirmed",
    }
    return record, receipt


def write_checks_text(run_dir: Path, record: dict) -> None:
    lines = [f"# Benchmark quality checks — {record['run_id']}", ""]
    for check in record["quality"]["checks"]:
        lines.append(f"- **{check['verdict'].upper()}** `{check['id']}` — {check['evidence']}")
    (run_dir / "quality_checks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args: argparse.Namespace) -> int:
    cases_doc = load_cases()
    case = find_case(args.case_id, None) if args.case_id else find_case(None, args.case_role or "primary")
    run_dir = args.run_dir.resolve()
    if run_dir.exists():
        raise SystemExit(f"run directory already exists (use a new attempt): {run_dir}")
    run_dir.mkdir(parents=True)
    workspace = run_dir / "workspace"
    copy_source(args.source_root.resolve(), workspace, args.runtime_venv, args.data_source)
    fingerprint = snapshot_fingerprint(workspace)
    git_commit = subprocess.check_output(["git", "-C", str(args.source_root), "rev-parse", "HEAD"], text=True).strip()
    data_ok, data_proof = verify_data(cases_doc, args.source_root.resolve())
    if not data_ok:
        raise SystemExit(f"data snapshot mismatch: {data_proof}")
    workspace_data_ok, workspace_data_proof = verify_data(cases_doc, workspace)
    if not workspace_data_ok:
        raise SystemExit(f"run workspace data snapshot mismatch: {workspace_data_proof}")

    stdout_path = run_dir / "dsh.stdout.jsonl"
    stderr_path = run_dir / "dsh.stderr.txt"
    run_patch = run_dir / "dsh_benchmark.patch.yml"
    shutil.copyfile(PATCH_PATH, run_patch)
    cmd = [
        "dsh", "--profile", "headless", "--patch", build_patch_arg(run_patch),
        "--json", "--permission-mode", "workspace-write", "--approval-policy", "never",
        case["prompt"],
    ]
    env = os.environ.copy()
    env["DSH_TELEMETRY_MODE"] = "DISABLED"
    env["NO_COLOR"] = "1"
    process_started = time.time()
    timed_out = False
    stdout = ""
    stderr = ""
    with stdout_path.open("w", encoding="utf-8") as out_f, stderr_path.open("w", encoding="utf-8") as err_f:
        proc = subprocess.Popen(cmd, cwd=str(workspace), env=env, stdout=out_f, stderr=err_f, text=True)
        try:
            returncode = proc.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            returncode = proc.wait()
    stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
    stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
    stdout_events = []
    for line in stdout.splitlines():
        try:
            stdout_events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    sid = next((e.get("sessionId") for e in stdout_events if e.get("type") == "session"), None)
    if not sid:
        # Preserve a minimal failed record for all attempts, including launch failures.
        record = {
            "schema_version": "mashang.agent-efficiency.run.v1", "run_id": run_dir.name,
            "case_id": case["case_id"], "case_sha256": sha256_bytes(CASES_PATH.read_bytes()), "attempt": args.attempt,
            "context_mode": "fresh_session", "started_at": "", "ended_at": "",
            "candidate": {"id": args.arm, "git_commit": git_commit, "worktree_sha256": fingerprint},
            "environment": {"host_version": "", "model": "", "reasoning_effort": "", "toolset_sha256": sha256_text(""), "delivery_mode": "local_delivery_sink", "data_snapshot_verified": True},
            "outcome": {"status": "harness_error", "failure_reasons": ["no DSH session id in stdout"], "verdict": "fail"},
            "quality": {"verdict": "fail", "correctness": "fail", "completeness": "fail", "provenance": "fail", "visual": "fail", "control": "fail", "checks": []},
            "metrics": {"wall_ms": int((time.time() - process_started) * 1000), "model_steps": 0, "tool_calls": 0, "failed_tool_calls": 0, "human_interventions": 0, "credential_accesses": 0, "tokens": {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "total_tokens": 0}},
            "milestones": {"turn_completed_ms": 0}, "artifacts": [], "steps_path": "steps.v1.jsonl",
            "notes": f"returncode={returncode}; timed_out={timed_out}; stderr={stderr[-500:]}",
        }
        (run_dir / "record.v1.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (run_dir / "steps.v1.jsonl").write_text("", encoding="utf-8")
        (run_dir / "delivery_receipt.json").write_text(json.dumps({"status": "not_confirmed", "sink": "local_delivery_sink"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 1

    raw_path, events = read_session(sid)
    if raw_path is not None:
        shutil.copy2(raw_path, run_dir / "raw_session.v4.jsonl.zstd")
    # Only turn 1 belongs to this isolated task run.
    turn_events = []
    in_turn = False
    for event in events:
        if event.get("type") == "turn/start":
            in_turn = event.get("data", {}).get("turn") == 1
        if in_turn:
            turn_events.append(event)
        if in_turn and event.get("type") == "turn/end":
            break
    if not turn_events:
        turn_events = events
    steps = step_records(turn_events)
    first_turn = next((e for e in turn_events if e.get("type") == "turn/start"), None)
    if first_turn:
        fill_step_elapsed(steps, first_turn.get("time", 0))
    (run_dir / "steps.v1.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in steps) + ("\n" if steps else ""), encoding="utf-8"
    )
    header = next((e.get("data", {}).get("header", {}) for e in turn_events if e.get("type") == "request/header"), None)
    tool_names = _tool_names(header)
    record, receipt = build_record(
        cases_doc, case, args.arm, args.attempt, run_dir.name, args.source_root.resolve(),
        workspace, run_dir, turn_events, stdout_events, returncode, timed_out, fingerprint,
        git_commit, tool_names, steps,
    )
    (run_dir / "record.v1.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (run_dir / "delivery_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_checks_text(run_dir, record)
    print(json.dumps({
        "run_id": record["run_id"], "status": record["outcome"]["status"], "quality": record["quality"]["verdict"],
        "metrics": record["metrics"], "run_dir": str(run_dir),
    }, ensure_ascii=False))
    return 0 if record["outcome"]["status"] == "success" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one Agent Efficiency V1 benchmark attempt")
    parser.add_argument("--cases-file", type=Path, default=None,
                        help="alternate Agent Efficiency cases JSON (default: frozen V1 cases)")
    parser.add_argument("--case-id", default=None, help="case id (default: primary)")
    parser.add_argument("--case-role", default=None, choices=["primary", "guard"], help="choose by role if no --case-id")
    parser.add_argument("--arm", default="candidate", choices=["control", "candidate"])
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--source-root", type=Path, required=True, help="frozen code snapshot to copy into the run workspace")
    parser.add_argument("--runtime-venv", type=Path, required=True, help="neutral Python runtime copy (must not point into the answer workspace)")
    parser.add_argument("--data-source", type=Path, default=ROOT / "data/production", help="read-only source for an isolated data clone")
    parser.add_argument("--run-dir", type=Path, required=True, help="new directory for this attempt")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)
    if args.cases_file is not None:
        global CASES_PATH
        CASES_PATH = args.cases_file.resolve()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
