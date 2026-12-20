# Power BI Build Guide — E-commerce Sales Dashboard

Recreate this dashboard in Power BI Desktop (free) from the aggregated CSVs in
`outputs/`. This takes ~1–2 hours. **Only add Power BI to your resume after you have
built this yourself** — then you can honestly say "rebuilt the dashboard in Power BI
with DAX measures".

## 1. Load the data

Home → Get Data → Text/CSV, load these files from `outputs/`:

| File | Use |
|---|---|
| `daily_country.csv` | Main fact table (date × country revenue/orders/units) |
| `monthly_revenue.csv` | Monthly trend |
| `top_products.csv` | Product table (top 100) |
| `top_countries.csv` | Country table |
| `rfm_segments.csv` | RFM segment summary |
| `cohort_retention.csv` | Cohort matrix (unpivot in Power Query: select cohort_month → Unpivot Other Columns, rename Attribute→period, Value→retention_pct) |

In Power Query for `daily_country`: set `date` to Date type, `revenue` to Decimal.
Close & Apply.

## 2. Create a date table

Modeling → New Table:

```DAX
DateTable = CALENDAR(DATE(2010,12,1), DATE(2011,12,9))
```

Add columns: `Year = YEAR([Date])`, `Month = FORMAT([Date], "yyyy-mm")`,
`MonthName = FORMAT([Date], "mmm yy")`, `Weekday = FORMAT([Date], "ddd")`.
Relate `DateTable[Date]` → `daily_country[date]` (one-to-many).

## 3. DAX measures (on daily_country)

```DAX
Total Revenue = SUM(daily_country[revenue])
Total Orders = SUM(daily_country[orders])
Units Sold = SUM(daily_country[units])
AOV = DIVIDE([Total Revenue], [Total Orders])
Items per Order = DIVIDE([Units Sold], [Total Orders])
Revenue Share % =
    DIVIDE([Total Revenue],
           CALCULATE([Total Revenue], ALL(daily_country[Country])))
MoM Growth % =
    VAR CurrentMonth = [Total Revenue]
    VAR PrevMonth = CALCULATE([Total Revenue], DATEADD(DateTable[Date], -1, MONTH))
    RETURN DIVIDE(CurrentMonth - PrevMonth, PrevMonth)
Cumulative Revenue =
    CALCULATE([Total Revenue],
              FILTER(ALL(DateTable), DateTable[Date] <= MAX(DateTable[Date])))
```

Sanity check: with no filters, Total Revenue should read **£10,247,219** and Total
Orders **19,773** — matching the Python/SQL pipeline.

## 4. Build page 1 — Sales Overview

- **KPI cards** (Card visuals): Total Revenue, Total Orders, AOV, Items per Order.
- **Column chart:** Axis = `DateTable[MonthName]` (sort by Month), Values = Total Revenue.
  Note in a text box: "Dec 2010 & Dec 2011 partial".
- **Bar chart:** Axis = Country, Values = Total Revenue (Top N filter = 10).
- **Bar chart:** Axis = Description (top_products), Values = revenue (Top N = 10).
- **Slicers:** Date range (DateTable[Date]) and Country — check cards respond.
- Format revenue as £ with 0 decimals; set a consistent theme colour.

## 5. Build page 2 — Customers

- **Bar chart:** RFM segment vs revenue_share_pct from `rfm_segments`.
- **Table:** segment, customers, revenue, avg_frequency, avg_monetary.
- **Matrix visual:** Rows = cohort_month, Columns = period, Values = retention_pct,
  with conditional formatting (background colour scale) — this is your cohort heatmap.
- Text box with 2–3 insights (Champions 66% of revenue; repeat rate 65.3%).

## 6. Finish

- Rename pages, add a title text box on each, align visuals (Format → Align).
- Save as `ecommerce_sales_dashboard.pbix`. Screenshot both pages for LinkedIn/portfolio.
- Optional: publish to Power BI Service (free account) and link it in the repo README.

## Resume line you can then honestly add

"Rebuilt the sales dashboard in Power BI (DAX measures for AOV, MoM growth and revenue
share; date-table model with country/date slicers) and validated totals against the
Python/SQL pipeline."
