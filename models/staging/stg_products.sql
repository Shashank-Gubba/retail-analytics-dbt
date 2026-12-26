select product_id, trim(category) as category, trim(product_name) as product_name,
       list_price_cents, unit_cost_cents, _loaded_at
from {{ source('retail_raw', 'products') }}
