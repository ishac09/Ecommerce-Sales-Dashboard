"""E-commerce Sales Dashboard — reproducible analysis pipeline.

Dataset: UCI Online Retail (UK online retailer, Dec 2010 - Dec 2011), CC BY 4.0.
Downloads the raw file if missing, cleans it with documented rules, computes KPIs,
RFM segments and cohort retention, executes the SQL in sql/analysis_queries.sql
against SQLite, and writes aggregated CSVs, charts (PNG+SVG) and an Excel dashboard.

Usage:
    python src/analysis.py                 # download raw data if needed, run all
    python src/analysis.py --raw path/to/Online Retail.xlsx
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
UCI_URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
NON_PRODUCT_CODES = {
    "POST", "DOT", "M", "m", "C2", "D", "S", "BANK CHARGES", "AMAZONFEE",
    "CRUK", "PADS", "B",
}
GBP = "\u00a3"

plt.rcParams.update({
    "figure.dpi": 150, "savefig.dpi": 150, "font.size": 10,
    "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25,
})
TEAL, NAVY, ORANGE, GREY = "#0e7c7b", "#1f3a5f", "#e67e22", "#7f8c8d"


def money(x: float) -> str:
    return f"{GBP}{x:,.0f}"


# --------------------------------------------------------------------------- data
def ensure_raw(raw_path: Path) -> Path:
    if raw_path.exists():
        return raw_path
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading UCI Online Retail from {UCI_URL} ...")
    with urllib.request.urlopen(UCI_URL) as resp:  # noqa: S310 (fixed UCI URL)
        blob = resp.read()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        name = [n for n in zf.namelist() if n.lower().endswith(".xlsx")][0]
        raw_path.write_bytes(zf.read(name))
    return raw_path


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Apply documented cleaning rules; return (sales, returns, cleaning_log)."""
    log = []

    def record(step: str, before: int, after: int, note: str) -> None:
        log.append({"step": step, "rows_before": before, "rows_removed": before - after,
                    "rows_after": after, "note": note})

    df = df.copy()
    df["InvoiceNo"] = df["InvoiceNo"].astype(str)
    df["StockCode"] = df["StockCode"].astype(str).str.strip()
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"])
    start = len(df)

    df = df.drop_duplicates()
    record("Remove exact duplicate rows", start, len(df), "Same invoice/line repeated verbatim")

    is_cancel = df["InvoiceNo"].str.startswith("C")
    returns = df[is_cancel].copy()
    before = len(df)
    df = df[~is_cancel]
    record("Separate cancellations (InvoiceNo starts with 'C')", before, len(df),
           "Kept aside for return-rate analysis, excluded from sales KPIs")

    before = len(df)
    df = df[df["Quantity"] > 0]
    record("Remove non-positive quantity lines", before, len(df),
           "Stock adjustments/write-offs (mostly zero-price), not sales")

    before = len(df)
    df = df[df["UnitPrice"] > 0]
    record("Remove zero/negative unit-price lines", before, len(df),
           "Free/manual lines with no revenue value")

    is_gift = df["StockCode"].str.lower().str.startswith("gift_")
    before = len(df)
    df = df[~df["StockCode"].isin(NON_PRODUCT_CODES) & ~is_gift]
    record("Remove non-product stock codes", before, len(df),
           "Postage (POST/DOT/C2), manual (M), discounts, bank charges, gift vouchers")

    # Fill missing descriptions from the modal description for the same stock code.
    mode_desc = (df.dropna(subset=["Description"])
                   .groupby("StockCode")["Description"]
                   .agg(lambda s: s.mode().iat[0]))
    df["Description"] = df["Description"].fillna(df["StockCode"].map(mode_desc)).fillna("UNKNOWN")
    df["Description"] = df["Description"].str.strip().str.title()

    df["Revenue"] = df["Quantity"] * df["UnitPrice"]
    returns["Revenue"] = returns["Quantity"] * returns["UnitPrice"]
    df = df.sort_values("InvoiceDate").reset_index(drop=True)
    return df, returns, pd.DataFrame(log)


