"""Tests: store_info_schema.json + store_info_loader（门店/经销商主数据）。

数据相关断言在正式生产 CSV 存在时执行；缺失时跳过（CI 不依赖生产数据目录）。
"""

import json
from pathlib import Path

import pytest

_PRJ = Path(__file__).resolve().parents[2]
_SCHEMA = _PRJ / "data/contracts/store_info_schema.json"
_SCHEMA_MD = _PRJ / "data/contracts/schema.md"
_DATA_PATH_MD = _PRJ / "data/contracts/data_path.md"

from data.loaders import store_info_loader as sl

REQUIRED_COLUMNS = {
    "Bloc Name": "经销商集团/投资人名称",
    "Dealer Name Fc": "门店名",
    "Dealer Code": "门店业务代码（主键）",
    "Dealer_type": "门店业态",
    "City Name": "城市",
    "Province Name": "省份",
    "Region Name": "大区",
    "Store Create Status Desc": "门店状态",
}
EXPECTED_FIELDS = [
    "bloc_name", "dealer_type", "store_format", "region_name", "city_name", "dealer_code", "dealer_name_fc",
]


def test_schema_json_exists_and_valid():
    assert _SCHEMA.exists()
    data = json.loads(_SCHEMA.read_text(encoding="utf-8"))
    assert data["table"] == "store_info"
    assert data["grain"]["key"] == "Dealer Code"
    cols = {c["field"]: c for c in data["columns"]}
    for col, semantic_kw in REQUIRED_COLUMNS.items():
        assert col in cols, f"missing column doc: {col}"
        assert semantic_kw in cols[col]["semantic"] or col in cols[col].get("aliases", [])
    # Bloc Name 应标注经销商集团/聚合用途
    assert "bloc" in json.dumps(cols["Bloc Name"], ensure_ascii=False).lower()


def test_schema_dealer_code_prefix_definitions():
    """门店类型分类模型：编码定义存在且 IMP = 快闪/慢闪。"""
    data = json.loads(_SCHEMA.read_text(encoding="utf-8"))
    defs = data.get("dealer_code_prefix_definitions")
    assert defs, "missing dealer_code_prefix_definitions"
    by_prefix = {p["prefix"]: p for p in defs["prefixes"]}
    # 用户口径：IMP 就是快闪/慢闪
    assert by_prefix["IMP"]["store_format"] == "快闪/慢闪"
    assert by_prefix["IME"]["store_format"] == "快闪/慢闪"
    assert by_prefix["IMH"]["store_format"] == "体验店"
    # 每个前缀的 store_format 都应在枚举内
    enum = set(defs["store_format_enum"])
    for p in defs["prefixes"]:
        assert p["store_format"] in enum, f"{p['prefix']} store_format 不在枚举内: {p['store_format']}"
    # store_format 作为派生字段被登记
    derived = {d["field"] for d in data.get("derived_fields", [])}
    assert "store_format" in derived


def test_get_store_format_mapping():
    assert sl.get_store_format("IMP597") == "快闪/慢闪"
    assert sl.get_store_format("IMP716") == "快闪/慢闪"
    assert sl.get_store_format("imp123") == "快闪/慢闪"
    assert sl.get_store_format("IMA236") == "授权经销商门店"
    assert sl.get_store_format("IMH160") == "体验店"
    assert sl.get_store_format("IML014") == "城市空间"
    assert sl.get_store_format("ZZZ999") == sl.UNKNOWN_STORE_FORMAT
    assert sl.get_store_format("") == sl.UNKNOWN_STORE_FORMAT
    assert sl.get_store_format(None) == sl.UNKNOWN_STORE_FORMAT


def test_schema_registered_in_schema_md():
    text = _SCHEMA_MD.read_text(encoding="utf-8")
    assert "store_info_schema.json" in text
    assert "Bloc Name" in text and "Dealer Name Fc" in text and "Dealer Code" in text


def test_schema_registered_in_data_path_md():
    text = _DATA_PATH_MD.read_text(encoding="utf-8")
    assert "门店信息" in text
    assert "store_info_loader" in text or "store_info_schema.json" in text


def test_store_info_path_comes_from_dataset_registry():
    from data.contracts.dataset_registry import DATASETS_BY_KEY

    assert sl.get_store_info_csv_path() == DATASETS_BY_KEY["store_info"].path
    assert DATASETS_BY_KEY["store_info"].path == _PRJ / "data/production/store_info.csv"


def _has_csv():
    return sl.get_store_info_csv_path() is not None


@pytest.fixture
def fixed_store_info_csv(monkeypatch):
    """Use version-controlled synthetic rows, never the machine's live store list."""
    path = Path(__file__).parent / "fixtures" / "store_info_filter.csv"
    monkeypatch.setattr(sl, "get_store_info_csv_path", lambda: path)
    sl.load_store_info_raw.cache_clear()
    yield
    sl.load_store_info_raw.cache_clear()


@pytest.mark.skipif(not _has_csv(), reason="data/production/store_info.csv 不存在")
def test_load_store_info_summary():
    s = sl.summary()
    assert s["loaded"] is True
    assert s["rows"] > 1000
    assert s["unique_blocs"] > 100
    assert s["unique_store_names"] > 500
    assert s["unique_codes"] == s["rows"]


