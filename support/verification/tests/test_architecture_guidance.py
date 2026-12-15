"""P0 guard for newly introduced legacy guidance. Human review still covers meaning."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
BASELINE = Path(__file__).with_name("guidance_p0.json")
LEGACY = re.compile(
    r"Semantic Foundation|Base Capabilities|(?:Daily )?Business (?:Analytics )?Workspace"
    r"|Capability Lifecycle|脚本晋级|能力产品化路径|唯一主工作区|稳定业务脚本放在"
    r"|(?:先查|必须.*读).*ASSETS[.]md|(?:必须|一律|默认|先成为|稳定后再沉淀).*business_scripts"
    r"|(?:所有|一律|必须|默认).{0,24}(?:登记|注册).{0,12}(?:能力表|注册表|Registry)",
    re.IGNORECASE,
)


def active(path):
    if path.startswith(("docs/archive/", "docs/architecture/", "workspace/outputs/", "outputs/")):
        return False
    return (Path(path).name in {"AGENTS.md", "README.md", "SKILL.md", "ASSETS.md"}
            or (path.startswith((".opencode/", "support/verification/", ".agents/", ".github/", ".dsh/", "plugins/",
                                 "skills/", "docs/共享规范/", "support/reports/templates/"))
                and path.endswith((".md", ".yml", ".yaml", ".json", ".html")))
            or path in {"pyproject.toml", "opencode.jsonc", "Makefile"}
            or Path(path).name.startswith(("build_workspace_", "generate_skill")))


def findings():
    names = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
    ).decode().split("\0")
    for path in sorted(set(filter(active, names))):
        target = ROOT / path
        if target.is_symlink() or not target.is_file():
            continue
        for number, line in enumerate(target.read_text().splitlines(), 1):
            if LEGACY.search(line):
                digest = hashlib.sha256(line.strip().encode()).hexdigest()[:16]
                yield path, number, digest


def test_no_new_legacy_guidance():
    allowed = json.loads(BASELINE.read_text())
    # Compare occurrences, not aggregate counts. Deleting one rule cannot pay for a new one.
    remaining = Counter((p, digest) for p, hashes in allowed.items() for digest in hashes)
    unexpected = []
    for path, line, digest in findings():
        remaining[path, digest] -= 1
        if remaining[path, digest] < 0:
            unexpected.append(f"{path}:{line}")
    assert not unexpected, f"Review newly introduced legacy guidance: {unexpected}"
    stale = [path for (path, _), count in remaining.items() if count > 0]
    assert not stale, f"Remove obsolete allowances in guidance_p0.json: {stale}"


def test_archive_and_new_instructions_are_distinct():
    assert not active("docs/archive/README.md")
    assert active("skills/orders/SKILL.md")
    assert LEGACY.search("研究完成后必须先写入 business_scripts")
    assert LEGACY.search("开展业务研究前先查 [ASSETS.md](ASSETS.md)")
    assert not LEGACY.search("一次性分析只交付结果。")
