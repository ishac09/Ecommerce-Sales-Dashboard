-- E-commerce Sales Dashboard: business queries (SQLite dialect)
-- Table `sales` is the cleaned transaction-line table built by src/analysis.py
-- (cancellations, non-product codes and non-positive lines already removed).
-- Each query is executed by the pipeline, results land in outputs/sql_results/.

-- name: 01_headline_kpis
SELECT
    ROUND(SUM(revenue), 2)                       AS total_revenue,
    COUNT(DISTINCT invoice_no)                   AS total_orders,
    COUNT(DISTINCT customer_id)                  AS unique_customers,
    SUM(quantity)                                AS units_sold,
    ROUND(SUM(revenue) * 1.0 / COUNT(DISTINCT invoice_no), 2) AS avg_order_value,
    ROUND(SUM(quantity) * 1.0 / COUNT(DISTINCT invoice_no), 2) AS items_per_order
FROM sales;

-- name: 02_monthly_revenue_mom
WITH monthly AS (
    SELECT strftime('%Y-%m', invoice_date) AS month,
           SUM(revenue)                   AS revenue,
           COUNT(DISTINCT invoice_no)     AS orders
    FROM sales
    GROUP BY month
)
SELECT
    month,
    ROUND(revenue, 2) AS revenue,
    orders,
    ROUND(revenue / orders, 2) AS aov,
    ROUND((revenue - LAG(revenue) OVER (ORDER BY month)) * 100.0
          / LAG(revenue) OVER (ORDER BY month), 2) AS mom_growth_pct,
    ROUND(SUM(revenue) OVER (ORDER BY month), 2)   AS cumulative_revenue
FROM monthly
ORDER BY month;

-- name: 03_top_products
SELECT
    stock_code,
    description,
    ROUND(SUM(revenue), 2)        AS revenue,
    SUM(quantity)                 AS units,
    COUNT(DISTINCT invoice_no)    AS orders,
    ROUND(SUM(revenue) * 100.0 / (SELECT SUM(revenue) FROM sales), 2) AS revenue_share_pct,
    RANK() OVER (ORDER BY SUM(revenue) DESC) AS revenue_rank
FROM sales
GROUP BY stock_code, description
ORDER BY revenue DESC
LIMIT 20;

-- name: 04_country_ranking
SELECT
    country,
    ROUND(SUM(revenue), 2)     AS revenue,
    COUNT(DISTINCT invoice_no) AS orders,
    COUNT(DISTINCT customer_id) AS customers,
    ROUND(SUM(revenue) / COUNT(DISTINCT invoice_no), 2) AS aov,
    ROUND(SUM(revenue) * 100.0 / (SELECT SUM(revenue) FROM sales), 2) AS revenue_share_pct,
    RANK() OVER (ORDER BY SUM(revenue) DESC) AS revenue_rank
FROM sales
GROUP BY country
ORDER BY revenue DESC;

-- name: 05_repeat_customer_rate
WITH per_customer AS (
    SELECT customer_id, COUNT(DISTINCT invoice_no) AS orders
    FROM sales
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id
)
SELECT
    COUNT(*)                                        AS customers,
    SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END)     AS repeat_customers,
    ROUND(AVG(CASE WHEN orders > 1 THEN 1.0 ELSE 0 END) * 100, 2) AS repeat_rate_pct,
    ROUND(AVG(orders), 2)                           AS avg_orders_per_customer,
    MAX(orders)                                     AS max_orders_one_customer
FROM per_customer;

-- name: 06_rfm_base
SELECT
    customer_id,
    CAST(julianday((SELECT MAX(invoice_date) FROM sales)) - julianday(MAX(invoice_date)) AS INTEGER)
        AS recency_days,
    COUNT(DISTINCT invoice_no) AS frequency,
    ROUND(SUM(revenue), 2)     AS monetary
FROM sales
WHERE customer_id IS NOT NULL
GROUP BY customer_id
ORDER BY monetary DESC
LIMIT 50;

-- name: 07_basket_analysis
WITH baskets AS (
    SELECT invoice_no,
           SUM(revenue)  AS basket_value,
           SUM(quantity) AS items,
           COUNT(*)      AS lines
    FROM sales
    GROUP BY invoice_no
)
SELECT
    CASE
        WHEN basket_value < 50  THEN '1. Under £50'
        WHEN basket_value < 100 THEN '2. £50-£100'
        WHEN basket_value < 250 THEN '3. £100-£250'
        WHEN basket_value < 500 THEN '4. £250-£500'
        ELSE '5. £500+'
    END AS basket_band,
    COUNT(*)                        AS orders,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM baskets), 2) AS order_share_pct,
    ROUND(SUM(basket_value), 2)     AS revenue,
    ROUND(AVG(items), 1)            AS avg_items
