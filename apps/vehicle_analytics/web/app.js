(function () {
  "use strict";

  var DATA = window.__VEHICLE_ANALYTICS__;
  if (!DATA || !DATA.scopes) return;

  var META = DATA.meta;
  var MONTHS = META.months;
  var nf = new Intl.NumberFormat("zh-CN");

  var state = {
    start: META.default.start,
    end: META.default.end,
    seriesKey: META.default.series,
    orderKey: META.default.order,
    selection: null
  };

  function $(id) { return document.getElementById(id); }
  function fmt(value) { return nf.format(value); }

  function pct(value) {
    if (value > 0 && value < 0.05) return "<0.1%";
    return value.toFixed(1) + "%";
  }

  function pctValue(part, total) { return total ? (part / total) * 100 : 0; }

  function esc(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function scopeOf(seriesKey, orderKey) {
    return DATA.scopes[seriesKey + ":" + orderKey] || null;
  }

  function rangeMonths() {
    var i = MONTHS.indexOf(state.start);
    var j = MONTHS.indexOf(state.end);
    if (i < 0) i = 0;
    if (j < 0) j = MONTHS.length - 1;
    if (i > j) { var swap = i; i = j; j = swap; }
    return MONTHS.slice(i, j + 1);
  }

  function monthLabel(month) { return META.month_labels[month] || month; }

  function rangeLabel() {
    return state.start === state.end
      ? monthLabel(state.start)
      : monthLabel(state.start) + " ~ " + monthLabel(state.end);
  }

  function seriesLabel() {
    var option = (DATA.series_options || []).filter(function (item) {
      return item.key === state.seriesKey;
    })[0];
    return option ? option.label : state.seriesKey;
  }

  function modeLabel() {
    var option = (DATA.order_options || []).filter(function (item) {
      return item.key === state.orderKey;
    })[0];
    return option ? option.label : state.orderKey;
  }

  function scopeTotal(seriesKey, orderKey, months) {
    var scope = scopeOf(seriesKey, orderKey);
    if (!scope) return 0;
    return months.reduce(function (sum, month) {
      return sum + (scope.totals[month] || 0);
    }, 0);
  }

  function metaTotal(key, months) {
    return months.reduce(function (sum, month) {
      return sum + (META[key][month] || 0);
    }, 0);
  }

  /* ── 按所选月份汇总 ── */
  function buildModel(seriesKey, orderKey) {
    var months = rangeMonths();
    var scope = scopeOf(seriesKey, orderKey);
    var counts = Object.create(null);
    if (scope) {
      months.forEach(function (month) {
        (scope.months[month] || []).forEach(function (row) {
          counts[row[0]] = (counts[row[0]] || 0) + row[1];
        });
      });
    }

    var products = [];
    var total = 0;
    Object.keys(counts).forEach(function (index) {
      var count = counts[index];
      if (!count) return;
      var product = DATA.catalog.products[index];
      var generation = DATA.catalog.generations[product.generation];
      products.push({
        name: product.name,
        power: product.power,
        generation: product.generation,
        family: generation.family,
        count: count
      });
      total += count;
    });

    var generationTotals = Object.create(null);
    var familyTotals = Object.create(null);
    products.forEach(function (product) {
      generationTotals[product.generation] = (generationTotals[product.generation] || 0) + product.count;
      familyTotals[product.family] = (familyTotals[product.family] || 0) + product.count;
    });

    var families = Object.keys(familyTotals).map(function (familyKey) {
      var familyMeta = DATA.catalog.families[familyKey] ||
        { key: familyKey, label: familyKey, color: "#6B7280" };
      var generationKeys = Object.keys(generationTotals).filter(function (generationKey) {
        return DATA.catalog.generations[generationKey].family === familyKey;
      });
      generationKeys.sort(function (a, b) {
        return DATA.catalog.generations[a].order - DATA.catalog.generations[b].order;
      });

      var generations = generationKeys.map(function (generationKey) {
        var generationMeta = DATA.catalog.generations[generationKey];
        var generationProducts = products.filter(function (product) {
          return product.generation === generationKey;
        }).sort(function (a, b) {
          return b.count - a.count || a.name.localeCompare(b.name, "zh-CN");
        }).map(function (product) {
          product.share = pctValue(product.count, generationTotals[generationKey]);
          return product;
        });
        return {
          key: generationKey,
          label: generationMeta.label,
          total: generationTotals[generationKey],
          share_of_family: pctValue(generationTotals[generationKey], familyTotals[familyKey]),
          share_of_scope: pctValue(generationTotals[generationKey], total),
          color: generationMeta.color,
          text_color: generationMeta.text_color,
          products: generationProducts
        };
      });

      return {
        key: familyKey,
        label: familyMeta.label,
        color: familyMeta.color,
        total: familyTotals[familyKey],
        share: pctValue(familyTotals[familyKey], total),
        generations: generations
      };
    });

    families.sort(function (a, b) {
      return b.total - a.total || a.key.localeCompare(b.key, "zh-CN");
    });

    var champion = null;
    if (families.length) {
      var topFamily = families[0];
      var topGeneration = topFamily.generations.slice().sort(function (a, b) {
        return b.total - a.total;
      })[0];
      var topProduct = topGeneration.products[0];
      champion = {
        family: topFamily.key,
        family_label: topFamily.label,
        family_total: topFamily.total,
        family_share: topFamily.share,
        generation: topGeneration.key,
        generation_label: topGeneration.label,
        generation_total: topGeneration.total,
        generation_share: topGeneration.share_of_family,
        product: topProduct.name,
        product_total: topProduct.count,
        product_share: topProduct.share
      };
    }

    var generationCount = families.reduce(function (sum, family) {
      return sum + family.generations.length;
    }, 0);

    return {
      months: months,
      total: total,
      families: families,
      champion: champion,
      onSale: {
        families: families.length,
        generations: generationCount,
        products: products.length
      }
    };
  }

  function ensureSelection(model) {
    var family = null;
    if (state.selection) {
      family = model.families.filter(function (item) {
        return item.key === state.selection.family;
      })[0];
    }
    var generation = family && family.generations.filter(function (item) {
      return item.key === state.selection.generation;
    })[0];
    if (!family || !generation) {
      state.selection = model.champion
        ? { family: model.champion.family, generation: model.champion.generation }
        : null;
    }
  }

  /* ── Header / filter hint ── */
  function renderHeader() {
    $("header-meta").textContent = "mashang | " + META.built_at.slice(0, 10);
    $("hero-sub").textContent =
      rangeLabel() + " · " + seriesLabel() + " · " + modeLabel() +
      "口径 · 锁单（剔除测试单 " + fmt(metaTotal("excluded_test_orders_by_month", rangeMonths())) + " 单）";
    var hint = rangeMonths().length + " 个月";
    if (state.end > META.latest_complete_month) hint += " · 含未完整月";
    $("range-hint").textContent = hint;
  }

  /* ── Meta strip ── */
  function renderMeta(model) {
    var months = rangeMonths();
    var fullTotal = scopeTotal(state.seriesKey, "full", months);
    var retailTotal = scopeTotal(state.seriesKey, "retail", months);
    var allModels = metaTotal("all_models_by_month", months);
    var pills = [
      ["统计窗口", state.start + " ~ " + state.end],
      ["全部车型锁单", fmt(allModels) + " 单"],
      ["剔除测试单", fmt(metaTotal("excluded_test_orders_by_month", months)) + " 单"],
      ["当前范围", seriesLabel() + " " + fmt(model.total) + " 单（占 " +
        pct(pctValue(model.total, allModels)) + "）", true]
    ];
    var nonRetail = Math.max(fullTotal - retailTotal, 0);
    if (nonRetail > 0) {
      pills.push([
        state.orderKey === "retail" ? "已剔除非零售" : "含非零售",
        fmt(nonRetail) + " 单"
      ]);
    }
    $("meta-strip").innerHTML = pills.map(function (pill) {
      return '<span class="meta-pill' + (pill[2] ? " is-accent" : "") + '">' +
        esc(pill[0]) + " <b>" + esc(pill[1]) + "</b></span>";
    }).join("");
  }

  /* ── KPI cards ── */
  function renderCards(model) {
    var onSale = model.onSale;
    var champion = model.champion;
    var html = '<article class="kpi">' +
      '<div class="kpi-head"><span class="kpi-label">在售车型数</span>' +
      '<span class="tag">' + esc(modeLabel()) + "口径</span></div>" +
      '<div class="kpi-value">' + fmt(onSale.families) + '<span class="kpi-unit">款</span></div>' +
      '<div class="kpi-note">覆盖 ' + fmt(onSale.generations) + " 个代际 · " +
      fmt(onSale.products) + " 个配置车型</div>" +
      '<div class="kpi-sub">统计口径：统计窗口内产生锁单的车系；配置车型按 product_name 去重</div></article>';

    if (champion) {
      html += '<article class="kpi kpi-champion">' +
        '<div class="kpi-head"><span class="kpi-label">销量冠军</span>' +
        '<span class="tag">' + esc(modeLabel()) + "口径</span></div>" +
        '<div class="kpi-value kpi-value-name">' + esc(champion.family_label) + "</div>" +
        '<div class="kpi-note"><strong>' + fmt(champion.family_total) +
        "</strong> 单 · 占当前范围 " + pct(champion.family_share) + "</div>" +
        '<div class="kpi-sub">主力代际 <b>' + esc(champion.generation_label) + " " +
        fmt(champion.generation_total) + "</b> 单（占该车系 " + pct(champion.generation_share) +
        "）· 核心配置 <b>" + esc(champion.product) + " " + fmt(champion.product_total) +
        "</b> 单</div></article>";
    } else {
      html += '<article class="kpi kpi-champion">' +
        '<div class="kpi-head"><span class="kpi-label">销量冠军</span>' +
        '<span class="tag">' + esc(modeLabel()) + "口径</span></div>" +
        '<div class="kpi-value kpi-value-name">—</div>' +
        '<div class="kpi-note">当前范围与口径下无锁单</div>' +
        '<div class="kpi-sub">可扩大统计窗口或切换到「全量」再看看</div></article>';
    }
    $("kpi-grid").innerHTML = html;
  }

  /* ── Stacked bar chart ── */
  function niceTicks(max, count) {
    if (!(max > 0)) return { max: 1, values: [0, 1] };
    var rawStep = max / count;
    var magnitude = Math.pow(10, Math.floor(Math.log(rawStep) / Math.LN10));
    var normalized = rawStep / magnitude;
    var step = (normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 2.5 ? 2.5 : normalized <= 5 ? 5 : 10) * magnitude;
    var top = Math.ceil(max / step) * step;
    var values = [];
    for (var value = 0; value <= top + step * 0.001; value += step) values.push(value);
    return { max: top, values: values };
  }

  function renderEmptyChart(message) {
    var svg = $("stack-chart");
    svg.setAttribute("viewBox", "0 0 600 180");
    svg.innerHTML = '<text x="300" y="94" text-anchor="middle" fill="#6B7280" font-size="13">' +
      esc(message) + "</text>";
    svg.classList.remove("is-filtered");
    $("chart-note").textContent = "";
  }

  function renderStackChart(model) {
    var families = model.families;
    if (!families.length) {
      renderEmptyChart("当前范围与「" + modeLabel() + "」口径下无锁单");
      return;
    }

    var svg = $("stack-chart");
    var wrap = $("chart-wrap");
    var width = Math.max(wrap.clientWidth || 900, 320);
    var height = 380;
    var margin = { top: 30, right: 18, bottom: 56, left: 62 };
    var plotW = width - margin.left - margin.right;
    var plotH = height - margin.top - margin.bottom;
    var selection = state.selection;

    var maxTotal = Math.max.apply(null, families.map(function (family) { return family.total; }));
    var ticks = niceTicks(maxTotal, 4);
    var scaleY = function (value) {
      return margin.top + plotH - (value / ticks.max) * plotH;
    };
    var band = plotW / Math.max(families.length, 1);
    var barW = Math.min(104, band * 0.52);
    var parts = [];

    parts.push('<text x="0" y="12" fill="#6B7280" font-size="11">锁单数（单）</text>');

    ticks.values.forEach(function (value) {
      var y = scaleY(value);
      parts.push('<g class="axis">' +
        '<line x1="' + margin.left + '" y1="' + y + '" x2="' + (width - margin.right) + '" y2="' + y + '"/>' +
        '<text x="' + (margin.left - 10) + '" y="' + (y + 4) + '" text-anchor="end">' +
        fmt(value) + "</text></g>");
    });

    families.forEach(function (family, index) {
      var cx = margin.left + band * index + band / 2;
      var left = cx - barW / 2;
      var acc = 0;
      family.generations.forEach(function (generation) {
        var yBottom = scaleY(acc);
        var yTop = scaleY(acc + generation.total);
        var h = Math.max(yBottom - yTop, 3);
        var selected = !!selection && selection.family === family.key &&
          selection.generation === generation.key;
        var label = "";
        if (h >= 32 && barW >= 78) {
          label = '<text x="' + cx + '" y="' + (yTop + h / 2 - 3) + '" text-anchor="middle" fill="' +
            generation.text_color + '">' + esc(generation.label) + "</text>" +
            '<text x="' + cx + '" y="' + (yTop + h / 2 + 13) + '" text-anchor="middle" fill="' +
            generation.text_color + '" opacity=".82">' + fmt(generation.total) + "</text>";
        } else if (h >= 16 && barW >= 56) {
          label = '<text x="' + cx + '" y="' + (yTop + h / 2 + 4) + '" text-anchor="middle" fill="' +
            generation.text_color + '">' + esc(generation.label) + "</text>";
        }
        var aria = family.label + " " + generation.label + "，" + fmt(generation.total) +
          " 单，点击查看分车型结构";
        parts.push('<g class="segment" data-family="' + esc(family.key) + '" data-generation="' +
          esc(generation.key) + '" tabindex="0" role="button" aria-pressed="' + selected +
          '" aria-label="' + esc(aria) + '">' +
          '<rect x="' + left + '" y="' + yTop + '" width="' + barW + '" height="' + h +
          '" rx="2" fill="' + generation.color + '" stroke="#FFFFFF" stroke-width="1"/>' +
          label + "</g>");
        acc += generation.total;
      });

      parts.push('<text class="family-label" x="' + cx + '" y="' + (height - 32) +
        '" text-anchor="middle">' + esc(family.label) + "</text>");
      parts.push('<text class="family-total" x="' + cx + '" y="' + (height - 15) +
        '" text-anchor="middle">' + fmt(family.total) + " 单</text>");
    });

    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("role", "group");
    svg.setAttribute("aria-label", rangeLabel() + " · " + seriesLabel() + "：" + modeLabel() +
      "口径下车型按代际堆叠的锁单对比，共 " + families.length + " 个车系");
    svg.innerHTML = parts.join("");
    svg.classList.toggle("is-filtered", !!selection);

    $("chart-note").textContent = "共 " + families.length + " 个车系 · " +
      model.onSale.generations + " 个在售代际 · " + modeLabel() + "口径 · " +
      model.months.length + " 个月 · 点击色块切换下方分车型结构。";
  }

  function selectGeneration(familyKey, generationKey) {
    state.selection = { family: familyKey, generation: generationKey };
    var model = buildModel(state.seriesKey, state.orderKey);
    renderStackChart(model);
    renderProducts(model);
  }

  /* ── Tooltip ── */
  function lookupSegment(model, familyKey, generationKey) {
    var family = model.families.filter(function (item) { return item.key === familyKey; })[0];
    if (!family) return null;
    var generation = family.generations.filter(function (item) {
      return item.key === generationKey;
    })[0];
    return generation ? { family: family, generation: generation } : null;
  }

  function showTooltip(segment, x, y) {
    var model = buildModel(state.seriesKey, state.orderKey);
    var hit = lookupSegment(model, segment.dataset.family, segment.dataset.generation);
    if (!hit) return;
    var generation = hit.generation;
    var powerTotals = generation.products.reduce(function (acc, product) {
      acc[product.power] = (acc[product.power] || 0) + product.count;
      return acc;
    }, {});
    var powerSummary = Object.keys(powerTotals).map(function (power) {
      return esc(power) + " " + fmt(powerTotals[power]);
    }).join(" · ");
    var tooltip = $("tooltip");
    tooltip.innerHTML = "<b>" + esc(hit.family.label) + " · " + esc(generation.label) + "</b><br>" +
      "<b>" + fmt(generation.total) + "</b> 单 · 占 " + esc(hit.family.label) + " " +
      pct(generation.share_of_family) + " · 占当前范围 " + pct(generation.share_of_scope) +
      '<br><span class="tooltip-dim">' + generation.products.length + " 个配置车型 · " +
      powerSummary + "</span><br><span class=\"tooltip-dim\">点击查看分车型结构</span>";
    tooltip.hidden = false;
    var rect = tooltip.getBoundingClientRect();
    var left = x + 16;
    var top = y + 18;
    if (left + rect.width > window.innerWidth - 12) left = x - rect.width - 16;
    if (top + rect.height > window.innerHeight - 12) top = y - rect.height - 16;
    tooltip.style.left = Math.max(12, left) + "px";
    tooltip.style.top = Math.max(12, top) + "px";
  }

  function hideTooltip() { $("tooltip").hidden = true; }

  /* ── Product bars ── */
  function renderProducts(model) {
    var selection = state.selection;
    if (!selection) {
      $("products-title").textContent = "分车型结构";
      $("products-sub").textContent = "当前范围与「" + modeLabel() + "」口径下无锁单";
      $("products-badge").textContent = modeLabel() + "口径";
      $("product-list").innerHTML = '<p class="empty-note">可扩大统计窗口或切换到「全量」再看看</p>';
      return;
    }

    var family = model.families.filter(function (item) { return item.key === selection.family; })[0];
    var generation = family.generations.filter(function (item) {
      return item.key === selection.generation;
    })[0];

    $("products-title").textContent = family.label + " · " + generation.label + " 分车型结构";
    $("products-sub").textContent = fmt(generation.total) + " 单 · 占 " + family.label + " " +
      pct(generation.share_of_family) + " · 占当前范围 " + pct(generation.share_of_scope) +
      " · " + generation.products.length + " 个配置车型";
    $("products-badge").textContent = modeLabel() + "口径";

    $("product-list").innerHTML = generation.products.map(function (product) {
      var color = (DATA.power_colors && DATA.power_colors[product.power]) || "#6B7280";
      return '<div class="product-row">' +
        '<div class="product-name"><span>' + esc(product.name) + "</span>" +
        '<span class="power-chip" style="color:' + color + '">' + esc(product.power) + "</span></div>" +
        '<div class="product-track"><div class="product-bar" style="width:' +
        Math.max(product.share, 0.8) + "%;background:" + color + '"></div></div>' +
        '<div class="product-count">' + fmt(product.count) + "</div>" +
        '<div class="product-share">' + pct(product.share) + "</div></div>";
    }).join("") || '<p class="empty-note">该代际当前窗口内无锁单</p>';
  }

  /* ── Scope card ── */
  function breakdownText(seriesKey, months) {
    var byMonth = (DATA.order_types_by_series || {})[seriesKey] || {};
    var totals = {};
    months.forEach(function (month) {
      Object.keys(byMonth[month] || {}).forEach(function (orderType) {
        totals[orderType] = (totals[orderType] || 0) + byMonth[month][orderType];
      });
    });
    return Object.keys(totals)
      .filter(function (orderType) { return orderType !== META.retail_order_type; })
      .sort(function (a, b) { return totals[b] - totals[a] || a.localeCompare(b, "zh-CN"); })
      .map(function (orderType) {
        return esc(orderType) + " " + fmt(totals[orderType]);
      }).join(" · ");
  }

  function renderScopeCard(model) {
    var months = rangeMonths();
    var nonRetail = Math.max(
      scopeTotal(state.seriesKey, "full", months) - scopeTotal(state.seriesKey, "retail", months),
      0
    );
    var modeText = modeLabel() + "：" + (
      (DATA.order_options || []).filter(function (item) {
        return item.key === state.orderKey;
      })[0] || {}
    ).description;
    if (nonRetail > 0) {
      modeText += (state.orderKey === "retail" ? "；已剔除非零售 " : "；其中非零售 ") +
        fmt(nonRetail) + " 单（" + breakdownText(state.seriesKey, months) + "）";
    }
    var seriesDescription = (
      (DATA.series_options || []).filter(function (item) {
        return item.key === state.seriesKey;
      })[0] || {}
    ).description || "";
    var unclassified = metaTotal("unclassified_by_month", months);
    var items = [
      ["数据来源", META.source],
      ["时间窗口", state.start + " 至 " + state.end + "（" + months.length + " 个自然月）"],
      ["锁单口径", META.metric],
      ["订单类型口径", modeText],
      ["测试单", "按共享 flag_test_orders 规则剔除 " +
        fmt(metaTotal("excluded_test_orders_by_month", months)) + " 单"],
      ["代际归因", "knowledge/rules/business_definition.json 的 series_group_logic；动力按 product_version_series 解析"],
      ["当前范围", seriesDescription + "，共 " + fmt(model.total) + " 单"],
      ["生成时间", META.built_at]
    ];
    if (unclassified > 0) {
      items.push(["未归类订单", fmt(unclassified) + " 单（未纳入「其他」分组）"]);
    }
    $("scope-card").innerHTML = items.map(function (item) {
      return "<div><b>" + esc(item[0]) + "：</b>" + esc(item[1]) + "</div>";
    }).join("");
  }

  /* ── Toggles ── */
  function toggleMarkup(options, activeKey) {
    return options.map(function (option) {
      return '<button type="button" data-key="' + esc(option.key) + '" aria-pressed="' +
        (option.key === activeKey) + '" title="' + esc(option.description || "") + '">' +
        esc(option.label) + "</button>";
    }).join("");
  }

  function syncToggles() {
    Array.prototype.forEach.call(
      $("series-toggle").querySelectorAll("button[data-key]"),
      function (button) {
        button.setAttribute("aria-pressed", String(button.dataset.key === state.seriesKey));
      }
    );
    Array.prototype.forEach.call(
      $("order-toggle").querySelectorAll("button[data-key]"),
      function (button) {
        button.setAttribute("aria-pressed", String(button.dataset.key === state.orderKey));
      }
    );
  }

  function initToggles() {
    $("series-toggle").innerHTML = toggleMarkup(DATA.series_options || [], state.seriesKey);
    $("order-toggle").innerHTML = toggleMarkup(DATA.order_options || [], state.orderKey);

    $("series-toggle").addEventListener("click", function (event) {
      var button = event.target.closest("button[data-key]");
      if (!button || button.dataset.key === state.seriesKey) return;
      state.seriesKey = button.dataset.key;
      syncToggles();
      renderAll();
    });
    $("order-toggle").addEventListener("click", function (event) {
      var button = event.target.closest("button[data-key]");
      if (!button || button.dataset.key === state.orderKey) return;
      state.orderKey = button.dataset.key;
      syncToggles();
      renderAll();
    });
  }

  /* ── Month range ── */
  function presetRange(kind) {
    var end = META.latest_complete_month;
    var endIndex = MONTHS.indexOf(end);
    var start;
    if (kind === "3m") start = MONTHS[Math.max(0, endIndex - 2)];
    else if (kind === "6m") start = MONTHS[Math.max(0, endIndex - 5)];
    else if (kind === "ytd") {
      start = end.slice(0, 4) + "-01";
      if (MONTHS.indexOf(start) < 0) start = MONTHS[0];
    } else start = MONTHS[0];
    return { start: start, end: end };
  }

  function syncPresets() {
    Array.prototype.forEach.call(
      $("preset-group").querySelectorAll("button[data-preset]"),
      function (button) {
        var range = presetRange(button.dataset.preset);
        button.setAttribute(
          "aria-pressed",
          String(range.start === state.start && range.end === state.end)
        );
      }
    );
  }

  function initRange() {
    var startInput = $("range-start");
    var endInput = $("range-end");
    startInput.min = endInput.min = META.available_start;
    startInput.max = endInput.max = META.available_end;
    startInput.value = state.start;
    endInput.value = state.end;

    function commit() {
      var start = startInput.value;
      var end = endInput.value;
      if (!start || !end) return;
      if (start > end) {
        if (document.activeElement === startInput) {
          end = start;
          endInput.value = end;
        } else {
          start = end;
          startInput.value = start;
        }
      }
      if (start < META.available_start) { start = META.available_start; startInput.value = start; }
      if (end > META.available_end) { end = META.available_end; endInput.value = end; }
      if (start === state.start && end === state.end) return;
      state.start = start;
      state.end = end;
      state.selection = null;
      syncPresets();
      renderAll();
    }

    startInput.addEventListener("change", commit);
    endInput.addEventListener("change", commit);

    $("preset-group").addEventListener("click", function (event) {
      var button = event.target.closest("button[data-preset]");
      if (!button) return;
      var range = presetRange(button.dataset.preset);
      state.start = range.start;
      state.end = range.end;
      state.selection = null;
      startInput.value = range.start;
      endInput.value = range.end;
      syncPresets();
      renderAll();
    });
  }

  /* ── Chart events ── */
  function initChartEvents() {
    var svg = $("stack-chart");
    svg.addEventListener("click", function (event) {
      var segment = event.target.closest(".segment");
      if (!segment) return;
      selectGeneration(segment.dataset.family, segment.dataset.generation);
    });
    svg.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      var segment = event.target.closest(".segment");
      if (!segment) return;
      event.preventDefault();
      selectGeneration(segment.dataset.family, segment.dataset.generation);
    });
    svg.addEventListener("pointermove", function (event) {
      var segment = event.target.closest(".segment");
      if (!segment) { hideTooltip(); return; }
      showTooltip(segment, event.clientX, event.clientY);
    });
    svg.addEventListener("pointerleave", hideTooltip);
    window.addEventListener("scroll", hideTooltip, { passive: true });
  }

  var resizeTimer = null;
  window.addEventListener("resize", function () {
    hideTooltip();
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      renderStackChart(buildModel(state.seriesKey, state.orderKey));
    }, 120);
  });

  function renderAll() {
    var model = buildModel(state.seriesKey, state.orderKey);
    ensureSelection(model);
    renderHeader();
    renderMeta(model);
    renderCards(model);
    renderStackChart(model);
    renderProducts(model);
    renderScopeCard(model);
  }

  initRange();
  initToggles();
  initChartEvents();
  syncToggles();
  syncPresets();
  renderAll();
})();