@pytest.mark.skipif(not _has_csv(), reason="data/production/store_info.csv 不存在")
def test_dealer_type_and_status_enums():
    df = sl.load_store_info()
    assert df is not None
    types = set(df["Dealer_type"].dropna().unique())
    statuses = set(df["Store Create Status Desc"].dropna().unique())
    assert types.issubset({"交付店", "体验店", "售后服务店", "未分类"})
    assert statuses.issubset({"开业", "暂停", "在建", "停业"})
    assert "全部" not in statuses and "全部" not in types


@pytest.mark.skipif(not _has_csv(), reason="data/production/store_info.csv 不存在")
def test_resolve_known_stores():
    cases = {
        "合肥包河": {"bloc": "上海易茂"},
        "青岛城阳车城店": {"bloc": "青岛鸿发"},
        "无锡万象城": {"bloc": "无锡海鹏"},
    }
    for store, want in cases.items():
        info = sl.resolve_dealer_info(store)
        assert info is not None, f"{store} 未能解析"
        assert info["bloc_name"] == want["bloc"], f"{store} bloc 不一致: {info}"


@pytest.mark.skipif(not _has_csv(), reason="data/production/store_info.csv 不存在")
def test_load_store_info_has_store_format():
    df = sl.load_store_info()
    assert df is not None
    assert "store_format" in df.columns
    # 快闪/慢闪 门店应能映射，且均为 IMP/IME 编码
    popup = df[df["store_format"] == "快闪/慢闪"]
    assert len(popup) > 0
    assert popup["Dealer Code"].str[:3].isin({"IMP", "IME"}).all()
    # 未匹配前缀不应出现在数据中（全部门店都有 IMP/IMA... 前缀）
    assert sl.UNKNOWN_STORE_FORMAT not in set(df["store_format"])


def test_list_stores_by_format_uses_fixed_data(fixed_store_info_csv):
    all_popup = sorted([
        "杭州快闪门店",
        "苏州慢闪门店",
        "南京快闪暂停门店",
        "无锡慢闪暂停门店",
    ])
    opened_popup = sorted(["杭州快闪门店", "苏州慢闪门店"])
    paused_popup = sorted(["南京快闪暂停门店", "无锡慢闪暂停门店"])

    assert sl.list_stores_by_format("快闪/慢闪") == all_popup
    assert sl.list_stores_by_format("快闪/慢闪", statuses=["开业"]) == opened_popup
    assert sl.list_stores_by_format("快闪/慢闪", statuses=["暂停"]) == paused_popup
    assert sl.list_stores_by_format("授权经销商门店", statuses=["开业"]) == ["广州授权门店"]
    assert sl.list_stores_by_format("__不存在形态__") == []


@pytest.mark.skipif(not _has_csv(), reason="data/production/store_info.csv 不存在")
def test_resolve_returns_expected_fields():
    info = sl.resolve_dealer_info("上海宝山高境")
    assert info is not None
    for f in EXPECTED_FIELDS:
        assert f in info, f"missing field {f}"
    assert info["store_name"] == "上海宝山高境"


def test_missing_store_returns_none_graceful():
    # 无数据（无 CSV 或查不到）都应返回 None 而非抛异常
    df_exists = _has_csv()
    r = sl.resolve_dealer_info("__不存在的门店__")
    assert r is None
    assert df_exists or sl.summary()["loaded"] is False


@pytest.mark.parametrize("raw,expected", [
    ("杭州城北万象城-换铺", "杭州城北万象城"),
    ("南京景枫中心2026", "南京景枫中心"),
    ("成都温江合生汇2025", "成都温江合生汇"),
    ("popup  吴中永旺梦乐城  0829-1101", "吴中永旺梦乐城"),
    ("苏州太仓万达  260829-261101", "苏州太仓万达"),
    ("苏州大悦城10/15~11/15", "苏州大悦城"),
    ("长沙北辰三角洲大悦城（换铺）", "长沙北辰三角洲大悦城"),
    ("深圳kkmall", "深圳kkmall"),
    ("上海2026广场", "上海2026广场"),
])
def test_store_suffix_cleanup_preserves_name(raw, expected):
    assert sl._strip_noise_tokens(sl._normalize_name(raw)) == expected


def test_resolve_cleaned_name_and_reject_ambiguity(monkeypatch):
    monkeypatch.setattr(sl, "get_store_identity_lookup", lambda as_of=None: {})
    def row(name):
        return [{"dealer_name_fc": name, "bloc_name": name}]

    monkeypatch.setattr(sl, "get_dealer_lookup", lambda: {
        "杭州城北万象城体验中心": row("杭州城北万象城体验中心"),
        "苏州吴中永旺梦乐城城市展厅": row("苏州吴中永旺梦乐城城市展厅"),
        "南京景枫中心体验中心": row("南京景枫中心体验中心"),
        "南京景枫中心城市展厅": row("南京景枫中心城市展厅"),
    })
    assert sl.resolve_dealer_info("杭州城北万象城-换铺")["dealer_name_fc"] == "杭州城北万象城体验中心"
    assert sl.resolve_dealer_info("popup 吴中永旺梦乐城 0829-1101")["dealer_name_fc"] == "苏州吴中永旺梦乐城城市展厅"
    assert sl.resolve_dealer_info("南京景枫中心2026") is None
    assert sl.resolve_dealer_info("南京景枫中心体验中心")["dealer_name_fc"] == "南京景枫中心体验中心"
    assert sl.resolve_dealer_info("") is None
    assert sl.resolve_dealer_info("2026") is None


