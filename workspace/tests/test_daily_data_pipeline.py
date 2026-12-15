"""
Phase 13 Step 2.5 — Dataset Updater Integration & Daily Pipeline Naming

验证 dataset updater 存在、Makefile targets 正确、pipeline 文档完整。
"""

import sys
from pathlib import Path

import pytest

_WS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WS_DIR))

from utils.paths import PROJECT_ROOT, WORKSPACE_ROOT, UTILITY_SCRIPTS_DIR

DATASET_DIR = PROJECT_ROOT / "dataset"
UPDATER_DIR = DATASET_DIR / "updater"
MAKEFILE_PATH = PROJECT_ROOT / "Makefile"
REGISTRY_PATH = WORKSPACE_ROOT / "registry" / "capability_registry.json"
PIPELINE_DOC = PROJECT_ROOT / "docs" / "数据获取" / "daily_data_pipeline.md"


def test_updater_exists():
    """dataset/updater/ 存在。"""
    assert UPDATER_DIR.exists(), f"updater dir not found: {UPDATER_DIR}"


def test_update_all_datasets_exists():
    """dataset/updater/update_all_datasets.py 存在。"""
    assert (UPDATER_DIR / "update_all_datasets.py").exists()


def test_order_data_to_parquet_exists():
    """dataset/updater/order_data_to_parquet.py 存在。"""
    assert (UPDATER_DIR / "order_data_to_parquet.py").exists()


def test_order_config_to_parquet_exists():
    """dataset/updater/order_config_to_parquet.py 存在。"""
    assert (UPDATER_DIR / "order_config_to_parquet.py").exists()


def test_lock_attribution_data_to_parquet_exists():
    """dataset/updater/lock_attribution_data_to_parquet.py 存在。"""
    assert (UPDATER_DIR / "lock_attribution_data_to_parquet.py").exists()


def test_utility_scripts_skills_order_observation_exists():
    """utility_scripts/skills_order_observation_daily.py 存在。"""
    assert (UTILITY_SCRIPTS_DIR / "skills_order_observation_daily.py").exists()


def test_utility_scripts_dataset_validate_exists():
    """utility_scripts/dataset_validate.py 存在。"""
    assert (UTILITY_SCRIPTS_DIR / "dataset_validate.py").exists()


def test_makefile_has_dataset_update():
    """Makefile 包含 dataset-update target。"""
    text = MAKEFILE_PATH.read_text()
    assert "dataset-update:" in text


def test_makefile_has_dataset_validate():
    """Makefile 包含 dataset-validate target。"""
    text = MAKEFILE_PATH.read_text()
    assert "dataset-validate:" in text


def test_makefile_has_daily_observation_dry_run():
    """Makefile 包含 daily-observation-dry-run target。"""
    text = MAKEFILE_PATH.read_text()
    assert "daily-observation-dry-run:" in text


def test_makefile_has_daily_observation_sync():
    """Makefile 包含 daily-observation-sync target。"""
    text = MAKEFILE_PATH.read_text()
    assert "daily-observation-sync:" in text


def test_makefile_has_daily_data_pipeline():
    """Makefile 包含 daily-data-pipeline 和 daily-data-pipeline-dry-run。"""
    text = MAKEFILE_PATH.read_text()
    assert "daily-data-pipeline:" in text
    assert "daily-data-pipeline-dry-run:" in text


def test_makefile_daily_sync_dry_run_is_deprecated():
    """Makefile 中 daily-sync-dry-run 是 deprecated alias。"""
    text = MAKEFILE_PATH.read_text()
    assert "DEPRECATED" in text
    assert "daily-observation-dry-run" in text


def test_jobs_config_not_referencing_updater():
    """jobs config 不引用 dataset/updater。"""
    text = (PROJECT_ROOT / "jobs" / "config" / "jobs_config.json").read_text()
    assert "dataset/updater" not in text
    assert "update_all_datasets" not in text


def test_capability_registry_not_referencing_updater():
    """capability_registry 不把 dataset updater 标记为 capability。"""
    import json
    reg = json.loads(REGISTRY_PATH.read_text())
    for cap in reg:
        assert "update_all_datasets" not in cap.get("script", ""), \
            f"capability {cap['capability_id']} references updater"
        assert "updater" not in cap.get("script", ""), \
            f"capability {cap['capability_id']} references updater"


