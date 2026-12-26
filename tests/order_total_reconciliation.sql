{{ config(tags=['gate']) }}
select order_id, order_total_cents, sold_cents
from {{ ref('int_orders') }}
where sold_cents is null or order_total_cents <> sold_cents
