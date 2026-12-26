select order_item_id, order_id, product_id, quantity, unit_price_cents,
       unit_discount_cents, unit_cost_cents, _loaded_at
from {{ source('retail_raw', 'order_items') }}
