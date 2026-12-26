select payment_id, order_id, lower(trim(payment_status)) as payment_status,
       lower(trim(payment_method)) as payment_method, amount_cents, _loaded_at
from {{ source('retail_raw', 'payments') }}
