#!/usr/bin/env python
"""
workspace — 路径工具模块

提供跨脚本统一的项目根目录和工作区目录定位。

路径规则:
  PROJECT_ROOT   = mashang-service 根目录 (含 dataset/ .env 等)
   WORKSPACE_ROOT = workspace 目录 (含 business_scripts/ research_scripts/ 等)
  DATASET_DIR    = PROJECT_ROOT / "dataset"
  OUTPUTS_DIR    = WORKSPACE_ROOT / "outputs"
  DOCS_DIR       = PROJECT_ROOT / "docs"
"""

import sys
from pathlib import Path

# 根据本文件位置推导：utils/paths.py → WORKSPACE_ROOT → PROJECT_ROOT
_WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
_PROJECT_ROOT = _WORKSPACE_ROOT.parent  # mashang-service/

WORKSPACE_ROOT = _WORKSPACE_ROOT
PROJECT_ROOT = _PROJECT_ROOT
DATASET_DIR = _PROJECT_ROOT / "dataset"
OUTPUTS_DIR = _WORKSPACE_ROOT / "outputs"
DOCS_DIR = _PROJECT_ROOT / "docs"
BUSINESS_SCRIPTS_DIR = _WORKSPACE_ROOT / "business_scripts"
RESEARCH_SCRIPTS_DIR = _WORKSPACE_ROOT / "research_scripts"
UTILITY_SCRIPTS_DIR = _WORKSPACE_ROOT / "utility_scripts"
LEGACY_SCRIPTS_DIR = _WORKSPACE_ROOT / "legacy_scripts"  # retired — directory deleted
REPORTS_DIR = OUTPUTS_DIR / "reports"
EVAL_DIR = PROJECT_ROOT / "eval"
TESTS_DIR = _WORKSPACE_ROOT / "tests"
UTILS_DIR = _WORKSPACE_ROOT / "utils"
CASES_DIR = EVAL_DIR / "cases"
SHARED_OPERATORS_DIR = PROJECT_ROOT / "operators"
BUSINESS_DEFINITION_PATH = PROJECT_ROOT / "knowledge/rules/business_definition.json"
CONFIG_SEMANTICS_PATH = PROJECT_ROOT / "knowledge/rules/config_semantics.json"
SHARED_DATA_PATH_MD = PROJECT_ROOT / "data" / "contracts" / "data_path.md"


def resolve_data_path(description_keyword: str) -> Path | None:
    ensure_project_on_path()
    from data.contracts.paths import resolve_data_path as resolve
    return resolve(description_keyword, registry=SHARED_DATA_PATH_MD, root=PROJECT_ROOT)


def ensure_workspace_on_path() -> None:
    """确保 WORKSPACE_ROOT 在 sys.path 中。"""
    ws = str(WORKSPACE_ROOT)
    if ws not in sys.path:
        sys.path.insert(0, ws)


def ensure_project_on_path() -> None:
    """确保 PROJECT_ROOT 在 sys.path 中。"""
    pr = str(PROJECT_ROOT)
    if pr not in sys.path:
        sys.path.insert(0, pr)


def get_output_path(kind: str, filename: str) -> Path:
    """返回 outputs/{kind}/{filename} 的完整路径。kind: tables/reports/charts"""
    valid = {"tables", "reports", "charts"}
    if kind not in valid:
        raise ValueError(f"kind 必须是 {valid} 之一，收到 '{kind}'")
    p = OUTPUTS_DIR / kind / filename
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def get_cases_path(filename: str) -> Path:
    """返回 eval/cases/{filename} 的完整路径。"""
    p = CASES_DIR / filename
    return p


# 启动时自动确保所有路径在 sys.path 中
ensure_workspace_on_path()
ensure_project_on_path()
