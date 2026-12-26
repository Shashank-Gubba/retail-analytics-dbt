{{ config(tags=['gate']) }}
select r.return_id, r.return_date, o.order_date, o.status
from {{ ref('stg_returns') }} r
join {{ ref('stg_order_items') }} i using (order_item_id)
join {{ ref('stg_orders') }} o using (order_id)
where o.status <> 'completed'
   or r.return_date < o.order_date
   or r.return_date > current_date
