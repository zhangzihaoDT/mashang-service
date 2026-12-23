"""Run from the service root. Only aggregate counts are printed."""
import json
from pathlib import Path

import duckdb
import pandas as pd

from operators.product_attributes import resolve_product_attributes
from operators.vin_decoder import decode_vin


def main():
    db = duckdb.connect()
    for table, source in [('inv', 'delivery_inventory'), ('orders', 'order_data')]:
        db.execute(f"create view {table} as from 'data/production/{source}.parquet'")
        print(table, db.sql(f"""select count(*), count(vin), count(distinct vin)
                                from {table}""").fetchone())
    vins = db.sql("select vin from inv union select vin from orders").fetchall()
    decoded = pd.DataFrame([dict(vin=v, **decode_vin(v)) for v, in vins if v is not None])
    db.register('decoded', decoded)
    for table in ['inv', 'orders', 'decoded']:
        print(table, db.sql(f"""select count(*), countif(checksum_valid),
            countif(manufacturer is not null and series is not null and power_type is not null
            and seat_count is not null and vin_year is not null and assembly_plant is not null
            and production_sequence is not null)
            from decoded semi join {table} t using(vin)""").fetchone())
    print('year', decoded.vin_year.value_counts().to_dict())
    print('plant', decoded.assembly_plant.value_counts().to_dict())
    print('calendar match', db.sql("""select count(real_as_offline_time),
        countif(year(real_as_offline_time)=vin_year) from inv join decoded using(vin)""").fetchone())
    db.execute("""create view timeline as
        select vin, bloc_name, is_retailed, order_binding_time, real_as_offline_time,
               vin_year - year(real_as_offline_time) as gap,
               case when delivered then 'delivered' when linked then 'undelivered'
                    else 'unmatched' end as cohort
        from inv join decoded using(vin) left join (
            select vin, true as linked, bool_or(delivery_date is not null) as delivered
            from orders where vin is not null group by vin
        ) using(vin)""")
    print('cohort / gap / VINs', db.sql("""
        select cohort,gap,count(*) from timeline group by all order by 1,2""").fetchall())
    print('gap / offline year / VINs / first and last offline month-day', db.sql("""
        select gap,year(real_as_offline_time),count(*),
               min(strftime(real_as_offline_time,'%m-%d')),
               max(strftime(real_as_offline_time,'%m-%d'))
        from timeline where gap<>0 group by all order by 1,2""").fetchall())
    print('ahead: bloc / retail / VINs / bound', db.sql("""
        select bloc_name,is_retailed,count(*),count(order_binding_time)
        from timeline where gap>0 group by all order by 3 desc""").fetchall())
    products = db.sql('select distinct product_name,series from orders where vin is not null').df()
    rules = json.loads(Path('knowledge/rules/business_definition.json').read_text())
    attrs = resolve_product_attributes(products, rules)
    products['power'] = attrs.power_type
    products['seats'] = attrs.seat_count
    db.register('products', products)
    db.execute("""create view checked as select o.vin,o.series as label,d.series as model,
        power,power_type,seats,seat_count from orders o join decoded d using(vin)
        left join products p on p.product_name=o.product_name and p.series=o.series""")
    db.execute("""create view config as select o.vin,d.seat_count,
        case when c.value like '%五座%' then '五座'
             when c.value like '%六座%' then '六座' end as seats
        from orders o join decoded d using(vin)
        join 'data/production/config_attribute.parquet' c
        on c.vin=o.vin and c."Order Number"=o.order_number
        where c.Attribute='座椅'""")
    seat_sql = "case seat_count when 5 then '五座' when 6 then '六座' end"
    for source, field, prediction in [
        ('checked', 'label', 'model'), ('checked', 'power', 'power_type'),
        ('checked', 'seats', seat_sql), ('config', 'seats', seat_sql),
    ]:
        print(source, field, 'rows / matched rows / VINs / conflicts / matched VINs',
              db.sql(f"""with per_vin as (
                  select vin,count(*) as n,count(distinct {field}) as labels,
                         countif({field}={prediction}) as hits
                  from {source} where {field} not in ('未知','未标座位','')
                  group by vin
              ) select sum(n),sum(hits),countif(labels=1),countif(labels>1),
                       countif(labels=1 and hits=n) from per_vin""").fetchone())


if __name__ == '__main__':
    main()