def test_daily_data_pipeline_doc_exists():
    """docs/数据获取/daily_data_pipeline.md 存在。"""
    assert PIPELINE_DOC.exists(), f"pipeline doc not found: {PIPELINE_DOC}"


def test_makefile_has_python_variable():
    """Makefile 定义 PYTHON ?= .venv/bin/python。"""
    text = MAKEFILE_PATH.read_text()
    assert "PYTHON ?= .venv/bin/python" in text, "Makefile 缺少 PYTHON 变量"


def test_makefile_no_bare_python():
    """Makefile 中 no bare python calls (only pytest or $(PYTHON))."""
    text = MAKEFILE_PATH.read_text()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("python ") or stripped.startswith("python3 "):
            # Allow in @echo lines only
            if stripped.startswith("@"):
                continue
            raise AssertionError(f"bare python found: {line}")


def test_makefile_data_refresh_uses_python_var():
    """Makefile 中 canonical data-refresh 使用 $(PYTHON)（dataset-update 为兼容别名）。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    found = False
    for i, line in enumerate(lines):
        if line.strip() == "data-refresh:":
            next_line = lines[i + 1]
            assert "$(PYTHON)" in next_line, f"data-refresh not using $(PYTHON): {next_line}"
            found = True
    assert found, "data-refresh target not found"


def test_makefile_data_validate_uses_python_var():
    """Makefile 中 canonical data-validate 使用 $(PYTHON)（dataset-validate 为兼容别名）。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    found = False
    for i, line in enumerate(lines):
        if line.strip() == "data-validate:":
            next_line = lines[i + 1]
            assert "$(PYTHON)" in next_line, f"data-validate not using $(PYTHON): {next_line}"
            found = True
    assert found, "data-validate target not found"


def test_makefile_observe_dry_run_uses_python_var():
    """Makefile 中 canonical observe-dry-run 使用 $(PYTHON)（daily-observation-dry-run 为兼容别名）。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    found = False
    for i, line in enumerate(lines):
        if line.strip() == "observe-dry-run:":
            next_line = lines[i + 1]
            assert "$(PYTHON)" in next_line, f"observe-dry-run not using $(PYTHON): {next_line}"
            found = True
    assert found, "observe-dry-run target not found"


def test_makefile_jobs_run_uses_python_var():
    """Makefile 中 jobs-run 使用 $(PYTHON)。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    found = False
    for i, line in enumerate(lines):
        if line.strip() == "jobs-run:":
            next_line = lines[i + 1]
            assert "$(PYTHON)" in next_line, f"jobs-run not using $(PYTHON): {next_line}"
            found = True
    assert found, "jobs-run target not found"


def test_makefile_python_overridable():
    """Makefile 保留 PYTHON 可覆盖的写法 (?=)。"""
    text = MAKEFILE_PATH.read_text()
    assert "PYTHON ?=" in text, "PYTHON 未使用 ?= 运算符，不可覆盖"


def test_no_today_wording_in_docs():
    """文档中不存在"今天的数据更新并同步"。"""
    import subprocess
    r = subprocess.run(
        ["grep", "-rn", "今天的数据更新并同步", str(PROJECT_ROOT / "docs"),
         str(PROJECT_ROOT / "AGENTS.md"), str(WORKSPACE_ROOT / "AGENTS.md")],
        capture_output=True, text=True, timeout=5,
    )
    assert r.returncode != 0, f"发现'今天的数据更新并同步': {r.stdout}"


def test_data_update_and_sync_wording_in_docs():
    """文档中存在"数据更新并同步"。"""
    docs_text = PIPELINE_DOC.read_text()
    assert "数据更新并同步" in docs_text, "daily_data_pipeline.md 缺少'数据更新并同步'"


def test_data_update_and_sync_not_date_analysis():
    """AGENTS.md 说明"数据更新并同步"不是日期条件分析问题。"""
    agents_text = (WORKSPACE_ROOT / "AGENTS.md").read_text()
    assert "不是带日期条件的分析问题" in agents_text or "非日期分析问题" in agents_text, \
        "AGENTS.md 未说明不是日期条件分析"


