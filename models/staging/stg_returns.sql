select return_id, order_item_id, return_date, quantity, refund_cents, _loaded_at
from {{ source('retail_raw', 'returns') }}
