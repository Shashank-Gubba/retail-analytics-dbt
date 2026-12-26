with monthly as (
    select date_trunc('month', order_date)::date as sales_month, count(*) as completed_orders,
           sum(net_sales_usd) as net_sales_usd, sum(gross_profit_usd) as gross_profit_usd
    from {{ ref('fct_orders') }}
    group by 1
),
with_prior as (
    select *, lag(net_sales_usd) over (order by sales_month) as previous_month_sales_usd,
           lag(sales_month) over (order by sales_month) as previous_month
    from monthly
)
select sales_month, completed_orders, net_sales_usd, gross_profit_usd, previous_month_sales_usd,
       case when previous_month = (sales_month - interval '1 month')::date
            then round(100.0 * (net_sales_usd - previous_month_sales_usd) /
                       nullif(previous_month_sales_usd, 0), 2)
       end as month_over_month_growth_pct
from with_prior
