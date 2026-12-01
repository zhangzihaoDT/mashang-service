from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
df = pd.read_parquet(ROOT/'dataset/order_data.parquet', columns=['order_number','lock_time','order_type','series'])
df['lock_time'] = pd.to_datetime(df.lock_time, errors='coerce')
assert df.order_number.is_unique and df.order_number.notna().all()
df = df[df.lock_time.ge('2026-01-01') & df.lock_time.lt('2026-11-23')].copy()
df['date'] = df.lock_time.dt.normalize()
dates = pd.date_range('2026-01-01', '2026-11-22')
daily = df.groupby('date').order_number.nunique().reindex(dates,fill_value=0).rename('locks').to_frame()
daily['retail'] = df[df.order_type.eq('用户车')].groupby('date').order_number.nunique().reindex(dates,fill_value=0)
daily['weekend'] = daily.index.dayofweek >= 5
daily['week_start'] = daily.index-pd.to_timedelta(daily.index.dayofweek,unit='D')
daily['month'] = daily.index.strftime('%Y-%m')
def stats(d,col='locks'):
    w=d.loc[d.weekend,col]; b=d.loc[~d.weekend,col]
    return dict(total=int(d[col].sum()),weekend=int(w.sum()),weekend_share=float(w.sum()/d[col].sum()),weekend_daily=float(w.mean()),weekday_daily=float(b.mean()),ratio=float(w.mean()/b.mean()),days=len(d))
weekly=[]
for start,g in daily.groupby('week_start'):
    if len(g)!=7: continue
    row=dict(start=str(start.date()),end=str((start+pd.Timedelta(days=6)).date()),**stats(g))
    row['retail_share']=stats(g,'retail')['weekend_share']
    row['peak_on_weekend']=bool(g.loc[g.locks.idxmax(),'weekend'])
    row['weekend_both_top2']=bool(g.nlargest(2,'locks').weekend.all())
    weekly.append(row)
weeks=pd.DataFrame(weekly)
weeks['rolling4_share']=weeks.weekend.rolling(4).sum()/weeks.total.rolling(4).sum()
periods={}
for name,start,end in [('Q1','2026-01-01','2026-03-31'),('Q2','2026-04-01','2026-06-30'),('Q3','2026-07-01','2026-09-30'),('Q4_to_date','2026-10-01','2026-11-22'),('first8weeks','2026-01-05','2026-03-01'),('previous8weeks','2026-08-03','2026-09-27'),('last8weeks','2026-09-28','2026-11-22'),('last4weeks','2026-10-26','2026-11-22')]:
    d=daily.loc[start:end]; w=weeks[(weeks.start>=start)&(weeks.end<=end)]
    periods[name]={**stats(d),'retail':stats(d,'retail'),'weekly_median_share':float(w.weekend_share.median()),'peak_weekend_weeks':int(w.peak_on_weekend.sum()),'weeks':len(w)}
monthly={m:stats(g) for m,g in daily.groupby('month')}
series={}
for s,g in df.groupby('series'):
    ser=daily[['weekend']].copy(); ser['locks']=g.groupby('date').order_number.nunique().reindex(dates,fill_value=0)
    if ser.locks.sum()<500:continue
    series[s]={k:stats(ser.loc[a:b]) for k,a,b in [('H1','2026-01-01','2026-06-30'),('H2','2026-07-01','2026-11-22')] if ser.loc[a:b,'locks'].sum() and ser.loc[a:b].loc[~ser.loc[a:b].weekend,'locks'].sum()}
summary={'ytd':stats(daily),'this_week':daily.loc['2026-11-16':,'locks'].to_dict(),'this_week_stats':stats(daily.loc['2026-11-16':]),'previous_week_stats':stats(daily.loc['2026-11-09':'2026-11-15']),'monthly':monthly,'periods':periods,'series':series,'top_days':daily.nlargest(12,'locks')[['locks','weekend']].reset_index().astype(str).to_dict('records'),'zero_days':int(daily.locks.eq(0).sum()),'weekly_spearman':float(pd.Series(np.arange(len(weeks))).corr(weeks.weekend_share,method='spearman'))}
summary['this_week']={str(k.date()):int(v) for k,v in summary['this_week'].items()}
assert daily.locks.sum()==df.order_number.nunique()
assert daily.loc['2026-11-16':,'locks'].sum()==1180
daily.to_csv(OUT/'daily.csv',index_label='date')
weeks.to_csv(OUT/'weekly.csv',index=False)
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
