"""Compatibility import for the Feishu authentication connector."""

import sys

from connectors.feishu import auth

sys.modules[__name__] = auth