# --------------------------------------------------------------------------- KPIs
def compute(sales: pd.DataFrame, returns: pd.DataFrame) -> dict:
    out: dict = {}
    orders = sales.groupby("InvoiceNo").agg(
        revenue=("Revenue", "sum"), items=("Quantity", "sum"),
        lines=("StockCode", "count"), date=("InvoiceDate", "min"),
        customer=("CustomerID", "first"), country=("Country", "first"))
    known = sales.dropna(subset=["CustomerID"])
    cust_orders = known.groupby("CustomerID")["InvoiceNo"].nunique()
    total_invoices = sales["InvoiceNo"].nunique() + returns["InvoiceNo"].nunique()

    kpi = {
        "date_min": str(sales["InvoiceDate"].min().date()),
        "date_max": str(sales["InvoiceDate"].max().date()),
        "total_revenue_gbp": round(float(sales["Revenue"].sum()), 2),
        "total_orders": int(sales["InvoiceNo"].nunique()),
        "total_line_items": int(len(sales)),
        "units_sold": int(sales["Quantity"].sum()),
        "unique_customers_known": int(sales["CustomerID"].nunique()),
        "unique_products": int(sales["StockCode"].nunique()),
        "countries": int(sales["Country"].nunique()),
        "avg_order_value_gbp": round(float(orders["revenue"].mean()), 2),
        "median_order_value_gbp": round(float(orders["revenue"].median()), 2),
        "items_per_order": round(float(orders["items"].mean()), 2),
        "lines_per_order": round(float(orders["lines"].mean()), 2),
        "repeat_customer_rate_pct": round(float((cust_orders > 1).mean() * 100), 2),
        "avg_orders_per_customer": round(float(cust_orders.mean()), 2),
        "cancelled_invoices": int(returns["InvoiceNo"].nunique()),
        "cancellation_rate_pct": round(float(returns["InvoiceNo"].nunique() / total_invoices * 100), 2),
        "returned_value_gbp": round(float(-returns["Revenue"].sum()), 2),
        "returned_value_share_pct": round(float(-returns["Revenue"].sum() / sales["Revenue"].sum() * 100), 2),
        "revenue_missing_customer_pct": round(
            float(sales.loc[sales["CustomerID"].isna(), "Revenue"].sum() / sales["Revenue"].sum() * 100), 2),
        "uk_revenue_share_pct": round(
            float(sales.loc[sales["Country"] == "United Kingdom", "Revenue"].sum()
                  / sales["Revenue"].sum() * 100), 2),
    }
    out["kpi"] = kpi
    out["orders"] = orders

    # Monthly revenue (note first/last months are partial: 1 Dec 2010 - 9 Dec 2011)
    monthly = (sales.set_index("InvoiceDate").resample("M")
               .agg(revenue=("Revenue", "sum"), orders=("InvoiceNo", "nunique"),
                    customers=("CustomerID", "nunique"), units=("Quantity", "sum"))
               .reset_index().rename(columns={"InvoiceDate": "month"}))
    monthly["month"] = monthly["month"].dt.to_period("M").dt.to_timestamp()
    monthly["aov"] = monthly["revenue"] / monthly["orders"]
    monthly["mom_growth_pct"] = monthly["revenue"].pct_change() * 100
    monthly["is_partial"] = [True] + [False] * (len(monthly) - 2) + [True]
    out["monthly"] = monthly

    products = (sales.groupby(["StockCode", "Description"])
                .agg(revenue=("Revenue", "sum"), units=("Quantity", "sum"),
                     orders=("InvoiceNo", "nunique"))
                .reset_index().sort_values("revenue", ascending=False))
    products["revenue_share_pct"] = products["revenue"] / products["revenue"].sum() * 100
    products["cumulative_share_pct"] = products["revenue_share_pct"].cumsum()
    out["products"] = products

    countries = (sales.groupby("Country")
                 .agg(revenue=("Revenue", "sum"), orders=("InvoiceNo", "nunique"),
                      customers=("CustomerID", "nunique"), units=("Quantity", "sum"))
                 .reset_index().sort_values("revenue", ascending=False))
    countries["revenue_share_pct"] = countries["revenue"] / countries["revenue"].sum() * 100
    countries["aov"] = countries["revenue"] / countries["orders"]
    out["countries"] = countries

    sales = sales.assign(weekday=sales["InvoiceDate"].dt.day_name(),
                         dow=sales["InvoiceDate"].dt.dayofweek,
                         hour=sales["InvoiceDate"].dt.hour)
    out["weekday"] = (sales.groupby(["dow", "weekday"])
                      .agg(revenue=("Revenue", "sum"), orders=("InvoiceNo", "nunique"))
                      .reset_index().sort_values("dow"))
    out["hour"] = (sales.groupby("hour")
                   .agg(revenue=("Revenue", "sum"), orders=("InvoiceNo", "nunique"))
                   .reset_index())
    out["sales"] = sales

    # Pareto: share of revenue from top X% of customers / products
    cust_rev = known.groupby("CustomerID")["Revenue"].sum().sort_values(ascending=False)
    pareto = {}
    for pct in (5, 10, 20):
        n = max(1, int(len(cust_rev) * pct / 100))
        pareto[f"top_{pct}pct_customers_revenue_share"] = round(
            float(cust_rev.head(n).sum() / cust_rev.sum() * 100), 2)
        n_p = max(1, int(len(products) * pct / 100))
        pareto[f"top_{pct}pct_products_revenue_share"] = round(
            float(products.head(n_p)["revenue"].sum() / products["revenue"].sum() * 100), 2)
    # How many customers/products make 80% of revenue?
    for name, series in (("customers", cust_rev), ("products", products["revenue"])):
        cum = series.cumsum() / series.sum()
        pareto[f"pct_{name}_for_80pct_revenue"] = round(float((cum <= 0.80).mean() * 100), 2)
    out["pareto"] = pareto

    # Daily x country aggregate so the Streamlit app can filter without raw data
    daily_country = (sales.assign(date=sales["InvoiceDate"].dt.date)
                     .groupby(["date", "Country"])
                     .agg(revenue=("Revenue", "sum"), orders=("InvoiceNo", "nunique"),
                          units=("Quantity", "sum"))
                     .reset_index())
    out["daily_country"] = daily_country
    return out


