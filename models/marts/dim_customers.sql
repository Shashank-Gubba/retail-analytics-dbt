select customer_id, region, signup_date, segment
from {{ ref('stg_customers') }}
