from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import duckdb

SCRIPT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

import automotive_query


def _literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


class AutomotiveQueryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="automotive-query-test-")
        self.root = Path(self.temp.name).resolve()
        self.write_local_fixture(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_local_fixture(self, service_root: Path) -> Path:
        parquet_root = service_root / automotive_query.LOCAL_ASSET / "parquet"
        parquet_root.mkdir(parents=True)
        tables = []
        connection = duckdb.connect(":memory:")
        try:
            for table, definition in automotive_query.TABLES.items():
                columns = definition["required_columns"]
                rows = self._rows_for(table, columns)
                for row in rows:
                    for metric in definition["metrics"]:
                        if row.get(metric) == "sample":
                            row[metric] = 1.0
                selects = []
                for row in rows:
                    values = []
                    for column in columns:
                        value = row.get(column)
                        if column == "date_month" or column not in {"sales", *definition["metrics"]}:
                            sql_type = "VARCHAR"
                        else:
                            sql_type = "DOUBLE"
                        values.append(
                            f"{_literal(value)}::{sql_type} AS {automotive_query._quote_identifier(column)}"
                        )
                    selects.append("SELECT " + ", ".join(values))
                query = " UNION ALL ".join(selects)
                path = parquet_root / definition["file_name"]
                escaped_path = str(path).replace("'", "''")
                connection.execute(f"COPY ({query}) TO '{escaped_path}' (FORMAT PARQUET)")
                tables.append({
                    "table_name": table,
                    "parquet_path": path.name,
                    "grain": definition["grain"],
                    "build_status": "success",
                    "row_count": len(rows),
                    "date_min": "2026-10-01",
                    "date_max": "2026-10-01",
                })
        finally:
            connection.close()

        registry = service_root / automotive_query.LOCAL_REGISTRY
        registry.parent.mkdir()
        registry.write_text(json.dumps({
            "dataset_name": "tp_and_mix_ways",
            "build_timestamp": "2026-11-28T06:46:16",
            "tables": tables,
        }), encoding="utf-8")
        return registry

    @staticmethod
    def _rows_for(table: str, columns: list[str]) -> list[dict[str, Any]]:
        base = {column: "sample" for column in columns}
        base.update({"date_month": "2026-10-01", "sales": 1.0})
        if table == "model_monthly":
            def model_row(
                brand: str,
                model: str,
                sub_model: str,
                fuel_type: str,
                sales: float,
                sub_model_id: str,
            ) -> dict[str, Any]:
                row = dict(base)
                row.update(
                    {
                        "brand": brand,
                        "model": model,
                        "sub_model": sub_model,
                        "sub_model_id": sub_model_id,
                        "fuel_type": fuel_type,
                        "fuel_type_group": "新能源",
                        "sales": sales,
                    }
                )
                return row

            return [
                model_row("小鹏", "P7", "P7 BEV", "纯电动", 7, "1"),
                model_row("小鹏", "P7", "P7 PHEV", "插电式混合动力", 5, "2"),
                model_row("小鹏", "P7+", "P7+ BEV", "纯电动", 4, "3"),
                model_row("腾势", "腾势N8", "N8 EV", "纯电动", 11, "4"),
                model_row("腾势", "腾势N8", "N8 DM", "插电式混合动力", 3, "5"),
            ]
        return [base]

    def _run(self, *argv: str):
        parser = automotive_query.build_parser()
        args = parser.parse_args(list(argv))
        automotive_query._validate_args(parser, args)
        with patch.object(automotive_query, "SERVICE_ROOT", self.root):
            return automotive_query.run_query(args)

    def test_local_default_uses_only_required_table_and_actual_coverage(self) -> None:
        (self.root / automotive_query.LOCAL_ASSET / "parquet" / "brand_monthly.parquet").unlink()
        args = ["--query", "brand_breakdown", "--brand", "小鹏汽车"]
        result = self._run(*args, "--month", "2026-10")
        uncovered = self._run(*args, "--month", "2026-11")
        missing = self._run("--query", "dataset_status")
        self.assertEqual(result["status"], "success", result["errors"])
        self.assertEqual(result["result"]["tables"][0]["rows"], [
            {"model": "P7", "sales": 12}, {"model": "P7+", "sales": 4},
        ])
        source = result["scope"]["data_source"]
        self.assertEqual(source["mode"], "service-local")
        self.assertEqual(source["parquet_path"], "data/production/TP&MIX-ways/parquet/model_monthly.parquet")
        self.assertNotIn("folder_url", source)
        self.assertEqual(uncovered["errors"][0]["code"], "DATA_NOT_AVAILABLE")
        self.assertEqual(uncovered["scope"]["time_window"]["data_coverage"]["end_month"], "2026-10")
        self.assertEqual(missing["errors"][0]["code"], "LOCAL_DATA_UNAVAILABLE")

    def test_local_registry_mismatch_is_rejected(self) -> None:
        registry = self.root / automotive_query.LOCAL_REGISTRY
        document = json.loads(registry.read_bytes())
        document["tables"][0]["row_count"] += 1
        registry.write_text(json.dumps(document), encoding="utf-8")
        result = self._run("--query", "dataset_status")
        self.assertEqual(result["errors"][0]["code"], "DATA_VERSION_UNVERIFIED")

    def test_dataset_status_reads_all_tables(self) -> None:
        contract = self._run("--query", "dataset_status")
        self.assertEqual(contract["status"], "success")
        self.assertEqual(contract["result"]["metrics"]["table_count"], 6)
        self.assertEqual(contract["result"]["metrics"]["common_available_months"], ["2026-10"])

    def test_model_energy_sales_resolves_unique_model_suffix_and_energy(self) -> None:
        contract = self._run(
            "--query", "model_energy_sales", "--brand", "腾势", "--model", "N8",
            "--energy", "BEV", "--month", "2026-10",
        )
        self.assertEqual(contract["status"], "success")
        self.assertEqual(
            contract["result"]["tables"][0]["rows"],
            [{"brand": "腾势", "model": "腾势N8", "fuel_type": "纯电动", "sales": 11}],
        )

    def test_missing_entity_returns_no_match(self) -> None:
        contract = self._run(
            "--query", "model_sales", "--brand", "腾势", "--model", "不存在车型",
            "--month", "2026-10",
        )
        self.assertEqual(contract["errors"][0]["code"], "NO_MATCH")

    def test_out_of_coverage_month_returns_data_not_available(self) -> None:
        contract = self._run(
            "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2027-01",
        )
        self.assertEqual(contract["errors"][0]["code"], "DATA_NOT_AVAILABLE")

    def test_json_contract_is_emitted_by_cli(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch.object(automotive_query, "SERVICE_ROOT", self.root):
            exit_code = automotive_query.main(
                [
                    "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
                    "--format", "json",
                ]
            )
        contract = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(contract["status"], "success")
        self.assertIn("scope", contract)
        self.assertIn("result", contract)

    def test_brand_breakdown_split_by_fuel_type_is_additive(self) -> None:
        contract = self._run(
            "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
            "--split-by", "fuel_type",
        )
        self.assertEqual(contract["status"], "success")
        self.assertEqual(
            contract["result"]["tables"][0]["rows"],
            [
                {"model": "P7", "fuel_type": "纯电动", "sales": 7},
                {"model": "P7", "fuel_type": "插电式混合动力", "sales": 5},
                {"model": "P7+", "fuel_type": "纯电动", "sales": 4},
            ],
        )
        self.assertEqual(
            [item["name"] for item in contract["result"]["dimensions"]],
            ["model", "fuel_type"],
        )
        self.assertEqual(contract["scope"]["filters"]["split_by"], "fuel_type")

    def test_brand_breakdown_split_by_rejects_dimension_conflict(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                self._run(
                    "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
                    "--split-by", "fuel_type", "--dimension", "model",
                )
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--split-by 不能与 --dimension 同时使用", stderr.getvalue())

    def test_split_by_rejects_unsupported_query_or_value(self) -> None:
        for argv in (
            ["--query", "market_overview", "--month", "2026-10", "--split-by", "fuel_type"],
            ["--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
             "--split-by", "model"],
        ):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit):
                    self._run(*argv)
            self.assertIn("--split-by", stderr.getvalue())



if __name__ == "__main__":
    unittest.main()
