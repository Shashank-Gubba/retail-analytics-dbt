-- Power BI import tables or DirectQuery source views.
-- Use fct_orders for order KPIs, fct_sales for product analysis.
select * from analytics_marts.fct_orders;
select * from analytics_marts.fct_sales;
select * from analytics_marts.dim_customers;
select * from analytics_marts.dim_products;
select * from analytics_marts.mart_daily_sales;
select * from analytics_marts.mart_product_performance;
select * from analytics_marts.mart_customer_value;
select * from analytics_marts.mart_monthly_sales;
