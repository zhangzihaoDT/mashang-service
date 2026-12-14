"""Compatibility imports for the shared order classification rules."""

from operators.series_group_logic import (
    _eval_series_group_logic_expr as eval_series_group_logic_expr,
    _rule_condition as rule_condition,
    _rule_priority as rule_priority,
    apply_series_group_logic as apply_series_group_logic,
)

DEFAULT_GROUP = "其他"
