"""Read-only order_config_mix command for a verified snapshot."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from jobs.snapshot import read_verified_snapshot
from jobs.snapshot_query import run_cli
from operators.orders import order_config_mix as analysis

SCRIPT = "apps.cli.orders.order_config_mix"


def query(manifest: Path, request: dict, definition_version: str | None = None):
    options = analysis.validate_options(request)
    datasets = analysis.required_datasets(request["dimension"])
    snapshot = read_verified_snapshot(manifest, datasets, analysis.DEFINITIONS, definition_version)
    return analysis.compute(*snapshot, request=request, options=options)


if __name__ == "__main__":
    raise SystemExit(run_cli(SCRIPT, query))
