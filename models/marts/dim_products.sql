select product_id, category, product_name,
       {{ cents_to_dollars('list_price_cents') }} as list_price_usd,
       {{ cents_to_dollars('unit_cost_cents') }} as unit_cost_usd
from {{ ref('stg_products') }}
