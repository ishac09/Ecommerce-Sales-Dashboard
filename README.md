# E-commerce Sales Dashboard

End-to-end sales analysis of a UK online giftware retailer: **541,909 raw transaction
lines cleaned to 522,537 sales lines**, analysed with **Python (pandas), SQL (SQLite,
12 business queries), Excel and a Streamlit dashboard** — with RFM customer
segmentation, cohort retention and Pareto analysis.

![All outputs in one frame](charts/00_all_outputs_one_frame.svg)

## Headline KPIs (1 Dec 2010 – 9 Dec 2011, GBP)

| KPI | Value |
|---|---|
| Total revenue (cleaned sales) | **£10,247,219** |
| Orders | **19,773** |
| Customers (known ID) | 4,334 across 38 countries |
| Average order value | **£518.24** (median £302.20) |
| Items per order | 281.3 (wholesale-style baskets) |
| Repeat-customer rate | **65.3%** (avg 4.25 orders/customer) |
| Cancellation rate | 16.3% of invoices; returned value £893,980 (8.7% of sales) |
| UK revenue share | 85.1% |
| Peak month | Nov 2011 — £1,452,116 (pre-Christmas) |

## Key insights

1. **Strong Christmas seasonality.** Revenue climbs Sep (£1.03M) → Oct (£1.10M) →
   Nov 2011 (£1.45M, +31.6% MoM), roughly **2.9× the February trough** (£0.51M).
   Inventory, staffing and marketing should be planned around an autumn ramp, not a
   flat monthly target. *(Dec 2010/2011 are partial months in the data.)*
2. **This is a wholesale business, not typical retail.** AOV is £518 with 281 items per
   order, orders peak on **Thursday** and around **midday**, and there are **no Saturday
   orders**. Baskets of £500+ are only 23.8% of orders but **66% of revenue** — protecting
   large-account relationships matters more than chasing small orders.
3. **Revenue is concentrated in loyal customers.** **Champions** (25.8% of known
   customers) drive **66.0%** of known-customer revenue; the top 5% of customers alone
   account for 50.4%. By Nov 2011, **~88% of known-customer revenue came from returning
   customers**, so retention beats acquisition for growth here.
4. **Cohorts retain unusually well — early ones best.** The Dec 2010 cohort still had
   36–40% of customers ordering in each of months 1–5; later cohorts retain ~15–25% in
   month 1, rising again towards Christmas. A win-back push for the *At Risk* (372
   customers, £324k historical revenue) and *Hibernating* segments is the obvious lever.
5. **UK-dominated, with high-value export pockets.** UK = 85.1% of revenue, but
   Netherlands orders average **£3,053 AOV** (93 orders, 9 customers) and Australia
   £2,466 — a handful of large overseas wholesale accounts worth dedicated account
   management. Germany is the largest non-UK customer base (94 customers).
6. **Cancellations are material.** 3,836 cancelled invoices (16.3%) worth £893,980
   (8.7% of sales value). The UK return-value share is 9.3%; Germany cancels 24.8% of
   invoices but only 3.5% of value (small orders). Root-causing UK cancellations is the
   biggest margin-protection opportunity in the data.
7. **Product Pareto is textbook.** The top 20% of 3,907 products generate **79.2%** of
   revenue; the £2–£5 price band alone is 40.0%. Top seller: *Regency Cakestand 3 Tier*
   (£174k). Note *Paper Craft, Little Birdie* (£168k) is a single 80,995-unit wholesale
   order — flagged, not treated as organic demand.

## Dataset & cleaning

**Source:** [UCI Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail)
(UCI Machine Learning Repository, CC BY 4.0) — transactions of a UK-based online
retailer selling giftware, largely to wholesalers. Raw data is **not** redistributed in
this repo; `src/analysis.py` downloads it from UCI on first run.

Cleaning is fully logged in [`outputs/cleaning_log.csv`](outputs/cleaning_log.csv):

| Step | Rows removed |
|---|---|
| Exact duplicate rows | 5,268 |
| Cancellations (InvoiceNo starts with `C`) — kept aside for return analysis | 9,251 |
| Non-positive quantity (stock adjustments) | 1,336 |
| Zero/negative unit price | 1,176 |
| Non-product codes (postage, manual, bank charges, gift vouchers) | 2,341 |
| **Clean sales lines** | **522,537** (from 541,909) |

Missing `CustomerID` (14.7% of revenue) is **kept for revenue KPIs** and excluded only
from customer-level analysis (RFM, cohorts, repeat rate) — dropping it would understate
revenue. Missing descriptions are filled from the modal description per stock code.

## What's in the repo

```
├── app.py                     Streamlit dashboard (filters, KPIs, RFM, cohorts)
├── src/analysis.py            Reproducible pipeline: download → clean → analyse → charts/Excel/SQL
├── sql/analysis_queries.sql   12 business queries (window functions, CTEs, RANK, LAG)
├── notebooks/                 EDA walkthrough notebook
├── outputs/                   Aggregated CSVs + metrics.json + sql_results/ (12 query outputs)
├── charts/                    PNG + SVG charts, incl. one-frame summary
├── dashboard/                 Excel dashboard (generated locally / in zip)
├── RESUME_AND_INTERVIEW_GUIDE.md
└── POWER_BI_BUILD_GUIDE.md    Recreate this dashboard in Power BI (step-by-step + DAX)
```

## SQL

12 queries in [`sql/analysis_queries.sql`](sql/analysis_queries.sql), all executed by the
pipeline against SQLite with results in `outputs/sql_results/`: headline KPIs, monthly
revenue with MoM growth (`LAG`) and cumulative revenue, top products/countries
(`RANK`), repeat-customer rate, RFM base table, basket-size bands, weekday/hour
pattern, customer Pareto, price-band analysis, new vs returning revenue, and
cancellations by country. SQL totals are cross-checked against pandas in the pipeline
(revenue £10,247,219.32 and 19,773 orders match exactly).

## How to run

```bash
pip install -r requirements.txt
python src/analysis.py        # downloads data, regenerates outputs/charts/Excel/SQL results
streamlit run app.py          # interactive dashboard (works from aggregated CSVs alone)
```

Excel dashboard: `dashboard/ecommerce_sales_dashboard.xlsx` (KPI cards, monthly trend,
top products/countries, RFM and cohort sheets) — generated by the pipeline.

## Methods

- **RFM:** recency/frequency/monetary quintile scores (rank-based, tie-safe) mapped to
  8 named segments (Champions, Loyal, Potential Loyalists, New, Needs Attention,
  At Risk, Hibernating, Lost).
- **Cohorts:** customers grouped by first-purchase month; retention = % ordering again
  in each subsequent month.
- **Pareto:** cumulative revenue share across ranked customers/products.

## Limitations

- Single retailer, ~13 months, giftware/wholesale — patterns (AOV, basket size, weekday
  profile) do not generalise to consumer retail.
- No cost, discount, payment-method or channel fields, so profit margin and
  payment/channel analysis are not possible from this dataset (price-band and
  cancellation analysis are used instead).
- 14.7% of revenue has no CustomerID; customer metrics cover known IDs only.
- First/last months are partial (data starts 1 Dec 2010, ends 9 Dec 2011); MoM growth
  around them is not meaningful.
- Wholesale bulk orders (e.g. one 80,995-unit order) inflate AOV and
  items-per-order; medians are reported alongside means for this reason.
