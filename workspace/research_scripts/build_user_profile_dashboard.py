"""Compatibility entry point for the app-owned user profile dashboard."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from apps.user_profile_dashboard.build_dashboard import (  # noqa: F401
    build_payload,
    main,
    parse_args,
    render_html,
)


if __name__ == "__main__":
    raise SystemExit(main())
