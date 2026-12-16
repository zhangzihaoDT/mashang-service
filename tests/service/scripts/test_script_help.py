"""
Smoke test: 确保核心脚本 --help 正常输出且不崩溃。
仅检查 CLI 解析，不验证业务逻辑。
"""

import subprocess
import sys
from pathlib import Path

_WS_DIR = Path(__file__).resolve().parents[2].parent / "workspace"
def _find_script(script_name):
    return _WS_DIR.parent / script_name


def _run_help(script_name: str) -> bool:
    """运行 python <tier>/<name>.py --help，返回是否成功。"""
    script_path = _find_script(script_name)
    if not script_path.exists():
        print(f"[FAIL] 脚本不存在: {script_path}")
        return False
    result = subprocess.run(
        [sys.executable, str(script_path), "--help"],
        capture_output=True, text=True, timeout=30,
    )
    ok = result.returncode == 0
    if ok:
        print(f"[PASS] {script_name} --help")
    else:
        print(f"[FAIL] {script_name} --help (rc={result.returncode})")
        if result.stderr:
            print(f"  stderr: {result.stderr[:500]}")
    return ok


CORE_SCRIPTS = [
    "apps/cli/orders/daily_lock_count.py",
    "apps/cli/orders/lock_distribution.py",
    "workspace/research_scripts/release_curve_analysis.py",
    "workspace/research_scripts/cohort_forecast.py",
    "apps/market/voc_theme_analysis.py",
    "apps/cli/data_dictionary.py",
    "workspace/research_scripts/dc_showroom_age_report.py",
    "apps/sales_monitor/current_state_diagnosis.py",
    "apps/sales_monitor/monthly_sales_order_type_to_feishu.py",
    "apps/cli/orders/presale_intention_funnel.py",
]


def test_all_scripts_help():
    failures = []
    for script in CORE_SCRIPTS:
        if not _run_help(script):
            failures.append(script)
    assert not failures, f"以下脚本 --help 失败: {failures}"
