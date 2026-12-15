"""Read-only launch_lock_summary command for a verified snapshot."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.cli.orders.launch_lock_summary import query, run_cli

SCRIPT = "workspace.business_scripts.launch_lock_summary"

if __name__ == "__main__":
    raise SystemExit(run_cli(SCRIPT, query))
