"""Project upstream assets into the app's versioned read models."""

from __future__ import annotations

import csv
import fcntl
import json
import os
import re
import tarfile
import tempfile
from hashlib import sha256
from contextlib import contextmanager
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parents[1]
SOURCES = json.loads((APP / "configs/sources.json").read_text(encoding="utf-8"))
VERSION = 1
MONTH_PATTERN = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")
INSURANCE_TABLES = ("market_energy_monthly", "brand_monthly")
MIIT_FIELDS = (
    "vehicle_record_id", "vehicle_name", "model_code", "vehicle_family_name",
    "batch_no", "stage", "detail_url", "energy_type",
    "left_right_photo_id", "tipmix_cumulative_sales",
    "tipmix_latest_month_sales", "tipmix_sales_through_month",
)
MIIT_SOURCE_FIELDS = (
    "vehicle_record_id", "vehicle_name", "model_code", "vehicle_family_name",
    "batch_no", "stage", "detail_url", "energy_type",
)
MIIT_PHOTO_NAME = "左-右部照片.jpg"
PHOTO_ID_PATTERN = re.compile(r"[0-9a-f]{64}")
ENERGY_TO_TIPMIX_FUEL = {
    "纯电动": "纯电动",
    "插电式混合动力": "插电式混合动力",
    "插电式增程混合动力": "增程型电动",
    "混合动力(HEV)": "非插电式混合动力",
    "汽油": "汽油",
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def snapshot_dir():
    return Path(os.environ.get("MARKET_MONITOR_SNAPSHOT_DIR", APP / "var"))


def miit_file():
    return Path(os.environ.get(
        "MARKET_MONITOR_MIIT_FILE", ROOT.parent / SOURCES["miit"]["artifact"],
    ))


def miit_photo_dir():
    return Path(os.environ.get(
        "MARKET_MONITOR_MIIT_PHOTO_DIR", ROOT.parent / SOURCES["miit"]["photo_artifact"],
    ))


def miit_match_file():
    return Path(os.environ.get(
        "MARKET_MONITOR_MIIT_MATCH_FILE",
        ROOT.parent / "mashang-data/MIIT/data/cross_source_matches/miit_tipmix/vehicle_energy_match.csv",
    ))


def build_insurance():
    import pandas as pd

    from shared.loaders.tp_and_mix_ways_loader import (
        load_tp_and_mix_ways_registry,
        load_tp_and_mix_ways_table,
    )
    from workspace.research_scripts.market_report.generate_monthly_brief import (
        ReportData,
        build_brand_landscape,
        build_overall_market,
    )

    registry = load_tp_and_mix_ways_registry()
    entries = {row["table_name"]: row for row in registry["tables"]}
    frames = {}
    coverage = {}
    for table in INSURANCE_TABLES:
        entry = entries[table]
        frame = load_tp_and_mix_ways_table(table)
        if frame is None or frame.empty or len(frame) != entry["row_count"]:
            raise ValueError(f"{table} 缺失或行数与 registry 不一致")
        dates = pd.to_datetime(frame["date_month"], errors="raise")
        if (dates.isna().any() or (dates.dt.day != 1).any()
                or dates.min().date().isoformat() != entry["date_min"]
                or dates.max().date().isoformat() != entry["date_max"]):
            raise ValueError(f"{table} 月份与 registry 不一致")
        if (frame.duplicated(entry["grain"]).any() or frame["sales"].isna().any()
                or (frame["sales"] < 0).any() or frame["weighted_tp"].isna().any()):
            raise ValueError(f"{table} 有重复粒度、缺失或异常数值")
        frames[table] = frame.assign(date_month=dates)
        coverage[table] = set(dates.dt.strftime("%Y-%m"))
    if registry != load_tp_and_mix_ways_registry():
        raise ValueError("上险 registry 在读取期间更新，请重试")
    market_months, brand_months = (coverage[table] for table in INSURANCE_TABLES)
    if market_months != brand_months:
        raise ValueError("上险总量表和品牌表的月份覆盖不一致")

    months = {}
    for month in sorted(market_months):
        report_data = ReportData(month, frames=frames)
        overall = build_overall_market(report_data)
        brands = build_brand_landscape(report_data)
        if overall["total_sales"] != brands["total_sales"]:
            raise ValueError(f"{month} 上险总量表与品牌表未对齐")
        months[month] = {
            "metrics": {key: overall[key] for key in (
                "total_sales", "mom_pct", "yoy_pct", "nev_penetration", "weighted_tp",
            )},
            "energy": [
                {key: row[key] for key in ("group", "type", "sales", "share_pct")}
                for row in sorted(overall["energy_breakdown"], key=lambda row: -row["sales"])
            ],
            "brands": [
                {key: row[key] for key in ("brand", "sales", "share_pct")}
                for row in brands["top20"][:10]
            ],
        }
    return envelope("insurance", months, registry.get("build_timestamp"))


def build_miit(path: Path, *, photo_dir: Path | None = None, asset_dir: Path | None = None,
               match_path: Path | None = None):
    with path.open("r", encoding="utf-8-sig", newline="") as upstream:
        reader = csv.DictReader(upstream)
        if not reader.fieldnames or not set(MIIT_SOURCE_FIELDS).issubset(reader.fieldnames):
            raise ValueError("MIIT pilot_parameters.csv 缺少必需字段")
        records = list(reader)
        modified_at = datetime.fromtimestamp(os.fstat(upstream.fileno()).st_mtime, timezone.utc)
    if not records:
        raise ValueError("MIIT pilot_parameters.csv 应包含记录")
    match_path = miit_match_file() if match_path is None else Path(match_path)
    matches = {}
    with match_path.open("r", encoding="utf-8-sig", newline="") as upstream:
        reader = csv.DictReader(upstream)
        required = {
            "vehicle_id", "miit_brand", "miit_model_name", "miit_energy_type", "tipmix_expected_fuel_type",
            "match_status", "tipmix_cumulative_sales", "tipmix_latest_month_sales",
            "tipmix_sales_through_month",
        }
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("vehicle_energy_match.csv 缺少必需字段")
        for match in reader:
            key = (match["miit_brand"].strip(), match["miit_model_name"].strip(), match["miit_energy_type"].strip())
            if key in matches:
                raise ValueError("vehicle_energy_match.csv 存在重复车型动力类型")
            matches[key] = match
    photo_dir = miit_photo_dir() if photo_dir is None else Path(photo_dir)
    if not photo_dir.is_dir():
        raise ValueError(f"MIIT 公告照片目录不存在：{photo_dir}")
    if asset_dir is not None:
        asset_dir = Path(asset_dir)
    seen = set()
    projected = []
    for record in records:
        batch, code, identity = (
            (record.get(key) or "").strip()
            for key in ("batch_no", "model_code", "vehicle_record_id")
        )
        if (not re.fullmatch(r"[0-9]+", batch) or not code
                or not (record.get("vehicle_name") or "").strip()):
            raise ValueError("MIIT pilot 记录缺少车型、批次号或型号")
        if identity != f"{batch}:{code}" or identity in seen:
            raise ValueError("MIIT pilot 记录身份不唯一或与批次、型号不匹配")
        if record.get("stage") not in {"proposed", "confirmed"}:
            raise ValueError("MIIT pilot 阶段必须为 proposed 或 confirmed")
        seen.add(identity)
        row = {
            key: (record.get(key) or "").strip()
            for key in MIIT_SOURCE_FIELDS
        }
        source_photo = photo_dir / f"{batch}_{code}" / MIIT_PHOTO_NAME
        photo_id = ""
        if source_photo.is_file():
            thumbnail = webp_thumbnail(source_photo)
            photo_id = sha256(thumbnail).hexdigest()
            if asset_dir is not None:
                store_photo_asset(asset_dir, photo_id, thumbnail)
        row["left_right_photo_id"] = photo_id
        vehicle_label = record["vehicle_name"].strip()
        miit_brand = vehicle_label.split(maxsplit=1)[0] if " " in vehicle_label else vehicle_label
        miit_model_name = vehicle_label.removeprefix(miit_brand).strip()
        match = matches.get((miit_brand, miit_model_name, record["energy_type"].strip()))
        if match and match.get("match_status") == "exact":
            if match.get("tipmix_expected_fuel_type") != ENERGY_TO_TIPMIX_FUEL.get(record["energy_type"]):
                raise ValueError("MIIT 动力类型与上险匹配表不一致")
            for field in ("tipmix_cumulative_sales", "tipmix_latest_month_sales", "tipmix_sales_through_month"):
                value = (match.get(field) or "").strip()
                if field != "tipmix_sales_through_month" and value and not re.fullmatch(r"[0-9]+(?:\.0+)?", value):
                    raise ValueError("vehicle_energy_match.csv 上险量字段格式异常")
                row[field] = value
        else:
            row["tipmix_cumulative_sales"] = ""
            row["tipmix_latest_month_sales"] = ""
            row["tipmix_sales_through_month"] = ""
        projected.append(row)
    projected.sort(key=lambda row: (-int(row["batch_no"]), row["vehicle_name"], row["model_code"]))
    return {
        "schema_version": VERSION,
        "source": "miit",
        "refreshed_at": stamp(),
        "upstream_updated_at": modified_at.isoformat(timespec="seconds"),
        "record_count": len(projected),
        "photo_count": sum(bool(row["left_right_photo_id"]) for row in projected),
        "records": projected,
    }


def webp_thumbnail(path: Path) -> bytes:
    from PIL import Image, ImageOps

    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((960, 600), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.convert("RGB").save(output, format="WEBP", quality=78, method=5)
    return output.getvalue()


def store_photo_asset(asset_dir: Path, photo_id: str, content: bytes):
    path = asset_dir / f"{photo_id}.webp"
    if path.is_file() and sha256(path.read_bytes()).hexdigest() == photo_id:
        return
    asset_dir.mkdir(parents=True, exist_ok=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(dir=asset_dir, delete=False) as temporary:
            temporary_name = temporary.name
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_name, path)
        temporary_name = None
    finally:
        if temporary_name:
            Path(temporary_name).unlink(missing_ok=True)


def build_miit_photo_bundle(snapshot, asset_dir: Path, output: Path, installed_ids=()):
    """Create a delta tar archive of content-addressed WebP thumbnails."""
    installed = set(installed_ids)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as temporary:
            temporary_name = temporary.name
        with tarfile.open(temporary_name, mode="w") as archive:
            photo_ids = {
                row["left_right_photo_id"] for row in snapshot["records"]
                if row["left_right_photo_id"] and row["left_right_photo_id"] not in installed
            }
            for photo_id in sorted(photo_ids):
                if not PHOTO_ID_PATTERN.fullmatch(photo_id):
                    raise ValueError("MIIT 照片标识不符合格式")
                source_photo = asset_dir / f"{photo_id}.webp"
                if not source_photo.is_file():
                    raise ValueError(f"MIIT WebP 缩略图缺失或哈希不匹配：{source_photo}")
                content = source_photo.read_bytes()
                if (len(content) > 2 * 1024 * 1024
                        or sha256(content).hexdigest() != photo_id):
                    raise ValueError(f"MIIT WebP 缩略图缺失或哈希不匹配：{source_photo}")
                member = tarfile.TarInfo(f"{photo_id}.webp")
                member.size = len(content)
                member.mode = 0o444
                archive.addfile(member, BytesIO(content))
            packaged_count = len(photo_ids)
        os.replace(temporary_name, output)
        temporary_name = None
    finally:
        if temporary_name:
            Path(temporary_name).unlink(missing_ok=True)
    return packaged_count


def import_miit_photo_bundle(directory: Path, stream):
    """Install validated content-addressed WebP members without arbitrary extraction."""
    photo_dir = directory / "miit_photos"
    photo_dir.mkdir(parents=True, exist_ok=True)
    installed = 0
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for member in archive:
            if (not member.isfile() or not re.fullmatch(r"[0-9a-f]{64}\.webp", member.name)
                    or member.size <= 0 or member.size > 2 * 1024 * 1024):
                raise ValueError("MIIT 照片包成员不符合契约")
            source = archive.extractfile(member)
            if source is None:
                raise ValueError("MIIT 照片包成员不可读取")
            content = source.read(member.size + 1)
            photo_id = member.name.removesuffix(".webp")
            if (len(content) != member.size or content[:4] != b"RIFF"
                    or content[8:12] != b"WEBP"
                    or sha256(content).hexdigest() != photo_id):
                raise ValueError("MIIT WebP 缩略图与内容哈希不匹配")
            target = photo_dir / member.name
            if target.is_file() and sha256(target.read_bytes()).hexdigest() == photo_id:
                continue
            temporary_name = None
            try:
                with tempfile.NamedTemporaryFile(dir=photo_dir, delete=False) as temporary:
                    temporary_name = temporary.name
                    temporary.write(content)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                os.replace(temporary_name, target)
                temporary_name = None
                installed += 1
            finally:
                if temporary_name:
                    Path(temporary_name).unlink(missing_ok=True)
    return installed


def installed_photo_ids(directory: Path):
    photo_dir = directory / "miit_photos"
    if not photo_dir.is_dir():
        return []
    return sorted(
        path.stem for path in photo_dir.glob("*.webp")
        if PHOTO_ID_PATTERN.fullmatch(path.stem)
        and sha256(path.read_bytes()).hexdigest() == path.stem
    )


def valid_miit_records(records):
    if not isinstance(records, list) or not records:
        return False
    seen = set()
    for row in records:
        if not isinstance(row, dict) or not set(MIIT_FIELDS).issubset(row):
            return False
        if any(not isinstance(row.get(key), str) for key in MIIT_FIELDS):
            return False
        if any(row.get(key) and not re.fullmatch(r"[0-9]+(?:\.0+)?", row[key]) for key in (
                "tipmix_cumulative_sales", "tipmix_latest_month_sales")):
            return False
        if row.get("tipmix_sales_through_month") and not MONTH_PATTERN.fullmatch(row["tipmix_sales_through_month"]):
            return False
        if row["left_right_photo_id"] and not PHOTO_ID_PATTERN.fullmatch(row["left_right_photo_id"]):
            return False
        batch = row.get("batch_no")
        code = row.get("model_code")
        identity = row.get("vehicle_record_id")
        if (not isinstance(batch, str) or not re.fullmatch(r"[0-9]+", batch)
                or not isinstance(code, str) or not code
                or not isinstance(row.get("vehicle_name"), str) or not row["vehicle_name"]
                or identity != f"{batch}:{code}" or identity in seen
                or row.get("stage") not in {"proposed", "confirmed"}):
            return False
        seen.add(identity)
    return True


def envelope(source, months, upstream_updated_at):
    return {
        "schema_version": VERSION,
        "source": source,
        "refreshed_at": stamp(),
        "upstream_updated_at": upstream_updated_at,
        "latest_month": max(months),
        "months": months,
    }


def read_snapshot(directory: Path, source: str):
    path = directory / f"{source}.json"
    try:
        snapshot = json.loads(path.read_bytes())
    except FileNotFoundError:
        return None
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != VERSION
            or snapshot.get("source") != source or not isinstance(snapshot.get("refreshed_at"), str)
            or "upstream_updated_at" not in snapshot):
        raise ValueError(f"{source} 快照格式不符")
    if source == "insurance":
        if (not isinstance(snapshot.get("months"), dict)
                or not isinstance(snapshot.get("latest_month"), str)
                or snapshot["latest_month"] not in snapshot["months"]):
            raise ValueError(f"{source} 快照格式不符")
    elif source == "miit":
        records = snapshot.get("records")
        if (not isinstance(records, list) or not records
                or snapshot.get("record_count") != len(records)
                or snapshot.get("photo_count") != sum(
                    bool(row.get("left_right_photo_id")) for row in records if isinstance(row, dict)
                )
                or not valid_miit_records(records)):
            raise ValueError(f"{source} 快照格式不符")
    return snapshot


def is_legacy_miit_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != VERSION
            or snapshot.get("source") != "miit"):
        return False
    if (isinstance(snapshot.get("months"), dict)
            and snapshot.get("latest_month") in snapshot["months"]):
        return True
    old_fields = {
        "vehicle_record_id", "vehicle_name", "model_code", "vehicle_family_name",
        "batch_no", "stage", "detail_url",
    }
    records = snapshot.get("records")
    return (
        isinstance(records, list) and bool(records)
        and snapshot.get("record_count") == len(records)
        and all(isinstance(row, dict) and old_fields.issubset(row) for row in records)
    )


