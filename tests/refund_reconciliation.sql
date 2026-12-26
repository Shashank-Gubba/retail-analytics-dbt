{{ config(tags=['gate']) }}
select r.return_id, r.refund_cents, r.quantity * (i.unit_price_cents - i.unit_discount_cents) as expected_refund_cents
from {{ ref('stg_returns') }} r
join {{ ref('stg_order_items') }} i using (order_item_id)
where r.refund_cents <> r.quantity * (i.unit_price_cents - i.unit_discount_cents)
