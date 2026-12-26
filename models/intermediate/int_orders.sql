-- Grain: one order, including cancelled and pending orders.
with item_totals as (
    select order_id, sum(quantity) as quantity, sum(returned_quantity) as returned_quantity,
           sum(gross_cents) as gross_cents, sum(discount_cents) as discount_cents,
           sum(sold_cents) as sold_cents, sum(refund_cents) as refund_cents,
           sum(net_cents) as net_cents, sum(net_cost_cents) as net_cost_cents
    from {{ ref('int_order_items') }}
    group by order_id
),
payment_totals as (
    select order_id, sum(case when payment_status = 'captured' then amount_cents else 0 end) as captured_cents
    from {{ ref('stg_payments') }}
    group by order_id
)
select o.order_id, o.customer_id, o.order_date, o.status, o.channel, o.order_total_cents,
       i.quantity, i.returned_quantity, i.gross_cents, i.discount_cents, i.sold_cents,
       i.refund_cents, i.net_cents, i.net_cost_cents, coalesce(p.captured_cents, 0) as captured_cents
from {{ ref('stg_orders') }} o
left join item_totals i on o.order_id = i.order_id
left join payment_totals p on o.order_id = p.order_id
