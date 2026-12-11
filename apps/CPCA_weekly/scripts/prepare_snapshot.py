#!/usr/bin/env python3
"""把 mashang-data 的 CPCA briefing 导出整理成页面审阅快照。

页面只读取 `data/reviewed_snapshot.json`，不直接消费上游导出；本脚本负责把
briefing 的 editions/sections 展平为稳定的行契约，并保留来源、口径和快照时间。

从仓库根目录运行：

    .venv/bin/python -m apps.CPCA_weekly.scripts.prepare_snapshot
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = APP_ROOT.parents[1]
DEFAULT_BRIEFING = REPO_ROOT.parent / "mashang-data" / "exports" / "cpca" / "briefing.v1.json"
DEFAULT_OUTPUT = APP_ROOT / "data" / "reviewed_snapshot.json"

METRIC_KEYS = {
    "passenger_retail": "passenger",
    "nev_retail": "nev",
}


def _metric(section: dict[str, Any], key: str) -> dict[str, Any]:
    metrics = section.get("metrics") or {}
    return metrics.get(key) or {}


def flatten_editions(editions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """展平各期报告，生成前端日历和报告卡片共用的行。"""
    rows: list[dict[str, Any]] = []
    for edition in editions:
        source = edition.get("source") or {}
        for section in edition.get("sections") or []:
            passenger = _metric(section, "passenger_retail")
            nev = _metric(section, "nev_retail")
            period = section.get("period") or {}
            rows.append(
                {
                    "edition": edition.get("edition"),
                    "section": section.get("key"),
                    "section_label": section.get("label"),
                    "start": period.get("start"),
                    "end": period.get("end"),
                    "days": period.get("days"),
                    "passenger": passenger.get("value"),
                    "passenger_yoy": passenger.get("yoy_pct"),
                    "passenger_estimated": bool(passenger.get("estimated")),
                    "nev": nev.get("value"),
                    "nev_yoy": nev.get("yoy_pct"),
                    "nev_estimated": bool(nev.get("estimated")),
                    "estimated": bool(passenger.get("estimated") or nev.get("estimated")),
                    "article": source.get("url"),
                    "article_title": source.get("title"),
                    "published_at": source.get("published_at"),
                    "report_status": edition.get("report_status"),
                }
            )
    return rows


def build_snapshot(briefing: dict[str, Any]) -> dict[str, Any]:
    source_meta = briefing.get("source") or {}
    editions = sorted(
        briefing.get("editions") or [],
        key=lambda edition: str(edition.get("edition") or ""),
        reverse=True,
    )
    if not editions:
        raise ValueError("briefing 中没有 editions")
    latest = editions[0]
    data_through = source_meta.get("data_through") or latest.get("edition")
    latest_source = latest.get("source") or {}

    return {
        "title": "中国乘用车零售周报",
        "generatedAt": briefing.get("generated_at"),
        "status": "ready",
        "dataThrough": data_through,
        "latestEdition": latest.get("edition"),
        "queries": {
            "retail": {
                "rows": flatten_editions(editions),
                "source": {
                    "label": "乘联会（CPCA）周度零售",
                    "publisher": source_meta.get("publisher_full")
                    or "乘用车市场信息联席分会（CPCA）",
                    "tables": [
                        "mashang-data/exports/cpca/briefing.v1.json",
                        source_meta.get("standard_dataset_path")
                        or "CPCA/data/standard_dataset.csv",
                    ],
                    "metricDefinitions": [
                        {
                            "label": "乘用车零售",
                            "definition": "乘联会周度报告口径的全国乘用车零售量，单位为万辆。",
                        },
                        {
                            "label": "新能源零售",
                            "definition": "乘联会周度报告口径的全国新能源乘用车零售量，单位为万辆。",
                        },
                        {
                            "label": "同比",
                            "definition": "报告原文的同比增速；由相邻两期累计值反推的区间同比保留估算标记。",
                        },
                        {
                            "label": "渗透率（计算）",
                            "definition": "新能源零售 ÷ 乘用车零售；仅用于页面摘要，四舍五入可能与发布值存在 0.1 个百分点差异。",
                        },
                    ],
                    "evidenceFlow": [
                        {
                            "title": "上游数据台账",
                            "detail": (
                                "乘联会（CPCA）《车市扫描》周度发布，经 mashang-data/CPCA "
                                "采集、校验并生成 briefing.v1.json。"
                            ),
                        },
                        {
                            "title": "页面快照",
                            "detail": (
                                "本页只读取 data/reviewed_snapshot.json；不重算销量、同比或估算区间。"
                            ),
                        },
                    ],
                    "attribution": source_meta.get("attribution") or "数据来源：乘联会（CPCA）",
                    "pipeline": source_meta.get("pipeline") or "mashang-data/CPCA",
                    "dataThrough": data_through,
                    "firstEdition": source_meta.get("first_edition"),
                    "editionCount": source_meta.get("edition_count") or len(editions),
                    "standardDatasetPath": source_meta.get("standard_dataset_path"),
                    "standardDatasetSha256": source_meta.get("standard_dataset_sha256"),
                    "cpcaCommit": source_meta.get("cpca_commit"),
                    "latestArticle": {
                        "title": latest_source.get("title"),
                        "url": latest_source.get("url"),
                        "publishedAt": latest_source.get("published_at"),
                    },
                },
                "methods": [
                    {
                        "language": "text",
                        "code": (
                            "按统计截止日降序展开 editions；week 区间用于零售日历，"
                            "month_to_date / year_to_date 用于各期报告卡片。"
                        ),
                    }
                ],
            }
        },
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="整理 CPCA 周报页面审阅快照")
    parser.add_argument(
        "--briefing",
        type=Path,
        default=DEFAULT_BRIEFING,
        help=f"mashang-data CPCA briefing 路径（默认 {DEFAULT_BRIEFING}）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"输出快照路径（默认 {DEFAULT_OUTPUT}）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    briefing = json.loads(args.briefing.read_text(encoding="utf-8"))
    snapshot = build_snapshot(briefing)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    rows = snapshot["queries"]["retail"]["rows"]
    editions = {row["edition"] for row in rows}
    print(f"  快照: {args.output}")
    print(f"  数据截止: {snapshot['dataThrough']} · 最新一期: {snapshot['latestEdition']}")
    print(f"  已整理: {len(editions)} 期 / {len(rows)} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
