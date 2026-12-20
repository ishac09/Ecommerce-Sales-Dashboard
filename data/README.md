# Data

**Dataset:** UCI Online Retail — transactions of a UK-based online retailer
(giftware, largely wholesale), 1 Dec 2010 – 9 Dec 2011, prices in GBP.

- Source: https://archive.ics.uci.edu/dataset/352/online+retail
- License: CC BY 4.0 (Creative Commons Attribution 4.0 International)
- Raw rows: 541,909 transaction lines; 8 columns (InvoiceNo, StockCode,
  Description, Quantity, InvoiceDate, UnitPrice, CustomerID, Country)

The raw file is not stored in this repo (keeps it light). Running
`python src/analysis.py` downloads it from UCI into `data/raw/` automatically.
Aggregated outputs in `../outputs/` are derived from it under the cleaning rules
documented in `../outputs/cleaning_log.csv`.
