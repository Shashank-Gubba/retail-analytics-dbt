# Data model

The six raw source tables use integer cents for monetary fields. dbt converts these to decimal USD in the reporting layer.

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : includes
    ORDERS ||--|| PAYMENTS : has
    ORDER_ITEMS ||--o{ RETURNS : may_have
```

| Source | Grain |
|---|---|
| customers | One customer |
| products | One catalog item |
| orders | One order, including cancelled and pending |
| order_items | One product line within an order |
| payments | One payment status per order in the simulation |
| returns | One return event for an order line |

| Reporting table | Grain |
|---|---|
| dim_customers | One customer |
| dim_products | One product |
| fct_orders | One completed order |
| fct_sales | One completed order line |
| mart_daily_sales | Date, region and channel |
| mart_product_performance | One sold product |
| mart_customer_value | One customer |
| mart_monthly_sales | One month |

Schemas default to `retail_raw`, `analytics_staging`, `analytics_intermediate` and `analytics_marts`. Set `DB_SCHEMA` to change the analytics prefix.

## Metric assumptions

- Net sales = gross sales minus discounts and returns. Only completed orders count.
- Gross profit = net sales minus net COGS. The simulation assumes returned units are restockable; shipping, taxes, overhead and payment fees are not represented.
- Refunds are attributed to the original sale date.
- Average order value = total net sales divided by completed orders. Calculate from totals rather than averaging daily AOVs; distinct customer counts are not additive across groups.
- Customer value measures observed net sales in the dataset window rather than predicted lifetime value. Repeat customers have more than one completed order.
- Monthly growth compares adjacent observed months. The rolling 365-day dataset can include partial first and last calendar months.

The current customer dimension represents the latest available customer attributes. It does not preserve prior regions or segments. The planned [customer history model](customer-history.md) will address that limitation.

## Other example queries

```sql
select sales_month, net_sales_usd, month_over_month_growth_pct
from analytics_marts.mart_monthly_sales
order by sales_month;

select product_name, category, net_sales_usd, gross_profit_usd, unit_return_rate_pct
from analytics_marts.mart_product_performance
order by net_sales_usd desc
limit 10;
```

See [Power BI source queries](../reports/power_bi_queries.sql) for the reporting tables.
