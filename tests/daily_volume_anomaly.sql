{{ config(tags=['gate'], severity='warn') }}
-- Heuristic high-volume anomaly; informational, not a forecasting model.
with daily as (
    select order_date, count(*) as order_count
    from {{ ref('stg_orders') }}
    group by order_date
),
baseline as (
    select percentile_cont(0.5) within group (order by order_count) as median_count
    from daily
)
select d.order_date, d.order_count, b.median_count
from daily d cross join baseline b
where d.order_count > greatest(50, 3 * b.median_count)
