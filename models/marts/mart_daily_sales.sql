select o.order_date, c.region, o.channel,
       count(*) as completed_orders, count(distinct o.customer_id) as purchasing_customers,
       sum(o.quantity) as units_sold, sum(o.returned_quantity) as units_returned,
       sum(o.gross_sales_usd) as gross_sales_usd, sum(o.discount_usd) as discount_usd,
       sum(o.refunds_usd) as refunds_usd, sum(o.net_sales_usd) as net_sales_usd,
       sum(o.gross_profit_usd) as gross_profit_usd,
       round(sum(o.net_sales_usd) / nullif(count(*), 0), 2) as average_order_value_usd,
       round(100.0 * sum(o.returned_quantity) / nullif(sum(o.quantity), 0), 2) as unit_return_rate_pct
from {{ ref('fct_orders') }} o
join {{ ref('dim_customers') }} c using (customer_id)
group by 1, 2, 3
