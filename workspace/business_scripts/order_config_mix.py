"""Read-only order_config_mix command for a verified snapshot."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.cli.orders.order_config_mix import query, run_cli

SCRIPT = "workspace.business_scripts.order_config_mix"

if __name__ == "__main__":
    raise SystemExit(run_cli(SCRIPT, query))
