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
  const LQ_DOMAIN = { min: 0.7, max: 1.3, minSample: 3 };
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
    $("hero-subtitle").textContent = `${state.primary} · 与对标车型按预售开放日对齐`;
    $("window-meta").innerHTML =
      `<span>预售 <b>${escapeHtml(first.opening.slice(0, 16))}</b></span>` +
      `<span>上市 <b>${escapeHtml(last.launch)}</b></span>` +
      `<span>快照 <b>${escapeHtml(SNAPSHOT.generatedAt.slice(0, 10))}</b></span>`;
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
    const primaryRows = rowsForPrimary();
    const compareModel = activeModels().find(model => model !== state.primary) ?? null;
    const compareRows = compareModel
      ? DAILY.filter(row => row.model === compareModel).sort((a, b) => a.day - b.day)
      : [];
    const primaryLast = primaryRows.at(-1);
    const compareLast = compareRows.at(-1);
    const sameDay = primaryLast && compareLast ? Math.min(primaryLast.day, compareLast.day) : null;
    const primaryAtSame = sameDay == null ? null : primaryRows.find(row => row.day === sameDay);
    const compareAtSame = sameDay == null ? null : compareRows.find(row => row.day === sameDay);
    const compareBlock = field => {
      if (!primaryAtSame || !compareAtSame) {
        return `<div class="summary-compare is-empty"><span>未选择对标</span></div>`;
      }
      const current = primaryAtSame[field];
      const other = compareAtSame[field];
      if (!Number.isFinite(current) || !Number.isFinite(other)) {
        return `<div class="summary-compare is-empty"><span>暂无对标</span></div>`;
      }
      const delta = current - other;
      const percent = other ? delta / other * 100 : null;
      const tone = delta > 0 ? "up" : delta < 0 ? "down" : "flat";
      return `<div class="summary-compare">` +
        `<span class="compare-head">${escapeHtml(compareModel)} · 同日 D${sameDay}</span>` +
        `<span class="compare-value">${number(other)}</span>` +
        `<span class="compare-delta ${tone}">${delta > 0 ? "+" : ""}${number(delta)}` +
        `${percent == null ? "" : `（${percent > 0 ? "+" : ""}${percent.toFixed(1)}%）`}</span>` +
        `</div>`;
    };
    const cards = [
      { label: "累计小订", value: primary?.total, unit: "单", tone: false, field: "total" },
      { label: "累计留存", value: primary?.kept, unit: "单", tone: true, field: "kept" },
    ];
    $("summary").innerHTML = cards.map(card => {
      const sameNote = primaryLast && sameDay != null && primaryLast.day !== sameDay && primaryAtSame
        ? `<div class="summary-same">同日 D${sameDay} · ${number(primaryAtSame[card.field])} ${card.unit}</div>`
        : "";
      return `<article class="summary-card${card.tone ? " is-primary" : ""}">` +
        `<div class="summary-main"><div class="summary-label">${card.label}</div>` +
        `<div class="summary-value">${number(card.value)}<small>${card.unit}</small></div>${sameNote}</div>` +
        compareBlock(card.field) +
        `</article>`;
    }).join("");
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
    const lastPrimaryRow = primaryRows.at(-1);
    const lastPrimaryIndex = lastPrimaryRow ? dayNumbers.indexOf(lastPrimaryRow.day) : -1;
    const dayStep = dayNumbers.length > 1 ? plotWidth / (dayNumbers.length - 1) : 0;
    const launchX = lastPrimaryIndex >= 0 ? x(lastPrimaryIndex) + dayStep / 2 : null;
    const showLaunch = launchX != null && lastPrimaryRow.day + 1 <= maxDay;
    if (showLaunch) {
      markup += `<rect class="launch-band" x="${launchX}" y="${plotTop}" width="${Math.max(0, width - right - launchX)}" height="${plotHeight}"/>`;
    }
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
    if (showLaunch) {
      markup += `<line class="launch-line" x1="${launchX}" y1="${plotTop}" x2="${launchX}" y2="${plotBottom}"/>`;
      markup += `<text class="launch-label" x="${launchX + 6}" y="${plotTop - 6}">上市 ${escapeHtml(lastPrimaryRow.launch)}</text>`;
    }
    for (const row of primaryRows) {
      const y = netY(row.net ?? 0);
      const index = dayNumbers.indexOf(row.day);
      markup += `<rect class="net-bar" x="${x(index) - barWidth / 2}" y="${y}" width="${barWidth}" ` +
        `height="${Math.max(0, plotBottom - y)}" rx="3"><title>${escapeHtml(`第 ${row.day} 天 · ${row.date} · 每日净增 ${number(row.net)} 单`)}</title></rect>`;
    }
    const endPoints = [];
    for (const model of models) {
      const points = dayNumbers.map((day, index) => {
        const row = byModelDay.get(`${model}:${day}`);
        return row ? { row, x: x(index), y: retainedY(row.kept) } : null;
      }).filter(Boolean);
      if (!points.length) continue;
      const lastPoint = points.at(-1);
      const path = points.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
      const color = COLORS[model] ?? "#919C9C";
      markup += `<path class="line-series" d="${path}" stroke="${color}"/>`;
      for (const point of points) {
        const radius = point === lastPoint ? 4.5 : 3.5;
        markup += `<circle class="line-dot" cx="${point.x}" cy="${point.y}" r="${radius}" fill="${color}">` +
          `<title>${escapeHtml(`${model} · 第 ${point.row.day} 天 · 累计留存 ${number(point.row.kept)} 单`)}</title></circle>`;
      }
      endPoints.push({ model, row: lastPoint.row, x: lastPoint.x, y: lastPoint.y, color });
    }
    const endLabels = endPoints.map(point => {
      const nearRight = point.x > width - right - 74;
      const otherYs = models
        .filter(other => other !== point.model)
        .map(other => byModelDay.get(`${other}:${point.row.day}`))
        .filter(Boolean)
        .map(row => retainedY(row.kept));
      const anchor = nearRight ? "end" : "start";
      const textX = point.x + (nearRight ? -10 : 10);
      const above = point.y - 10;
      const collides = otherYs.some(otherY => Math.abs(otherY - above) < 15);
      const textY = above < plotTop + 12 || collides ? point.y + 24 : above;
      return { ...point, anchor, textX, textY };
    });
    for (const label of endLabels) {
      markup += `<text class="chart-end-label" x="${label.textX}" y="${label.textY}" text-anchor="${label.anchor}" fill="${label.color}">${number(label.row.kept)}</text>`;
    }
    const lastPrimary = primaryRows.at(-1);
    if (lastPrimary) {
      const barTop = netY(lastPrimary.net ?? 0);
      const barHeight = Math.max(0, plotBottom - barTop);
      const barX = x(dayNumbers.indexOf(lastPrimary.day));
      const labelY = barTop - 7;
      const collides = endLabels.some(label => Math.abs(label.textX - barX) < 42 && Math.abs(label.textY - labelY) < 15);
      if (collides && barHeight >= 46) {
        markup += `<text class="chart-end-label inside" x="${barX}" y="${barTop + 14}" text-anchor="middle" fill="#fff">${number(lastPrimary.net)}</text>`;
      } else {
        const nearRight = barX > width - right - 26;
        markup += `<text class="chart-end-label" x="${nearRight ? barX - barWidth / 2 - 2 : barX}" y="${labelY}" text-anchor="${nearRight ? "end" : "middle"}" fill="#B25B38">${number(lastPrimary.net)}</text>`;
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
    const height = 236;
    const left = 78;
    const right = 78;
    const top = 28;
    const bottom = 186;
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
    $("version-note").textContent = namedRows.length
      ? "占比按已标注版本的留存订单计算；未标注订单不参与版本结构。"
      : "";
    const covered = total + unmarked;
    const namedShare = covered ? total / covered : 0;
    $("version-coverage").innerHTML = covered
      ? `<div class="coverage-head"><span>留存订单版本标注覆盖</span><strong>${percent(namedShare)}</strong></div>` +
        `<div class="coverage-bar"><i class="named" style="width:${(namedShare * 100).toFixed(2)}%"></i>` +
        `<i class="unnamed" style="width:${((1 - namedShare) * 100).toFixed(2)}%"></i></div>` +
        `<div class="coverage-legend"><span><i class="dot named"></i>已标注 ${number(total)} 单</span>` +
        `<span><i class="dot unnamed"></i>未标注 ${number(unmarked)} 单</span></div>`
      : "";
  }

  function renderRegions() {
    const rows = REGIONS.filter(row => row.model === state.primary && row.product === state.product && row.lq != null)
      .sort((a, b) => b.lq - a.lq || (b.kept ?? 0) - (a.kept ?? 0));
    $("region-count").textContent = `${rows.length} 个大区`;
    $("regions-subtitle").innerHTML = state.product
      ? `<button class="text-button" type="button" id="clear-product">返回全部版本</button>　·　${escapeHtml(shortProduct(state.product))}　·　LQ = 大区留存占比 ÷ 品牌基准占比。`
      : "LQ = 大区留存占比 ÷ 预售前 90 天该大区的品牌锁单占比。";
    if (!rows.length) {
      $("regions").innerHTML = '<div class="empty">当前选择下无大区留存记录。</div>';
      $("region-note").textContent = "";
      return;
    }
    const lqPercent = value =>
      Math.max(0, Math.min(100, (value - LQ_DOMAIN.min) / (LQ_DOMAIN.max - LQ_DOMAIN.min) * 100));
    const axis = `<div class="region-axis" aria-hidden="true"><span></span><span class="region-axis-track">` +
      [0.8, 1, 1.2].map(tick => `<i style="left:${lqPercent(tick).toFixed(2)}%">${tick.toFixed(1)}</i>`).join("") +
      `</span><span></span></div>`;
    const rowMarkup = row => {
      const sample = !row.kept ? "zero" : row.kept < LQ_DOMAIN.minSample ? "low" : "ok";
      const usable = row.lq != null && row.kept > 0;
      const position = usable ? lqPercent(row.lq) : 50;
      const bar = usable
        ? `<i class="lq-bar-fill${row.lq < 1 ? " under" : ""}${sample === "low" ? " low" : ""}" ` +
          `style="left:${Math.min(50, position).toFixed(2)}%;width:${Math.abs(position - 50).toFixed(2)}%"></i>`
        : "";
      const overflow = usable && (row.lq < LQ_DOMAIN.min || row.lq > LQ_DOMAIN.max)
        ? `<span class="region-overflow">${row.lq > LQ_DOMAIN.max ? "▲" : "▼"}</span>`
        : "";
      const value = usable ? `${row.lq.toFixed(2)}${overflow}` : "—";
      const title = `${row.region} · 留存 ${number(row.kept)} 单 · LQ ${row.lq == null ? "—" : row.lq.toFixed(2)}` +
        `${sample === "low" ? "（样本不足）" : ""}`;
      return `<div class="region-row" data-sample="${sample}" title="${escapeHtml(title)}">` +
        `<span class="region-name">${escapeHtml(row.region)}<span class="region-kept">${number(row.kept)} 单</span></span>` +
        `<span class="lq-bar">${bar}</span>` +
        `<span class="lq-value">${value}</span></div>`;
    };
    const columns = rows.length > 6
      ? [rows.slice(0, Math.ceil(rows.length / 2)), rows.slice(Math.ceil(rows.length / 2))]
      : [rows];
    $("regions").classList.toggle("is-single", columns.length === 1);
    $("regions").innerHTML = columns.map(column =>
      `<div class="lq-column">${axis}<div class="region-list">${column.map(rowMarkup).join("")}</div></div>`
    ).join("");
    const baseline = rows[0];
    $("region-note").textContent =
      `条形以 1 为中点，刻度范围 ${LQ_DOMAIN.min.toFixed(1)}–${LQ_DOMAIN.max.toFixed(1)}；` +
      `超出范围的数值以 ▲/▼ 标注并截断条形。留存少于 ${LQ_DOMAIN.minSample} 单的大区样本不足，以灰色显示。` +
      `基准期 ${baseline.baselineStart} 至 ${baseline.baselineEnd}；虚拟及未知大区不计入 LQ。`;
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
