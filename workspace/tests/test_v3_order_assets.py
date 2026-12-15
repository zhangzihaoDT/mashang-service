import json
import subprocess
import sys
from pathlib import Path

from connectors.feishu import auth
from operators.atp_analysis import _load_business_definition
from operators.series_group_logic import apply_series_group_logic
from workspace.utils.orders.classification import apply_series_group_logic as legacy_classify
from workspace.utils.paths import PROJECT_ROOT, SHARED_DATA_PATH_MD


def test_single_asset_sources():
    assert _load_business_definition()["time_periods"]["LS8"]["end"] == "2026-04-16"
    assert Path(auth.__file__).resolve() == PROJECT_ROOT / "connectors/feishu/auth.py"
    assert legacy_classify is apply_series_group_logic
    assert SHARED_DATA_PATH_MD == PROJECT_ROOT / "data/contracts/data_path.md"
    assert SHARED_DATA_PATH_MD.is_file()
    metric = PROJECT_ROOT / "knowledge/metrics/metric_definitions.md"
    assert metric.is_file() and not metric.is_symlink()


def test_host_discovery_resolves_same_skill():
    plugin = PROJECT_ROOT / "plugins/automotive-order-analysis"
    market = json.loads((PROJECT_ROOT / ".agents/plugins/marketplace.json").read_text())
    assert any((PROJECT_ROOT / row["source"]["path"]).resolve() == plugin for row in market["plugins"])
    for host in (".opencode", ".dsh"):
        for link in (PROJECT_ROOT / host / "skills").iterdir():
            if link.name in ("README.md", "diagram-design") or link.name.startswith("."):
                continue
            source = PROJECT_ROOT / "skills" / link.name
            assert link.is_symlink() and link.resolve(strict=True) == source
            assert (source / "SKILL.md").is_file()
    manifest = json.loads((plugin / ".codex-plugin/plugin.json").read_text())
    canonical = PROJECT_ROOT / "skills/order-analysis/SKILL.md"
    assert (plugin / manifest["skills"] / "order-analysis/SKILL.md").resolve() == canonical
    assert (PROJECT_ROOT / ".opencode/skills/order-analysis/SKILL.md").resolve() == canonical
    assert (canonical.parent / "references.md").is_file()


def test_order_cli_compatibility(tmp_path):
    args = ("--date", "2026-12-13", "--series", "LS8", "--format", "json")
    program = """
import runpy, sys
from pathlib import Path
import pandas as pd
pd.read_parquet = lambda *_args, **_kwargs: pd.DataFrame({
    'order_number': ['a', 'a', 'b', 'c'],
    'series': ['LS8'] * 4,
    'product_name': ['LS8', 'LS8', 'LS8NEO', 'LS8'],
    'lock_time': ['2026-12-13'] * 3 + ['2026-12-14'],
})
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
    reports = [
        json.loads(subprocess.check_output([sys.executable, "-c", program, str(PROJECT_ROOT / entry), *args],
                                          cwd=tmp_path, text=True))
        for entry in ("apps/cli/orders/daily_lock_count.py", "workspace/business_scripts/daily_lock_count.py")
    ]
    for report in reports:
        assert report["status"] == "success"
        assert report["result"]["metrics"]["total_lock_count"] == 1
    assert reports[0]["scope"] == reports[1]["scope"]
    assert reports[0]["result"] == reports[1]["result"]
    assert reports[0]["script"] == reports[1]["script"]


def test_order_sample_preserves_family_and_missing_city():
    import pandas as pd
    from operators.lock_sample import count_locks, lock_distribution, lock_sample

    fixture = PROJECT_ROOT / "eval/cases/cold_start_inputs.json"
    fields, *rows = json.loads(fixture.read_text())["orders"]
    sample = lock_sample(pd.DataFrame(rows, columns=fields),
                         "2026-11-30", "2026-12-07", series="LS8")
    assert count_locks(sample) == 4
    assert lock_distribution(sample, "license_city").sum() == 3
    assert lock_distribution(sample, "license_city", include_unknown=True).sum() == 4
    assert lock_distribution(sample, "product_name").to_dict() == {"LS8": 2, "LS8NEO": 2}
