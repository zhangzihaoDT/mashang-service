(() => {
  "use strict";

  const SNAPSHOT = JSON.parse(document.getElementById("reviewed-snapshot").textContent);
  const QUERIES = SNAPSHOT.queries;
  const DAILY = QUERIES.daily.rows;
  const LEADS = QUERIES.leads.rows;
  const VERSIONS = QUERIES.versions.rows;
  const REGIONS = QUERIES.regions.rows;
  const MODELS = [...new Set(DAILY.map(row => row.model))];
  const COLORS = { "LS8 NEO": "#D27048", CM3: "#919C9C" };
  const numberFormat = new Intl.NumberFormat("zh-CN");
  const $ = id => document.getElementById(id);
  const state = {
    primary: MODELS[0],
    compared: MODELS.slice(1),
    product: null,
    showLeads: true,
    showDelta: true,
  };

  function number(value) {
    return value == null || !Number.isFinite(value) ? "—" : numberFormat.format(value);
  }

  function percent(value, digits = 1) {
    return value == null || !Number.isFinite(value) ? "—" : `${(value * 100).toFixed(digits)}%`;
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
    })[character]);
  }

  function shortProduct(name) {
    return String(name ?? "").trim()
      .replace(/^(全新一代智己LS6|智己LS8\s*NEO)\s*/u, "") || "未标明版本";
  }

  function summaryFor(model) {
    return DAILY.filter(row => row.model === model).sort((a, b) => a.day - b.day).at(-1) ?? null;
  }

  function activeModels() {
    return [state.primary, ...state.compared].filter((model, index, list) =>
      MODELS.includes(model) && list.indexOf(model) === index);
  }

  function rowsForPrimary() {
    return DAILY.filter(row => row.model === state.primary).sort((a, b) => a.day - b.day);
  }

  function addDays(isoDate, offset) {
    const [year, month, day] = isoDate.split("-").map(Number);
    const date = new Date(Date.UTC(year, month - 1, day + offset));
    return date.toISOString().slice(0, 10);
  }

  function niceAxis(maxValue, count = 4) {
    if (!(maxValue > 0)) return { max: 1, values: [0, 0.25, 0.5, 0.75, 1] };
    const rawStep = maxValue / count;
    const magnitude = 10 ** Math.floor(Math.log10(rawStep));
    const normalized = rawStep / magnitude;
    const multiplier = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 2.5 ? 2.5 : normalized <= 5 ? 5 : 10;
    const step = multiplier * magnitude;
    const max = Math.ceil(maxValue / step) * step;
    return { max, values: Array.from({ length: Math.round(max / step) + 1 }, (_, index) => index * step) };
  }

  function niceStep(value) {
    if (value <= 0) return 1;
    const unit = 10 ** Math.floor(Math.log10(value));
    return ([1, 2, 2.5, 5, 10].find(step => step * unit >= value) ?? 10) * unit;
  }

  function renderHeader() {
    const first = rowsForPrimary()[0];
    const last = rowsForPrimary().at(-1);
    if (!first || !last) {
      $("hero-subtitle").textContent = "当前车型没有可用的预售记录。";
      $("window-meta").textContent = "";
      return;
    }
    $("hero-subtitle").textContent =
      `${state.primary} 预售开放 ${first.opening.slice(0, 16)} · 上市日 ${last.launch} · 对标按开放日序对齐`;
    $("window-meta").innerHTML =
      `<span>预售开放 <b>${escapeHtml(first.opening.slice(0, 16))}</b></span>` +
      `<span>上市 <b>${escapeHtml(last.launch)}</b></span>` +
      `<span>数据快照 <b>${escapeHtml(SNAPSHOT.generatedAt.slice(0, 10))}</b></span>`;
  }

  function renderControls() {
    $("primary-select").innerHTML = MODELS.map(model =>
      `<option value="${escapeHtml(model)}"${model === state.primary ? " selected" : ""}>${escapeHtml(model)}</option>`
    ).join("");
    $("compare-options").innerHTML = MODELS.filter(model => model !== state.primary).map(model =>
      `<label><input type="checkbox" value="${escapeHtml(model)}"${state.compared.includes(model) ? " checked" : ""}>` +
      `<span>${escapeHtml(model)}</span></label>`
    ).join("");
  }

  function renderSummary() {
    const primary = summaryFor(state.primary);
    const compared = activeModels().filter(model => model !== state.primary).map(model => summaryFor(model)).filter(Boolean);
    const leadRows = rowsForPrimary();
    const leadByDate = new Map(LEADS.map(row => [row.date, row]));
    const coveredLeads = leadRows.map(row => leadByDate.get(row.date));
    const leadComplete = coveredLeads.length === leadRows.length && coveredLeads.every(row => row?.leads != null);
    const leadTotal = leadComplete ? coveredLeads.reduce((sum, row) => sum + row.leads, 0) : null;
    const leadPeriod = leadRows.length ? `${leadRows[0].date.slice(5)} 至 ${leadRows.at(-1).date.slice(5)}` : "—";
    const cards = [
      { label: "累计小订", value: primary?.total, unit: "单", tone: false, note: compared.map(row => `${row.model} ${number(row.total)}`) },
      { label: "累计留存", value: primary?.kept, unit: "单", tone: true, note: compared.map(row => `${row.model} ${number(row.kept)}`) },
      { label: "品牌下发线索", value: leadTotal, unit: "条", tone: false, note: [leadTotal == null ? "线索数据不完整" : leadPeriod] },
    ];
    $("summary").innerHTML = cards.map(card =>
      `<article class="summary-card${card.tone ? " is-primary" : ""}">` +
      `<div class="summary-label">${card.label}</div>` +
      `<div class="summary-value">${number(card.value)}<small>${card.unit}</small></div>` +
      `<div class="summary-sub">${card.note.map(note => `<span>${escapeHtml(note)}</span>`).join("")}</div>` +
      `</article>`
    ).join("");
  }

  function renderOrderChart() {
    const models = activeModels();
    const rows = DAILY.filter(row => models.includes(row.model));
    const maxDay = Math.max(1, ...rows.map(row => row.day));
    const dayNumbers = Array.from({ length: maxDay }, (_, index) => index + 1);
    const byModelDay = new Map(rows.map(row => [`${row.model}:${row.day}`, row]));
    const primaryRows = dayNumbers.map(day => byModelDay.get(`${state.primary}:${day}`)).filter(Boolean);
    const retainedScale = niceAxis(Math.max(0, ...rows.map(row => row.kept ?? 0)));
    const netScale = niceAxis(Math.max(0, ...primaryRows.map(row => row.net ?? 0)));
    const width = 1000;
    const height = 352;
    const left = 80;
    const right = 82;
    const plotTop = 34;
    const plotBottom = 286;
    const plotHeight = plotBottom - plotTop;
    const plotWidth = width - left - right;
    const x = index => dayNumbers.length === 1 ? left + plotWidth / 2 : left + index * plotWidth / (dayNumbers.length - 1);
    const retainedY = value => plotBottom - value / retainedScale.max * plotHeight;
    const netY = value => plotBottom - value / netScale.max * plotHeight;
    const barWidth = Math.min(28, plotWidth / maxDay * 0.58);
    const stride = Math.max(1, Math.ceil(maxDay / 6));
    const labelIndexes = dayNumbers.map((_, index) => index)
      .filter(index => index % stride === 0 || index === dayNumbers.length - 1);
    let markup = `<svg class="chart-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="累计留存折线与每日净增柱形组合图，左右轴分别表示累计和日增订单数">`;
    markup += `<text class="chart-caption" x="${left}" y="17">累计留存 · 左轴（单）</text>`;
    markup += `<text class="chart-caption" x="${width - right}" y="17" text-anchor="end">每日净增 · 右轴（单）</text>`;
    for (const tick of retainedScale.values) {
      const y = retainedY(tick);
      markup += `<g><line class="chart-grid" x1="${left}" y1="${y}" x2="${width - right}" y2="${y}"/>` +
        `<text class="chart-axis" x="${left - 12}" y="${y + 4}" text-anchor="end">${number(tick)}</text></g>`;
    }
    for (const tick of netScale.values) {
      const y = netY(tick);
      markup += `<g><line class="${tick === 0 ? "chart-zero" : "chart-axis-tick"}" x1="${width - right}" y1="${y}" x2="${width - right + 5}" y2="${y}"/>` +
        `<text class="chart-axis" x="${width - right + 11}" y="${y + 4}">${number(tick)}</text></g>`;
    }
    for (const row of primaryRows) {
      const y = netY(row.net ?? 0);
      const index = dayNumbers.indexOf(row.day);
      markup += `<rect class="net-bar" x="${x(index) - barWidth / 2}" y="${y}" width="${barWidth}" ` +
        `height="${Math.max(0, plotBottom - y)}" rx="3"><title>${escapeHtml(`第 ${row.day} 天 · ${row.date} · 每日净增 ${number(row.net)} 单`)}</title></rect>`;
    }
    for (const model of models) {
      const points = dayNumbers.map((day, index) => {
        const row = byModelDay.get(`${model}:${day}`);
        return row ? { row, x: x(index), y: retainedY(row.kept) } : null;
      }).filter(Boolean);
      if (!points.length) continue;
      const path = points.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
      const color = COLORS[model] ?? "#919C9C";
      markup += `<path class="line-series" d="${path}" stroke="${color}"/>`;
      for (const point of points) {
        markup += `<circle class="line-dot" cx="${point.x}" cy="${point.y}" r="3.5" fill="${color}">` +
          `<title>${escapeHtml(`${model} · 第 ${point.row.day} 天 · 累计留存 ${number(point.row.kept)} 单`)}</title></circle>`;
      }
    }
    for (const index of labelIndexes) {
      markup += `<text class="chart-axis" x="${x(index)}" y="${plotBottom + 25}" text-anchor="middle">第 ${dayNumbers[index]} 天</text>`;
    }
    markup += "</svg>";
    $("order-chart").innerHTML = markup;
    $("order-legend").innerHTML = models.map(model =>
      `<span class="legend-item"><i class="legend-mark" style="background:${COLORS[model] ?? "#919C9C"}"></i>` +
      `${escapeHtml(model)} · 累计留存</span>`
    ).join("") + `<span class="legend-item"><i class="legend-mark bar"></i>${escapeHtml(state.primary)} · 每日净增</span>`;
  }

  function buildLeadRows() {
    const daily = rowsForPrimary();
    if (!daily.length) return [];
    const first = daily[0];
    const models = activeModels();
    const maxSelectedDay = Math.max(1, ...DAILY.filter(row => models.includes(row.model)).map(row => row.day));
    const leadByDate = new Map(LEADS.map(row => [row.date, row]));
    return Array.from({ length: maxSelectedDay }, (_, index) => {
      const day = index + 1;
      const date = addDays(first.date, index);
      return { day, date, ...(leadByDate.get(date) ?? {}) };
    });
  }

  function renderLeadChart() {
    const days = buildLeadRows();
    if (!days.length) {
      $("leads-chart").innerHTML = '<div class="empty">当前车型没有可用的线索窗口。</div>';
      $("leads-legend").innerHTML = "";
      return;
    }
    const changes = days.map(row => row.delta7d).filter(Number.isFinite);
    const topSteps = 4;
    const countStep = Math.max(1, niceStep(Math.max(0, ...days.map(row => row.leads ?? 0)) / topSteps));
    const deltaStep = niceStep(Math.max(0, ...changes.map(value => value < 0 ? -value / 2 : value / topSteps)));
    const bottomSteps = Math.ceil(Math.max(0, ...changes.map(value => -value)) / deltaStep);
    const tickSteps = Array.from({ length: topSteps + bottomSteps + 1 }, (_, index) => topSteps - index);
    const width = 1000;
    const height = 330;
    const left = 78;
    const right = 78;
    const top = 31;
    const bottom = 265;
    const plotWidth = width - left - right;
    const plotHeight = bottom - top;
    const y = steps => top + (topSteps - steps) / (topSteps + bottomSteps) * plotHeight;
    const baseline = y(0);
    const x = index => left + (index + 0.5) / days.length * plotWidth;
    const barWidth = Math.min(26, plotWidth / days.length * 0.58);
    const stride = Math.max(1, Math.ceil(days.length / 7));
    let markup = `<svg class="chart-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="品牌下发线索与七日前变化趋势">`;
    markup += `<text class="chart-caption" x="${left}" y="16">下发线索（条）</text>`;
    markup += `<text class="chart-caption" x="${width - right}" y="16" text-anchor="end">较 7 天前变化（%）</text>`;
    for (const tick of tickSteps) {
      const position = y(tick);
      markup += `<g><line class="${tick === 0 ? "chart-zero" : "chart-grid"}" x1="${left}" y1="${position}" x2="${width - right}" y2="${position}"/>` +
        `<text class="chart-axis" x="${left - 11}" y="${position + 4}" text-anchor="end">${tick < 0 ? "" : number(tick * countStep)}</text>` +
        `<text class="chart-axis" x="${width - right + 11}" y="${position + 4}">${(tick * deltaStep).toFixed(0)}%</text></g>`;
    }
    if (state.showLeads) {
      days.forEach((row, index) => {
        if (!Number.isFinite(row.leads)) return;
        const barTop = y(row.leads / countStep);
        markup += `<rect class="lead-bar" x="${x(index) - barWidth / 2}" y="${barTop}" width="${barWidth}" ` +
          `height="${Math.max(0, baseline - barTop)}" rx="2"><title>${escapeHtml(`第 ${row.day} 天 · ${row.date} · 下发线索 ${number(row.leads)} 条`)}</title></rect>`;
      });
    }
    if (state.showDelta) {
      let segment = [];
      const segments = [];
      for (let index = 0; index < days.length; index += 1) {
        const row = days[index];
        if (!Number.isFinite(row.delta7d)) {
          if (segment.length) segments.push(segment);
          segment = [];
          continue;
        }
        segment.push({ row, x: x(index), y: y(row.delta7d / deltaStep) });
      }
      if (segment.length) segments.push(segment);
      for (const points of segments) {
        const path = points.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
        markup += `<path class="delta-line" d="${path}"/>`;
        for (const point of points) {
          markup += `<circle class="delta-dot" cx="${point.x}" cy="${point.y}" r="3.5">` +
            `<title>${escapeHtml(`第 ${point.row.day} 天 · ${point.row.date} · 较 7 天前 ${point.row.delta7d.toFixed(1)}%`)}</title></circle>`;
        }
      }
    }
    days.forEach((row, index) => {
      if (index % stride === 0 || index === days.length - 1) {
        markup += `<text class="chart-axis" x="${x(index)}" y="${bottom + 24}" text-anchor="middle">第 ${row.day} 天</text>`;
      }
    });
    markup += "</svg>";
    $("leads-chart").innerHTML = markup;
    $("leads-legend").innerHTML =
      `<button class="legend-item legend-toggle" type="button" data-toggle="showLeads" aria-pressed="${state.showLeads}">` +
      `<i class="legend-mark bar"></i>下发线索</button>` +
      `<button class="legend-item legend-toggle" type="button" data-toggle="showDelta" aria-pressed="${state.showDelta}">` +
      `<i class="legend-mark"></i>较 7 天前变化</button>`;
    const last = rowsForPrimary().at(-1);
    $("leads-subtitle").textContent =
      `全品牌、全渠道 · 以 ${state.primary} 开放日为 D1 · X 轴覆盖已选车型最长窗口 D${days.length}（${days[0].date} 至 ${days.at(-1).date}）`;
    $("leads-note").textContent = last && days.length > last.day
      ? `第 ${last.day + 1} 天起为主车型上市后的品牌线索。`
      : "线索柱与折线共用日序；左右轴单位不同，零线对齐。";
  }

  function renderProducts() {
    const rows = VERSIONS.filter(row => row.model === state.primary).sort((a, b) => b.kept - a.kept);
    const namedRows = rows.filter(row => !["未知", "未标注", "未标明版本"].includes(shortProduct(row.product)));
    const total = namedRows.reduce((sum, row) => sum + row.kept, 0);
    const unmarked = rows.reduce((sum, row) => sum + row.kept, 0) - total;
    $("version-total").textContent = `${number(total)} 单`;
    $("products").innerHTML = namedRows.length ? namedRows.map(row => {
      const share = total ? row.kept / total : 0;
      const selected = state.product === row.product;
      return `<div class="product-row" data-selected="${selected}">` +
        `<button class="product-name" type="button" data-product="${escapeHtml(row.product)}" aria-pressed="${selected}" title="${escapeHtml(row.product)}">${escapeHtml(shortProduct(row.product))}</button>` +
        `<span class="product-track" aria-hidden="true"><span class="product-fill" style="width:${(share * 100).toFixed(2)}%"></span></span>` +
        `<strong class="product-count">${number(row.kept)}</strong><span class="product-share">${percent(share)}</span>` +
        `</div>`;
    }).join("") : '<div class="empty">当前主车型没有已标注的产品版本。</div>';
    $("version-note").textContent = `已标注合计 ${number(total)} 单${total ? "（100%）" : ""}，未标注 ${number(unmarked)} 单。`;
  }

  function renderRegions() {
    const rows = REGIONS.filter(row => row.model === state.primary && row.product === state.product)
      .sort((a, b) => b.kept - a.kept || a.region.localeCompare(b.region, "zh-CN"));
    const maxShare = Math.max(0.01, ...rows.map(row => Math.max(row.share ?? 0, row.baselineShare ?? 0)));
    const maxLqDistance = Math.max(1, ...rows.map(row => Math.abs((row.lq ?? 1) - 1)));
    $("region-count").textContent = `${rows.length} 个大区`;
    $("regions-subtitle").innerHTML = state.product
      ? `<button class="text-button" type="button" id="clear-product">返回全部版本</button>　·　${escapeHtml(shortProduct(state.product))}　·　LQ = 大区留存占比 ÷ 品牌基准占比。`
      : "LQ = 大区留存占比 ÷ 预售前 90 天该大区的品牌锁单占比。";
    if (!rows.length) {
      $("regions").innerHTML = '<div class="empty">当前选择下无大区留存记录。</div>';
      $("region-note").textContent = "";
      return;
    }
    const shareCell = (value, baseline = false) => value == null
      ? "—"
      : `<span class="meter-cell"><span>${percent(value)}</span><span class="meter-track"><i class="meter-fill${baseline ? " baseline" : ""}" style="width:${Math.min(100, value / maxShare * 100)}%"></i></span></span>`;
    const lqCell = value => {
      if (value == null) return "—";
      const offset = Math.max(-50, Math.min(50, (value - 1) / maxLqDistance * 50));
      const start = 50 + Math.min(0, offset);
      const width = Math.abs(offset);
      return `<span class="meter-cell"><span>${value.toFixed(2)}</span><span class="meter-track lq-track"><i class="lq-fill${offset < 0 ? " under" : ""}" style="left:${start}%;width:${width}%"></i></span></span>`;
    };
    $("regions").innerHTML = `<table><thead><tr><th>大区</th><th>留存</th><th>留存占比</th><th>品牌基准</th><th>LQ</th></tr></thead><tbody>` +
      rows.map(row => `<tr><td>${escapeHtml(row.region)}</td><td>${number(row.kept)}</td><td>${shareCell(row.share)}</td>` +
        `<td>${shareCell(row.baselineShare, true)}</td><td>${lqCell(row.lq)}</td></tr>`).join("") +
      "</tbody></table>";
    const baseline = rows[0];
    $("region-note").textContent =
      `占比两列共用刻度，LQ 条形中线为 1；高于 1 表示相较品牌基准更集中。基准期 ${baseline.baselineStart} 至 ${baseline.baselineEnd}；两侧占比均剔除虚拟及未知大区。`;
  }

  function renderProvenance() {
    const entries = Object.entries(QUERIES).flatMap(([queryId, query]) => {
      const source = query.source ?? {};
      const tables = source.tables?.join("、") ?? "未记录";
      const definitions = (source.metricDefinitions ?? []).map(item =>
        `<div class="provenance-item"><strong>${escapeHtml(item.label)}</strong>：${escapeHtml(item.definition)}</div>`
      ).join("");
      return [
        `<p class="provenance-item"><strong>${escapeHtml(source.label ?? queryId)}</strong><br>数据源：${escapeHtml(tables)}</p>`,
        definitions,
      ];
    });
    $("provenance-content").innerHTML = entries.join("");
  }

  function render() {
    renderControls();
    renderHeader();
    renderSummary();
    renderOrderChart();
    renderLeadChart();
    renderProducts();
    renderRegions();
    renderProvenance();
  }

  $("primary-select").addEventListener("change", event => {
    const next = event.target.value;
    const nextCompared = state.compared.filter(model => model !== next);
    if (state.compared.includes(next)) nextCompared.push(state.primary);
    state.primary = next;
    state.compared = nextCompared;
    state.product = null;
    render();
  });
  $("compare-options").addEventListener("change", event => {
    const input = event.target.closest("input[type=checkbox]");
    if (!input) return;
    state.compared = input.checked
      ? [...new Set([...state.compared, input.value])]
      : state.compared.filter(model => model !== input.value);
    render();
  });
  $("products").addEventListener("click", event => {
    const button = event.target.closest("button[data-product]");
    if (!button) return;
    state.product = state.product === button.dataset.product ? null : button.dataset.product;
    renderProducts();
    renderRegions();
  });
  $("regions-subtitle").addEventListener("click", event => {
    if (!event.target.closest("#clear-product")) return;
    state.product = null;
    renderProducts();
    renderRegions();
  });
  $("leads-legend").addEventListener("click", event => {
    const button = event.target.closest("button[data-toggle]");
    if (!button) return;
    state[button.dataset.toggle] = !state[button.dataset.toggle];
    renderLeadChart();
  });

  render();
})();
