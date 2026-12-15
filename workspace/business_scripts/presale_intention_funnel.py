"""Compatibility entry for the published presale funnel command."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.cli.orders.presale_intention_funnel import main
from operators.orders.presale_funnel import compute_funnel, resolve_default_generations, resolve_window

if __name__ == "__main__":
    main()
