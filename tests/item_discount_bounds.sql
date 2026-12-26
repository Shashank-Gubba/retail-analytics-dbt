{{ config(tags=['gate']) }}
select order_item_id, unit_price_cents, unit_discount_cents
from {{ ref('stg_order_items') }}
where unit_discount_cents > unit_price_cents
