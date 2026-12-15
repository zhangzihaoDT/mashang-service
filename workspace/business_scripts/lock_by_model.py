"""Legacy CLI forwarding to the shared lock distribution command."""

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.cli.orders.lock_distribution import main as distribution_main


def main():
    return distribution_main("model")


if __name__ == "__main__":
    main()
