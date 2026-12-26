select order_id, customer_id, order_date, lower(trim(status)) as status,
       lower(trim(channel)) as channel, order_total_cents, _loaded_at
from {{ source('retail_raw', 'orders') }}
