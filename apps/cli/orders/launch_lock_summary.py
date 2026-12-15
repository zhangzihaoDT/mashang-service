"""Read-only launch_lock_summary command for a verified snapshot."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from jobs.snapshot import read_verified_snapshot
from jobs.snapshot_query import run_cli
from operators.orders import launch_lock_summary as analysis

SCRIPT = "apps.cli.orders.launch_lock_summary"


def query(manifest: Path, request: dict, definition_version: str | None = None):
    generation, as_of, basis = analysis.parse_request(request)
    snapshot = read_verified_snapshot(manifest, ["order_data"], ["business_definition"], definition_version)
    return analysis.compute(*snapshot, generation=generation, as_of=as_of, basis=basis)


if __name__ == "__main__":
    raise SystemExit(run_cli(SCRIPT, query))
