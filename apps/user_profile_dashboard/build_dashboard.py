#!/usr/bin/env python3
"""Build a self-contained, cutoff-date-filterable user profile dashboard.

The generated HTML embeds only the minimum fields needed for browser-side
aggregation. It contains no order identifiers or direct personal identifiers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = REPO_ROOT / "workspace"
for _path in (REPO_ROOT, WORKSPACE_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from business_scripts.user_profile import (  # noqa: E402
    CITY_TO_PROVINCE,
    NEW_TIER1,
    TIER1,
    TIER2,
    norm_city,
)
from utils.monitors.series_group import apply_series_group_logic  # noqa: E402
from utils.paths import BUSINESS_DEFINITION_PATH  # noqa: E402

ORDER_DATA_PATH = REPO_ROOT / "dataset" / "order_data.parquet"
DEFAULT_OUTPUT = (
    REPO_ROOT / "apps" / "user_profile_dashboard" / "static-dist" / "index.html"
)

MODEL_SPECS = [
    {"name": "LS8 T1", "key": "LS8", "subtitle": "LS8 普通版 · 增程"},
    {"name": "LS8 M0", "key": "LS8Neo", "subtitle": "LS8 NEO · 纯电"},
    {"name": "LS6 M3", "key": "CM3", "subtitle": "全新一代 LS6"},
]

TIER_LABELS = ["一线", "新一线", "二线", "三线及以下"]
TIER_CODES = {label: index for index, label in enumerate(TIER_LABELS, start=1)}
GENDER_CODES = {"男": 1, "女": 2}


def _city_tier(city: str | None) -> str:
    """Keep the canonical user_profile.py city classification."""
    if city in TIER1:
        return "一线"
    if city in NEW_TIER1:
        return "新一线"
    if city in TIER2:
        return "二线"
    return "三线及以下"


def build_payload(
    orders: pd.DataFrame,
    time_periods: dict[str, dict[str, Any]],
    built_at: str | None = None,
) -> dict[str, Any]:
    """Encode filtered order rows using compact categorical indexes."""
    missing = {
        "series_group_logic",
        "lock_time",
        "order_type",
        "owner_gender",
        "owner_age",
        "license_city",
    } - set(orders.columns)
    if missing:
        raise ValueError(f"订单数据缺少必要字段: {', '.join(sorted(missing))}")

    specs = []
    for spec in MODEL_SPECS:
        period = time_periods.get(spec["key"]) or {}
        launch = period.get("end")
        if not launch:
            raise ValueError(f"time_periods.{spec['key']}.end 未配置正式上市日期")
        specs.append({**spec, "launch_date": date.fromisoformat(str(launch)[:10])})

    base_date = min(spec["launch_date"] for spec in specs)
    source = orders.copy()
    source["lock_time"] = pd.to_datetime(source["lock_time"], errors="coerce")
    source = source[
        source["lock_time"].notna()
        & source["order_type"].eq("用户车")
        & source["series_group_logic"].isin([spec["key"] for spec in specs])
    ].copy()

    source["lock_date"] = source["lock_time"].dt.date
    launch_by_key = {spec["key"]: spec["launch_date"] for spec in specs}
    source = source[
        source.apply(
            lambda row: row["lock_date"] >= launch_by_key[row["series_group_logic"]],
            axis=1,
        )
    ]
    if source.empty:
        raise ValueError("上市日期之后没有匹配到用户车锁单，无法构建看板")

    max_date = max(source["lock_date"])
    generation_code = {spec["key"]: index for index, spec in enumerate(specs)}
    source["_model_code"] = source["series_group_logic"].map(generation_code)
    source["_day_offset"] = source["lock_date"].map(lambda value: (value - base_date).days)
    source["_gender_code"] = (
        source["owner_gender"].map(GENDER_CODES).fillna(0).astype("int8")
    )
    source["_age_value"] = pd.to_numeric(source["owner_age"], errors="coerce")
    source["_tier_code"] = source["license_city"].map(
        lambda value: TIER_CODES[_city_tier(norm_city(value))]
    )
    source["_province"] = source["license_city"].map(
        lambda value: CITY_TO_PROVINCE.get(norm_city(value), "未知")
    )
    provinces = sorted(set(source["_province"]))
    province_code = {province: index for index, province in enumerate(provinces)}
    source["_province_code"] = source["_province"].map(province_code).astype("int8")
    group_columns = [
        "_model_code",
        "_day_offset",
        "_gender_code",
        "_age_value",
        "_tier_code",
        "_province_code",
    ]
    grouped = (
        source.groupby(group_columns, dropna=False, sort=False, observed=True)
        .size()
        .reset_index(name="_count")
    )
    records: list[list[Any]] = []
    for row in grouped.itertuples(index=False, name=None):
        model_code, day_offset, gender_code, age_value, tier_code, prov_code, count = row
        age = None if pd.isna(age_value) else float(age_value)
        records.append(
            [
                int(model_code),
                int(day_offset),
                int(gender_code),
                age,
                int(tier_code),
                int(prov_code),
                int(count),
            ]
        )

    return {
        "version": 1,
        "built_at": built_at or datetime.now().astimezone().isoformat(timespec="seconds"),
        "base_date": base_date.isoformat(),
        "max_date": max_date.isoformat(),
        "age_reference_year": 2026,
        "models": [
            {
                "name": spec["name"],
                "key": spec["key"],
                "subtitle": spec["subtitle"],
                "launch_date": spec["launch_date"].isoformat(),
                "code": index,
            }
            for index, spec in enumerate(specs)
        ],
        "genders": ["未知", "男", "女"],
        "tiers": ["未知", *TIER_LABELS],
        "provinces": provinces,
        "records": records,
        "record_count": len(records),
        "source_order_count": int(grouped["_count"].sum()),
    }


HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="LS8 T1、LS8 M0、LS6 M3上市以来用户车锁单画像动态看板">
<title>LS8 T1 / LS8 M0 / LS6 M3 用户画像看板</title>
<style>
:root {
  /* 智己报告版：企业级发布主题，独立于默认 Raccoon 蓝金主题。 */
  --im-accent:#D27048; --im-accent-deep:#B25B38; --im-accent-soft:#F3E7E1;
  --im-text:#414140; --im-muted:#7C827F; --im-card:#FFFFFF;
  --im-border:#CBCCCA; --im-panel:#ECEAE5; --im-row-alt:#F7F6F3;
  --im-negative:#E94C2B; --im-warning:#F8B24D; --im-neutral:#919C9C;
}
* { box-sizing:border-box; }
body { margin:0; color:var(--im-text); background:#fff; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif; }
header { height:64px; background:#fff; border-bottom:1px solid var(--im-border); }
.header-inner, main, footer { width:min(1220px,calc(100% - 40px)); margin:auto; }
.header-inner { height:100%; display:flex; align-items:center; justify-content:space-between; }
.brand { display:flex; gap:12px; align-items:center; font-weight:700; color:var(--im-text); }
.brand-mark { width:38px;height:38px;border-radius:50%;background:var(--im-panel);display:grid;place-items:center;color:var(--im-accent);font-size:13px;font-weight:800;letter-spacing:.02em; }
.header-meta { color:var(--im-muted);font-size:12px; }
main { padding:30px 0 52px; }
.hero { text-align:center; margin:4px auto 26px; }
h1 { color:var(--im-text);font-size:clamp(26px,4vw,36px);margin:0 0 10px;letter-spacing:-.03em; }
.hero p { color:var(--im-muted);margin:0;line-height:1.7; }
.filter-card,.card,.kpi { background:var(--im-card);border:1px solid var(--im-border);border-radius:12px; }
.filter-card { display:flex;align-items:end;gap:14px;flex-wrap:wrap;padding:18px 20px;margin-bottom:20px; }
.filter-field { display:flex;flex-direction:column;gap:6px;min-width:220px; }
.filter-field label { font-size:12px;font-weight:700;color:var(--im-muted); }
input[type=date] { border:1px solid var(--im-border);border-radius:8px;padding:10px 12px;color:var(--im-text);font:inherit;background:#fff; }
.quick-actions { display:flex;gap:8px;flex-wrap:wrap; }
button { cursor:pointer;border:1px solid var(--im-border);border-radius:8px;padding:10px 13px;background:#fff;color:var(--im-accent-deep);font:inherit;font-weight:600;font-size:13px; }
button:hover { background:var(--im-accent-soft); }
.filter-help { margin-left:auto;color:var(--im-muted);font-size:12px;line-height:1.6; }
.summary-grid { display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-bottom:20px; }
.summary-card { padding:17px 19px;border:1px solid var(--im-border);border-top:3px solid var(--im-accent);border-radius:10px;background:#fff; }
.summary-name { color:var(--im-muted);font-size:13px;font-weight:650; }
.summary-value { color:var(--im-text);font-size:28px;font-weight:760;margin:7px 0 2px;font-variant-numeric:tabular-nums; }
.summary-sub { color:var(--im-muted);font-size:12px; }
.card { padding:22px;margin-bottom:18px; }
.card h2 { color:var(--im-text);font-size:18px;margin:0 0 5px;border-left:3px solid var(--im-accent);padding-left:10px; }
.card-intro { color:var(--im-muted);font-size:12px;line-height:1.6;margin:0 0 18px; }
.models { display:grid;grid-template-columns:1fr;gap:18px; }
.model-card { padding:22px; }
.model-heading { display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px; }
.model-heading h2 { margin:0;font-size:21px; }
.badge { font-size:11px;padding:5px 9px;border-radius:20px;color:var(--im-accent-deep);background:var(--im-accent-soft);border:1px solid #E8C9BA; }
.model-meta { color:var(--im-muted);font-size:12px;margin:8px 0 16px; }
.kpis { display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:20px; }
.kpi { padding:14px 15px;border-radius:9px;box-shadow:none;background:#fff; }
.kpi-label { font-size:12px;color:var(--im-muted); }
.kpi-value { color:var(--im-text);font-size:22px;font-weight:730;margin-top:4px;font-variant-numeric:tabular-nums; }
.kpi-note { color:var(--im-muted);font-size:11px;margin-top:3px; }
.profile-grid { display:grid;grid-template-columns:1fr 1fr;gap:22px 28px; }
.subhead { font-size:14px;font-weight:700;color:var(--im-text);margin:0 0 8px; }
.table-wrap { overflow-x:auto; }
table { width:100%;border-collapse:collapse;font-size:12px; }
th { text-align:left;color:var(--im-text);font-size:11px;font-weight:700;background:var(--im-panel);border-bottom:2px solid var(--im-accent);padding:9px 8px;white-space:nowrap; }
td { padding:8px;border-bottom:1px solid var(--im-border); }
tbody tr:nth-child(even) { background:var(--im-row-alt); }
.num { text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap; }
.bar-track { position:relative;min-width:100px;height:22px;line-height:22px;background:var(--im-row-alt);border-radius:3px;padding:0 7px;overflow:hidden; }
.bar { position:absolute;inset:3px auto 3px 0;max-width:100%;background:rgba(210,112,72,.14);border-left:3px solid var(--im-accent);border-radius:2px; }
.bar-value { position:relative;font-size:11px;font-weight:700;color:var(--im-text); }
.note { font-size:11px;line-height:1.55;color:var(--im-muted);margin:7px 0 0; }
.observation-list { margin:0;padding-left:19px; }
.observation-list li { margin:9px 0;line-height:1.65;font-size:13px; }
.observation-list strong { color:var(--im-accent-deep); }
.empty { color:var(--im-muted);background:var(--im-panel);padding:24px;border-radius:8px;text-align:center; }
.method { background:var(--im-panel); }
.method-grid { display:grid;grid-template-columns:1fr 1fr;gap:12px 24px; }
.method-grid p { margin:0;font-size:12px;line-height:1.65; }
.method-grid strong { color:var(--im-text); }
footer { color:var(--im-muted);text-align:center;padding:0 0 24px;font-size:12px; }
.gold-rule { width:42px;height:3px;background:var(--im-accent);border-radius:2px;margin:0 auto 10px; }
@media(max-width:800px) { .profile-grid{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,1fr)}.summary-grid{grid-template-columns:1fr}.filter-help{width:100%;margin-left:0} }
@media(max-width:500px) { .header-inner,main,footer{width:calc(100% - 24px)}.card,.model-card{padding:16px}.kpis{gap:7px}.kpi{padding:11px}.kpi-value{font-size:19px} }
</style>
</head>
<body>
<header><div class="header-inner"><div class="brand"><span class="brand-mark" aria-hidden="true">IM</span><span>IMM Research</span></div><span class="header-meta">智己报告版 · 用户画像</span></div></header>
<main>
  <section class="hero">
    <h1>LS8 T1 / LS8 M0 / LS6 M3 用户画像</h1>
    <p>按各车型正式上市日起，筛选至指定锁单截止日；调整日期后，浏览器即时重算画像。</p>
  </section>
  <section class="filter-card" aria-label="统计日期筛选">
    <div class="filter-field"><label for="cutoff">统计截止日期（含当天）</label><input id="cutoff" type="date"></div>
    <div class="quick-actions">
      <button type="button" id="latest-btn">最新数据日</button>
      <button type="button" data-days="7">回退 7 天</button>
      <button type="button" data-days="30">回退 30 天</button>
    </div>
    <div class="filter-help" id="filter-help"></div>
  </section>
  <section class="summary-grid" id="summary"></section>
  <section class="card">
    <h2>当前筛选下的横向观察</h2>
    <p class="card-intro">三款车型分别自上市日累计。比较仅为描述性统计；LS8 M0 的可选窗口较短时，不应将比例差异直接视为稳定偏好差异。</p>
    <ul class="observation-list" id="observations"></ul>
  </section>
  <section class="models" id="models"></section>
  <section class="card method">
    <h2>数据与口径</h2>
    <div class="method-grid">
      <p><strong>数据源</strong><br>dataset/order_data.parquet；本页面包含截至构建时的三车型用户车锁单最小字段快照。</p>
      <p><strong>车型定义</strong><br>LS8 T1 → LS8；LS8 M0 → LS8Neo；LS6 M3 → CM3。车型与上市日期均读取业务定义。</p>
      <p><strong>样本与时间</strong><br>仅 order_type = 用户车；按 series_group_logic 分组；每车型从正式上市日到所选截止日（含当天），订单按原始锁单记录计数。</p>
      <p><strong>性别与年龄</strong><br>性别取 owner_gender，男/女占比以已知性别为分母；年龄取 owner_age。平均/中位年龄只用有效年龄。年龄代际按 2026 − owner_age 还原出生年；原画像脚本的分组缺少 1960–1964，本看板把该段计入“未映射年龄段”单列。</p>
      <p><strong>城市与省份</strong><br>按 license_city 清理市/地区等后缀，再使用 user_profile.py 的固定线级和省份映射。未映射省份单列；当前脚本沿用未列入线级清单即“三线及以下”的回退规则。</p>
      <p><strong>快照限制</strong><br>截止日期可在本地浏览器内动态调整，但不能超过构建时数据最大锁单日。刷新数据后需重新运行构建脚本生成新 HTML。</p>
    </div>
  <p class="note" id="snapshot-note"></p>
  </section>
</main>
<footer><div class="gold-rule"></div>用数据、AI 和一点点常识，研究复杂世界。</footer>
<script type="application/json" id="profile-data">__PROFILE_DATA__</script>
<script>
(() => {
  "use strict";
  const DATA = JSON.parse(document.getElementById("profile-data").textContent);
  const $ = (id) => document.getElementById(id);
  const dateInput = $("cutoff");
  const nf = new Intl.NumberFormat("zh-CN");
  const pct = (n, d) => Number.isFinite(n) && Number.isFinite(d) && d ? `${(n * 100 / d).toFixed(1)}%` : "—";
  const dateToDay = (iso) => {
    const [y, m, d] = iso.split("-").map(Number);
    return Math.floor(Date.UTC(y, m - 1, d) / 86400000);
  };
  const dayToIso = (day) => {
    const d = new Date(day * 86400000);
    return `${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,"0")}-${String(d.getUTCDate()).padStart(2,"0")}`;
  };
  const dayOffset = (iso) => dateToDay(iso) - dateToDay(DATA.base_date);
  const offsetToIso = (offset) => dayToIso(dateToDay(DATA.base_date) + offset);
  const safe = (value) => String(value).replace(/[&<>"']/g, (c) => {
    if (c === "&") return "&amp;";
    if (c === "<") return "&lt;";
    if (c === ">") return "&gt;";
    if (c.charCodeAt(0) === 34) return "&quot;";
    return "&#39;";
  });
  const bar = (share) => `<div class="bar-track"><span class="bar" style="width:${Math.max(share > 0 ? 1 : 0, Math.min(100, share * 100)).toFixed(1)}%"></span><span class="bar-value">${pct(share,1)}</span></div>`;
  const weightedMedian = (histogram, total) => {
    if (!total) return null;
    const values = [...histogram.entries()].sort((a,b)=>a[0]-b[0]);
    const targets = [Math.floor((total-1)/2), Math.floor(total/2)];
    const found = [];
    let cumulative = 0;
    for (const [age,count] of values) {
      const next = cumulative + count;
      for (const target of targets) if (target >= cumulative && target < next) found.push(age);
      cumulative = next;
      if (found.length === 2) break;
    }
    return found.length === 2 ? (found[0]+found[1])/2 : null;
  };
  const COHORTS = [
    ["00后", (y) => y >= 2000 && y <= 2009],
    ["95后", (y) => y >= 1995 && y <= 1999],
    ["90后", (y) => y >= 1990 && y <= 1994],
    ["85后", (y) => y >= 1985 && y <= 1989],
    ["80后", (y) => y >= 1980 && y <= 1984],
    ["75后", (y) => y >= 1975 && y <= 1979],
    ["70后", (y) => y >= 1970 && y <= 1974],
    ["65后", (y) => y >= 1965 && y <= 1969],
    ["60前", (y) => y <= 1959]
  ];
  const summarize = (model, endDay) => {
    const startDay = dayOffset(model.launch_date);
    const rows = DATA.records.filter(r => r[0] === model.code && r[1] >= startDay && r[1] <= endDay);
    const total = rows.reduce((sum,r)=>sum+r[6],0);
    const genderCounts = [0,0,0];
    const ageHistogram = new Map();
    let ageSum = 0;
    let ageTotal = 0;
    const cohortCounts = Object.fromEntries(COHORTS.map(([name]) => [name,0]));
    let ageUnclassified = 0;
    const tierCounts = [0,0,0,0,0];
    const provinceCounts = new Map();
    for (const r of rows) {
      const count = r[6];
      genderCounts[r[2] === 1 ? 1 : r[2] === 2 ? 2 : 0] += count;
      tierCounts[r[4] >= 1 && r[4] <= 4 ? r[4] : 0] += count;
      const province = DATA.provinces[r[5]] || "未知";
      provinceCounts.set(province, (provinceCounts.get(province) || 0) + count);
      if (typeof r[3] === "number" && Number.isFinite(r[3])) {
        ageSum += r[3] * count;
        ageTotal += count;
        ageHistogram.set(r[3], (ageHistogram.get(r[3]) || 0) + count);
        const birthYear = DATA.age_reference_year - r[3];
        const cohort = COHORTS.find(([, test]) => test(birthYear));
        if (cohort) cohortCounts[cohort[0]] += count;
        else ageUnclassified += count;
      }
    }
    const knownGender = genderCounts[1] + genderCounts[2];
    const meanAge = ageTotal ? ageSum/ageTotal : null;
    const medAge = weightedMedian(ageHistogram, ageTotal);
    const provinces = [...provinceCounts.entries()]
      .filter(([name]) => name !== "未知")
      .sort((a,b) => b[1]-a[1] || a[0].localeCompare(b[0],"zh-CN"))
      .slice(0,10)
      .map(([name,count],i) => ({rank:i+1,name,count,share:total ? count/total : 0}));
    const unknownProvince = provinceCounts.get("未知") || 0;
    const cohortRows = COHORTS.map(([name]) => ({name,count:cohortCounts[name],share:ageTotal ? cohortCounts[name]/ageTotal : 0}));
    if (ageUnclassified) cohortRows.push({name:"未映射年龄段",count:ageUnclassified,share:ageTotal ? ageUnclassified/ageTotal : 0});
    return {
      model, rows, total, genderCounts, knownGender, ageTotal, meanAge, medAge,
      cohortRows, tierCounts, provinces, unknownProvince, endDay, startDay
    };
  };
  const renderSummary = (summaries) => {
    $("summary").innerHTML = summaries.map(s => {
      const windowDays = s.total ? s.endDay - s.startDay + 1 : 0;
      return `<article class="summary-card"><div class="summary-name">${safe(s.model.name)} · 用户车锁单</div><div class="summary-value">${nf.format(s.total)}</div><div class="summary-sub">${safe(s.model.subtitle)} · ${windowDays} 天 · 女性 ${pct(s.genderCounts[2],s.knownGender)}</div></article>`;
    }).join("");
  };
  const renderModel = (s) => {
    const m = s.model;
    if (!s.total) return `<article class="model-card card"><div class="model-heading"><h2>${safe(m.name)}</h2><span class="badge">${safe(m.subtitle)}</span></div><div class="empty">截至 ${safe(offsetToIso(s.endDay))} 尚无上市后用户车锁单。</div></article>`;
    const windowDays = s.endDay - s.startDay + 1;
    const ageUnknown = s.total - s.ageTotal;
    const genderUnknown = s.total - s.knownGender;
    const tierLabels = DATA.tiers.slice(1);
    const genderNames = ["未知","男","女"];
    const top3 = s.provinces.slice(0,3);
    const top3Share = top3.reduce((n,p) => n+p.count,0) / s.total;
    const top10Share = s.provinces.reduce((n,p) => n+p.count,0) / s.total;
    const kpis = [
      ["锁单用户", nf.format(s.total), `用户车 · ${windowDays} 天窗口`],
      ["平均年龄", s.meanAge === null ? "—" : `${s.meanAge.toFixed(1)} 岁`, `年龄有效 ${nf.format(s.ageTotal)} 人`],
      ["女性占比", pct(s.genderCounts[2],s.knownGender), `已知性别 ${nf.format(s.knownGender)} 人`],
      ["一线+新一线", pct((s.tierCounts[1]+s.tierCounts[2])/s.total,1), `新一线 ${pct(s.tierCounts[2],s.total)}`]
    ];
    const genderRows = genderNames.map((name,i) => {
      const count = s.genderCounts[i];
      return `<tr><td>${name}</td><td class="num">${nf.format(count)}</td><td>${i === 0 ? "—" : bar(count/s.knownGender)}</td></tr>`;
    }).join("");
    const ageRows = s.cohortRows.map(row => `<tr><td>${row.name}</td><td class="num">${nf.format(row.count)}</td><td>${bar(row.share)}</td><td class="num">${pct(row.count,s.total)}</td></tr>`).join("");
    const tierRows = tierLabels.map((name,i) => {
      const count = s.tierCounts[i+1];
      return `<tr><td>${name}</td><td class="num">${nf.format(count)}</td><td>${bar(count/s.total)}</td></tr>`;
    }).join("");
    const provinceRows = s.provinces.map(p => `<tr><td class="num">${p.rank}</td><td>${safe(p.name)}</td><td class="num">${nf.format(p.count)}</td><td>${bar(p.share)}</td></tr>`).join("");
    return `<article class="model-card card">
      <div class="model-heading"><h2>${safe(m.name)}</h2><span class="badge">${safe(m.subtitle)}</span><span class="badge">代际键 ${safe(m.key)}</span></div>
      <p class="model-meta">观察窗口 ${safe(m.launch_date)} ~ ${safe(offsetToIso(s.endDay))}（${windowDays} 天） · 年龄缺失 ${nf.format(ageUnknown)} 人（${pct(ageUnknown,s.total)}） · 性别未知 ${nf.format(genderUnknown)} 人（${pct(genderUnknown,s.total)}）</p>
      <div class="kpis">${kpis.map(k => `<div class="kpi"><div class="kpi-label">${k[0]}</div><div class="kpi-value">${k[1]}</div><div class="kpi-note">${k[2]}</div></div>`).join("")}</div>
      <div class="profile-grid">
        <section><h3 class="subhead">性别分布</h3><div class="table-wrap"><table><thead><tr><th>性别</th><th class="num">人数</th><th>占已知性别</th></tr></thead><tbody>${genderRows}</tbody></table></div><p class="note">性别占比分母为已知性别 ${nf.format(s.knownGender)} 人。</p></section>
        <section><h3 class="subhead">年龄代际分布</h3><div class="table-wrap"><table><thead><tr><th>代际</th><th class="num">人数</th><th>占已知年龄</th><th class="num">占总量</th></tr></thead><tbody>${ageRows}</tbody></table></div><p class="note">年龄基准为 2026 年；出生年 = 2026 − owner_age。原分组未覆盖 1960–1964 出生用户，已在“未映射年龄段”单列；占比以已知年龄 ${nf.format(s.ageTotal)} 人为分母。</p></section>
        <section><h3 class="subhead">城市线级分布</h3><div class="table-wrap"><table><thead><tr><th>城市线级</th><th class="num">人数</th><th>占总样本</th></tr></thead><tbody>${tierRows}</tbody></table></div><p class="note">按上牌城市映射；未列入一/新一/二线清单的城市沿用脚本回退为三线及以下。</p></section>
        <section><h3 class="subhead">TOP10 省份占比</h3><div class="table-wrap"><table><thead><tr><th class="num">#</th><th>省份</th><th class="num">人数</th><th>占总样本</th></tr></thead><tbody>${provinceRows || '<tr><td colspan="4">无可识别省份</td></tr>'}</tbody></table></div><p class="note">占比分母为总样本 ${nf.format(s.total)} 单；另有 ${nf.format(s.unknownProvince)} 单城市映射未知，未计入 TOP10。</p></section>
      </div>
      <p class="note">年龄缺失 ${nf.format(ageUnknown)} 人；中位年龄 ${s.medAge === null ? "—" : `${s.medAge.toFixed(1)} 岁`}。TOP3 省份 ${top3.map(p=>safe(p.name)).join(" / ") || "—"} 合计 ${pct(top3Share,1)}；TOP10 合计 ${pct(top10Share,1)}。</p>
    </article>`;
  };
  const renderObservations = (summaries) => {
    const active = summaries.filter(s => s.total);
    if (!active.length) { $("observations").innerHTML = "<li>当前截止日期下，三款车型均无上市后样本。</li>"; return; }
    const byAge = [...active].filter(s => s.meanAge !== null).sort((a,b)=>a.meanAge-b.meanAge);
    const byFemale = [...active].sort((a,b)=>(b.genderCounts[2]/b.knownGender)-(a.genderCounts[2]/a.knownGender));
    const byHighTier = [...active].sort((a,b)=>((b.tierCounts[1]+b.tierCounts[2])/b.total)-((a.tierCounts[1]+a.tierCounts[2])/a.total));
    const ageText = byAge.length ? `平均年龄最低为 ${safe(byAge[0].model.name)}（${byAge[0].meanAge.toFixed(1)} 岁）` : "平均年龄暂无可比值";
    const femaleText = byFemale.length ? `女性占比最高为 ${safe(byFemale[0].model.name)}（${pct(byFemale[0].genderCounts[2],byFemale[0].knownGender)}）` : "女性占比暂无可比值";
    const tierText = byHighTier.length ? `一线+新一线占比最高为 ${safe(byHighTier[0].model.name)}（${pct((byHighTier[0].tierCounts[1]+byHighTier[0].tierCounts[2])/byHighTier[0].total)}）` : "";
    $("observations").innerHTML = `<li><strong>年龄：</strong>${ageText}。</li><li><strong>性别：</strong>${femaleText}。</li><li><strong>城市线级：</strong>${tierText}。</li><li><strong>省份：</strong>${active.map(s=>`${safe(s.model.name)} TOP3 ${s.provinces.slice(0,3).map(p=>safe(p.name)).join("/") || "无"}（${pct(s.provinces.slice(0,3).reduce((n,p)=>n+p.count,0),s.total)}）`).join("；")}。</li>`;
  };
  const render = () => {
    const cutoff = dateInput.value || DATA.max_date;
    const cutoffDay = dayOffset(cutoff);
    const summaries = DATA.models.map(model => summarize(model, cutoffDay));
    renderSummary(summaries);
    $("observations").innerHTML = "";
    renderObservations(summaries);
    $("models").innerHTML = summaries.map(renderModel).join("");
    $("filter-help").textContent = `统计起点按车型上市日；可选范围 ${DATA.models[0].launch_date} 至 ${DATA.max_date}。当前截止 ${cutoff}。`;
  };
  dateInput.min = DATA.models.map(m=>m.launch_date).sort()[0];
  dateInput.max = DATA.max_date;
  dateInput.value = DATA.max_date;
  $("latest-btn").addEventListener("click",()=>{dateInput.value=DATA.max_date;render();});
  document.querySelectorAll("button[data-days]").forEach(button => button.addEventListener("click",()=>{
    const target = Math.max(dateToDay(dateInput.min), dayOffset(DATA.max_date)-Number(button.dataset.days));
    dateInput.value = dayToIso(target);
    render();
  }));
  dateInput.addEventListener("change",render);
  $("snapshot-note").textContent = `数据构建时间：${DATA.built_at}；最大锁单日期：${DATA.max_date}；已嵌入 ${nf.format(DATA.record_count)} 个聚合分组（覆盖 ${nf.format(DATA.source_order_count)} 单），不含订单号。日期过滤在本地浏览器内完成，数据不会上传。`;
  render();
})();
</script>
</body>
</html>
"""


