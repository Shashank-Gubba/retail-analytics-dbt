{{ config(tags=['mart_checks']) }}
select order_item_id
from {{ ref('fct_sales') }}
where net_sales_usd <> gross_sales_usd - discount_usd - refunds_usd
   or gross_profit_usd <> net_sales_usd - net_cogs_usd
   or returned_quantity > quantity
