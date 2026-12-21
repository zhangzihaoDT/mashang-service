"""Physical boundaries for a standalone checkout."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def test_retired_roots():
    for name in ("shared", "scripts", "dataset", "capabilities", "raw", "results",
                 "logs", "scratch", "workspace/registry", "workspace/eval",
                 "workspace/utility_scripts", "workspace/business_scripts", "workspace/tests",
                 "workspace/plans", "jobs/scheduling"):
        path = ROOT / name
        assert not path.exists() and not path.is_symlink(), name
    for source in ("eval/run_eval.py", "data/contracts/dataset_registry.py",
                   "data/updater/update_all_datasets.py", "data/builders/build_tp_and_mix_ways_dataset.py",
                   "support/documents/render_official_document.py", "apps/cli/orders/daily_lock_count.py"):
        assert (ROOT / source).is_file()


def test_discovery_links_only():
    if not (ROOT / ".git").exists():
        return
    files = subprocess.check_output(["git", "ls-files", "-s", "-z"], cwd=ROOT).decode().split("\0")
    for row in files:
        if not row.startswith("120000 "):
            continue
        name = row.split("\t", 1)[1]
        assert name.startswith((".opencode/skills/", ".dsh/skills/", "plugins/")), name
        if name not in {".opencode/skills/diagram-design"}:
            assert (ROOT / name).resolve(strict=True).is_relative_to(ROOT / "skills")
    if subprocess.run([sys.executable, "support/capabilities/project.py", "--check"], cwd=ROOT).returncode:
        raise AssertionError("Canonical Skill host projections or capability references are inconsistent")


def test_documentation_and_research():
    assert (ROOT / "docs/README.md").is_file()
    assert (ROOT / "workspace/research_scripts").is_dir()
    assert not (ROOT / "workspace/.opencode").exists()