def render_html(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    serialized = (
        serialized.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return HTML_TEMPLATE.replace("__PROFILE_DATA__", serialized)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a self-contained cutoff-date-filterable vehicle user profile dashboard."
    )
    parser.add_argument("--input", type=Path, default=ORDER_DATA_PATH, help="订单 Parquet 路径")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 HTML 路径")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.input.is_file():
        raise SystemExit(f"数据文件不存在: {args.input}")
    business_definition = json.loads(BUSINESS_DEFINITION_PATH.read_text(encoding="utf-8"))
    columns = [
        "product_name",
        "order_type",
        "lock_time",
        "owner_gender",
        "owner_age",
        "license_city",
    ]
    orders = pd.read_parquet(args.input, columns=columns)
    orders = apply_series_group_logic(orders, business_definition)
    payload = build_payload(orders, business_definition.get("time_periods") or {})
    html = render_html(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    manifest = {
        "version": 1,
        "entrypoint": "index.html",
        "files": [{
            "path": "index.html",
            "bytes": args.output.stat().st_size,
            "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        }],
        "data_contract": [],
    }
    (args.output.parent / "static-site-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"HTML: {args.output.resolve()}\n"
        f"车型数: {len(payload['models'])} · 记录数: {payload['record_count']:,} · "
        f"最大锁单日期: {payload['max_date']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
