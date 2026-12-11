(() => {
  "use strict";

  const SNAPSHOT = JSON.parse(document.getElementById("reviewed-snapshot").textContent);
  const QUERY = SNAPSHOT.queries.retail;
  const ROWS = QUERY.rows;
  const SOURCE = QUERY.source;
  const WHITE_POINT = 20;
  const CALENDAR_YEARS = [...new Set(ROWS.map(row => String(row.start ?? "").slice(0, 4)))]
    .filter(year => /^\d{4}$/.test(year))
    .sort()
    .slice(-2)
    .map(Number);
  const SECTION_LABELS = [["week", "最新区间"], ["month_to_date", "当月累计"], ["year_to_date", "当年累计"]];
  const numberFormat = new Intl.NumberFormat("zh-CN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  const integerFormat = new Intl.NumberFormat("zh-CN");
  const $ = id => document.getElementById(id);
  const pad = value => String(value).padStart(2, "0");
  const state = { showAll: false };

  function number(value) {
    return value == null || !Number.isFinite(Number(value)) ? "—" : numberFormat.format(Number(value));
  }

  function integer(value) {
    return value == null || !Number.isFinite(Number(value)) ? "—" : integerFormat.format(Number(value));
  }

  function percent(value) {
    return value == null || !Number.isFinite(Number(value)) ? "—" : `${Number(value).toFixed(1)}%`;
  }

  function change(value, label = "同比") {
    if (value == null || !Number.isFinite(Number(value))) {
      return `<span class="delta flat">${label} —</span>`;
    }
    const numeric = Number(value);
    const tone = numeric > 0 ? "up" : numeric < 0 ? "down" : "flat";
    const sign = numeric > 0 ? "+" : "";
    return `<span class="delta ${tone}">${label} ${sign}${numeric.toFixed(1)}%</span>`;
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
    })[character]);
  }

  function shortDate(date) {
    return String(date ?? "").slice(5).replace("-", "/");
  }

  function shortRange(row) {
    if (!row) return "—";
    return `${shortDate(row.start)}–${shortDate(row.end)}`;
  }

  function daysInMonth(year, month) {
    return new Date(Date.UTC(year, month, 0)).getUTCDate();
  }

  function editions() {
    const grouped = new Map();
    for (const row of ROWS) {
      if (!grouped.has(row.edition)) grouped.set(row.edition, []);
      grouped.get(row.edition).push(row);
    }
    return [...grouped.entries()]
      .sort(([left], [right]) => right.localeCompare(left))
      .map(([edition, rows]) => ({ edition, rows, bySection: new Map(rows.map(row => [row.section, row])) }));
  }

  function latestEdition(list) {
    return list[0] ?? null;
  }

  function weeklyIntervals() {
    return ROWS
      .filter(row => row.section === "week" && row.passenger != null)
      .sort((left, right) => String(left.start).localeCompare(String(right.start)));
  }

  function renderHeader(list) {
    const latest = latestEdition(list);
    const latestWeek = latest?.bySection.get("week") ?? latest?.rows[0];
    const dataThrough = SNAPSHOT.dataThrough ?? latest?.edition ?? "—";
    $("hero-subtitle").textContent = latest
      ? `乘联会周度数据 · 最新报告 ${latest.edition}（${latestWeek?.section_label ?? "最新区间"} ${shortRange(latestWeek)}）· 数据截至 ${dataThrough}`
      : "乘联会周度数据";
    $("toolbar-latest").textContent = latest ? `${latest.edition} · ${shortRange(latestWeek)}` : "—";
    $("toolbar-through").textContent = dataThrough;
    $("toolbar-count").textContent = `${integer(list.length)} 期` +
      (SOURCE.firstEdition ? ` · ${SOURCE.firstEdition.slice(0, 7)} 起` : "");
  }

  function renderSummary(list) {
    const latest = latestEdition(list);
    if (!latest) {
      $("summary").innerHTML = '<div class="summary-card"><span class="summary-label">暂无数据</span></div>';
      return;
    }
    const week = latest.bySection.get("week") ?? latest.rows[0];
    const ytd = latest.bySection.get("year_to_date");
    const weekPenetration = week?.passenger ? week.nev / week.passenger * 100 : null;
    const ytdPenetration = ytd?.passenger ? ytd.nev / ytd.passenger * 100 : null;
    const cards = [
      {
        label: `最新区间 · 乘用车零售`,
        value: week?.passenger,
        unit: "万辆",
        meta: `${shortRange(week)} · ${change(week?.passenger_yoy)}`,
        primary: true,
      },
      {
        label: "最新区间 · 新能源零售",
        value: week?.nev,
        unit: "万辆",
        meta: `${change(week?.nev_yoy)}${weekPenetration == null ? "" : ` · 渗透率（计算） ${percent(weekPenetration)}`}`,
      },
      {
        label: "当年累计 · 乘用车零售",
        value: ytd?.passenger,
        unit: "万辆",
        meta: `截至 ${shortDate(ytd?.end ?? latest.edition)} · ${change(ytd?.passenger_yoy)}`,
      },
      {
        label: "当年累计 · 新能源零售",
        value: ytd?.nev,
        unit: "万辆",
        meta: `${change(ytd?.nev_yoy)}${ytdPenetration == null ? "" : ` · 累计渗透率（计算） ${percent(ytdPenetration)}`}`,
      },
    ];
    $("summary").innerHTML = cards.map(card =>
      `<article class="summary-card${card.primary ? " is-primary" : ""}">` +
      `<div><div class="summary-label">${escapeHtml(card.label)}</div>` +
      `<p class="summary-value">${number(card.value)}<small>${escapeHtml(card.unit)}</small></p></div>` +
      `<div class="summary-meta">${card.meta}</div>` +
      `</article>`
    ).join("");
  }

  function calendarRowsFor(year, intervals) {
    const start = `${year}-01-01`;
    const end = `${year}-12-31`;
    return intervals.filter(row => row.start <= end && row.end >= start);
  }

  function renderCalendarYear(year, intervals, cutoff, limit) {
    const rows = calendarRowsFor(year, intervals);
    const yearEditions = new Set(rows.map(row => row.edition)).size;
    let markup = `<div class="calendar-year">` +
      `<div class="calendar-year-head"><h3>${year} 年</h3><span>${integer(rows.length)} 个区间 · ${integer(yearEditions)} 期报告</span></div>` +
      `<div class="calendar-scroll" tabindex="0">` +
      `<table class="cpca-calendar" aria-label="${year} 年乘用车零售日历，单位万辆">` +
      `<thead><tr><th scope="col">月份</th>` +
      Array.from({ length: 31 }, (_, index) => `<th scope="col">${index + 1}</th>`).join("") +
      `</tr></thead><tbody>`;

    for (let month = 1; month <= 12; month += 1) {
      const prefix = `${year}-${pad(month)}-`;
      const lastDay = daysInMonth(year, month);
      let cells = "";
      let day = 1;
      while (day <= 31) {
        const date = `${prefix}${pad(day)}`;
        const row = day <= lastDay
          ? rows.find(item => item.start <= date && item.end >= date)
          : null;
        if (row) {
          const endsHere = String(row.end).startsWith(prefix);
          const endDay = endsHere ? Number(String(row.end).slice(8)) : lastDay;
          const crossMonth = String(row.start).slice(0, 7) !== String(row.end).slice(0, 7);
          const aboveWhite = Number(row.passenger) > WHITE_POINT;
          const ratio = aboveWhite
            ? (Number(row.passenger) - WHITE_POINT) / Math.max(1, limit - WHITE_POINT)
            : (WHITE_POINT - Number(row.passenger)) / WHITE_POINT;
          const mix = Math.max(0, Math.min(100, ratio * 100));
          const label = `${row.start} 至 ${row.end}，${number(row.passenger)} 万辆` +
            `${row.estimated ? "（估算）" : ""}`;
          const text = endsHere ? `${number(row.passenger)}${crossMonth ? "*" : ""}` : "";
          const dark = aboveWhite && ratio >= 0.72;
          cells += `<td class="cpca-interval${dark ? " is-dark" : ""}" colspan="${endDay - day + 1}" ` +
            `title="${escapeHtml(label)}" aria-label="${escapeHtml(label)}" ` +
            `data-estimated="${row.estimated ? "true" : "false"}" ` +
            `style="--cell-end:var(--im-heat-${aboveWhite ? "high" : "low"});--cell-mix:${mix.toFixed(2)}%">` +
            `${text}</td>`;
          day = endDay + 1;
        } else {
          const status = day > lastDay ? "无此日期" : date > cutoff ? "尚无报告" : "缺区间";
          const kind = day > lastDay ? "invalid" : date > cutoff ? "pending" : "gap";
          cells += `<td class="cpca-${kind}" aria-label="${status}"></td>`;
          day += 1;
        }
      }
      markup += `<tr><th scope="row">${month} 月</th>${cells}</tr>`;
    }
    markup += `</tbody></table></div></div>`;
    return markup;
  }

  function renderCalendarLegend(limit) {
    const whiteStop = `${(WHITE_POINT / limit * 100).toFixed(2)}%`;
    $("calendar-legend").innerHTML =
      `<span>区间乘用车零售量（万辆）</span>` +
      `<span class="legend-scale" style="--white-stop:${whiteStop}">` +
      `<span class="legend-gradient" aria-hidden="true"></span>` +
      `<span class="legend-scale-labels"><span>0</span><span>${WHITE_POINT}</span><span>${limit}</span></span>` +
      `</span>` +
      `<span class="legend-key"><i class="legend-swatch estimated"></i>估算区间</span>` +
      `<span class="legend-key"><i class="legend-swatch gap"></i>缺区间</span>` +
      `<span class="legend-key"><i class="legend-swatch pending"></i>尚无报告</span>` +
      `<span class="legend-key"><i class="legend-swatch invalid"></i>无此日期</span>` +
      `<span>* 跨月或跨年区间总量标在结束日所在行</span>`;
  }

  function renderCalendars() {
    const intervals = weeklyIntervals();
    if (!intervals.length) {
      $("calendars").innerHTML = '<div class="empty">暂无可用区间。</div>';
      $("calendar-legend").innerHTML = "";
      return;
    }
    const visible = intervals.filter(row => CALENDAR_YEARS.some(year =>
      row.start <= `${year}-12-31` && row.end >= `${year}-01-01`));
    const max = Math.max(...visible.map(row => Number(row.passenger) || 0));
    const limit = Math.max(WHITE_POINT + 10, 10 * Math.ceil(max / 10));
    const cutoff = SNAPSHOT.dataThrough ?? "9999-12-31";
    renderCalendarLegend(limit);
    $("calendars").innerHTML = CALENDAR_YEARS
      .map(year => renderCalendarYear(year, intervals, cutoff, limit))
      .join("");
  }

  function renderPeriod(label, row) {
    if (!row) {
      const note = label === "当月累计" ? "本月首期，当周即当月累计" : "本期无独立区间数据";
      return `<div class="period"><div class="period-head"><strong>${label}</strong><span>—</span></div>` +
        `<span class="period-empty">${note}</span></div>`;
    }
    return `<div class="period">` +
      `<div class="period-head"><strong>${label}</strong><span>${shortRange(row)}</span></div>` +
      `<div class="period-metrics">` +
      `<div><span class="metric-label">乘用车</span>` +
      `<span class="metric-value">${number(row.passenger)}<small>万辆</small></span>` +
      `<span class="metric-yoy ${row.passenger_yoy > 0 ? "up" : row.passenger_yoy < 0 ? "down" : ""}">同比 ${row.passenger_yoy == null ? "—" : `${row.passenger_yoy > 0 ? "+" : ""}${row.passenger_yoy.toFixed(1)}%`}</span></div>` +
      `<div><span class="metric-label">新能源</span>` +
      `<span class="metric-value">${number(row.nev)}<small>万辆</small></span>` +
      `<span class="metric-yoy ${row.nev_yoy > 0 ? "up" : row.nev_yoy < 0 ? "down" : ""}">同比 ${row.nev_yoy == null ? "—" : `${row.nev_yoy > 0 ? "+" : ""}${row.nev_yoy.toFixed(1)}%`}</span></div>` +
      `</div>` +
      `${row.estimated ? '<span class="period-estimate">区间销量及同比为估算</span>' : ""}` +
      `</div>`;
  }

  function renderEditionCard(edition, isLatest) {
    const first = edition.rows[0];
    const title = first?.article_title ? ` title="${escapeHtml(first.article_title)}"` : "";
    const published = first?.published_at ? `发布 ${shortDate(first.published_at.slice(0, 10))}` : "";
    const article = first?.article
      ? `<a class="edition-link" href="${escapeHtml(first.article)}" target="_blank" rel="noreferrer"${title}>原文 ↗</a>`
      : "";
    return `<article class="edition-card${isLatest ? " is-latest" : ""}">` +
      `<div class="edition-head"><span class="edition-date">${escapeHtml(edition.edition)}</span>${article}</div>` +
      `<div class="edition-body">` +
      SECTION_LABELS.map(([key, label]) => renderPeriod(label, edition.bySection.get(key))).join("") +
      `</div>` +
      `<div class="edition-foot"><span>${escapeHtml(first?.section_label ? `区间 ${shortRange(first)}` : "")}</span><span>${escapeHtml(published)}</span></div>` +
      `</article>`;
  }

  function recentEditions(list) {
    const latest = latestEdition(list);
    if (!latest) return [];
    const latestMonth = Number(latest.edition.slice(5, 7));
    const floor = Math.max(1, latestMonth - 2);
    return list.filter(edition => Number(edition.edition.slice(5, 7)) >= floor);
  }

  function renderEditions() {
    const all = editions();
    const year = all[0]?.edition.slice(0, 4) ?? "2026";
    const list = all.filter(edition => edition.edition.startsWith(`${year}-`));
    $("editions-title").textContent = `${year} 年各期报告`;
    $("editions-badge").textContent = `${integer(list.length)} 期`;
    const recent = recentEditions(list);
    const visible = state.showAll ? list : recent;
    const hidden = list.length - recent.length;
    $("editions").innerHTML = visible.length
      ? visible.map((edition, index) => renderEditionCard(edition, index === 0)).join("")
      : '<div class="card"><span class="summary-label">2026 年暂无报告。</span></div>';
    const button = $("toggle-editions");
    if (!hidden) {
      button.hidden = true;
      button.textContent = "";
      return;
    }
    button.hidden = false;
    button.setAttribute("aria-expanded", state.showAll ? "true" : "false");
    button.textContent = state.showAll ? "收起" : `更多（${hidden} 期）`;
  }

  function renderProvenance() {
    const tables = (SOURCE.tables ?? []).join("、");
    const articles = SOURCE.latestArticle;
    const definitions = (SOURCE.metricDefinitions ?? []).map(item =>
      `<p class="provenance-item"><strong>${escapeHtml(item.label)}</strong>：${escapeHtml(item.definition)}</p>`
    ).join("");
    const hash = SOURCE.standardDatasetSha256
      ? `${SOURCE.standardDatasetSha256.slice(0, 12)}…`
      : "未记录";
    $("provenance-content").innerHTML =
      `<p class="provenance-item"><strong>${escapeHtml(SOURCE.label ?? "乘联会（CPCA）")}</strong><br>` +
      `${escapeHtml(SOURCE.attribution ?? "数据来源：乘联会（CPCA）")}</p>` +
      `<p class="provenance-item"><strong>数据源</strong><br>${escapeHtml(tables || "未记录")}</p>` +
      `<p class="provenance-item"><strong>覆盖</strong><br>${escapeHtml(SOURCE.firstEdition ?? "—")} 起 ${integer(SOURCE.editionCount ?? 0)} 期 / ${integer(ROWS.length)} 行 · 数据截至 ${escapeHtml(SOURCE.dataThrough ?? SNAPSHOT.dataThrough ?? "—")}</p>` +
      `<p class="provenance-item"><strong>上游管线</strong><br>${escapeHtml(SOURCE.pipeline ?? "mashang-data/CPCA")} · 数据集校验值 ${escapeHtml(hash)}</p>` +
      definitions +
      `<p class="provenance-item"><strong>最新原文</strong><br>` +
      (articles?.url
        ? `<a href="${escapeHtml(articles.url)}" target="_blank" rel="noreferrer">${escapeHtml(articles.title ?? articles.url)}</a>`
        : "未记录") +
      `</p>` +
      `<p class="provenance-item"><strong>快照生成</strong><br>${escapeHtml(SNAPSHOT.generatedAt ?? "—")} · 页面只读取审阅快照，不重算原始发布值。</p>`;
  }

  function bindEvents() {
    $("toggle-editions").addEventListener("click", () => {
      state.showAll = !state.showAll;
      renderEditions();
    });
  }

  function init() {
    const list = editions();
    renderHeader(list);
    renderSummary(list);
    renderCalendars();
    renderEditions();
    renderProvenance();
    bindEvents();
  }

  init();
})();
