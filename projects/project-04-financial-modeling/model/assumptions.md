# Financial Model Assumptions

Every input below is set in `src/financial_model.py`; this document explains it. If the two ever
disagree, the code is what produced the numbers.

## Company profile (fictional)

| Item | Value |
|---|---|
| Business | Urban Bistro, a fictional full-service restaurant |
| Base year | FY2023A (synthetic) |
| Projection | Y1-Y5, labeled FY2024-FY2028 |
| Scenarios | Base, Upside, Downside |

**Data source.** `data/historical_financials.csv` holds 24 months (FY2022-FY2023) of synthetic
monthly data generated for illustration. Food cost (32.0%), beverage cost (9.0%), labor (28.0%) and
card fees (3.0%) are fixed percentages of revenue in every month. The data is not drawn from any real
business, point-of-sale system or accounting system, and it has not been validated against outside
sources. All assumptions below are illustrative.

## Base year summary (synthetic)

| Metric | FY2022 | FY2023 |
|---|---:|---:|
| Revenue | $2,044,000 | $2,215,000 |
| Food cost % | 32.0% | 32.0% |
| Beverage cost % | 9.0% | 9.0% |
| Labor cost % | 28.0% | 28.0% |
| Prime cost % (food + beverage + labor) | 69.0% | 69.0% |
| Gross margin (revenue - food - beverage) | 59.0% | 59.0% |

## Scenario assumptions

### Base: steady growth, modest menu-pricing and scheduling gains

| Driver | Y1 FY2024 | Y2 FY2025 | Y3 FY2026 | Y4 FY2027 | Y5 FY2028 |
|---|---:|---:|---:|---:|---:|
| Revenue growth | 6.0% | 5.0% | 4.5% | 4.0% | 3.5% |
| Food cost % | 31.5% | 31.0% | 31.0% | 30.5% | 30.5% |
| Beverage cost % | 9.0% | 9.0% | 8.5% | 8.5% | 8.5% |
| Labor cost % | 28.0% | 27.5% | 27.5% | 27.0% | 27.0% |
| Capex | $25,000 | $20,000 | $15,000 | $30,000 | $15,000 |

### Upside: strong demand, better purchasing, larger reinvestment

Includes a $100,000 remodel in Year 4, funded from operating cash. No new debt is assumed.

| Driver | Y1 FY2024 | Y2 FY2025 | Y3 FY2026 | Y4 FY2027 | Y5 FY2028 |
|---|---:|---:|---:|---:|---:|
| Revenue growth | 10.0% | 12.0% | 10.0% | 8.0% | 7.0% |
| Food cost % | 31.0% | 30.5% | 30.0% | 29.5% | 29.0% |
| Beverage cost % | 8.5% | 8.5% | 8.0% | 8.0% | 8.0% |
| Labor cost % | 27.5% | 27.0% | 26.5% | 26.0% | 26.0% |
| Capex | $35,000 | $50,000 | $40,000 | $100,000 | $50,000 |

### Downside: recession, flat traffic, food and wage inflation, deferred capex

| Driver | Y1 FY2024 | Y2 FY2025 | Y3 FY2026 | Y4 FY2027 | Y5 FY2028 |
|---|---:|---:|---:|---:|---:|
| Revenue growth | 2.0% | 0.0% | 1.0% | 2.0% | 3.0% |
| Food cost % | 33.0% | 34.0% | 33.5% | 33.0% | 32.5% |
| Beverage cost % | 9.5% | 10.0% | 9.5% | 9.5% | 9.0% |
| Labor cost % | 29.0% | 30.0% | 29.5% | 29.0% | 28.5% |
| Capex | $15,000 | $10,000 | $10,000 | $15,000 | $10,000 |

## Operating expenses

| Expense | Base | Upside | Downside | Basis |
|---|---:|---:|---:|---|
| Rent, Year 1 | $156,000 | $156,000 | $156,000 | Escalates 3% a year (FY2023: $150,000) |
| Insurance | $24,000/yr | $24,000/yr | $24,000/yr | Fixed |
| Utilities | 2.0% | 1.9% | 2.2% | % of revenue |
| Marketing | 2.0% | 2.5% | 1.5% | % of revenue |
| Supplies | 1.5% | 1.4% | 1.6% | % of revenue |
| Repairs & maintenance | 1.0% | 0.9% | 1.2% | % of revenue |
| Credit card fees | 3.0% | 3.0% | 3.0% | % of revenue |
| Other operating expenses | 1.5% | 1.4% | 1.6% | % of revenue |
| General & administrative | 2.0% | 2.0% | 2.0% | % of revenue, from Y1 |

