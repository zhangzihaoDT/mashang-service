"""只读上市复盘 Business Job。"""
import argparse
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import sys

import pandas as pd

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.contracts.dataset_registry import DATASETS_BY_KEY, load_registry_snapshot
from data.loaders.order_config import read_config
from knowledge.rules.config_semantics import CONFIG_SEMANTICS_PATH
from jobs.result_contract import build_error_contract, build_partial_contract, build_success_contract
from knowledge.rules.definitions import BUSINESS_DEFINITION_PATH
from operators.launch_report import ReviewError, compute

KEYS = ("order_data", "config_attribute", "order_phone_map", "test_drive_data", "assign_data", "tp_mix_model_monthly")


def _configuration_reader(path, mtime_ns):
    def read(ids):
        rows = read_config(path, ids)
        if path.stat().st_mtime_ns != mtime_ns:
            raise ValueError("配置文件版本变化")
        return rows
    return read


def _load(scope, day):
    registry = load_registry_snapshot()
    entries = {item["key"]: item for item in registry["datasets"]}
    scope["registry_generated_at"] = registry["generated_at"]
    frames = {}
    warnings = []
    for key in KEYS:
        entry = entries.get(key, {})
        source = scope["data_source"][key] = {
            field: entry.get(field) for field in ("data_asof", "refresh_status", "file_mtime")}
        spec = DATASETS_BY_KEY[key]
        try:
            if (entry.get("path") != spec.display_path or not entry.get("exists")
                    or entry.get("refresh_status") not in ("refreshed", "unchanged", "manual")
                    or "data_asof" not in entry):
                raise ValueError("登记缺失、路径不一致或刷新异常")
            if key == "order_data" and (not source["data_asof"] or pd.Timestamp(source["data_asof"]) < day + pd.Timedelta(days=1)):
                raise ValueError("登记截止未覆盖观察日")
            before = spec.path.stat()
            if datetime.fromtimestamp(before.st_mtime).isoformat() != source["file_mtime"]:
                raise ValueError("文件与登记版本不一致")
            if key == "config_attribute":
                semantics = CONFIG_SEMANTICS_PATH.read_bytes()
                scope["config_semantics_sha256"] = hashlib.sha256(semantics).hexdigest()
                frames["config_semantics"] = json.loads(semantics)
                frames[key] = _configuration_reader(spec.path, before.st_mtime_ns)
                continue
            table = pd.read_csv(spec.path) if spec.path.suffix == ".csv" else pd.read_parquet(spec.path)
            if spec.path.stat().st_mtime_ns != before.st_mtime_ns:
                raise ValueError("读取期间文件变化")
            frames[key] = table
        except (OSError, ValueError, KeyError) as exc:
            if key == "order_data":
                raise ReviewError("订单快照不可用，请核对登记版本和完整日覆盖") from exc
            warnings.append(f"{key} 无法读取或登记异常")
    if registry != load_registry_snapshot():
        raise ReviewError("读取期间数据登记变化，请重试")
    return frames, warnings


def build_contract(generation, as_of):
    params = {"generation": generation, "as_of": as_of}
    scope = {"filters": params, "data_source": {}, "metric_definition": "docs/launch_review.md"}
    common = dict(script="jobs/launch_review.py", command="python -m jobs.launch_review", scope=scope)
    try:
        if date.fromisoformat(as_of).isoformat() != as_of:
            raise ValueError("观察日期必须为 YYYY-MM-DD")
        day = pd.Timestamp(as_of)
        content = BUSINESS_DEFINITION_PATH.read_bytes()
        definition = json.loads(content)
        scope["definition_sha256"] = hashlib.sha256(content).hexdigest()
        listing = definition["time_periods"].get(generation, {}).get("end")
        if not listing or generation not in definition["series_group_logic"]:
            raise ReviewError("未知代际或缺少上市日期")
        if day < pd.Timestamp(listing):
            raise ReviewError("观察日早于正式上市日")
        frames, warnings = _load(scope, day)
        result, gaps = compute(frames, definition, generation, day)
        scope["order_scope"] = {
            "presale_pool": "全类型非测试小订，保留空类型",
            "presale_conversion": "池内用户车，支付至观察日末锁单",
            "launch_locks": "用户车，上市开放至观察日末",
        }
        scope["time_window"] = result["window"]
        warnings.extend(gaps)
        build = build_partial_contract if warnings else build_success_contract
        return build(**common, result=result, warnings=warnings,
                     followup_context={"job": "launch_review", **params})
    except ReviewError as exc:
        return build_error_contract(**common, error_message=str(exc))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError):
        return build_error_contract(**common, error_message="输入日期、快照字段或定义无效")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", required=True)
    parser.add_argument("--as-of", required=True)
    contract = build_contract(**vars(parser.parse_args()))
    print(json.dumps(contract, ensure_ascii=False, allow_nan=False))
    return int(contract["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
