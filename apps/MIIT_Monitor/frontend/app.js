const $ = (selector) => document.querySelector(selector);
const view = $("#view");
const notice = $("#notice");
const sourceNote = $("#source-note");
const coverage = $("#coverage");
const number = new Intl.NumberFormat("zh-CN");
const timeFormat = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short",
});
const stages = { proposed: "公示", confirmed: "正式" };
const ENERGY_TYPES = [
  "纯电动", "插电式混合动力", "插电式增程混合动力", "混合动力(HEV)", "汽油",
];

let sources = {};
let pending;

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value != null) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function option(label, value) {
  return new Option(label, value);
}

async function get(path, signal) {
  const staticMode = document.documentElement.dataset.dataMode === "static";
  let requestPath = path;
  if (staticMode) {
    if (path === "/api/v1/status") requestPath = "./data/status.json";
    else if (path === "/api/v1/miit") requestPath = "./data/miit.json";
  }
  const response = await fetch(requestPath, { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function miitPhotoUrl(photoId) {
  return document.documentElement.dataset.dataMode === "static"
    ? `./data/miit_photos/${photoId}.webp`
    : `/api/v1/miit/photos/${photoId}`;
}

function makeTable(headers, rows, numericColumns = []) {
  const container = node("div", null, "table-scroll");
  if (headers.length > 4) {
    container.tabIndex = 0;
    container.setAttribute("role", "region");
    container.setAttribute("aria-label", "横向滚动表格");
  }
  const table = node("table");
  const header = table.createTHead().insertRow();
  headers.forEach((label, index) => {
    const cell = node("th", label, numericColumns.includes(index) ? "num" : null);
    cell.scope = "col";
    header.append(cell);
  });
  const body = table.createTBody();
  rows.forEach((values) => {
    const row = body.insertRow();
    values.forEach((value, index) => {
      const cell = row.insertCell();
      if (numericColumns.includes(index)) cell.className = "num";
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value;
    });
  });
  container.append(table);
  return container;
}

function panel(title, hint) {
  const section = node("section", null, "panel");
  const heading = node("div", null, "panel-head");
  const copy = node("div");
  copy.append(node("h2", title));
  if (hint) copy.append(node("p", hint, "hint"));
  heading.append(copy);
  section.append(heading);
  return { section, heading };
}

function detailLink(raw, code) {
  try {
    const url = new URL(raw);
    const hosts = ["miit.gov.cn", "miit-eidc.org.cn"];
    if (url.protocol === "https:" && hosts.some(host => url.hostname === host || url.hostname.endsWith(`.${host}`))) {
      const link = node("a", code);
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      return link;
    }
  } catch {
    // Some historical rows have no detail URL.
  }
  return node("span", code);
}

function renderMiit({ data }) {
  const { section } = panel(
    "拟上市车型 × TIPMIX 参照",
    "按车型归组查看 MIIT 申报记录，并在精确匹配时呈现 TIPMIX 销量数据",
  );
  const filters = node("div", null, "filters");
  const search = node("input");
  search.type = "search";
  search.placeholder = "车型、型号或车系";
  const stage = node("select");
  stage.append(option("全部阶段", ""), ...Object.entries(stages).map(([key, value]) => option(value, key)));
  const batch = node("select");
  batch.append(option("全部批次", ""), ...[...new Set(data.map(row => row.batch_no))]
    .sort((a, b) => Number(b) - Number(a)).map(value => option(`第 ${value} 批`, value)));
  const tipmix = node("select");
  tipmix.append(option("全部 TIPMIX 状态", ""), option("已匹配", "matched"), option("未匹配", "unmatched"));
  [["关键词", search], ["阶段", stage], ["批次", batch], ["TIPMIX 匹配", tipmix]].forEach(([label, input]) => {
    const field = node("label", label);
    field.append(input);
    filters.append(field);
  });
  const results = node("div");
  const tally = node("p", null, "hint");
  tally.setAttribute("role", "status");
  section.append(filters, tally, results);

  function renderVehicle(group) {
    const card = node("article", null, "miit-vehicle-card");
    const header = node("div", null, "miit-vehicle-head");
    const title = node("div");
    title.append(node("h3", group.name));
    title.append(node("p", `车系 · ${group.family || "—"} · ${group.records.length} 个申报条目`, "hint"));
    header.append(title);

    const counts = new Map();
    group.records.forEach((row) => {
      const energy = row.energy_type || "未标注";
      if (!counts.has(energy)) counts.set(energy, new Set());
      counts.get(energy).add(row.vehicle_record_id);
    });
    const summary = node("div", null, "miit-energy-summary");
    const energyTypes = [...ENERGY_TYPES, ...[...counts.keys()].filter(type => !ENERGY_TYPES.includes(type)).sort()];
    energyTypes.forEach((type) => {
      const count = counts.get(type)?.size ?? 0;
      const badge = node("span", `${type} ${count}`, count ? "energy-badge" : "energy-badge empty");
      summary.append(badge);
    });
    header.append(summary);
    card.append(header);

    const groups = [...counts.keys()].sort((a, b) => {
      const ai = ENERGY_TYPES.indexOf(a);
      const bi = ENERGY_TYPES.indexOf(b);
      return (ai < 0 ? ENERGY_TYPES.length : ai) - (bi < 0 ? ENERGY_TYPES.length : bi)
        || a.localeCompare(b, "zh-CN");
    });
    groups.forEach((energy, index) => {
      const records = group.records.filter(row => (row.energy_type || "未标注") === energy);
      const details = node("details", null, "miit-energy-group");
      details.open = index === 0;
      const summary = node("summary", `${energy} · ${counts.get(energy).size} 个申报条目`);
      details.append(summary);

      const tipmix = records.find(row => row.tipmix_cumulative_sales);
      if (tipmix) {
        const metrics = node("dl", null, "miit-tipmix-metrics");
        [
          ["TIPMIX 累计销量", `${number.format(Number(tipmix.tipmix_cumulative_sales))} 辆`],
          ["TIPMIX 最新月销量", `${number.format(Number(tipmix.tipmix_latest_month_sales))} 辆`],
          ["TIPMIX 数据截止月份", tipmix.tipmix_sales_through_month],
        ].forEach(([label, value]) => {
          const item = node("div");
          item.append(node("dt", label), node("dd", value));
          metrics.append(item);
        });
        details.append(metrics);
      }

      const table = makeTable(
        ["车型", "型号", "车系", "来源公告批次", "阶段"],
        records.map((row) => {
          const model = node("div", null, "miit-model-cell");
          if (row.left_right_photo_id) {
            const photo = node("a", null, "miit-model-photo-link");
            photo.href = miitPhotoUrl(row.left_right_photo_id);
            photo.target = "_blank";
            photo.rel = "noopener noreferrer";
            photo.setAttribute("aria-label", `${row.vehicle_name} ${row.model_code} 左-右部照片`);
            const image = node("img");
            image.src = photo.href;
            image.alt = "";
            image.loading = "lazy";
            image.decoding = "async";
            photo.append(image);
            model.append(photo);
          }
          model.append(detailLink(row.detail_url, row.model_code || "—"));
          return [
            row.vehicle_name || "—",
            model,
            row.vehicle_family_name || "—",
            node("span", `第 ${row.batch_no} 批`, "batch"),
            node("span", stages[row.stage] ?? "—", `stage ${row.stage}`),
          ];
        }),
      );
      table.querySelector("table").className = "miit-table";
      details.append(table);
      card.append(details);
    });
    return card;
  }

  function update() {
    const query = search.value.trim().toLowerCase();
    const matching = data.filter(row =>
      (!stage.value || row.stage === stage.value) &&
      (!batch.value || row.batch_no === batch.value) &&
      (!tipmix.value || (tipmix.value === "matched" ? Boolean(row.tipmix_cumulative_sales) : !row.tipmix_cumulative_sales)) &&
      [row.vehicle_name, row.model_code, row.vehicle_family_name]
        .some(value => String(value ?? "").toLowerCase().includes(query)));
    results.replaceChildren();
    if (!matching.length) {
      tally.textContent = "显示 0 条申报记录 · 0 个车型";
      results.append(node("p", "没有匹配的公告记录。"));
      return;
    }
    const vehicles = new Map();
    matching.forEach((row) => {
      const name = row.vehicle_name || "未命名车型";
      if (!vehicles.has(name)) vehicles.set(name, { name, family: row.vehicle_family_name, records: [] });
      vehicles.get(name).records.push(row);
    });
    const groups = [...vehicles.values()].sort((a, b) => a.name.localeCompare(b.name, "zh-CN"));
    tally.textContent = `显示 ${matching.length} 条申报记录 · ${groups.length} 个车型`;
    groups.forEach(group => results.append(renderVehicle(group)));
  }
  search.addEventListener("input", update);
  stage.addEventListener("change", update);
  batch.addEventListener("change", update);
  tipmix.addEventListener("change", update);
  update();
  view.append(section);
}

function displaySources(data) {
  coverage.replaceChildren();
  const metadata = sources.miit;
  const matched = data.filter(row => row.tipmix_cumulative_sales).length;
  for (const [label, value] of [
    ["MIIT 申报记录", metadata?.state === "available" ? `${number.format(metadata.record_count)} 条` : "暂无快照"],
    ["TIPMIX 精确匹配", `${number.format(matched)} 条`],
  ]) {
    const item = node("span", label);
    item.append(node("b", value));
    coverage.append(item);
  }
}

async function start() {
  pending?.abort();
  const controller = new AbortController();
  pending = controller;
  view.replaceChildren();
  sourceNote.hidden = true;
  try {
    ({ sources } = await get("/api/v1/status", controller.signal));
    const metadata = sources.miit;
    if (metadata?.state !== "available") {
      notice.textContent = "MIIT 快照暂无可用数据。";
      return;
    }
    notice.textContent = "正在读取 MIIT 申报记录与 TIPMIX 匹配数据…";
    const payload = await get("/api/v1/miit", controller.signal);
    if (controller.signal.aborted) return;
    displaySources(payload.data);
    renderMiit(payload);
    notice.textContent = "";
    const refreshed = timeFormat.format(new Date(metadata.refreshed_at));
    const detail = node("details");
    detail.append(node("summary", "数据来源与口径"),
      node("p", `${metadata.name} · 快照生成于 ${refreshed}（北京时间）`),
      node("p", metadata.scope),
      node("p", metadata.artifact),
      node("p", metadata.match_artifact));
    sourceNote.replaceChildren(detail);
    sourceNote.hidden = false;
  } catch (error) {
    if (controller.signal.aborted) return;
    notice.textContent = "MIIT 与 TIPMIX 联合快照读取失败，请刷新页面重试。";
  }
}

start();
