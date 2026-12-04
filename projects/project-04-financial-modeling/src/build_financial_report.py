"""
Financial Model Web Page Builder
================================
Runs the model in financial_model.py and writes the project web page
(index.html in the project folder). Every number on the page comes from the
model run; nothing is typed by hand. It also refreshes the results table in
README.md between the RESULTS markers.

Usage (from the project folder or the repository root):
    python src/financial_model.py          # writes model/financial_model.xlsx
    python src/build_financial_report.py   # writes index.html, updates README.md
"""

import html
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import financial_model as fm  # noqa: E402

PROJECT_DIR = fm.PROJECT_DIR
INDEX_FILE = PROJECT_DIR / "index.html"
README_FILE = PROJECT_DIR / "README.md"

REPO_URL = "https://github.com/jkatz015/portfolio"
PROJECT_URL = f"{REPO_URL}/tree/main/projects/project-04-financial-modeling"
CODE_URL = f"{REPO_URL}/blob/main/projects/project-04-financial-modeling/src/financial_model.py"
ASSUMPTIONS_URL = f"{REPO_URL}/blob/main/projects/project-04-financial-modeling/model/assumptions.md"


# ------------------------------------------------------------------
# Formatting
# ------------------------------------------------------------------

def k(v):
    """Currency in thousands: $1,234.5K / -$1.2K."""
    if abs(v) < 50:
        v = 0.0
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v) / 1000:,.1f}K"


def m(v):
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v) / 1_000_000:,.2f}M"


def usd(v):
    if abs(v) < 0.005:
        v = 0.0
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.0f}"


def pct(v, d=1):
    return f"{v * 100:.{d}f}%"


def x(v):
    return f"{v:.2f}x"


def esc(s):
    return html.escape(str(s))


