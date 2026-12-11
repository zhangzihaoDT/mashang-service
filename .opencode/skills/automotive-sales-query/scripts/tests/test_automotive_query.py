from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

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
        self.root = Path(self.temp.name)
        self.paths: dict[str, Path] = {}
        self.manifest_path = self.root / "manifest.json"
        self._create_cloud_fixture_files()
        self._write_manifest()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _create_cloud_fixture_files(self) -> None:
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
                path = self.root / definition["file_name"]
                escaped_path = str(path).replace("'", "''")
                connection.execute(f"COPY ({query}) TO '{escaped_path}' (FORMAT PARQUET)")
                self.paths[table] = path
        finally:
            connection.close()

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

    def _write_manifest(self) -> None:
        files = []
        for table, path in self.paths.items():
            files.append(
                {
                    "table": table,
                    "file_name": automotive_query.TABLES[table]["file_name"],
                    "file_id": f"fixture-{table}",
                    "parent_folder_id": automotive_query.SOURCE["folder_id"],
                    "modified_at": "2026-12-10T11:39:19",
                    "size_bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "download_complete": True,
                }
            )
        self.manifest_path.write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "provider": "unit-test-host-adapter",
                    "source_folder_id": automotive_query.SOURCE["folder_id"],
                    "source_folder_url": automotive_query.SOURCE["folder_url"],
                    "enumerated_at": "2026-12-10T11:39:25",
                    "downloaded_at": "2026-12-10T11:40:00",
                    "files": files,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def _args(self, *argv: str):
        parser = automotive_query.build_parser()
        args = parser.parse_args(list(argv))
        automotive_query._validate_args(parser, args)
        return args

    def _model_file_arg(self) -> str:
        return f"--data-file=model_monthly={self.paths['model_monthly']}"

    def _status_file_args(self) -> list[str]:
        return [
            item
            for table, path in self.paths.items()
            for item in ("--data-file", f"{table}={path}")
        ]

    def test_dataset_status_reads_all_cloud_fixture_tables(self) -> None:
        contract = automotive_query.run_query(
            self._args(
                "--query", "dataset_status", "--manifest", str(self.manifest_path),
                *self._status_file_args(),
            )
        )
        self.assertEqual(contract["status"], "success")
        self.assertEqual(contract["result"]["metrics"]["table_count"], 6)
        self.assertEqual(contract["result"]["metrics"]["common_available_months"], ["2026-10"])

    def test_brand_breakdown_sums_model_subrows_and_resolves_alias(self) -> None:
        contract = automotive_query.run_query(
            self._args(
                "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
                "--manifest", str(self.manifest_path), "--data-file", f"model_monthly={self.paths['model_monthly']}",
            )
        )
        self.assertEqual(contract["status"], "success")
        self.assertEqual(
            contract["result"]["tables"][0]["rows"],
            [{"model": "P7", "sales": 12}, {"model": "P7+", "sales": 4}],
        )

    def test_model_energy_sales_resolves_unique_model_suffix_and_energy(self) -> None:
        contract = automotive_query.run_query(
            self._args(
                "--query", "model_energy_sales", "--brand", "腾势", "--model", "N8",
                "--energy", "BEV", "--month", "2026-10", "--manifest", str(self.manifest_path),
                "--data-file", f"model_monthly={self.paths['model_monthly']}",
            )
        )
        self.assertEqual(contract["status"], "success")
        self.assertEqual(
            contract["result"]["tables"][0]["rows"],
            [{"brand": "腾势", "model": "腾势N8", "fuel_type": "纯电动", "sales": 11}],
        )

    def test_missing_entity_returns_no_match(self) -> None:
        contract = automotive_query.run_query(
            self._args(
                "--query", "model_sales", "--brand", "腾势", "--model", "不存在车型",
                "--month", "2026-10", "--manifest", str(self.manifest_path),
                "--data-file", f"model_monthly={self.paths['model_monthly']}",
            )
        )
        self.assertEqual(contract["errors"][0]["code"], "NO_MATCH")

    def test_month_without_rows_returns_data_not_available(self) -> None:
        contract = automotive_query.run_query(
            self._args(
                "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-11",
                "--manifest", str(self.manifest_path), "--data-file", f"model_monthly={self.paths['model_monthly']}",
            )
        )
        self.assertEqual(contract["errors"][0]["code"], "DATA_NOT_AVAILABLE")

    def test_out_of_coverage_month_returns_data_not_available(self) -> None:
        contract = automotive_query.run_query(
            self._args(
                "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2027-01",
                "--manifest", str(self.manifest_path), "--data-file", f"model_monthly={self.paths['model_monthly']}",
            )
        )
        self.assertEqual(contract["errors"][0]["code"], "DATA_NOT_AVAILABLE")

    def test_tampered_file_fails_hash_validation(self) -> None:
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        manifest["files"][2]["sha256"] = "0" * 64
        self.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        contract = automotive_query.run_query(
            self._args(
                "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
                "--manifest", str(self.manifest_path), "--data-file", f"model_monthly={self.paths['model_monthly']}",
            )
        )
        self.assertEqual(contract["errors"][0]["code"], "FILE_INTEGRITY_FAILED")

    def test_json_contract_is_emitted_by_portable_entrypoint(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = automotive_query.main(
                [
                    "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
                    "--manifest", str(self.manifest_path),
                    "--data-file", f"model_monthly={self.paths['model_monthly']}",
                    "--format", "json",
                ]
            )
        contract = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(contract["status"], "success")
        self.assertIn("scope", contract)
        self.assertIn("result", contract)

    def test_all_twelve_query_ids_are_runnable(self) -> None:
        cases = [
            [
                "--query", "market_overview", "--month", "2026-10",
                "--data-file", f"market_energy_monthly={self.paths['market_energy_monthly']}",
            ],
            [
                "--query", "brand_sales", "--brand", "sample", "--month", "2026-10",
                "--data-file", f"brand_monthly={self.paths['brand_monthly']}",
            ],
            [
                "--query", "brand_breakdown", "--brand", "小鹏汽车", "--month", "2026-10",
                "--data-file", f"model_monthly={self.paths['model_monthly']}",
            ],
            [
                "--query", "model_sales", "--brand", "腾势", "--model", "N8", "--month", "2026-10",
                "--data-file", f"model_monthly={self.paths['model_monthly']}",
            ],
            [
                "--query", "model_energy_sales", "--brand", "腾势", "--model", "N8",
                "--energy", "BEV", "--month", "2026-10",
                "--data-file", f"model_monthly={self.paths['model_monthly']}",
            ],
            [
                "--query", "model_ranking", "--month", "2026-10",
                "--data-file", f"model_monthly={self.paths['model_monthly']}",
            ],
            [
                "--query", "brand_ranking", "--month", "2026-10",
                "--data-file", f"brand_monthly={self.paths['brand_monthly']}",
            ],
            [
                "--query", "geo_sales", "--month", "2026-10",
                "--data-file", f"geo_monthly={self.paths['geo_monthly']}",
            ],
            [
                "--query", "price_segment", "--month", "2026-10",
                "--data-file", f"price_segment_monthly={self.paths['price_segment_monthly']}",
            ],
            [
                "--query", "product_segment", "--month", "2026-10",
                "--data-file", f"product_segment_monthly={self.paths['product_segment_monthly']}",
            ],
            [
                "--query", "sales_trend", "--topic", "market", "--month", "2026-10",
                "--data-file", f"market_energy_monthly={self.paths['market_energy_monthly']}",
            ],
            ["--query", "dataset_status", *self._status_file_args()],
        ]
        for case in cases:
            with self.subTest(query=case[1]):
                contract = automotive_query.run_query(
                    self._args(*case, "--manifest", str(self.manifest_path))
                )
                self.assertEqual(contract["status"], "success", contract["errors"])


if __name__ == "__main__":
    unittest.main()
