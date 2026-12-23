"""order_phone_map 全量重建与 OneID 字段测试（合成数据，无生产依赖）。"""

import hashlib

import pandas as pd

from data.updater import order_phone_map_to_parquet as updater


def _raw():
    return pd.DataFrame(
        {
            "order_number": ["O1", "O2", "O3"],
            "buyer_cell_phone": ["13800138000", "13800138001", "13800138002"],
            "lead_phone_number": ["13800138000", "13800138001", "13800138002"],
            "capp_order_phone": ["13800138000", None, None],
            "buyer_one_id": [" oid-1 ", "oid-2", ""],
        }
    )


def test_build_frame_preserves_oneid_and_hashes_phone():
    out = updater.attach_flags(updater.build_frame(_raw()))

    assert len(out) == 3
    assert out["order_number"].is_unique
    assert out["buyer_one_id"].iloc[0] == "oid-1"
    assert out["buyer_one_id"].iloc[1] == "oid-2"
    assert pd.isna(out["buyer_one_id"].iloc[2])
    assert out["has_oneid"].tolist() == [True, True, False]
    assert out["has_phone"].all()
    assert out["buyer_phone_md5"].iloc[0] == hashlib.md5(
        b"13800138000"
    ).hexdigest()


def test_full_rebuild_does_not_merge_old_parquet(tmp_path, monkeypatch):
    input_csv = tmp_path / "full_export.csv"
    _raw().to_csv(input_csv, sep="\t", encoding="utf-16", index=False)

    output = tmp_path / "order_phone_map.parquet"
    pd.DataFrame(
        {
            "order_number": ["OLD"],
            "buyer_phone_md5": ["x"],
            "lead_phone_md5": ["x"],
            "capp_phone_md5": [None],
            "has_phone": [True],
        }
    ).to_parquet(output, index=False)

    monkeypatch.setattr(updater, "OUTPUT_FILE", output)
    monkeypatch.setattr(updater, "DATASET_DIR", tmp_path)

    assert updater.process_order_phone_map(input_csv, full_rebuild=True) == 0
    got = pd.read_parquet(output)
    assert len(got) == 3
    assert "OLD" not in set(got["order_number"])
    assert {"buyer_one_id", "has_oneid"} <= set(got.columns)
    assert got["buyer_one_id"].tolist()[:2] == ["oid-1", "oid-2"]
