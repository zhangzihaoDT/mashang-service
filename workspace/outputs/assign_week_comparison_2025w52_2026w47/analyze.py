from pathlib import Path
from datetime import date, datetime
from zoneinfo import ZoneInfo
import json
import hashlib
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'dataset/assign_data.csv'
df = pd.read_csv(SOURCE)
df['date'] = pd.to_datetime(df['Assign Time 年/月/日'], format='%Y年%m月%d日', errors='raise')
assert not df.date.duplicated().any()
columns = [c for c in df if c.startswith('下发线索数')]
results = []
for year, week in [(2025, 52), (2026, 47)]:
    start = pd.Timestamp(date.fromisocalendar(year, week, 1))
    end = start + pd.Timedelta(days=6)
    x = df[df.date.between(start, end)].copy().sort_values('date')
    assert x.date.tolist() == pd.date_range(start, end).tolist()
    assert x[columns].notna().all().all() and (x[columns] >= 0).all().all()
    x['weekend'] = x.date.dt.dayofweek >= 5
    metrics = {}
    for col in columns:
        weekday = int(x.loc[~x.weekend, col].sum())
        weekend = int(x.loc[x.weekend, col].sum())
        total = int(x[col].sum())
        assert weekday + weekend == total
        metrics[col] = dict(total=total, weekday=weekday, weekend=weekend,
                            weekend_share=weekend/total,
                            weekday_daily=weekday/5, weekend_daily=weekend/2,
                            weekend_to_weekday_daily_ratio=(weekend/2)/(weekday/5))
    daily = [dict(date=r.date.strftime('%Y-%m-%d'), weekday=int(r.date.dayofweek)+1,
                  count=int(r['下发线索数']), share=float(r['下发线索数']/metrics['下发线索数']['total']))
             for _, r in x.iterrows()]
    results.append(dict(week=f'{year}-W{week}', start=str(start.date()), end=str(end.date()),
                        daily=daily, metrics=metrics))
a, b = [r['metrics']['下发线索数'] for r in results]
delta = {k: b[k]-a[k] for k in a}
growth = {k: b[k]/a[k]-1 for k in ['total','weekday','weekend']}
output = dict(source=str(SOURCE), source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              source_file_modified=datetime.fromtimestamp(SOURCE.stat().st_mtime, ZoneInfo('Asia/Shanghai')).isoformat(),
              date_coverage=[str(df.date.min().date()), str(df.date.max().date())],
              definition='ISO周；周中=周一至周五；周末=周六、周日；按下发日期汇总下发线索数；全渠道，无车型或地域过滤',
              checks='两周各7天、日期唯一、所用线索字段无缺失且非负、分组加总与周总量一致',
              results=results, delta=delta, growth=growth,
              limitations=['仅比较指定两周，不代表全年变化或因果策略变化；渠道列不穷尽总线索，不能直接相加替代总量'])
Path(__file__).with_name('result.json').write_text(json.dumps(output, ensure_ascii=False, indent=2))
print(json.dumps(dict(summary=[r['metrics']['下发线索数'] for r in results], delta=delta, growth=growth), ensure_ascii=False, indent=2))
