{{ config(tags=['mart_checks']) }}
select order_date, region, channel, count(*) as row_count
from {{ ref('mart_daily_sales') }}
group by 1, 2, 3
having count(*) > 1
