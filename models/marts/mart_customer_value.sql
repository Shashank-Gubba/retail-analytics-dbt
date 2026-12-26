-- Observed revenue in the synthetic data window; not predicted lifetime value.
select c.customer_id, c.region, c.segment,
       count(o.order_id) as completed_orders, min(o.order_date) as first_order_date,
       max(o.order_date) as last_order_date, coalesce(sum(o.net_sales_usd), 0) as observed_net_sales_usd,
       coalesce(sum(o.gross_profit_usd), 0) as observed_gross_profit_usd,
       count(o.order_id) > 1 as repeat_customer
from {{ ref('dim_customers') }} c
left join {{ ref('fct_orders') }} o using (customer_id)
group by 1, 2, 3
