"""E-commerce Sales Dashboard (Streamlit).

Reads only the aggregated CSVs in outputs/, so it runs from a fresh repo clone
without the raw dataset:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"

st.set_page_config(page_title="E-commerce Sales Dashboard", layout="wide")


@st.cache_data
def load(name: str, **kw) -> pd.DataFrame:
    return pd.read_csv(OUT / name, **kw)


daily = load("daily_country.csv", parse_dates=["date"])
monthly = load("monthly_revenue.csv", parse_dates=["month"])
products = load("top_products.csv")
countries = load("top_countries.csv")
rfm = load("rfm_segments.csv")
cohort = load("cohort_retention.csv", index_col=0)
weekday = load("weekday_pattern.csv")
hour = load("hour_pattern.csv")
kpi = load("kpi_summary.csv", index_col=0)["value"]

st.title("E-commerce Sales Dashboard")
st.caption("UCI Online Retail · UK online giftware retailer · 1 Dec 2010 – 9 Dec 2011 · GBP (£) · "
           "cleaned sales only (cancellations excluded)")

# ---------------------------------------------------------------- filters
with st.sidebar:
    st.header("Filters")
    dmin, dmax = daily["date"].min().date(), daily["date"].max().date()
    date_range = st.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax)
    all_countries = sorted(daily["Country"].unique())
    chosen = st.multiselect("Countries (empty = all)", all_countries)
    st.markdown("---")
    st.markdown("Filters apply to KPIs, trend and country charts. "
                "Products, RFM and cohort views are for the full period.")

start, end = (date_range if len(date_range) == 2 else (dmin, dmax))
f = daily[(daily["date"].dt.date >= start) & (daily["date"].dt.date <= end)]
if chosen:
    f = f[f["Country"].isin(chosen)]

# ---------------------------------------------------------------- KPIs
revenue, orders, units = f["revenue"].sum(), f["orders"].sum(), f["units"].sum()
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Revenue", f"£{revenue:,.0f}")
c2.metric("Orders", f"{orders:,}")
c3.metric("Avg order value", f"£{revenue / orders:,.2f}" if orders else "—")
c4.metric("Units sold", f"{units:,}")
c5.metric("Items / order", f"{units / orders:.1f}" if orders else "—")
st.caption(f"Full period: repeat-customer rate {float(kpi['repeat_customer_rate_pct']):.1f}% · "
           f"cancellation rate {float(kpi['cancellation_rate_pct']):.1f}% of invoices · "
           f"UK share {float(kpi['uk_revenue_share_pct']):.1f}% of revenue")

# ---------------------------------------------------------------- trend
st.subheader("Revenue trend")
trend = (f.assign(month=f["date"].dt.to_period("M").dt.to_timestamp())
           .groupby("month").agg(revenue=("revenue", "sum"), orders=("orders", "sum"))
           .reset_index())
trend["mom_growth_pct"] = trend["revenue"].pct_change() * 100
col_a, col_b = st.columns([3, 2])
with col_a:
    st.plotly_chart(px.bar(trend, x="month", y="revenue", title="Monthly revenue (£)"),
                    use_container_width=True)
with col_b:
    st.dataframe(trend.assign(month=trend["month"].dt.strftime("%Y-%m")).round(1),
                 use_container_width=True, hide_index=True)
st.caption("Dec 2010 and Dec 2011 are partial months in the source data.")

# ---------------------------------------------------------------- products / countries
col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Top 10 products (full period)")
    top = products.head(10)
    st.plotly_chart(px.bar(top, x="revenue", y="Description", orientation="h",
                           title="Revenue by product (£)").update_layout(
                               yaxis={"categoryorder": "total ascending"}),
                    use_container_width=True)
with col_b:
    st.subheader("Top countries (filtered)")
    by_country = (f.groupby("Country").agg(revenue=("revenue", "sum"),
                                           orders=("orders", "sum"))
                    .reset_index().sort_values("revenue", ascending=False).head(10))
    by_country["aov"] = by_country["revenue"] / by_country["orders"]
    st.plotly_chart(px.bar(by_country, x="revenue", y="Country", orientation="h",
                           title="Revenue by country (£)").update_layout(
                               yaxis={"categoryorder": "total ascending"}),
                    use_container_width=True)
    st.dataframe(by_country.round(1), use_container_width=True, hide_index=True)

# ---------------------------------------------------------------- patterns
st.subheader("When do customers order?")
col_a, col_b = st.columns(2)
with col_a:
    st.plotly_chart(px.bar(weekday, x="weekday", y="orders", title="Orders by weekday"),
                    use_container_width=True)
with col_b:
    st.plotly_chart(px.bar(hour, x="hour", y="orders", title="Orders by hour of day"),
                    use_container_width=True)
st.caption("No Saturday orders and a midday peak — a B2B/wholesale ordering pattern.")

# ---------------------------------------------------------------- RFM + cohort
st.subheader("RFM customer segments")
st.plotly_chart(px.bar(rfm, x="segment", y="revenue_share_pct",
                       title="Share of known-customer revenue by segment (%)"),
                use_container_width=True)
st.dataframe(rfm.round(1), use_container_width=True, hide_index=True)

st.subheader("Cohort retention (% ordering again, by months since first purchase)")
st.plotly_chart(px.imshow(cohort.iloc[:, :12], text_auto=".0f", aspect="auto",
                          labels={"x": "Months since first purchase",
                                  "y": "Cohort month", "color": "% retained"},
                          color_continuous_scale="YlGnBu"),
                use_container_width=True)

st.markdown("---")
st.caption("Data: UCI Online Retail (CC BY 4.0). Revenue excludes cancellations, postage and "
           "non-product codes. Customer metrics use known CustomerID only "
           f"({float(kpi['revenue_missing_customer_pct']):.1f}% of revenue has no customer ID).")
