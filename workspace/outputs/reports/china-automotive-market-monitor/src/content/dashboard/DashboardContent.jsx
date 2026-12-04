import React, { useState } from "react";
import { DataComponent, SectionHeader, useDataApp } from "../../data-app-public.jsx";
import "./cpca.css";

const whitePoint = 20;
const years = [2025, 2026];
const months = Array.from({ length: 12 }, (_, index) => index + 1);
const days = Array.from({ length: 31 }, (_, index) => index + 1);
const pad = (value) => String(value).padStart(2, "0");
const sections = [
  ["week", "最新区间"],
  ["month_to_date", "当月累计"],
  ["year_to_date", "当年累计"],
];
const number = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 1, maximumFractionDigits: 1,
});
const shortDate = (date) => date.slice(5).replace("-", "/");
const change = (value) => value == null ? "—" : `${value > 0 ? "+" : ""}${number.format(value)}%`;

function Calendar({ year, rows, cutoff, limit }) {
  return <DataComponent id={`cpca-calendar-${year}`} queryId="retail"
    sourceRows={rows} variant="card" title={`${year} 年`}>
    <div className="cpca-calendar-scroll" tabIndex={0} data-reviewed-rows>
      <table className="cpca-calendar" aria-label={`${year} 年零售日历，单位万辆`}>
        <thead><tr><th scope="col">月份</th>{days.map((day) =>
          <th scope="col" key={day}>{day}</th>)}</tr></thead>
        <tbody>{months.map((month) => {
          const prefix = `${year}-${pad(month)}-`;
          const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
          const cells = [];
          for (let day = 1; day <= 31;) {
            const date = prefix + pad(day);
            const row = day <= lastDay && rows.find((item) => item.start <= date && item.end >= date);
            if (row) {
              const endsHere = row.end.startsWith(prefix);
              const endDay = endsHere ? Number(row.end.slice(8)) : lastDay;
              const crossMonth = row.start.slice(0, 7) !== row.end.slice(0, 7);
              const label = `${row.start} 至 ${row.end}，${number.format(row.passenger)} 万辆${row.estimated ? "（估算）" : ""}`;
              const aboveWhite = row.passenger > whitePoint;
              const ratio = aboveWhite
                ? (row.passenger - whitePoint) / (limit - whitePoint)
                : (whitePoint - row.passenger) / whitePoint;
              cells.push(<td key={day} colSpan={endDay - day + 1} title={label} aria-label={label}
                className="cpca-interval" style={{
                  "--cpca-intensity": `${ratio * 100}%`,
                  "--cpca-interval-end": aboveWhite ? "var(--cpca-heat-blue)" : "var(--cpca-heat-gray)",
                  color: aboveWhite && ratio >= 0.72 ? "white" : "#102d44",
                }}>
                {endsHere && `${number.format(row.passenger)}${crossMonth ? "*" : ""}`}
              </td>);
              day = endDay + 1;
            } else {
              const status = day > lastDay ? "无此日期" : date > cutoff ? "尚无报告" : "缺区间";
              cells.push(<td key={day} aria-label={status} className={
                day > lastDay ? "cpca-invalid" : date > cutoff ? "cpca-pending" : "cpca-gap"
              } />);
              day += 1;
            }
          }
          return <tr key={month}><th scope="row">{month} 月</th>{cells}</tr>;
        })}</tbody>
      </table>
    </div>
  </DataComponent>;
}

function Period({ label, row }) {
  return <div className="cpca-period">
    <div className="cpca-period-heading">
      <strong>{label}</strong>
      {row && <span>{shortDate(row.start)}–{shortDate(row.end)}</span>}
    </div>
    {row ? <>
      <div className="cpca-metrics">
        {["passenger", "nev"].map((key) => <div key={key}>
          <span>{key === "passenger" ? "乘用车" : "新能源乘用车"}</span>
          <b>{row[key] == null ? "—" : number.format(row[key])}</b>
          <small>同比 {change(row[`${key}_yoy`])}</small>
        </div>)}
      </div>
      {row.estimated && <small className="cpca-estimate">区间销量及同比为估算</small>}
    </> : <small>本期无独立区间数据</small>}
  </div>;
}