def ratio_fmt(name, v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/m" if name == "Interest coverage" else "n/a"
    if name in fm.PCT_ROWS:
        return pct(v)
    if name in fm.X_ROWS:
        return x(v)
    return f"{v:.0f}"


# ------------------------------------------------------------------
# HTML pieces
# ------------------------------------------------------------------

CSS = """
* { box-sizing: border-box; }
body { font-family: Arial, sans-serif; background: #f5f5f5; color: #333; margin: 0;
       padding: 20px; line-height: 1.5; }
.container { max-width: 1060px; margin: 0 auto; }
a { color: #388e3c; }
.back { display: inline-block; margin-bottom: 15px; text-decoration: none; }
.back:hover { text-decoration: underline; }
header { margin-bottom: 20px; }
h1 { font-size: 2em; margin: 0 0 6px 0; font-weight: 600; }
.byline { color: #666; margin: 0 0 4px 0; }
.card { background: white; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        padding: 25px; margin-bottom: 25px; }
.card h2 { font-size: 1.3em; margin: 0 0 15px 0; padding-bottom: 8px;
           border-bottom: 2px solid #4CAF50; font-weight: 600; }
.card h3 { font-size: 1.05em; margin: 20px 0 8px 0; }
.notice { background: #fff8e1; border-left: 4px solid #f9a825; border-radius: 8px;
          padding: 15px 20px; margin-bottom: 25px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 0.92em; }
th { background: #4CAF50; color: white; text-align: right; padding: 8px 10px;
     font-weight: 600; white-space: nowrap; }
th:first-child { text-align: left; }
td { padding: 6px 10px; border-bottom: 1px solid #e5e5e5; text-align: right;
     white-space: nowrap; }
td:first-child { text-align: left; white-space: normal; min-width: 150px; }
td.def { min-width: 220px; }
td.def { text-align: left; color: #666; white-space: normal; font-size: 0.95em; }
tr.total td { font-weight: bold; border-top: 1px solid #999; }
tr.check td { color: #2e7d32; font-weight: bold; background: #f1f8e9; }
tr.sub td:first-child { padding-left: 24px; color: #555; }
td.hl { background: #e8f5e9; font-weight: bold; }
.small { font-size: 0.88em; color: #666; }
ul { margin: 8px 0; padding-left: 22px; }
li { margin-bottom: 6px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
        gap: 15px; margin-top: 10px; }
.kpi { background: #f9f9f9; border-radius: 8px; padding: 14px; text-align: center; }
.kpi .v { font-size: 1.5em; font-weight: bold; }
.kpi .l { font-size: 0.85em; color: #666; }
footer { text-align: center; color: #888; font-size: 0.85em; padding: 10px 0 30px; }
"""


def table(header, rows, row_classes=None, col_classes=None):
    out = ['<div class="table-wrap"><table><thead><tr>']
    out += [f"<th>{esc(h)}</th>" for h in header]
    out.append("</tr></thead><tbody>")
    for i, r in enumerate(rows):
        cls = (row_classes or {}).get(i, "")
        out.append(f'<tr class="{cls}">' if cls else "<tr>")
        for j, c in enumerate(r):
            cc = (col_classes or {}).get((i, j), "")
            out.append(f'<td class="{cc}">{c}</td>' if cc else f"<td>{c}</td>")
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def statement_table(df, lines, first_header="($ thousands)", subs=(), blanks=None):
    header = [first_header] + list(df.columns)
    rows, classes = [], {}
    for i, line in enumerate(lines):
        vals = []
        for c in df.columns:
            if blanks and (line, c) in blanks:
                vals.append(blanks[(line, c)])
            else:
                v = df.loc[line, c]
                vals.append(usd(v) if "check" in line or "Difference" in line else k(v))
        rows.append([esc(line)] + vals)
        if line in fm.TOTAL_ROWS:
            classes[i] = "total"
        elif "check" in line or "Difference" in line:
            classes[i] = "check"
        elif line in subs:
            classes[i] = "sub"
    return table(header, rows, classes)


def sens_table(grid, col_label, base_col):
    header = [f"Growth \\ {col_label}"] + [pct(c) for c in grid.columns]
    rows, cc = [], {}
    for i, (g, vals) in enumerate(grid.iterrows()):
        rows.append([pct(g, 0)] + [k(v) for v in vals])
        for j, c in enumerate(grid.columns):
            if abs(c - base_col) < 1e-9 and abs(g - 0.04) < 1e-9:
                cc[(i, j + 1)] = "hl"
    return table(header, rows, col_classes=cc)


# ------------------------------------------------------------------
# Page
# ------------------------------------------------------------------

def build_page(model):
    res = model["results"]
    base = res["Base"]
    summ = model["summary"]
    inc, bal, cf, rat = base["income"], base["balance"], base["cashflow"], base["ratios"]
    last = fm.YEAR_LABELS[-1]
    first = fm.YEAR_LABELS[0]
    cagr_key = [i for i in summ.index if i.startswith("Revenue CAGR")][0]
    a = fm.SCENARIOS["Base"]
    worst_check = summ.loc["Max |balance check|, all years"].max()
    payoff = model["loan_payoff_month"]
    hist23 = model["annual"].loc[fm.BASE_YEAR]
    hist22 = model["annual"].loc[fm.BASE_YEAR - 1]

    p = []
    p.append(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Restaurant Three-Statement Financial Model | Jonathan Katzmark</title>
<style>{CSS}</style>
</head>
<body>
<div class="container">
<a class="back" href="../../">&larr; Back to portfolio</a>
<header>
<h1>Restaurant Three-Statement Financial Model</h1>
<p class="byline">Jonathan Katzmark</p>
</header>

<div class="card">
<h2>Overview</h2>
<p>A five-year plan for <strong>Urban Bistro</strong>, a fictional full-service restaurant.
The model links an income statement, balance sheet and cash flow statement, runs three
scenarios (Base, Upside, Downside), and stress-tests the plan with sensitivity grids that
re-run the whole model. The question it answers: how much cash can the owner take out each
year while keeping a safe cash cushion, and what happens to profit if growth, food costs or
labor costs move against the plan?</p>
<div class="kpis">
<div class="kpi"><div class="v">{m(inc.loc['Revenue', last])}</div><div class="l">Base Year 5 revenue ({pct(summ.loc[cagr_key, 'Base'])} CAGR from {fm.BASE_LABEL})</div></div>
<div class="kpi"><div class="v">{k(inc.loc['EBITDA', last])}</div><div class="l">Base Year 5 EBITDA ({pct(rat.loc['EBITDA margin', last])} margin)</div></div>
<div class="kpi"><div class="v">{k(inc.loc['Net income', last])}</div><div class="l">Base Year 5 net income ({pct(rat.loc['Net margin', last])} margin)</div></div>
<div class="kpi"><div class="v">{k(summ.loc['5-year owner distributions', 'Base'])}</div><div class="l">Base 5-year owner distributions</div></div>
<div class="kpi"><div class="v">{usd(worst_check)}</div><div class="l">Largest balance-sheet imbalance, any year or scenario</div></div>
</div>
</div>

<div class="notice">
<strong>Illustrative case, synthetic data.</strong> Urban Bistro is not a real business. The
FY2022&ndash;FY2023 &ldquo;historical&rdquo; figures were generated for this exercise with fixed
cost ratios (food {pct(hist23['Food_Cost'] / hist23['Revenue'])}, beverage
{pct(hist23['Beverage_Cost'] / hist23['Revenue'])}, labor
{pct(hist23['Labor_Cost'] / hist23['Revenue'])} and card fees
{pct(hist23['Credit_Card_Fees'] / hist23['Revenue'])} of revenue in every month). The
projection years Y1&ndash;Y5 carry the labels FY2024&ndash;FY2028 because they follow the
synthetic FY2023 base year; they are a planning exercise, not a forecast of what restaurants
actually experienced in those years. All assumptions are illustrative.
</div>
""")

    # ---------------- Assumptions ----------------
    yrs = fm.YEAR_LABELS
    rows = [
        ["Revenue growth"] + [pct(v) for v in a["revenue_growth"]],
        ["Food cost % of revenue"] + [pct(v) for v in a["food_cost_pct"]],
        ["Beverage cost % of revenue"] + [pct(v) for v in a["beverage_cost_pct"]],
        ["Labor cost % of revenue"] + [pct(v) for v in a["labor_cost_pct"]],
        ["Prime cost % (food + beverage + labor)"] + [pct(v) for v in rat.loc["Prime cost %", yrs]],
        ["Rent (3% annual escalation)"] + [k(v) for v in inc.loc["Rent", yrs]],
        ["G&A allowance % of revenue"] + [pct(fm.GA_PCT)] * len(yrs),
        ["Capital expenditures"] + [k(v) for v in a["capex"]],
    ]
    other_pct = (a["utilities_pct"] + a["marketing_pct"] + a["supplies_pct"] + a["repairs_pct"]
                 + a["cc_fees_pct"] + a["other_opex_pct"])
    p.append(f"""<div class="card">
<h2>Key Assumptions (Base case)</h2>
{table(["Driver"] + yrs, rows)}
<h3>Other assumptions (all scenarios unless noted)</h3>
<ul>
<li><strong>Base year ({fm.BASE_LABEL}, synthetic):</strong> revenue {k(hist23['Revenue'])}
(up {pct(hist23['Revenue'] / hist22['Revenue'] - 1)} on FY2022), prime cost
{pct(rat.loc['Prime cost %', fm.BASE_LABEL])}, EBITDA margin {pct(rat.loc['EBITDA margin', fm.BASE_LABEL])}.</li>
<li><strong>Other operating costs (Base):</strong> utilities, marketing, supplies, repairs, card
fees and other expenses total {pct(other_pct)} of revenue; insurance {k(a['insurance_annual'])} a year.</li>
<li><strong>G&amp;A allowance:</strong> {pct(fm.GA_PCT)} of revenue from Y1 for accounting,
legal, payroll service, software and licenses. The synthetic history has no such line, so Y1
EBITDA margin steps down from the base year on purpose.</li>
<li><strong>Working capital:</strong> receivables {fm.WORKING_CAPITAL['ar_days']} days of revenue,
inventory {fm.WORKING_CAPITAL['inventory_days']} days and payables {fm.WORKING_CAPITAL['ap_days']}
days of food and beverage cost, accrued payroll {fm.WORKING_CAPITAL['accrued_payroll_days']} days of
labor. Opening balances use the same day counts, so no cash is released by a change in policy.</li>
<li><strong>Owner distributions / minimum cash:</strong> the restaurant keeps cash equal to
{fm.MIN_CASH_DAYS} days of cash operating costs (everything above EBITDA). Any cash above that at
year end is paid to the owner. The base year opens with {rat.loc['Days cash on hand', fm.BASE_LABEL]:.0f} days
of cash, so Y1 distributions are smaller while the cushion is rebuilt.</li>
<li><strong>Debt:</strong> {k(fm.OPENING_DEBT)} term loan at {pct(fm.DEBT_INTEREST_RATE, 0)},
{usd(fm.MONTHLY_DEBT_PAYMENT)} a month, amortized monthly; it is paid off in month {payoff}
(Y5). The current portion is the principal due in the next 12 months. No new borrowing in any scenario.</li>
<li><strong>Depreciation:</strong> {k(fm.EXISTING_DEPRECIATION)} a year on opening assets; new
capex over a {fm.NEW_ASSET_LIFE_YEARS}-year blended straight-line life with a half-year convention.</li>
<li><strong>Tax:</strong> a flat {pct(fm.TAX_RATE, 0)} on pre-tax income, presented as if the
restaurant were taxed as a corporation. If it is an LLC or S-corp, the tax is paid by the owner
instead; the {pct(fm.TAX_RATE, 0)} keeps net income comparable either way.</li>
</ul>
</div>
""")

    # ---------------- Scenarios ----------------
    sc_rows_def = [
        ("Growth range", lambda n: f"{pct(min(fm.SCENARIOS[n]['revenue_growth']))} &ndash; {pct(max(fm.SCENARIOS[n]['revenue_growth']))}"),
        ("Year 5 prime cost %", lambda n: pct(summ.loc['Year 5 prime cost %', n])),
        ("5-year capex", lambda n: k(sum(fm.SCENARIOS[n]['capex']))),
        ("Year 5 revenue", lambda n: m(summ.loc['Year 5 revenue', n])),
        (f"Revenue CAGR, {fm.BASE_LABEL} to Y5 (5 yrs)", lambda n: pct(summ.loc[cagr_key, n])),
        ("Year 5 EBITDA", lambda n: k(summ.loc['Year 5 EBITDA', n])),
        ("Year 5 EBITDA margin", lambda n: pct(summ.loc['Year 5 EBITDA margin', n])),
        ("Year 5 net income", lambda n: k(summ.loc['Year 5 net income', n])),
        ("Year 5 net margin", lambda n: pct(summ.loc['Year 5 net margin', n])),
        ("5-year free cash flow (CFO &minus; capex)", lambda n: k(summ.loc['5-year cumulative free cash flow', n])),
        ("5-year owner distributions", lambda n: k(summ.loc['5-year owner distributions', n])),
        ("Year 5 ending cash", lambda n: k(summ.loc['Year 5 ending cash', n])),
        ("Year 5 current ratio", lambda n: x(summ.loc['Year 5 current ratio', n])),
        ("Largest balance check, any year", lambda n: usd(summ.loc['Max |balance check|, all years', n])),
    ]
    sc_rows = [[lab] + [f(n) for n in fm.SCENARIO_NAMES] for lab, f in sc_rows_def]
    desc = "".join(f"<li><strong>{n}:</strong> {esc(fm.SCENARIOS[n]['description'])}.</li>"
                   for n in fm.SCENARIO_NAMES)
    p.append(f"""<div class="card">
<h2>Scenario Summary</h2>
<ul>{desc}</ul>
{table(["Metric"] + fm.SCENARIO_NAMES, sc_rows)}
<p class="small">CAGR is measured over five periods, from the {fm.BASE_LABEL} base year to Year 5
(FY{fm.PROJECTION_YEARS[-1]}), the same way for every scenario. Full statements for all three
scenarios are in the workbook.</p>
</div>
""")

    # ---------------- Income statement ----------------
    is_lines = ["Revenue", "Food cost", "Beverage cost", "Cost of goods sold (COGS)",
                "Gross profit", "Labor", "Rent", "General & administrative",
                "Total operating expenses", "EBITDA", "Depreciation",
                "EBIT (operating income)", "Interest expense", "Pre-tax income",
                "Income tax", "Net income"]
    p.append(f"""<div class="card">
<h2>Income Statement (Base case, condensed)</h2>
{statement_table(inc, is_lines, subs=("Food cost", "Beverage cost", "Labor", "Rent", "General & administrative"),
                 blanks={("General & administrative", fm.BASE_LABEL): "not in data"})}
<p class="small">Total operating expenses include labor, rent, G&amp;A and the smaller lines
(utilities, marketing, insurance, supplies, repairs, card fees, other) shown in full in the
workbook. {fm.BASE_LABEL} interest is implied by the loan balance and payment terms.</p>
</div>
""")

    # ---------------- Balance sheet ----------------
    bs_lines = ["Cash", "Accounts receivable", "Inventory", "Total current assets",
                "Fixed assets, net", "Total assets", "Accounts payable", "Accrued payroll",
                "Current portion of debt", "Total current liabilities", "Long-term debt",
                "Total liabilities", "Owner's equity", "Total liabilities & equity",
                "Balance check (A - L - E)"]
    p.append(f"""<div class="card">
<h2>Balance Sheet (Base case, year end)</h2>
{statement_table(bal, bs_lines, subs=("Accounts receivable", "Inventory", "Accrued payroll", "Current portion of debt"))}
<p class="small">Cash is carried over from the cash flow statement; owner's equity is rolled
forward as prior equity + net income &minus; distributions. The balance check (assets &minus;
liabilities &minus; equity, in whole dollars) is therefore a real test, not a plug, and it is
$0 in every year of all three scenarios. The {fm.BASE_LABEL} opening equity is the balancing
figure of the opening balance sheet.</p>
</div>
""")

    # ---------------- Cash flow ----------------
    cf_lines = ["Net income", "Depreciation", "(Increase) in accounts receivable",
                "(Increase) in inventory", "Increase in accounts payable",
                "Increase in accrued payroll", "Cash from operations", "Capital expenditures",
                "Cash from investing", "Loan principal repaid", "Owner distributions",
                "Cash from financing", "Net change in cash", "Beginning cash", "Ending cash",
                "Cash per balance sheet", "Difference (should be 0)",
                "Free cash flow (CFO - capex)", "Minimum cash per policy"]
    p.append(f"""<div class="card">
<h2>Cash Flow Statement (Base case)</h2>
{statement_table(cf, cf_lines)}
</div>
""")

    # ---------------- Ratios ----------------
    rrows = []
    for name, d in fm.RATIO_DEFINITIONS.items():
        rrows.append([esc(name)] + [ratio_fmt(name, rat.loc[name, c]) for c in rat.columns]
                     + [esc(d)])
    cc = {(i, len(rat.columns) + 1): "def" for i in range(len(rrows))}
    p.append(f"""<div class="card">
<h2>Key Ratios (Base case)</h2>
{table(["Ratio"] + list(rat.columns) + ["Definition"], rrows, col_classes=cc)}
<ul class="small">
<li><strong>Gross margin vs. prime cost:</strong> gross margin deducts only food and beverage
cost; prime cost adds labor, the other big controllable cost in a restaurant.</li>
<li><strong>Days cash on hand</strong> sits at the {fm.MIN_CASH_DAYS}-day policy floor from Y1
because everything above it is distributed.</li>
<li><strong>Current ratio</strong> rises in Y5 because the loan is paid off, so there is no
current portion of debt left. The model leaves out sales tax payable, gift-card balances and
other accruals that a real restaurant carries, so its liquidity ratios read higher than they
would in practice.</li>
<li><strong>Interest coverage</strong> is n/m (not meaningful) once interest falls below $5K a
year as the loan winds down.</li>
<li><strong>Return on equity and assets</strong> look very high because book equity and assets
are small: the owner takes out excess cash and the fixed assets are mostly depreciated. They
describe a small owner-operated business, not exceptional performance.</li>
</ul>
</div>
""")

    # ---------------- Sensitivity ----------------
    sens = model["sensitivity"]
    p.append(f"""<div class="card">
<h2>Sensitivity Analysis: Year 5 (FY{fm.PROJECTION_YEARS[-1]}) Net Income</h2>
<p>Each cell is a complete re-run of the three-statement model with Base case assumptions,
except that the two drivers named are held flat at the grid value in all five years. Rent,
depreciation, interest and tax are all included. The highlighted cell is closest to the Base case
(Base growth averages {pct(summ.loc[cagr_key, 'Base'])} a year).</p>
<h3>Revenue growth &times; food cost % (labor follows the Base path)</h3>
{sens_table(sens['growth_x_food_net_income'], 'Food cost %', a['food_cost_pct'][-1])}
<h3>Revenue growth &times; labor cost % (food follows the Base path)</h3>
{sens_table(sens['growth_x_labor_net_income'], 'Labor cost %', a['labor_cost_pct'][-1])}
<p class="small">Reading the grids: at 4% growth, each 1.5-point rise in food cost cuts Year 5 net
income by about {k(sens['growth_x_food_net_income'].loc[0.04].diff().abs().mean())}, and each
1-point rise in labor cost by about {k(sens['growth_x_labor_net_income'].loc[0.04].diff().abs().mean())}.
Year 5 EBITDA versions of both grids are in the workbook.</p>
</div>
""")

    # ---------------- Limitations ----------------
    p.append(f"""<div class="card">
<h2>Limitations</h2>
<ul>
<li>The base year is synthetic and unusually clean (fixed cost ratios every month), so there is no
real volatility or seasonality behind the projections.</li>
<li>The Base case assumes prime cost improves from {pct(rat.loc['Prime cost %', fm.BASE_LABEL])}
to {pct(rat.loc['Prime cost %', last])} over five years. That improvement drives most of the
margin gain and is the assumption a lender would question first; the Downside case and the
sensitivity grids show results without it.</li>
<li>Annual model: no monthly seasonality, so the minimum-cash policy is tested only at year end.</li>
<li>No revolving credit line, new borrowing, sales tax payable, gift-card liability or
deferred taxes. Tax is a flat {pct(fm.TAX_RATE, 0)} with no benefit for losses.</li>
<li>The workbook holds values exported by Python. Only the balance-check and cash tie-out rows
are live Excel formulas; changing an assumption in Excel will not recalculate the statements.</li>
</ul>
</div>

<div class="card">
<h2>Downloads and Code</h2>
<ul>
<li><a href="model/financial_model.xlsx">Excel workbook</a>: all three scenarios, debt schedule,
ratios, sensitivity grids and the synthetic monthly data</li>
<li><a href="{CODE_URL}">Model code on GitHub</a> (Python)</li>
<li><a href="{ASSUMPTIONS_URL}">Assumptions document</a></li>
<li><a href="{PROJECT_URL}">Project README and folder</a></li>
</ul>
</div>

<footer>Fictional restaurant, synthetic data. Generated from the model by
src/build_financial_report.py.</footer>
</div>
</body>
</html>
""")
    return "".join(p)


# ------------------------------------------------------------------
# README results block
# ------------------------------------------------------------------

def readme_block(model):
    summ = model["summary"]
    cagr_key = [i for i in summ.index if i.startswith("Revenue CAGR")][0]
    rat = model["results"]["Base"]["ratios"]
    last = fm.YEAR_LABELS[-1]
    lines = [
        "| Metric | " + " | ".join(fm.SCENARIO_NAMES) + " |",
        "|---|" + "---:|" * len(fm.SCENARIO_NAMES),
    ]
    spec = [
        ("Year 5 revenue", "Year 5 revenue", m),
        (f"Revenue CAGR, {fm.BASE_LABEL} to Y5", cagr_key, pct),
        ("Year 5 EBITDA", "Year 5 EBITDA", k),
        ("Year 5 EBITDA margin", "Year 5 EBITDA margin", pct),
        ("Year 5 net income", "Year 5 net income", k),
        ("Year 5 net margin", "Year 5 net margin", pct),
        ("Year 5 prime cost %", "Year 5 prime cost %", pct),
        ("5-year owner distributions", "5-year owner distributions", k),
        ("Year 5 ending cash", "Year 5 ending cash", k),
        ("Year 5 current ratio", "Year 5 current ratio", x),
        ("Largest balance check, any year", "Max |balance check|, all years", usd),
    ]
    for lab, key, f in spec:
        lines.append(f"| {lab} | " + " | ".join(f(summ.loc[key, n]) for n in fm.SCENARIO_NAMES) + " |")
    lines.append("")
    lines.append(f"Base case ratios, {fm.YEAR_LABELS[0]} / {last}: current ratio "
                 f"{x(rat.loc['Current ratio', fm.YEAR_LABELS[0]])} / {x(rat.loc['Current ratio', last])}, "
                 f"days cash on hand {rat.loc['Days cash on hand', fm.YEAR_LABELS[0]]:.0f} / "
                 f"{rat.loc['Days cash on hand', last]:.0f}, debt/EBITDA "
                 f"{x(rat.loc['Debt / EBITDA', fm.YEAR_LABELS[0]])} / {x(rat.loc['Debt / EBITDA', last])}, "
                 f"interest coverage {ratio_fmt('Interest coverage', rat.loc['Interest coverage', fm.YEAR_LABELS[0]])} / "
                 f"{ratio_fmt('Interest coverage', rat.loc['Interest coverage', last])}.")
    return "\n".join(lines)


def update_readme(model):
    if not README_FILE.exists():
        return
    text = README_FILE.read_text(encoding="utf-8")
    new = re.sub(r"(<!-- RESULTS:START -->\n).*?(<!-- RESULTS:END -->)",
                 lambda mt: mt.group(1) + readme_block(model) + "\n" + mt.group(2),
                 text, flags=re.S)
    README_FILE.write_text(new, encoding="utf-8")


def main():
    model = fm.run_model()
    INDEX_FILE.write_text(build_page(model), encoding="utf-8")
    update_readme(model)
    print(f"Saved: {INDEX_FILE.relative_to(PROJECT_DIR)}")
    print(f"Updated results block in: {README_FILE.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
