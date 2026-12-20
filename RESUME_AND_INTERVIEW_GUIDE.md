# Resume & Interview Guide — E-commerce Sales Dashboard

## Paste-ready resume entry

**E-commerce Sales Dashboard** — Data Analysis · Python, SQL, Excel, Streamlit
GitHub: https://github.com/ishac09/Ecommerce-Sales-Dashboard

- Analysed 541,909 e-commerce transactions (UCI Online Retail, £10.25M revenue, 19,773
  orders) with a documented cleaning pipeline (duplicates, cancellations, non-product
  codes) and built KPI reporting for revenue, AOV (£518), repeat-customer rate (65.3%)
  and cancellation rate (16.3%).
- Wrote 12 SQL business queries (CTEs, window functions for MoM growth and Pareto
  analysis) and cross-validated SQL totals against pandas; found the top 5% of
  customers drive 50.4% of revenue and Nov 2011 revenue (£1.45M) was 2.9× the
  February trough.
- Delivered an Excel dashboard and an interactive Streamlit app with date/country
  filters, RFM customer segmentation (Champions = 66% of known-customer revenue) and
  cohort retention analysis to identify at-risk customers for win-back campaigns.

**Shorter 2-bullet version** (if space is tight):

- Cleaned and analysed 541,909 e-commerce transactions (£10.25M revenue) in Python;
  built KPI, RFM segmentation and cohort retention analysis, finding Champions drive
  66% of revenue and repeat customers 65.3% of the base.
- Wrote 12 SQL queries (window functions, CTEs) validated against pandas, and delivered
  Excel + Streamlit dashboards with interactive filters.

> Do **not** add Power BI to your resume from this project until you have actually
> built the Power BI version yourself using `POWER_BI_BUILD_GUIDE.md`.

## 60-second pitch

"I took the UCI Online Retail dataset — about 542,000 transaction lines from a UK
giftware retailer. First I cleaned it with a documented log: duplicates, cancellations
kept aside for return analysis, postage and other non-product codes removed, leaving
522,537 sales lines worth £10.25 million across 19,773 orders. Then I built KPIs —
AOV £518, repeat rate 65%, cancellation rate 16% — and answered business questions
three ways: pandas analysis, 12 SQL queries that I cross-checked against pandas, and
dashboards in Excel and Streamlit. The interesting findings were how wholesale the
business is — 281 items per order, no Saturday orders — how seasonal it is, with
November revenue nearly triple February's, and how concentrated revenue is: RFM
Champions are a quarter of customers but two-thirds of revenue. That points to
retention and win-back campaigns as the biggest lever."

## Interview Q&A

**How did you clean the data?**
Exact duplicates (5,268) removed; cancellations (InvoiceNo starting with 'C', 9,251
lines) separated — excluded from sales KPIs but kept for return-rate analysis;
non-positive quantity/price lines removed as stock adjustments; non-product codes
(postage POST/DOT, manual M, bank charges, gift vouchers) removed. Every step is
counted in `outputs/cleaning_log.csv`. Missing CustomerID (14.7% of revenue) was kept
for revenue but excluded from customer-level metrics — dropping it would understate
revenue by £1.5M.

**What is AOV and why is yours so high (£518)?**
AOV = total revenue / number of orders. It's high because this retailer sells mainly to
wholesalers: 281 items per order, median order £302, orders peak Thursday midday with
none on Saturday. I report median alongside mean because a few huge orders (one
80,995-unit order) skew the mean.

**Explain RFM segmentation.**
Each customer gets recency (days since last order), frequency (order count) and
monetary (total spend) quintile scores 1–5. I used rank-based quintiles because
frequency has many ties. Score combinations map to named segments: Champions
(recent + frequent, 66% of revenue), At Risk (were frequent, now lapsing — win-back
targets), Lost, etc. It turns a customer list into actionable groups.

**What does cohort retention show?**
Customers grouped by first-purchase month; each cell is the % who ordered again that
many months later. The Dec 2010 cohort retained 36–40% monthly; later cohorts start
lower (~15–25% in month 1) and rise towards Christmas — consistent with seasonal
wholesale reordering.

**How did you calculate MoM growth in SQL?**
Monthly revenue in a CTE, then `LAG(revenue) OVER (ORDER BY month)` for the previous
month and `(revenue - lag) * 100.0 / lag`. Same query also produces cumulative revenue
with `SUM(...) OVER (ORDER BY month)`. I flagged partial first/last months so nobody
misreads the Dec 2011 "drop".

**What is Pareto analysis here?**
Ranking customers/products by revenue and plotting cumulative share: top 20% of
products = 79.2% of revenue; top 5% of customers = 50.4%. It tells the business where
focus and protection matter most.

**Why is the cancellation rate 16.3% — is that returns?**
It's cancelled invoices (3,836) over all invoices; returned value is 8.7% of sales.
Some are partial cancellations/amendments typical in wholesale, not just consumer
returns — I report both invoice rate and value share so it isn't overstated.

**What would you do next with more data?**
Cost/margin data for profitability by product, payment/channel fields, and a second
year to separate seasonality from growth. Also customer-level margin for RFM instead of
revenue-only.

## Run-it-yourself checklist (before interviews)

- [ ] Clone the repo, `pip install -r requirements.txt`, run `streamlit run app.py`,
      change the date/country filters and check the KPI cards move.
- [ ] Run `python src/analysis.py` once (downloads the UCI data) and confirm the
      printed KPIs match the README.
- [ ] Open the Excel dashboard and find the monthly trend chart + RFM sheet.
- [ ] Read 3 of the SQL queries and be able to explain `LAG`, `RANK` and the CTEs.
- [ ] Build the Power BI version from `POWER_BI_BUILD_GUIDE.md` if you want Power BI
      on your resume.