def test_daily_data_pipeline_dry_run_does_not_depend_on_update():
    """daily-data-pipeline-dry-run 不依赖 dataset-update。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith("daily-data-pipeline-dry-run:"):
            depends = line.split(":", 1)[1].strip()
            assert "dataset-update" not in depends, \
                f"dry-run target depends on dataset-update: {depends}"
            break


def test_dataset_validate_script_works():
    """dataset_validate.py --json 可执行。"""
    import subprocess
    r = subprocess.run(
        [sys.executable, str(UTILITY_SCRIPTS_DIR / "dataset_validate.py"), "--json"],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0 or r.returncode == 1, f"dataset_validate failed: {r.stderr}"
    import json
    data = json.loads(r.stdout)
    assert "status" in data
    assert "files" in data
    # 15 个自动刷新数据集 + 1 个手工登记（竞争 PK，step_id=manual）
    assert len(data["files"]) == 16


def _load_merge_order_data():
    """加载 dataset/updater/order_data_to_parquet.py 的 merge_order_data 函数。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("odp_merge", UPDATER_DIR / "order_data_to_parquet.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 {UPDATER_DIR / 'order_data_to_parquet.py'}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.merge_order_data


def _load_updater_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("odp_mod", UPDATER_DIR / "order_data_to_parquet.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 {UPDATER_DIR / 'order_data_to_parquet.py'}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_is_connectivity_error_detects_network_failures():
    """办公网 Tableau DNS 失败应判定为网络不可达，触发 mobile 回退。"""
    mod = _load_updater_module()
    assert mod._is_connectivity_error(
        "Tableau 登录失败 (HTTP 0): <urlopen error [Errno 8] nodename nor servname provided, or not known>"
    ) is True
    assert mod._is_connectivity_error("getaddrinfo failed") is True
    assert mod._is_connectivity_error("timed out") is True
    assert mod._is_connectivity_error("Connection refused") is True
    assert mod._is_connectivity_error("HTTP 404: site not found") is False
    assert mod._is_connectivity_error("HTTP 401: unauthorized") is False
    assert mod._is_connectivity_error(None) is False


def test_merge_backfills_intention_for_existing_no_lock_order():
    """底座已存在订单（仅 order_create_date，意向金为空），CSV 后补意向金 → 字段级回填不丢单。

    回归：此前 upsert 对"无锁单且已在底座"的订单整行丢弃 CSV 更新，
    导致已有订单的 intention_payment_time 更新丢失（L6 M2 预售 47 单漏计）。
    """
    import pandas as pd
    merge = _load_merge_order_data()
    base = pd.DataFrame({
        "order_number": ["O1", "O2"],
        "product_name": ["全新一代智己L6", "智己L6"],
        "intention_payment_time": [pd.NaT, pd.NaT],
        "lock_time": [pd.NaT, pd.NaT],
        "order_create_date": [pd.Timestamp("2026-08-10"), pd.Timestamp("2026-08-10")],
    })
    new = pd.DataFrame({
        "order_number": ["O1"],
        "product_name": ["全新一代智己L6"],
        "intention_payment_time": [pd.Timestamp("2026-08-18 20:30:00")],
        "lock_time": [pd.NaT],
        "order_create_date": [pd.Timestamp("2026-08-10")],
    })
    out = merge(base, new)
    row = out[out["order_number"] == "O1"]
    assert row["intention_payment_time"].iloc[0] == pd.Timestamp("2026-08-18 20:30:00")
    assert len(out) == 2  # O2 保留


def test_merge_preserves_historical_lock_time_for_no_lock_csv():
    """底座订单已有历史 lock_time，CSV 无锁单 → 底座锁单时间不得被覆盖。"""
    import pandas as pd
    merge = _load_merge_order_data()
    base = pd.DataFrame({
        "order_number": ["O1"],
        "product_name": ["智己L6"],
        "intention_payment_time": [pd.Timestamp("2026-05-01 10:00:00")],
        "lock_time": [pd.Timestamp("2026-06-01 09:00:00")],
    })
    new = pd.DataFrame({
        "order_number": ["O1"],
        "product_name": ["智己L6"],
        "intention_payment_time": [pd.Timestamp("2026-05-01 10:00:00")],
        "lock_time": [pd.NaT],
    })
    out = merge(base, new)
    row = out[out["order_number"] == "O1"]
    assert row["lock_time"].iloc[0] == pd.Timestamp("2026-06-01 09:00:00")
    assert row["intention_payment_time"].iloc[0] == pd.Timestamp("2026-05-01 10:00:00")


def test_merge_locked_csv_row_overrides_base():
    """CSV 有锁单时间 → 整行覆盖底座（含更新的意向金时间）。"""
    import pandas as pd
    merge = _load_merge_order_data()
    base = pd.DataFrame({
        "order_number": ["O1"],
        "product_name": ["智己L6"],
        "intention_payment_time": [pd.NaT],
        "lock_time": [pd.NaT],
    })
    new = pd.DataFrame({
        "order_number": ["O1"],
        "product_name": ["智己L6"],
        "intention_payment_time": [pd.Timestamp("2026-08-18 21:00:00")],
        "lock_time": [pd.Timestamp("2026-08-18 22:00:00")],
    })
    out = merge(base, new)
    row = out[out["order_number"] == "O1"]
    assert row["lock_time"].iloc[0] == pd.Timestamp("2026-08-18 22:00:00")
    assert row["intention_payment_time"].iloc[0] == pd.Timestamp("2026-08-18 21:00:00")


def test_merge_appends_brand_new_no_lock_order():
    """CSV 无锁单且底座无此单 → 追加为新订单。"""
    import pandas as pd
    merge = _load_merge_order_data()
    base = pd.DataFrame({
        "order_number": ["O1"],
        "product_name": ["智己L6"],
        "intention_payment_time": [pd.NaT],
        "lock_time": [pd.NaT],
    })
    new = pd.DataFrame({
        "order_number": ["O2"],
        "product_name": ["全新一代智己L6"],
        "intention_payment_time": [pd.Timestamp("2026-08-18 21:00:00")],
        "lock_time": [pd.NaT],
    })
    out = merge(base, new)
    assert len(out) == 2
    assert out[out["order_number"] == "O2"]["intention_payment_time"].iloc[0] == pd.Timestamp("2026-08-18 21:00:00")


def test_content_exploration_unavailable_classification():
    """HTTP 400 + errorCode=121 应归类为 discovery 服务不可用，而非对象不存在。"""
    mod = _load_updater_module()
    assert mod._is_content_exploration_unavailable(
        400, '<error errorCode="121">content exploration unavailable</error>'
    ) is True
    assert mod._is_content_exploration_unavailable(400, '{"errorCode": 121}') is True
    assert mod._is_content_exploration_unavailable(400, "content exploration service down") is True
    # 真实 Tableau 400 报文（code="400117" + detail 内 errorCode=121）
    real_payload = (
        '<tsResponse><error code="400117"><summary>错误请求</summary>'
        "<detail>SearchServiceClientException: "
        "com.tableau.contentexploration.client.exception.ContentExplorationHttpException: "
        "Content exploration service request failed (errorCode=121)</detail></error></tsResponse>"
    )
    assert mod._is_content_exploration_unavailable(400, real_payload) is True
    assert mod._is_content_exploration_unavailable(404, "view not found") is False
    assert mod._is_content_exploration_unavailable(400, "some other bad request") is False


def test_discovery_error_raises_classified_exception():
    """发现类请求 400/121 抛 TableauDiscoveryUnavailable，普通错误抛 RuntimeError。"""
    mod = _load_updater_module()
    with pytest.raises(mod.TableauDiscoveryUnavailable) as ei:
        mod._raise_tableau_discovery_error(400, b'<error errorCode="121">boom</error>', "查询视图失败")
    assert ei.value.code == "tableau_content_exploration_unavailable"
    with pytest.raises(RuntimeError) as ei2:
        mod._raise_tableau_discovery_error(500, b"server error", "查询视图失败")
    assert not isinstance(ei2.value, mod.TableauDiscoveryUnavailable)


def test_view_id_config_round_trip(tmp_path):
    """配置中的稳定 view 身份可读写，供日常刷新直接复用。"""
    mod = _load_updater_module()
    cfg = tmp_path / "tableau_views.json"
    mod.update_tableau_view_identity(
        cfg,
        "order_data",
        content_url="core_metric_observation/11",
        view_id="V1",
        workbook_id="W1",
    )
    entry = mod.get_tableau_view_identity(cfg, "order_data")
    assert entry["view_id"] == "V1"
    assert entry["workbook_id"] == "W1"
    assert entry["content_url"] == "core_metric_observation/11"
    # 再次更新仅刷新 view_id，保留既有 content_url
    mod.update_tableau_view_identity(cfg, "order_data", view_id="V2")
    entry2 = mod.get_tableau_view_identity(cfg, "order_data")
    assert entry2["view_id"] == "V2"
    assert entry2["workbook_id"] == "W1"
    assert entry2["content_url"] == "core_metric_observation/11"


def test_match_view_id_from_xml():
    """workbook-scoped 返回的 XML 能按 contentUrl 匹配 view_id。"""
    mod = _load_updater_module()
    xml = (
        b'<?xml version="1.0"?>'
        b"<tsResponse><views>"
        b'<view id="abc-123" name="11" contentUrl="core_metric_observation/11" viewUrlName="11"/>'
        b"</views></tsResponse>"
    )
    vid = mod._match_view_id_from_xml(
        xml, workbook_url_name="core_metric_observation", view_url_name="11"
    )
    assert vid == "abc-123"


def test_view_discovery_split_by_scope():
    """workbook-scoped 与 site-wide 拆分；旧 site-wide-first 函数已移除。"""
    mod = _load_updater_module()
    assert hasattr(mod, "tableau_find_view_id_in_workbook")
    assert hasattr(mod, "tableau_find_view_id_site_wide")
    assert hasattr(mod, "discover_view_id")
    assert not hasattr(mod, "tableau_find_view_id")


def test_view_unavailable_code():
    mod = _load_updater_module()
    assert mod.TableauViewUnavailable("x").code == "tableau_view_unavailable"


def _patch_tableau_env(monkeypatch):
    monkeypatch.setenv("TABLEAU_TOKEN_NAME", "t")
    monkeypatch.setenv("TABLEAU_TOKEN_VALUE", "s")
    monkeypatch.delenv("TABLEAU_SERVER_URL", raising=False)
    monkeypatch.delenv("TABLEAU_SERVER_URL_MOBILE", raising=False)
    monkeypatch.delenv("TABLEAU_SITE_CONTENT_URL", raising=False)


def test_step_export_prefers_configured_view_id(tmp_path, monkeypatch):
    """Tier 1：配置中有可用 view_id 时直接导出，不进入 discovery。"""
    mod = _load_updater_module()
    cfg = tmp_path / "tableau_views.json"
    mod.update_tableau_view_identity(
        cfg, "order_data", content_url="core_metric_observation/11", view_id="KNOWN", workbook_id="WB1"
    )
    _patch_tableau_env(monkeypatch)
    monkeypatch.setattr(mod, "tableau_sign_in", lambda **kw: ("3.25", "tok", "site"))
    monkeypatch.setattr(mod, "tableau_sign_out", lambda **kw: None)
    downloaded: dict[str, str] = {}
    monkeypatch.setattr(
        mod, "tableau_download_view_data_csv", lambda **kw: downloaded.setdefault("view_id", kw["view_id"])
    )

    def fail_discover(**kw):
        raise AssertionError("configured view_id 可用时不应进入 discovery")

    monkeypatch.setattr(mod, "discover_view_id", fail_discover)

    ok, err = mod.step_export_tableau_order_data_2026(config_path=cfg)
    assert ok is True and err is None
    assert downloaded["view_id"] == "KNOWN"


def test_step_export_rediscovers_and_caches_when_view_id_stale(tmp_path, monkeypatch):
    """Tier 1 失效 → discovery 命中并回写缓存。"""
    mod = _load_updater_module()
    cfg = tmp_path / "tableau_views.json"
    mod.update_tableau_view_identity(
        cfg, "order_data", content_url="core_metric_observation/11", view_id="STALE"
    )
    _patch_tableau_env(monkeypatch)
    monkeypatch.setattr(mod, "tableau_sign_in", lambda **kw: ("3.25", "tok", "site"))
    monkeypatch.setattr(mod, "tableau_sign_out", lambda **kw: None)

    used: list[str] = []

    def fake_download(**kw):
        if kw["view_id"] == "STALE":
            raise mod.TableauViewUnavailable("404 stale")
        used.append(kw["view_id"])

    monkeypatch.setattr(mod, "tableau_download_view_data_csv", fake_download)
    monkeypatch.setattr(mod, "discover_view_id", lambda **kw: ("FRESH", "WB2", "workbook-scoped"))

    ok, err = mod.step_export_tableau_order_data_2026(config_path=cfg)
    assert ok is True and err is None
    assert used == ["FRESH"]
    assert mod.get_tableau_view_identity(cfg, "order_data")["view_id"] == "FRESH"
    assert mod.get_tableau_view_identity(cfg, "order_data")["workbook_id"] == "WB2"


def test_step_export_reports_discovery_unavailable(tmp_path, monkeypatch):
    """discovery 服务不可用 → 返回明确分类码，而非"视图不存在"。"""
    mod = _load_updater_module()
    cfg = tmp_path / "tableau_views.json"  # 无已知 view_id
    _patch_tableau_env(monkeypatch)
    monkeypatch.setattr(mod, "tableau_sign_in", lambda **kw: ("3.25", "tok", "site"))
    monkeypatch.setattr(mod, "tableau_sign_out", lambda **kw: None)

    def fail_discover(**kw):
        raise mod.TableauDiscoveryUnavailable("content exploration down")

    monkeypatch.setattr(mod, "discover_view_id", fail_discover)

    ok, err = mod.step_export_tableau_order_data_2026(config_path=cfg)
    assert ok is False
    assert err is not None
    assert err.startswith("tableau_content_exploration_unavailable")


def test_step_export_no_discovery_requires_known_view_id(tmp_path, monkeypatch):
    """--no-discovery 且无已知 view_id → 直接失败，不调用 discovery。"""
    mod = _load_updater_module()
    cfg = tmp_path / "tableau_views.json"
    _patch_tableau_env(monkeypatch)
    monkeypatch.setattr(mod, "tableau_sign_in", lambda **kw: ("3.25", "tok", "site"))
    monkeypatch.setattr(mod, "tableau_sign_out", lambda **kw: None)

    def fail_discover(**kw):
        raise AssertionError("--no-discovery 时不应调用 discovery")

    monkeypatch.setattr(mod, "discover_view_id", fail_discover)

    ok, err = mod.step_export_tableau_order_data_2026(config_path=cfg, allow_discovery=False)
    assert ok is False
    assert err is not None and err.startswith("tableau_view_unavailable")


# ── dataset update-all / registry / status-only ─────────────────────────────

DATASET_REGISTRY_PATH = UPDATER_DIR / "dataset_registry.py"
ALL_DATASET_KEYS = {
    "order_data",
    "config_attribute",
    "order_phone_map",
    "assign_data",
    "test_drive_data",
    "lock_attribution",
    "delivery_inventory",
    "store_info",
    "store_daily_leads",
    # 手工登记（外部 BI 周度导出，step_id=manual，不参与自动刷新）
    "competition_pk_weekly",
    # TP&MIX-ways 6 张上险表（registry 以 tp_mix_* 注册）
    "tp_mix_brand_monthly",
    "tp_mix_geo_monthly",
    "tp_mix_market_energy_monthly",
    "tp_mix_model_monthly",
    "tp_mix_price_segment_monthly",
    "tp_mix_product_segment_monthly",
}


def _load_module(path: Path, name: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_dataset_registry_is_single_source_of_truth():
    """registry 唯一清单：10 个基础数据集（含 1 个手工登记）+ TP&MIX 6 表、key 唯一。"""
    mod = _load_module(DATASET_REGISTRY_PATH, "dsreg_test")
    keys = [d.key for d in mod.DATASETS]
    assert len(keys) == 16
    assert len(set(keys)) == 16
    assert set(keys) == ALL_DATASET_KEYS


def test_update_all_run_returns_code_without_raising(tmp_path):
    """run() continue-on-error：失败返回退出码，不抛 SystemExit。"""
    mod = _load_module(UPDATER_DIR / "update_all_datasets.py", "uad_test")
    rc = mod.run([sys.executable, "-c", "import sys; sys.exit(3)"], cwd=tmp_path, step_timeout=30)
    assert rc == 3


def _uad_args(**overrides):
    import argparse

    base = dict(
        timeout=600,
        mobile=False,
        lock_view=None,
        skip_store_info=False,
        skip_store_leads=False,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def test_update_all_daily_scope_only_order_and_assign():
    """--scope daily：仅刷新订单 + 下发线索，且下发线索走独立 assign updater。"""
    mod = _load_module(UPDATER_DIR / "update_all_datasets.py", "uad_scope_daily")
    steps = mod.build_steps(_uad_args(), mobile=False, scope="daily")
    assert [s["id"] for s in steps] == ["1", "3"]
    cmds = " ".join(" ".join(str(c) for c in s["cmd"]) for s in steps)
    assert "order_data_to_parquet.py" in cmds
    assert "assign_data_to_csv.py" in cmds
    # daily 范围外数据集不得出现
    assert "order_config_to_parquet.py" not in cmds
    assert "test_drive_data_to_csv.py" not in cmds
    assert "lock_attribution_data_to_parquet.py" not in cmds
    assert "delivery_inventory_to_parquet.py" not in cmds
    assert "store_info_to_csv.py" not in cmds
    assert "store_daily_leads_to_csv.py" not in cmds


def test_update_all_full_scope_includes_all_steps():
    """--scope full（默认）：覆盖 step 1-6 全量数据集（assign/test_drive/lock 各自独立）。"""
    mod = _load_module(UPDATER_DIR / "update_all_datasets.py", "uad_scope_full")
    steps = mod.build_steps(_uad_args(), mobile=False, scope="full")
    assert [s["id"] for s in steps] == ["1", "2", "2", "3", "3", "3", "4", "5", "6"]
    cmds = " ".join(" ".join(str(c) for c in s["cmd"]) for s in steps)
    assert "assign_data_to_csv.py" in cmds
    assert "test_drive_data_to_csv.py" in cmds
    assert "lock_attribution_data_to_parquet.py" in cmds
    assert "order_config_to_parquet.py" in cmds
    assert "delivery_inventory_to_parquet.py" in cmds


def test_assign_and_test_drive_have_dedicated_updaters():
    """assign / test_drive 各自有独立 updater，复用 tableau_export。"""
    assign = _load_module(UPDATER_DIR / "assign_data_to_csv.py", "assign_csv_test")
    test_drive = _load_module(UPDATER_DIR / "test_drive_data_to_csv.py", "test_drive_csv_test")
    assert hasattr(assign, "export_assign")
    assert hasattr(test_drive, "export_test_drive")
    assert assign.OUTPUT_CSV.name == "assign_data.csv"
    assert test_drive.OUTPUT_CSV.name == "test_drive_data.csv"


def test_tableau_export_module_is_shared():
    """Tableau 导出能力抽到共享 tableau_export 模块。"""
    mod = _load_module(PROJECT_ROOT / "connectors/tableau/tableau_export.py", "tableau_export_test")
    assert hasattr(mod, "export_tableau_csv_to_original")
    assert hasattr(mod, "parse_tableau_view_path")
    assert hasattr(mod, "load_env_file")


def test_makefile_has_data_refresh_daily_and_allupdate():
    """Makefile 存在 data-refresh-daily、allupdate 与 updateall(兼容别名) target。"""
    text = MAKEFILE_PATH.read_text()
    assert "data-refresh-daily:" in text
    assert "allupdate:" in text
    assert "updateall:" in text


def test_data_pipeline_uses_daily_refresh():
    """data-pipeline 使用 data-refresh-daily（仅订单+下发线索），不依赖全量 data-refresh。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    found = False
    for line in lines:
        if line.strip().startswith("data-pipeline:"):
            depends = line.split(":", 1)[1].strip()
            assert "data-refresh-daily" in depends, f"data-pipeline 未使用 data-refresh-daily: {depends}"
            assert "data-refresh " not in depends + " ", f"data-pipeline 仍依赖全量 data-refresh: {depends}"
            found = True
            break
    assert found, "data-pipeline target not found"


def test_update_all_status_only_lists_every_dataset():
    """--status-only 只读打印全部数据集与「数据最新时点」，退出码 0。"""
    import subprocess

    r = subprocess.run(
        [sys.executable, str(UPDATER_DIR / "update_all_datasets.py"), "--status-only"],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert r.returncode == 0, f"status-only failed: {r.stderr}"
    assert "数据最新时点" in r.stdout
    for label in ["订单数据", "选配信息", "下发线索", "试驾数据", "锁单归因",
                  "交付-库存", "门店主数据", "每日下发线索（by门店）"]:
        assert label in r.stdout, f"status-only 缺少数据集: {label}"


def test_makefile_has_data_status():
    """Makefile 包含 data-status target。"""
    text = MAKEFILE_PATH.read_text()
    assert "data-status:" in text


def test_makefile_data_status_uses_python_var():
    """Makefile 中 data-status 使用 $(PYTHON)。"""
    text = MAKEFILE_PATH.read_text()
    lines = text.splitlines()
    found = False
    for i, line in enumerate(lines):
        if line.strip() == "data-status:":
            assert "$(PYTHON)" in lines[i + 1], f"data-status not using $(PYTHON): {lines[i + 1]}"
            found = True
    assert found, "data-status target not found"
