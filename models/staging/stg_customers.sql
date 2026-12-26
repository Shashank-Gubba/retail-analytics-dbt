select customer_id, trim(region) as region, signup_date, lower(trim(segment)) as segment, _loaded_at
from {{ source('retail_raw', 'customers') }}
