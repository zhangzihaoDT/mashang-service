"""Local order definitions. Snapshot callers must pass their pinned rules."""

import json
from pathlib import Path

DEFINITION_PATH = Path(__file__).resolve().parents[2] / "knowledge/rules/business_definition.json"


def local_rules():
    return json.loads(DEFINITION_PATH.read_text(encoding="utf-8"))


def launch_day(rules, generation):
    return rules["time_periods"].get(generation, {}).get("end")


def daily_selector(name, rules):
    """Daily CLI gives an exact generation key precedence over a family name."""
    if name and name in rules["series_group_logic"]:
        return "generation"
    return "family"