def test_code_identity_precedes_name_and_checks_bloc(monkeypatch, tmp_path):
    path = tmp_path / "leads.csv"
    path.write_text("门店,日期,门店代码,经销商主体\n北京朝阳,2026-10-26,IMA002,正确集团\n", encoding="utf-8")
    monkeypatch.setattr(sl, "get_store_identity_path", lambda: path)
    monkeypatch.setattr(sl, "get_dealer_lookup", lambda: {
        "北京朝阳公园用户中心": [{"dealer_code": "IMA001", "bloc_name": "错误集团", "dealer_name_fc": "北京朝阳公园用户中心"}],
        "北京朝阳用户中心": [{"dealer_code": "IMA002", "bloc_name": "正确集团", "dealer_name_fc": "北京朝阳用户中心"}],
    })
    assert sl.resolve_dealer_info("北京朝阳")["dealer_code"] == "IMA002"
    assert sl.resolve_dealer_info("任何名称", dealer_code="ima002", bloc_name="正确集团")["dealer_code"] == "IMA002"
    assert sl.resolve_dealer_info("北京朝阳", dealer_code="IMA999") is None
    assert sl.resolve_dealer_info("北京朝阳", bloc_name="错误集团") is None
    # 不能用未来观测的 code 推断过去归属。
    assert sl.resolve_dealer_info("北京朝阳", as_of="2026-10-25")["dealer_code"] == "IMA001"
    path.write_text("门店,日期,门店代码,经销商主体\n北京朝阳,2026-10-26,IMA001,错误集团\n", encoding="utf-8")
    assert sl.resolve_dealer_info("北京朝阳")["dealer_code"] == "IMA001"


def test_conflicting_observed_codes_do_not_fall_back(monkeypatch, tmp_path):
    path = tmp_path / "leads.csv"
    path.write_text("门店,日期,门店代码,经销商主体\n某店,2026-10-26,IMA001,甲\n某店,2026-10-26,IMA002,乙\n", encoding="utf-8")
    monkeypatch.setattr(sl, "get_store_identity_path", lambda: path)
    monkeypatch.setattr(sl, "get_dealer_lookup", lambda: {"某店体验中心": [{"dealer_code": "IMA001", "bloc_name": "甲"}]})
    assert sl.resolve_dealer_info("某店") is None


def test_short_identity_alias_uses_code_not_first_master_row(monkeypatch):
    monkeypatch.setattr(sl, "get_dealer_lookup", lambda: {
        "深圳壹方城体验中心": [
            {"dealer_code": "IMH020", "bloc_name": "深圳车易"},
            {"dealer_code": "IMH267", "bloc_name": "深圳车易"},
        ],
    })
    monkeypatch.setattr(sl, "get_store_identity_lookup", lambda as_of=None: {
        "深圳壹方城（2025）": ("IMH267", "深圳车易"),
    } if as_of != "2025-01-01" else {})
    assert sl.resolve_dealer_info("深圳壹方城")["dealer_code"] == "IMH267"
    assert sl.resolve_dealer_info(" 深圳壹方城 ")["dealer_code"] == "IMH267"
    assert sl.resolve_dealer_info("深圳壹方城（2025）")["dealer_code"] == "IMH267"
    assert sl.resolve_dealer_info("深圳壹方城", as_of="2025-01-01")["dealer_code"] == "IMH020"


def test_short_alias_conflict_blocks_fuzzy_fallback_but_exact_wins(monkeypatch):
    monkeypatch.setattr(sl, "get_dealer_lookup", lambda: {
        "某店体验中心": [
            {"dealer_code": "IMH001", "bloc_name": "甲"},
            {"dealer_code": "IMH002", "bloc_name": "乙"},
        ],
    })
    monkeypatch.setattr(sl, "get_store_identity_lookup", lambda as_of=None: {
        "某店（2025）": ("IMH001", "甲"), "某店（2026）": ("IMH002", "乙"),
    })
    assert sl.resolve_dealer_info("某店") is None
    assert sl.resolve_dealer_info("某店", bloc_name="乙")["dealer_code"] == "IMH002"
    assert sl.resolve_dealer_info("某店（2025）")["dealer_code"] == "IMH001"


def test_identity_alias_preserves_investor_and_does_not_match_substrings():
    assert sl._identity_alias("上海长泰广场（郑隆）") != sl._identity_alias("上海长泰广场")
    assert sl._identity_alias("深圳壹方城") != sl._identity_alias("深圳龙华壹方城")