# --------------------------------------------------------------------------- RFM
def rfm(sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    known = sales.dropna(subset=["CustomerID"]).copy()
    snapshot = known["InvoiceDate"].max() + pd.Timedelta(days=1)
    r = known.groupby("CustomerID").agg(
        recency_days=("InvoiceDate", lambda s: (snapshot - s.max()).days),
        frequency=("InvoiceNo", "nunique"),
        monetary=("Revenue", "sum")).reset_index()

    def score(series: pd.Series, ascending: bool) -> pd.Series:
        ranks = series.rank(method="first", ascending=ascending)
        return pd.qcut(ranks, 5, labels=[1, 2, 3, 4, 5]).astype(int)

    r["R"] = score(r["recency_days"], ascending=False)  # recent = high score
    r["F"] = score(r["frequency"], ascending=True)
    r["M"] = score(r["monetary"], ascending=True)

    def segment(row: pd.Series) -> str:
        R, F, M = row["R"], row["F"], row["M"]
        if R >= 4 and F >= 4:
            return "Champions"
        if F >= 4:
            return "Loyal Customers"
        if R >= 4 and F >= 2:
            return "Potential Loyalists"
        if R >= 4:
            return "New Customers"
        if R == 3:
            return "Needs Attention"
        if R <= 2 and F >= 3:
            return "At Risk"
        if R == 1 and F == 1:
            return "Lost"
        return "Hibernating"

    r["segment"] = r.apply(segment, axis=1)
    summary = (r.groupby("segment")
               .agg(customers=("CustomerID", "count"), revenue=("monetary", "sum"),
                    avg_recency_days=("recency_days", "mean"),
                    avg_frequency=("frequency", "mean"),
                    avg_monetary=("monetary", "mean"))
               .reset_index().sort_values("revenue", ascending=False))
    summary["customer_share_pct"] = summary["customers"] / summary["customers"].sum() * 100
    summary["revenue_share_pct"] = summary["revenue"] / summary["revenue"].sum() * 100
    return r, summary


# --------------------------------------------------------------------------- cohort
def cohort(sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    known = sales.dropna(subset=["CustomerID"]).copy()
    known["order_month"] = known["InvoiceDate"].dt.to_period("M")
    first = known.groupby("CustomerID")["order_month"].min().rename("cohort_month")
    known = known.join(first, on="CustomerID")
    known["period"] = (known["order_month"] - known["cohort_month"]).apply(lambda x: x.n)
    counts = (known.groupby(["cohort_month", "period"])["CustomerID"].nunique()
              .unstack(fill_value=0))
    sizes = counts[0].rename("cohort_size")
    retention = counts.div(sizes, axis=0) * 100
    # Mask cohort periods beyond the data window (not true zeros)
    max_period = known["period"].max()
    for i, cohort_month in enumerate(counts.index):
        start_offset = (cohort_month - counts.index.min()).n
        for j in counts.columns:
            if start_offset + j > max_period:
                retention.iloc[i, j] = np.nan
    retention.index = retention.index.astype(str)
    sizes.index = sizes.index.astype(str)
    return retention.round(2), sizes.reset_index()


# --------------------------------------------------------------------------- charts
def save(fig: plt.Figure, name: str) -> None:
    for ext in ("png", "svg"):
        fig.savefig(ROOT / "charts" / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def charts(res: dict, rfm_summary: pd.DataFrame, retention: pd.DataFrame) -> None:
    monthly, products, countries = res["monthly"], res["products"], res["countries"]
    kpi = res["kpi"]

    fig, ax = plt.subplots(figsize=(10, 4.2))
    labels = monthly["month"].dt.strftime("%b %y")
    colors = [GREY if p else TEAL for p in monthly["is_partial"]]
    ax.bar(labels, monthly["revenue"] / 1000, color=colors)
    ax.set_ylabel(f"Revenue ({GBP}000s)")
    ax.set_title("Monthly revenue (grey = partial month)")
    plt.setp(ax.get_xticklabels(), rotation=40, ha="right")
    save(fig, "01_monthly_revenue")

    top = products.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.barh(top["Description"].str.slice(0, 42), top["revenue"] / 1000, color=NAVY)
    ax.set_xlabel(f"Revenue ({GBP}000s)")
    ax.set_title("Top 10 products by revenue")
    save(fig, "02_top_products")

    top_c = countries.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.barh(top_c["Country"], top_c["revenue"] / 1000, color=TEAL)
    ax.set_xlabel(f"Revenue ({GBP}000s, log scale)")
    ax.set_xscale("log")
    ax.set_title("Top 10 countries by revenue (UK dominates)")
    save(fig, "03_top_countries")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    wd = res["weekday"]
    axes[0].bar(wd["weekday"].str.slice(0, 3), wd["orders"], color=TEAL)
    axes[0].set_title("Orders by weekday")
    axes[0].tick_params(axis="x", rotation=40)
    hr = res["hour"]
    axes[1].bar(hr["hour"], hr["orders"], color=ORANGE)
    axes[1].set_title("Orders by hour of day")
    axes[1].set_xlabel("Hour")
    save(fig, "04_weekday_hour")

    seg = rfm_summary.sort_values("revenue")
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.barh(seg["segment"], seg["revenue"] / 1000, color=NAVY)
    for i, (rev, share) in enumerate(zip(seg["revenue"], seg["revenue_share_pct"])):
        ax.text(rev / 1000 + 8, i, f"{share:.1f}%", va="center", fontsize=9)
    ax.set_xlabel(f"Revenue ({GBP}000s)")
    ax.set_title("RFM segments: revenue and share")
    save(fig, "05_rfm_segments")

    fig, ax = plt.subplots(figsize=(11, 5))
    data = retention.iloc[:, :12]
    im = ax.imshow(data.values, cmap="YlGnBu", vmin=0, vmax=60, aspect="auto")
    ax.set_xticks(range(len(data.columns)), [f"M{c}" for c in data.columns])
    ax.set_yticks(range(len(data.index)), data.index)
    ax.set_xlabel("Months since first purchase")
    ax.set_ylabel("Cohort (first-purchase month)")
    ax.set_title("Cohort retention (% of cohort ordering again)")
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data.values[i, j]
            if v > 0:
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if v > 35 else "black")
    fig.colorbar(im, ax=ax, label="% retained")
    ax.grid(False)
    save(fig, "06_cohort_retention")

    cum = products["cumulative_share_pct"].values
    x = np.arange(1, len(cum) + 1) / len(cum) * 100
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.plot(x, cum, color=TEAL, lw=2)
    ax.axhline(80, color=GREY, ls="--", lw=1)
    ax.axvline(res["pareto"]["pct_products_for_80pct_revenue"], color=GREY, ls="--", lw=1)
    ax.set_xlabel("% of products (ranked by revenue)")
    ax.set_ylabel("Cumulative % of revenue")
    ax.set_title("Pareto curve: products")
    save(fig, "07_pareto_products")

    # One-frame dashboard summary for the README
    fig = plt.figure(figsize=(14, 9))
    gs = fig.add_gridspec(3, 3, height_ratios=[0.55, 1, 1], hspace=0.55, wspace=0.35)
    fig.suptitle("E-commerce Sales Dashboard — all outputs in one frame\n"
                 f"UCI Online Retail, {kpi['date_min']} to {kpi['date_max']} (GBP)",
                 fontsize=15, fontweight="bold")
    ax0 = fig.add_subplot(gs[0, :]); ax0.axis("off")
    cards = [
        ("Revenue", money(kpi["total_revenue_gbp"])),
        ("Orders", f"{kpi['total_orders']:,}"),
        ("Customers*", f"{kpi['unique_customers_known']:,}"),
        ("AOV", f"{GBP}{kpi['avg_order_value_gbp']:,.2f}"),
        ("Repeat rate", f"{kpi['repeat_customer_rate_pct']:.1f}%"),
        ("UK share", f"{kpi['uk_revenue_share_pct']:.1f}%"),
    ]
    for i, (label, value) in enumerate(cards):
        x0 = i / len(cards)
        ax0.text(x0 + 0.012, 0.72, value, fontsize=16, fontweight="bold",
                 color=NAVY, transform=ax0.transAxes)
        ax0.text(x0 + 0.012, 0.30, label, fontsize=10, color=GREY,
                 transform=ax0.transAxes)
    ax0.text(0.012, -0.05, "* known CustomerID only", fontsize=8, color=GREY,
             transform=ax0.transAxes)

    ax = fig.add_subplot(gs[1, :2])
    ax.bar(monthly["month"].dt.strftime("%b %y"), monthly["revenue"] / 1000, color=TEAL)
    ax.set_title("Monthly revenue (£000s; first/last partial)")
    ax.tick_params(axis="x", rotation=40, labelsize=8)

    ax = fig.add_subplot(gs[1, 2])
    top5 = countries.head(5).iloc[::-1]
    ax.barh(top5["Country"], top5["revenue_share_pct"], color=NAVY)
    ax.set_title("Revenue share by country (%)")

    ax = fig.add_subplot(gs[2, 0])
    t5 = products.head(5).iloc[::-1]
    ax.barh(t5["Description"].str.slice(0, 30), t5["revenue"] / 1000, color=ORANGE)
    ax.set_title("Top 5 products (£000s)")
    ax.tick_params(labelsize=8)

    ax = fig.add_subplot(gs[2, 1])
    seg5 = rfm_summary.head(5).iloc[::-1]
    ax.barh(seg5["segment"], seg5["revenue_share_pct"], color=TEAL)
    ax.set_title("RFM segment revenue share (%)")
    ax.tick_params(labelsize=8)

    ax = fig.add_subplot(gs[2, 2])
    data = retention.iloc[:10, :10]
    ax.imshow(data.values, cmap="YlGnBu", vmin=0, vmax=60, aspect="auto")
    ax.set_xticks(range(0, 10, 2), [f"M{c}" for c in range(0, 10, 2)], fontsize=8)
    ax.set_yticks(range(len(data.index)), data.index, fontsize=7)
    ax.set_title("Cohort retention (%)")
    ax.grid(False)
    save(fig, "00_all_outputs_one_frame")


# --------------------------------------------------------------------------- SQL
def run_sql(sales: pd.DataFrame, returns: pd.DataFrame) -> dict:
    db = sqlite3.connect(":memory:")
    tbl = sales.rename(columns={
        "InvoiceNo": "invoice_no", "StockCode": "stock_code",
        "Description": "description", "Quantity": "quantity",
        "InvoiceDate": "invoice_date", "UnitPrice": "unit_price",
        "CustomerID": "customer_id", "Country": "country", "Revenue": "revenue",
    })[["invoice_no", "stock_code", "description", "quantity", "invoice_date",
        "unit_price", "customer_id", "country", "revenue"]].copy()
    tbl["invoice_date"] = tbl["invoice_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    tbl.to_sql("sales", db, index=False)
    ret = returns.rename(columns={
        "InvoiceNo": "invoice_no", "StockCode": "stock_code",
        "Description": "description", "Quantity": "quantity",
        "InvoiceDate": "invoice_date", "UnitPrice": "unit_price",
        "CustomerID": "customer_id", "Country": "country", "Revenue": "revenue",
    })[["invoice_no", "stock_code", "description", "quantity", "invoice_date",
        "unit_price", "customer_id", "country", "revenue"]].copy()
    ret["invoice_date"] = pd.to_datetime(ret["invoice_date"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    ret.to_sql("returns", db, index=False)

    sql_text = (ROOT / "sql" / "analysis_queries.sql").read_text()
    results = {}
    for chunk in sql_text.split(";"):
        chunk = chunk.strip()
        code = re.sub(r"--.*", "", chunk).strip()
        if not code:
            continue
        m = re.search(r"--\s*name:\s*(\w+)", chunk)
        name = m.group(1) if m else f"query_{len(results)+1}"
        df = pd.read_sql_query(chunk, db)
        df.to_csv(ROOT / "outputs" / "sql_results" / f"{name}.csv", index=False)
        results[name] = df
    db.close()
    return results


# --------------------------------------------------------------------------- Excel
def excel_dashboard(res: dict, rfm_summary: pd.DataFrame, retention: pd.DataFrame) -> None:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    kpi, monthly = res["kpi"], res["monthly"]
    wb = Workbook()
    navy_fill = PatternFill("solid", fgColor="1F3A5F")
    teal_fill = PatternFill("solid", fgColor="0E7C7B")
    white_bold = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(bold=True, size=16, color="1F3A5F")
    money_fmt = '"£"#,##0'
    pct_fmt = '0.0"%"'

    def style_header(ws, row=1, ncols=1):
        for c in range(1, ncols + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill, cell.font = navy_fill, white_bold
            cell.alignment = Alignment(horizontal="center", wrap_text=True)

    def dump(ws, df: pd.DataFrame, money_cols=(), pct_cols=()):
        ws.append(list(df.columns))
        for row in df.itertuples(index=False):
            ws.append(list(row))
        style_header(ws, 1, len(df.columns))
        ws.freeze_panes = "A2"
        for i, col in enumerate(df.columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(14, min(44, len(str(col)) + 8))
            fmt = money_fmt if col in money_cols else pct_fmt if col in pct_cols else None
            if fmt:
                for r in range(2, len(df) + 2):
                    ws.cell(row=r, column=i).number_format = fmt

    ws = wb.active
    ws.title = "Dashboard"
    ws["A1"] = "E-commerce Sales Dashboard"
    ws["A1"].font = title_font
    ws["A2"] = f"UCI Online Retail · {kpi['date_min']} to {kpi['date_max']} · GBP"
    cards = [
        ("Total revenue", kpi["total_revenue_gbp"], money_fmt),
        ("Orders", kpi["total_orders"], "#,##0"),
        ("Customers (known ID)", kpi["unique_customers_known"], "#,##0"),
        ("Avg order value", kpi["avg_order_value_gbp"], '"£"#,##0.00'),
        ("Items per order", kpi["items_per_order"], "0.0"),
        ("Repeat customer rate", kpi["repeat_customer_rate_pct"], pct_fmt),
        ("Cancellation rate", kpi["cancellation_rate_pct"], pct_fmt),
        ("UK revenue share", kpi["uk_revenue_share_pct"], pct_fmt),
    ]
    r = 4
    for label, value, fmt in cards:
        ws.cell(row=r, column=1, value=label).font = Font(bold=True)
        c = ws.cell(row=r, column=2, value=value)
        c.number_format, c.fill = fmt, PatternFill("solid", fgColor="E6F2F2")
        r += 1
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 18

    m = monthly.copy()
    m["month"] = m["month"].dt.strftime("%Y-%m")
    ws_m = wb.create_sheet("Monthly")
    dump(ws_m, m[["month", "revenue", "orders", "customers", "units", "aov", "mom_growth_pct"]],
         money_cols=("revenue", "aov"), pct_cols=("mom_growth_pct",))
    chart = LineChart()
    chart.title = "Monthly revenue"
    chart.add_data(Reference(ws_m, min_col=2, min_row=1, max_row=len(m) + 1), titles_from_data=True)
    chart.set_categories(Reference(ws_m, min_col=1, min_row=2, max_row=len(m) + 1))
    chart.width, chart.height = 20, 9
    ws_m.add_chart(chart, "I2")
    # mirror monthly table onto Dashboard sheet chart
    for row in ws_m.iter_rows(min_row=1, max_row=len(m) + 1, min_col=1, max_col=2):
        for cell in row:
            ws.cell(row=cell.row + 13, column=cell.column, value=cell.value)
    style_header(ws, 14, 2)
    dchart = LineChart()
    dchart.title = "Monthly revenue (£)"
    dchart.add_data(Reference(ws, min_col=2, min_row=14, max_row=14 + len(m)), titles_from_data=True)
    dchart.set_categories(Reference(ws, min_col=1, min_row=15, max_row=14 + len(m)))
    dchart.width, dchart.height = 20, 9
    ws.add_chart(dchart, "D4")

    ws_p = wb.create_sheet("Top Products")
    dump(ws_p, res["products"].head(25)[["StockCode", "Description", "revenue", "units", "orders", "revenue_share_pct"]],
         money_cols=("revenue",), pct_cols=("revenue_share_pct",))
    bchart = BarChart(); bchart.type = "bar"; bchart.title = "Top 10 products by revenue"
    bchart.add_data(Reference(ws_p, min_col=3, min_row=1, max_row=11), titles_from_data=True)
    bchart.set_categories(Reference(ws_p, min_col=2, min_row=2, max_row=11))
    bchart.width, bchart.height = 22, 10
    ws_p.add_chart(bchart, "H2")

    ws_c = wb.create_sheet("Countries")
    dump(ws_c, res["countries"], money_cols=("revenue", "aov"), pct_cols=("revenue_share_pct",))
    cchart = BarChart(); cchart.type = "bar"; cchart.title = "Revenue by country (top 10)"
    cchart.add_data(Reference(ws_c, min_col=2, min_row=1, max_row=11), titles_from_data=True)
    cchart.set_categories(Reference(ws_c, min_col=1, min_row=2, max_row=11))
    cchart.width, cchart.height = 22, 10
    ws_c.add_chart(cchart, "I2")

    ws_r = wb.create_sheet("RFM Segments")
    dump(ws_r, rfm_summary, money_cols=("revenue", "avg_monetary"),
         pct_cols=("customer_share_pct", "revenue_share_pct"))

    ws_h = wb.create_sheet("Cohort Retention")
    coh = retention.reset_index().rename(columns={"index": "cohort_month"})
    dump(ws_h, coh)

    out = ROOT / "dashboard" / "ecommerce_sales_dashboard.xlsx"
    out.parent.mkdir(exist_ok=True)
    wb.save(out)


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "data" / "raw" / "Online Retail.xlsx"))
    args = ap.parse_args()

    raw = ensure_raw(Path(args.raw))
    print(f"Reading {raw} ...")
    df = pd.read_excel(raw)
    raw_rows = len(df)
    sales, returns, log = clean(df)
    res = compute(sales, returns)
    sales = res["sales"]
    rfm_customers, rfm_summary = rfm(sales)
    retention, cohort_sizes = cohort(sales)

    (ROOT / "outputs" / "sql_results").mkdir(parents=True, exist_ok=True)
    (ROOT / "charts").mkdir(exist_ok=True)
    log.to_csv(ROOT / "outputs" / "cleaning_log.csv", index=False)
    pd.DataFrame([res["kpi"]]).T.rename(columns={0: "value"}).rename_axis("metric") \
        .to_csv(ROOT / "outputs" / "kpi_summary.csv")
    res["monthly"].to_csv(ROOT / "outputs" / "monthly_revenue.csv", index=False)
    res["products"].head(100).to_csv(ROOT / "outputs" / "top_products.csv", index=False)
    res["countries"].to_csv(ROOT / "outputs" / "top_countries.csv", index=False)
    res["weekday"].to_csv(ROOT / "outputs" / "weekday_pattern.csv", index=False)
    res["hour"].to_csv(ROOT / "outputs" / "hour_pattern.csv", index=False)
    res["daily_country"].to_csv(ROOT / "outputs" / "daily_country.csv", index=False)
    rfm_summary.to_csv(ROOT / "outputs" / "rfm_segments.csv", index=False)
    retention.to_csv(ROOT / "outputs" / "cohort_retention.csv")
    cohort_sizes.to_csv(ROOT / "outputs" / "cohort_sizes.csv", index=False)

    sql_results = run_sql(sales, returns)
    sql_kpi = sql_results["01_headline_kpis"].iloc[0]
    checks = {
        "revenue_pandas": res["kpi"]["total_revenue_gbp"],
        "revenue_sql": round(float(sql_kpi["total_revenue"]), 2),
        "orders_pandas": res["kpi"]["total_orders"],
        "orders_sql": int(sql_kpi["total_orders"]),
    }
    assert abs(checks["revenue_pandas"] - checks["revenue_sql"]) < 0.05, checks
    assert checks["orders_pandas"] == checks["orders_sql"], checks

    charts(res, rfm_summary, retention)
    excel_dashboard(res, rfm_summary, retention)

    metrics = {
        "dataset": {
            "name": "UCI Online Retail",
            "source": "UCI Machine Learning Repository (dataset 352)",
            "url": "https://archive.ics.uci.edu/dataset/352/online+retail",
            "license": "CC BY 4.0",
            "raw_rows": int(raw_rows),
            "clean_sales_rows": int(len(sales)),
            "currency": "GBP",
        },
        "kpi": res["kpi"],
        "pareto": res["pareto"],
        "rfm_segments": rfm_summary.round(2).to_dict("records"),
        "sql_crosscheck": checks,
        "top_product": res["products"].iloc[0][["StockCode", "Description", "revenue"]].to_dict(),
        "peak_month_excl_partial": res["monthly"].loc[
            ~res["monthly"]["is_partial"]].nlargest(1, "revenue")
            .assign(month=lambda d: d["month"].dt.strftime("%Y-%m"))
            [["month", "revenue", "orders"]].iloc[0].to_dict(),
    }
    (ROOT / "outputs" / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))
    print(json.dumps({"kpi": res["kpi"], "pareto": res["pareto"],
                      "sql_crosscheck": checks}, indent=2))
    print("\nRFM segments:\n", rfm_summary.round(1).to_string(index=False))
    print("\nMonthly:\n", res["monthly"].round(1).to_string(index=False))
    print("\nTop products:\n", res["products"].head(10).round(1).to_string(index=False))
    print("\nTop countries:\n", res["countries"].head(10).round(1).to_string(index=False))
    print("\nCohort retention (first 6 cols):\n", retention.iloc[:, :6].to_string())
    print("\nCleaning log:\n", log.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