function Edition({ edition, rows, latest }) {
  const dataBySection = new Map(rows.map((row) => [row.section, row]));
  return <DataComponent variant="card" id={`cpca-edition-${edition}`} queryId="retail"
    sourceRows={rows} title={edition}
    className={`cpca-month${latest ? " cpca-latest" : ""}`}>
    <div data-reviewed-rows>
      <div className="cpca-month-meta">
        <span>统计截止日</span>
        {rows[0].article && <a href={rows[0].article} target="_blank" rel="noreferrer">原文</a>}
      </div>
      {sections.map(([key, label]) => <Period key={key} label={label} row={dataBySection.get(key)} />)}
    </div>
  </DataComponent>;
}

export function DashboardContent() {
  const { reviewedRows } = useDataApp();
  const [more, setMore] = useState(false);
  const retail = reviewedRows("retail");
  const editionsByDate = new Map();
  const intervals = retail.filter((row) => row.section === "week" && row.passenger != null);
  for (const row of retail) {
    if (!row.edition.startsWith("2026-")) continue;
    if (!editionsByDate.has(row.edition)) editionsByDate.set(row.edition, []);
    editionsByDate.get(row.edition).push(row);
  }
  const editions = [...editionsByDate.keys()].sort().reverse();
  const cutoff = editions[0] ?? "";
  const latestMonth = Number(cutoff.slice(5, 7));
  const recent = editions.filter((edition) => Number(edition.slice(5, 7)) >= latestMonth - 2);
  const visibleEditions = more ? editions : recent;
  const hiddenCount = editions.length - recent.length;
  const limit = Math.max(whitePoint + 10, 10 * Math.ceil(Math.max(...intervals.map((row) => row.passenger)) / 10));

  return <div className="cpca-dashboard">
    <section aria-label="乘用车零售日历">
      <SectionHeader id="cpca-calendars-heading" title="乘用车零售日历" />
      <div className="cpca-legend">
        <span>区间乘用车零售量（万辆）</span>
        <div className="cpca-scale" style={{ "--cpca-white-stop": `${whitePoint / limit * 100}%` }}>
          <div className="cpca-gradient" aria-hidden="true" />
          <div className="cpca-scale-labels"><span>0</span><span>{whitePoint}</span><span>{limit}</span></div>
        </div>
        <span className="cpca-key cpca-gap">缺区间</span>
        <span className="cpca-key cpca-pending">尚无报告</span>
        <span className="cpca-key cpca-invalid">无此日期</span>
        <span>* 跨月或跨年区间总量标在结束日所在行</span>
      </div>
      <div className="cpca-calendars">
        {years.map((year) => <Calendar key={year} year={year} cutoff={cutoff} limit={limit}
          rows={intervals.filter((row) => row.start <= `${year}-12-31` && row.end >= `${year}-01-01`)} />)}
      </div>
    </section>
    <section aria-label="2026 年各期报告">
      <SectionHeader id="cpca-months-heading" title="2026 年各期报告" />
      <p className="cpca-note">数据来源为乘联会（CPCA）。销量单位为万辆。</p>
      <div className="cpca-months" id="cpca-months">
        {visibleEditions.map((edition, index) => <Edition key={edition} edition={edition}
          rows={editionsByDate.get(edition)} latest={index === 0} />)}
      </div>
      {hiddenCount > 0 && <button className="cpca-more" type="button"
        aria-expanded={more} aria-controls="cpca-months" onClick={() => setMore(!more)}>
        {more ? "收起" : `更多（${hiddenCount} 期）`}
      </button>}
    </section>
  </div>;
}
