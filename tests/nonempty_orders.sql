{{ config(tags=['gate']) }}
select 'orders' as source_name
where not exists (select 1 from {{ ref('stg_orders') }})
union all
select 'completed_orders'
where not exists (select 1 from {{ ref('stg_orders') }} where status = 'completed')
