{{ config(tags=['gate']) }}
select o.order_id, o.status, o.order_total_cents, p.payment_status, p.amount_cents
from {{ ref('stg_orders') }} o
left join {{ ref('stg_payments') }} p using (order_id)
where p.order_id is null
   or (o.status = 'completed' and (p.payment_status <> 'captured' or p.amount_cents <> o.order_total_cents))
   or (o.status = 'pending' and (p.payment_status <> 'pending' or p.amount_cents <> 0))
   or (o.status = 'cancelled' and (p.payment_status <> 'voided' or p.amount_cents <> 0))
