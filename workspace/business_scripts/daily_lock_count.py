"""Forward the existing daily lock CLI to its canonical application."""

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.cli.orders.daily_lock_count import main

if __name__ == "__main__":
    main()
