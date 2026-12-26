{{ config(tags=['mart_checks']) }}
with checks as (
    select (select coalesce(sum(net_sales_usd), 0) from {{ ref('fct_sales') }}) as line_sales,
           (select coalesce(sum(net_sales_usd), 0) from {{ ref('fct_orders') }}) as order_sales,
           (select coalesce(sum(net_sales_usd), 0) from {{ ref('mart_daily_sales') }}) as daily_sales,
           (select coalesce(sum(net_sales_usd), 0) from {{ ref('mart_product_performance') }}) as product_sales,
           (select coalesce(sum(observed_net_sales_usd), 0) from {{ ref('mart_customer_value') }}) as customer_sales,
           (select coalesce(sum(net_sales_usd), 0) from {{ ref('mart_monthly_sales') }}) as monthly_sales,
           (select coalesce(sum(order_total_cents), 0) / 100.0 from {{ ref('stg_orders') }} where status='completed')
           - (select coalesce(sum(refund_cents), 0) / 100.0 from {{ ref('stg_returns') }}) as expected_sales
)
select * from checks
where line_sales <> expected_sales or line_sales <> order_sales or line_sales <> daily_sales
   or line_sales <> product_sales or line_sales <> customer_sales or line_sales <> monthly_sales