def publish(directory: Path, source: str, snapshot):
    content = encode(snapshot)
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temporary:
            name = temporary.name
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(name, directory / f"{source}.json")
    finally:
        if name:
            Path(name).unlink(missing_ok=True)


@contextmanager
def snapshot_lock(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def import_snapshot(directory: Path, source: str, snapshot):
    """Accept the versioned app projection from a trusted deployment operator."""
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != VERSION
            or snapshot.get("source") != source or "upstream_updated_at" not in snapshot):
        raise ValueError("快照版本或来源不符")
    refreshed_at = datetime.fromisoformat(snapshot["refreshed_at"])
    if refreshed_at.tzinfo is None:
        raise ValueError("快照生成时间缺少时区")
    if source == "insurance":
        months = snapshot.get("months")
        if (not isinstance(months, dict) or not months
                or any(not MONTH_PATTERN.fullmatch(key) or key.startswith("0000") for key in months)
                or snapshot.get("latest_month") != max(months)):
            raise ValueError("快照月份或来源元数据不符")
        for data in months.values():
            if (not isinstance(data, dict) or not isinstance(data.get("metrics"), dict)
                    or not isinstance(data.get("energy"), list) or not isinstance(data.get("brands"), list)
                    or "total_sales" not in data["metrics"]):
                raise ValueError("上险快照缺少所需字段")
    elif source == "miit":
        records = snapshot.get("records")
        if (not isinstance(records, list) or not records
                or snapshot.get("record_count") != len(records)
                or snapshot.get("photo_count") != sum(
                    bool(row.get("left_right_photo_id")) for row in records if isinstance(row, dict)
                )
                or not valid_miit_records(records)):
            raise ValueError("MIIT 快照缺少所需字段")
    else:
        raise ValueError("未知快照来源")
    with snapshot_lock(directory):
        try:
            previous = read_snapshot(directory, source)
        except ValueError:
            old_path = directory / f"{source}.json"
            legacy = json.loads(old_path.read_bytes()) if source == "miit" else None
            if source == "miit" and is_legacy_miit_snapshot(legacy):
                previous = None
            else:
                raise
        if previous and refreshed_at < datetime.fromisoformat(previous["refreshed_at"]):
            raise ValueError("快照时间或最新覆盖月早于线上版本")
        if (source == "insurance" and previous
                and snapshot["latest_month"] < previous["latest_month"]):
            raise ValueError("快照时间或最新覆盖月早于线上版本")
        publish(directory, source, snapshot)