FROM baskets
GROUP BY basket_band
ORDER BY basket_band;

-- name: 08_weekday_hour_pattern
SELECT
    CASE CAST(strftime('%w', invoice_date) AS INTEGER)
        WHEN 0 THEN 'Sunday' WHEN 1 THEN 'Monday' WHEN 2 THEN 'Tuesday'
        WHEN 3 THEN 'Wednesday' WHEN 4 THEN 'Thursday' WHEN 5 THEN 'Friday'
        ELSE 'Saturday' END AS weekday,
    CAST(strftime('%H', invoice_date) AS INTEGER) AS hour,
    COUNT(DISTINCT invoice_no) AS orders,
    ROUND(SUM(revenue), 2)     AS revenue
FROM sales
GROUP BY weekday, hour
ORDER BY orders DESC
LIMIT 25;

-- name: 09_top_customers_pareto
WITH cust AS (
    SELECT customer_id, SUM(revenue) AS revenue,
           COUNT(DISTINCT invoice_no) AS orders
    FROM sales
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (ORDER BY revenue DESC) AS rn,
           COUNT(*) OVER ()                          AS n_customers,
           SUM(revenue) OVER (ORDER BY revenue DESC) AS cum_revenue,
           SUM(revenue) OVER ()                      AS total_revenue
    FROM cust
)
SELECT
    ROUND(rn * 100.0 / n_customers, 1)        AS top_pct_of_customers,
    ROUND(cum_revenue * 100.0 / total_revenue, 2) AS cumulative_revenue_share_pct
FROM ranked
WHERE rn IN (CAST(n_customers * 0.05 AS INTEGER),
             CAST(n_customers * 0.10 AS INTEGER),
             CAST(n_customers * 0.20 AS INTEGER),
             CAST(n_customers * 0.50 AS INTEGER))
ORDER BY rn;

-- name: 10_price_band_analysis
-- Products most associated with small/negative-margin lines are not in `sales`
-- (cancellations removed), instead: low-price high-volume vs premium products.
SELECT
    CASE
        WHEN unit_price < 1  THEN '1. Under £1'
        WHEN unit_price < 2  THEN '2. £1-£2'
        WHEN unit_price < 5  THEN '3. £2-£5'
        WHEN unit_price < 10 THEN '4. £5-£10'
        ELSE '5. £10+'
    END AS price_band,
    COUNT(*)                   AS lines,
    SUM(quantity)              AS units,
    ROUND(SUM(revenue), 2)     AS revenue,
    ROUND(SUM(revenue) * 100.0 / (SELECT SUM(revenue) FROM sales), 2) AS revenue_share_pct
FROM sales
GROUP BY price_band
ORDER BY price_band;

-- name: 11_new_vs_returning_monthly
WITH first_order AS (
    SELECT customer_id, MIN(strftime('%Y-%m', invoice_date)) AS first_month
    FROM sales
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id
)
SELECT
    strftime('%Y-%m', s.invoice_date) AS month,
    ROUND(SUM(CASE WHEN f.first_month = strftime('%Y-%m', s.invoice_date)
                   THEN s.revenue ELSE 0 END), 2) AS new_customer_revenue,
    ROUND(SUM(CASE WHEN f.first_month < strftime('%Y-%m', s.invoice_date)
                   THEN s.revenue ELSE 0 END), 2) AS returning_customer_revenue
FROM sales s
JOIN first_order f ON f.customer_id = s.customer_id
GROUP BY month
ORDER BY month;

-- name: 12_cancellations_by_country
WITH sales_by_country AS (
    SELECT country, COUNT(DISTINCT invoice_no) AS sales_orders, SUM(revenue) AS sales_revenue
    FROM sales GROUP BY country
),
returns_by_country AS (
    SELECT country, COUNT(DISTINCT invoice_no) AS cancelled_orders,
           -SUM(revenue) AS returned_value
    FROM returns GROUP BY country
)
SELECT
    s.country,
    s.sales_orders,
    COALESCE(r.cancelled_orders, 0) AS cancelled_orders,
    ROUND(COALESCE(r.cancelled_orders, 0) * 100.0
          / (s.sales_orders + COALESCE(r.cancelled_orders, 0)), 2) AS cancellation_rate_pct,
    ROUND(COALESCE(r.returned_value, 0), 2) AS returned_value,
    ROUND(COALESCE(r.returned_value, 0) * 100.0 / s.sales_revenue, 2) AS returned_value_share_pct
FROM sales_by_country s
LEFT JOIN returns_by_country r ON r.country = s.country
ORDER BY cancellation_rate_pct DESC;
