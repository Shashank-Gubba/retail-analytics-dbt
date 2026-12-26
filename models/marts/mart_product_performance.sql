select p.product_id, p.product_name, p.category,
       count(distinct s.order_id) as completed_orders, sum(s.quantity) as units_sold,
       sum(s.returned_quantity) as units_returned, sum(s.net_sales_usd) as net_sales_usd,
       sum(s.gross_profit_usd) as gross_profit_usd,
       round(100.0 * sum(s.returned_quantity) / nullif(sum(s.quantity), 0), 2) as unit_return_rate_pct
from {{ ref('fct_sales') }} s
join {{ ref('dim_products') }} p using (product_id)
group by 1, 2, 3
