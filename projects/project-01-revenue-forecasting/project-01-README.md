# Project 1: Pizza Sales Analysis & Revenue Forecasting

> **One-line summary:** Analyzed a year of restaurant sales to guide staffing and inventory, and built a 7-day revenue forecast that averages about 11% error in normal weeks. Then I showed exactly why it breaks at Christmas.

**[View the full report](./index.html)**

## Business Context

In restaurant operations, poor demand forecasting creates a chain of problems:

- **Food waste:** over-prepping ingredients that spoil
- **Stockouts:** running out of popular items during the rush
- **Labor inefficiency:** overstaffing slow periods and understaffing busy ones
- **Cash flow stress:** over-ordering ties up working capital

From my own experience managing multi-concept restaurant operations, I've seen prepped food thrown away in slow weeks and customers walk out when signature items ran out on a Friday night. This project asks what one year of point-of-sale data can tell a manager, and where a purely statistical forecast stops being trustworthy.

## What I Built

1. **Operational analysis** of 12 months of sales (21,350 orders, $817,860 revenue) answering five business questions
2. **A 7-day revenue forecast** using an ARIMA time-series model
3. **An honest accuracy test:** the model was re-trained and tested week by week across 20 weeks, and compared with a simple baseline
4. **A failure analysis** of Christmas week, with a concrete plan to fix it

## Key Findings

| Question | Answer | What to do |
|---|---|---|
| Peak hours? | **12–2pm and 5–7pm**: 4 hours that bring in 48% of revenue | Full staffing in those windows; no breaks or prep work |
| Best and worst day? | **Friday** $136K/year (≈$2,721 per day open); **Sunday** $99K (≈$1,908) | Maximize Friday capacity; run Sunday promotions |
| Best-selling pizza? | **Classic Deluxe** (2,453 sold), nearly tied with Barbecue Chicken (2,432) and Hawaiian (2,422). Thai Chicken earns the most revenue. | Treat the top sellers as a group that must never run out |
| Most popular size? | **Large**: 38% of pizzas sold, 46% of revenue | Plan dough, boxes and pricing around Large first |
| Average order? | **$38.31** average; the middle order is **$32.50** | See the delivery-minimum note below |

**Delivery minimum:** a $35 minimum would turn away 57% of orders, and $40 would turn away 65%. The dataset doesn't mark which orders were deliveries, so the report shows the trade-off at each level instead of recommending one number.

## The Forecast

- **Model:** ARIMA with weekly seasonality, settings chosen by `auto.arima()`
- **Data:** 2015 daily revenue on a full calendar. The restaurant had no sales on 7 days (including Christmas Day). Those days are kept as blanks so every 7-day cycle stays lined up with real weekdays.

### How accurate is it?

The model was re-trained every week from August to mid-December and asked to forecast the following 7 days.

| Measure | Result |
|---|---|
| Normal weeks tested | 18 (Labor Day and Thanksgiving weeks excluded) |
| Average error | **11%** (best week 6%, worst 21%) |
| Average miss per day | about $264 |
| Simple baseline (repeat last week) | 14% average error |
| **Christmas week (Dec 25–31)** | **48% average error**, about $742 a day |

### The Christmas failure, and what I learned

The forecast expected about $2,220–$2,260 a day. Actual sales on December 26–30 came in 26%–41% below that, and New Year's Eve came in 29% above it. The restaurant was closed on Christmas Day.

**Why it failed:** the model has no information about holidays. Christmas appears only once in a year of data, and the model knows "Saturday," not "the day after Christmas." Its weekly pattern is also weak, so the forecast stays close to the year's daily average.

**How I'd fix it for production:**

1. Add a holiday calendar as a model input
2. Plan holiday weeks separately from ordinary weeks
3. Use a model built for holidays, such as Prophet
4. Bring in weather, local events and promotions
5. Let managers override the forecast when they know a week will be unusual

A forecast that ignores business context can be worse than none, because it creates false confidence.

## Illustrative Business Value

These are **illustrations built on stated assumptions, not measured results**:

| Lever | Assumption | Illustrative value |
|---|---|---|
| Sunday promotions | Sunday sales rise 10% (Sunday revenue is from the data) | ≈ $10K/year |
| Less food waste | Food cost ≈ 30% of revenue; waste 4–10% of food cost; forecast cuts waste by 15% | ≈ $1.5K–$3.7K/year |
| Faster planning | 10 manager hours/week saved at $15/hour | ≈ $7.8K/year |

## Deliverables

**For hiring managers**
- **[Final report](./index.html):** findings, forecast, accuracy test and lessons learned
- **[Exploratory analysis](./notebooks/01_eda.html):** first look at the data patterns
- **[Forecasting notebook](./notebooks/02_forecasting.html):** first version of the model

**For technical reviewers**
- [Report source (R Markdown)](https://github.com/jkatz015/portfolio/blob/main/projects/project-01-revenue-forecasting/notebooks/pizza_sales_report.Rmd): every number in the report is calculated from the data at build time
- [Exploratory analysis source](https://github.com/jkatz015/portfolio/blob/main/projects/project-01-revenue-forecasting/notebooks/01_eda.Rmd)
- [Forecasting notebook source](https://github.com/jkatz015/portfolio/blob/main/projects/project-01-revenue-forecasting/notebooks/02_forecasting.Rmd)
- Dataset: [Kaggle Pizza Restaurant Sales](https://www.kaggle.com/datasets/shilongzhuang/pizza-sales) (48,620 order line items; not stored in this repo)

## Skills Demonstrated

**Operations:** turning sales data into staffing, inventory and pricing decisions; understanding restaurant cost drivers

**Technical:** time-series forecasting (ARIMA), rolling-origin backtesting against a baseline, R (tidyverse, forecast, ggplot2), reproducible reporting (R Markdown)

**Business judgment:** quantifying trade-offs, separating measured results from assumptions, and documenting what didn't work and why

## Rebuilding the Report

1. Download the Kaggle dataset and save it as `data/raw/Data Model - Pizza Sales.xlsx`
2. Open `notebooks/pizza_sales_report.Rmd` in RStudio and click **Knit**
3. Copy the resulting `pizza_sales_report.html` to `index.html` in this folder

Packages: `tidyverse`, `lubridate`, `readxl`, `forecast`, `scales`, `knitr`, `kableExtra`, `rmarkdown`

## Project Files

```
project-01-revenue-forecasting/
├── index.html                    # Final report (the published page)
├── project-01-README.md          # This file
├── data/raw/                     # Place the Kaggle .xlsx here (not committed)
└── notebooks/
    ├── pizza_sales_report.Rmd    # Final report source
    ├── report-style.css          # Page styling (matches the other projects)
    ├── back-link.html            # "Back to portfolio" link
    ├── 01_eda.Rmd / .html        # Exploratory analysis
    └── 02_forecasting.Rmd / .html  # First forecasting notebook
```

*Completed: December 2025 · Tools: R, ARIMA, ggplot2, R Markdown · Dataset: 1 year, 21,350 orders, $817,860 revenue*
