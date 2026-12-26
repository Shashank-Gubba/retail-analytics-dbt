-- Grain: one row per order item. A returned unit is assumed restockable.
with returns_by_item as (
    select order_item_id, sum(quantity) as returned_quantity, sum(refund_cents) as refund_cents
    from {{ ref('stg_returns') }}
    group by order_item_id
)
select i.order_item_id, i.order_id, i.product_id, o.customer_id, o.order_date, o.status, o.channel,
       i.quantity, i.unit_price_cents, i.unit_discount_cents, i.unit_cost_cents,
       i.quantity::bigint * i.unit_price_cents as gross_cents,
       i.quantity::bigint * i.unit_discount_cents as discount_cents,
       i.quantity::bigint * (i.unit_price_cents - i.unit_discount_cents) as sold_cents,
       coalesce(r.returned_quantity, 0) as returned_quantity,
       coalesce(r.refund_cents, 0) as refund_cents,
       i.quantity::bigint * (i.unit_price_cents - i.unit_discount_cents) - coalesce(r.refund_cents, 0) as net_cents,
       (i.quantity - coalesce(r.returned_quantity, 0)) * i.unit_cost_cents as net_cost_cents
from {{ ref('stg_order_items') }} i
join {{ ref('stg_orders') }} o on i.order_id = o.order_id
left join returns_by_item r on i.order_item_id = r.order_item_id
