# Project 3: Executive Sales & Profit Dashboard

A one-page executive view of a retailer's sales and profitability, generated with Python from the Kaggle Superstore dataset.

**Live page:** https://jkatz015.github.io/portfolio/projects/project-03-executive-dashboard/

Completed December 2025, revised December 2026.

---

## Purpose

Show how a retailer is doing at a glance: headline revenue and profit, how revenue moves month to month, and which regions, product categories, customers and products drive sales and profit. The page is a static HTML file built by a Python script; it has no live data connection.

## Dataset

**Source:** [Superstore dataset (Kaggle)](https://www.kaggle.com/datasets/vivek468/superstore-dataset-final): 9,994 order lines, 5,009 orders, 793 customers, order dates 2014-2017.

The CSV is not stored in this repository. To run the code, download it from Kaggle and save it as:

```
projects/project-03-executive-dashboard/data/Sample - Superstore.csv
```

Notes on what the data does and does not contain:
- **Revenue** is the dataset's `Sales` column.
- **Profit Margin** is total profit divided by total sales. The dataset has no cost of goods, so this is not a gross margin.
- **Ship Days** is ship date minus order date. Delivery dates are not in the data.
- Each row is an order line; one order can have several lines.

## What the page shows

Numbers below are computed by the code (`reports/kpi_metrics.csv` and the other CSVs it writes).

| Metric | Value |
|--------|-------|
| Total Revenue | $2,297,200.86 |
| Total Profit | $286,397.02 |
| Profit Margin (profit / sales) | 12.5% |
| Total Orders | 5,009 |
| Total Customers | 793 |
| Avg Order Value (per order) | $458.61 |
| Revenue, 2017 vs 2016 | +20.4% (2017: $733.2K) |
| Profit, 2017 vs 2016 | +14.2% (2017: $93.4K) |
| Avg Ship Days (order to ship) | 4.0 |

Sections on the page: KPI cards, definitions, monthly revenue line chart, revenue by region / category / segment, profit by category, regional and category performance tables (revenue, profit, margin, orders), top 10 customers, top 10 products, and ship days by ship mode.

### By region

| Region | Revenue | Profit | Profit Margin |
|--------|---------|--------|---------------|
| West | $725.5K | $108.4K | 14.9% |
| East | $678.8K | $91.5K | 13.5% |
| Central | $501.2K | $39.7K | 7.9% |
| South | $391.7K | $46.7K | 11.9% |

### By category

| Category | Revenue | Profit | Profit Margin |
|----------|---------|--------|---------------|
| Technology | $836.2K | $145.5K | 17.4% |
| Furniture | $742.0K | $18.5K | 2.5% |
| Office Supplies | $719.0K | $122.5K | 17.0% |

## Key takeaways

- **Growth:** 2017 revenue was 20.4% above 2016 and profit was 14.2% above 2016, so profit grew more slowly than revenue.
- **Furniture is the biggest profit problem.** It has the second-highest revenue ($742.0K) but only a 2.5% margin and $18.5K of profit, against 17.4% for Technology and 17.0% for Office Supplies.
- **Central is the weakest region.** Its 7.9% margin is the lowest of the four, even though it is the third-largest by revenue ($501.2K). West has the highest revenue and the highest margin (14.9%).
- **Technology and Office Supplies earn most of the profit** ($145.5K and $122.5K of $286.4K total).

The data cannot say why Furniture and Central have low margins. The dataset has discounts but no costs, so a natural next step would be to look at discounting in those two groups; this project does not do that analysis.

## How to run

From the repository root (requires Python 3 with pandas):

```bash
pip install pandas
python projects/project-03-executive-dashboard/data/prep_data.py
python projects/project-03-executive-dashboard/data/build_kpi_dashboard.py
```

`prep_data.py` reads the Kaggle CSV and writes `data/superstore_prepped.csv`. `build_kpi_dashboard.py` writes `index.html` (the live page) and three CSVs in `reports/`. Open `index.html` in a browser.

## Files

- `index.html`: the generated dashboard (the live page)
- `data/prep_data.py`: adds calculated fields (Revenue, Profit Margin, Ship Days, calendar fields)
- `data/build_kpi_dashboard.py`: computes the KPIs and writes the page and the summary CSVs
- `reports/`: `kpi_metrics.csv`, `region_metrics.csv`, `category_metrics.csv` (written when you run the build; not committed)

## Limitations

- Static snapshot of a public sample dataset; not connected to live data.
- Profit Margin is profit over sales, not a gross margin, because costs are not in the data.
- Charts are plain HTML/CSS and inline SVG; the monthly line shows each month's value on hover but there are no filters or drill-downs.