**Why a G&A line was added.** The synthetic history has no line for accounting, legal, payroll
service, software, licenses or bank charges, which any real restaurant pays. Leaving them out would
overstate margins, so the projection adds a 2% allowance. This makes Y1 EBITDA margin step down
from the base year on purpose.

## Balance sheet

### Working capital

| Item | Days | Of |
|---|---:|---|
| Accounts receivable | 3 | Revenue (card settlement lag, some catering) |
| Inventory | 7 | Food and beverage cost |
| Accounts payable | 14 | Food and beverage cost |
| Accrued payroll | 7 | Labor cost (average lag on a biweekly payroll) |

### Opening balance sheet (end of FY2023)

Cash, net fixed assets and the loan balance are inputs. Receivables, inventory, payables and accrued
payroll are calculated from FY2023 activity with the day counts above, so the opening balances match
the projection drivers and no cash is released in Year 1 by a change in policy. Owner's equity is the
balancing figure.

| Item | Amount | Basis |
|---|---:|---|
| Cash | $85,000 | Input |
| Accounts receivable | $18,205 | 3 days of FY2023 revenue |
| Inventory | $17,417 | 7 days of FY2023 food and beverage cost |
| Fixed assets, net | $180,000 | Input |
| **Total assets** | **$300,622** | |
| Accounts payable | $34,833 | 14 days of FY2023 food and beverage cost |
| Accrued payroll | $11,894 | 7 days of FY2023 labor |
| Current portion of debt | $22,307 | Principal due in FY2024 per loan schedule |
| Long-term debt | $97,693 | Remainder of $120,000 loan |
| **Total liabilities** | **$166,727** | |
| **Owner's equity** | **$133,895** | Balancing figure |

### Fixed assets and depreciation

| Item | Assumption |
|---|---|
| Opening assets | $25,000 depreciation a year |
| New capex | Straight-line over a 7-year blended life (kitchen equipment, furniture and improvements combined); half-year convention in the year placed in service |

## Financing

| Item | Assumption |
|---|---|
| Term loan | $120,000 outstanding at the end of FY2023 |
| Interest rate | 7.0% |
| Payment | $2,500 a month (principal + interest), amortized monthly |
| Payoff | Month 57 of the projection (during Y5); about 57 payments remain at the start of Y1 |
| Current portion | Principal due in the next 12 months, from the schedule |
| New debt | None in any scenario |

## Owner distributions and minimum cash

The restaurant keeps a minimum cash balance of **30 days of cash operating costs** (all costs above
EBITDA: food, beverage, labor, rent, operating expenses and G&A). At each year end, any cash above
that amount is distributed to the owner. If cash is below the minimum, nothing is distributed. The
base year opens with about 16 days of cash, so Year 1 distributions are smaller while the cushion is
rebuilt. The model stops with an error if cash would go negative before distributions, because there
is no credit line.

## Tax

A flat 25% is applied to pre-tax income, presented as if the restaurant were taxed as a corporation.
An LLC or S-corp would pay no entity-level income tax; its owner would pay tax personally, typically
funded by distributions. The 25% keeps net income comparable under either structure. No tax benefit
is recorded on losses (none occur in these scenarios).

## Ratios reported

| Ratio | Definition |
|---|---|
| Gross margin | (Revenue - food and beverage cost) / revenue |
| Prime cost % | (Food + beverage + labor) / revenue |
| EBITDA margin | Earnings before interest, tax, depreciation / revenue |
| Net margin | Net income / revenue |
| Current ratio | Current assets / current liabilities |
| Quick ratio | (Cash + receivables) / current liabilities |
| Days cash on hand | Cash / (cash operating costs / 365) |
| Debt / EBITDA | Loan balance / EBITDA |
| Interest coverage | EBIT / interest; shown as n/m when interest is under $5,000 |
| Liabilities / equity | Total liabilities / owner's equity |
| Return on equity | Net income / average owner's equity |
| Return on assets | Net income / average total assets |

No external benchmark targets are used. Results are judged against the model's own base year and
across scenarios.

## Sensitivity analysis

Each grid cell is a full re-run of the three-statement model with Base case assumptions, except the
two flexed drivers, which are held flat at the grid value in all five years. Outputs are Year 5
(FY2028) net income and EBITDA.

| Grid | Rows | Columns |
|---|---|---|
| Growth x food cost | Revenue growth 0%, 2%, 4%, 6%, 8% | Food cost 29.0%, 30.5%, 32.0%, 33.5%, 35.0% |
| Growth x labor cost | Revenue growth 0%, 2%, 4%, 6%, 8% | Labor cost 25% to 30% in 1-point steps |
