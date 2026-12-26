-- Grain: completed order, used for correct average order value.
select order_id, customer_id, order_date, channel, quantity, returned_quantity,
       {{ cents_to_dollars('gross_cents') }} as gross_sales_usd,
       {{ cents_to_dollars('discount_cents') }} as discount_usd,
       {{ cents_to_dollars('refund_cents') }} as refunds_usd,
       {{ cents_to_dollars('net_cents') }} as net_sales_usd,
       {{ cents_to_dollars('net_cost_cents') }} as net_cogs_usd,
       {{ cents_to_dollars('net_cents - net_cost_cents') }} as gross_profit_usd
from {{ ref('int_orders') }}
where status = 'completed'
