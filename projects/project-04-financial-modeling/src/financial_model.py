"""
Three-Statement Financial Model with Scenario and Sensitivity Analysis
=====================================================================
Illustrative case: "Urban Bistro", a FICTIONAL full-service restaurant.
The FY2022-FY2023 "historical" data in data/historical_financials.csv is
SYNTHETIC (generated for illustration, with fixed cost ratios). It is not
the record of any real business, and the FY2024-FY2028 projection years are
labels for an illustrative five-year plan, not a forecast of those years.

How the statements link (no plugs):
  1. Income statement: revenue and cost drivers -> EBITDA -> depreciation ->
     interest (from a monthly loan amortization schedule) -> tax -> net income.
  2. Cash flow statement: net income + depreciation - working-capital build
     - capex - loan principal - owner distributions = change in cash.
     Owner distributions sweep any cash above a minimum-cash policy.
  3. Balance sheet: cash comes from the cash flow statement; every other line
     is rolled forward from its own driver. Equity = opening equity + net
     income - distributions. A balance check (assets - liabilities - equity)
     is computed for every year and scenario and must equal zero.

Usage (from the project folder or the repository root):
    python src/financial_model.py

Output:
    model/financial_model.xlsx
"""

from pathlib import Path

import pandas as pd

# ============================================================
# PATHS (relative to this file, so the script runs from any directory)
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_DIR / "data" / "historical_financials.csv"
OUTPUT_FILE = PROJECT_DIR / "model" / "financial_model.xlsx"

# ============================================================
# GLOBAL ASSUMPTIONS
# ============================================================

COMPANY = "Urban Bistro (fictional)"
BASE_YEAR = 2023
PROJECTION_YEARS = [2024, 2025, 2026, 2027, 2028]
BASE_LABEL = "FY2023A"
YEAR_LABELS = [f"Y{i + 1} FY{y}" for i, y in enumerate(PROJECTION_YEARS)]
SCENARIO_NAMES = ["Base", "Upside", "Downside"]

# Working capital, in days of the related annual flow
WORKING_CAPITAL = {
    "ar_days": 3,                # of revenue (mostly card settlement lag, some catering)
    "inventory_days": 7,         # of COGS (food and beverage)
    "ap_days": 14,               # of COGS (vendor terms)
    "accrued_payroll_days": 7,   # of labor cost (average lag on a biweekly payroll)
}

# Opening balance sheet inputs at end of FY2023. Working-capital lines are
# derived from FY2023 activity using the day counts above, so the opening
# balances are consistent with the projection drivers. Owner's equity is the
# balancing figure of the opening balance sheet.
OPENING_CASH = 85_000
OPENING_FIXED_ASSETS_NET = 180_000
OPENING_DEBT = 120_000

# Depreciation
EXISTING_DEPRECIATION = 25_000   # per year on the opening fixed assets
NEW_ASSET_LIFE_YEARS = 7         # blended straight-line life for new capex
# New capex uses a half-year convention: half a year of depreciation in the
# year it is placed in service.

# Term loan (amortized monthly)
DEBT_INTEREST_RATE = 0.07
MONTHLY_DEBT_PAYMENT = 2_500

# Income tax: flat blended rate applied to pre-tax income (C-corp-equivalent
# presentation). No tax benefit is recorded on losses.
TAX_RATE = 0.25

# Owner distribution policy: keep a minimum cash balance equal to this many
# days of cash operating costs (all costs above EBITDA); distribute any cash
# above that at year end. If cash is below the minimum, nothing is distributed.
MIN_CASH_DAYS = 30

# General and administrative allowance (accounting, legal, payroll service,
# software, licenses, bank charges). The synthetic history has no G&A line;
# the projection adds this allowance so the plan is not built on an
# understated cost base.
GA_PCT = 0.02

# Interest coverage is shown as "n/m" (not meaningful) when interest expense
# is below this amount.
INTEREST_COVERAGE_MIN_INTEREST = 5_000

# ============================================================
# SCENARIO ASSUMPTIONS (one value per projection year where listed)
# ============================================================

SCENARIOS = {
    "Base": {
        "description": "Steady growth; modest menu-pricing and scheduling gains",
        "revenue_growth": [0.06, 0.05, 0.045, 0.04, 0.035],
        "food_cost_pct": [0.315, 0.31, 0.31, 0.305, 0.305],
        "beverage_cost_pct": [0.09, 0.09, 0.085, 0.085, 0.085],
        "labor_cost_pct": [0.28, 0.275, 0.275, 0.27, 0.27],
        "rent_year1": 156_000,
        "rent_escalation": 0.03,
        "utilities_pct": 0.02,
        "marketing_pct": 0.02,
        "insurance_annual": 24_000,
        "supplies_pct": 0.015,
        "repairs_pct": 0.01,
        "cc_fees_pct": 0.03,
        "other_opex_pct": 0.015,
        "capex": [25_000, 20_000, 15_000, 30_000, 15_000],
    },
    "Upside": {
        "description": "Strong demand, better purchasing; larger reinvestment "
                       "including a $100K Year 4 remodel funded from cash",
        "revenue_growth": [0.10, 0.12, 0.10, 0.08, 0.07],
        "food_cost_pct": [0.31, 0.305, 0.30, 0.295, 0.29],
        "beverage_cost_pct": [0.085, 0.085, 0.08, 0.08, 0.08],
        "labor_cost_pct": [0.275, 0.27, 0.265, 0.26, 0.26],
        "rent_year1": 156_000,
        "rent_escalation": 0.03,
        "utilities_pct": 0.019,
        "marketing_pct": 0.025,
        "insurance_annual": 24_000,
        "supplies_pct": 0.014,
        "repairs_pct": 0.009,
        "cc_fees_pct": 0.03,
        "other_opex_pct": 0.014,
        "capex": [35_000, 50_000, 40_000, 100_000, 50_000],
    },
    "Downside": {
        "description": "Recession: flat traffic, food and wage inflation, "
                       "deferred capex",
        "revenue_growth": [0.02, 0.00, 0.01, 0.02, 0.03],
        "food_cost_pct": [0.33, 0.34, 0.335, 0.33, 0.325],
        "beverage_cost_pct": [0.095, 0.10, 0.095, 0.095, 0.09],
        "labor_cost_pct": [0.29, 0.30, 0.295, 0.29, 0.285],
        "rent_year1": 156_000,
        "rent_escalation": 0.03,
        "utilities_pct": 0.022,
        "marketing_pct": 0.015,
        "insurance_annual": 24_000,
        "supplies_pct": 0.016,
        "repairs_pct": 0.012,
        "cc_fees_pct": 0.03,
        "other_opex_pct": 0.016,
        "capex": [15_000, 10_000, 10_000, 15_000, 10_000],
    },
}

# Sensitivity grids: each cell is a full re-run of the model with the Base
# case, except the flexed drivers are held flat at the grid value in all
# five projection years.
SENS_GROWTH = [0.00, 0.02, 0.04, 0.06, 0.08]
SENS_FOOD = [0.290, 0.305, 0.320, 0.335, 0.350]
SENS_LABOR = [0.25, 0.26, 0.27, 0.28, 0.29, 0.30]

# ============================================================
# HISTORICAL DATA
# ============================================================

HIST_COLUMNS = [
    "Revenue", "Food_Cost", "Beverage_Cost", "Labor_Cost", "Rent", "Utilities",
    "Marketing", "Insurance", "Supplies", "Repairs_Maintenance",
    "Credit_Card_Fees", "Other_OpEx", "CapEx", "Debt_Payment",
]


def load_monthly():
    return pd.read_csv(DATA_FILE)


def load_annual(monthly):
    return monthly.groupby("Year")[HIST_COLUMNS].sum()


# ============================================================
# DEBT SCHEDULE
# ============================================================

def debt_schedule(opening_balance=OPENING_DEBT, rate=DEBT_INTEREST_RATE,
                  payment=MONTHLY_DEBT_PAYMENT, n_years=len(PROJECTION_YEARS) + 1):
    """Monthly amortization rolled up to years. Returns a list of dicts."""
    r = rate / 12
    bal = opening_balance
    years = []
    month = 0
    payoff_month = None
    for _ in range(n_years):
        interest = principal = 0.0
        begin = bal
        for _ in range(12):
            month += 1
            if bal <= 0:
                continue
            i = bal * r
            p = min(payment - i, bal)
            interest += i
            principal += p
            bal -= p
            if bal <= 1e-9 and payoff_month is None:
                bal = 0.0
                payoff_month = month
        years.append({"begin": begin, "interest": interest,
                      "principal": principal, "end": bal})
    return years, payoff_month


def base_year_interest():
    """FY2023 interest implied by an end-of-year balance of OPENING_DEBT."""
    r = DEBT_INTEREST_RATE / 12
    p = MONTHLY_DEBT_PAYMENT
    growth = (1 + r) ** 12
    begin = (OPENING_DEBT + p * (growth - 1) / r) / growth
    return 12 * p - (begin - OPENING_DEBT)


# ============================================================
# BASE YEAR (FY2023A, synthetic)
# ============================================================

def base_year(annual):
    h = annual.loc[BASE_YEAR]
    rev = h["Revenue"]
    cogs = h["Food_Cost"] + h["Beverage_Cost"]
    other = (h["Rent"] + h["Utilities"] + h["Marketing"] + h["Insurance"]
             + h["Supplies"] + h["Repairs_Maintenance"] + h["Credit_Card_Fees"]
             + h["Other_OpEx"])
    ebitda = rev - cogs - h["Labor_Cost"] - other
    interest = base_year_interest()
    ebt = ebitda - EXISTING_DEPRECIATION - interest
    tax = max(0.0, ebt * TAX_RATE)
    is_ = {
        "Revenue": rev,
        "Food cost": h["Food_Cost"],
        "Beverage cost": h["Beverage_Cost"],
        "Cost of goods sold (COGS)": cogs,
        "Gross profit": rev - cogs,
        "Labor": h["Labor_Cost"],
        "Rent": h["Rent"],
        "Utilities": h["Utilities"],
        "Marketing": h["Marketing"],
        "Insurance": h["Insurance"],
        "Supplies": h["Supplies"],
        "Repairs & maintenance": h["Repairs_Maintenance"],
        "Credit card fees": h["Credit_Card_Fees"],
        "Other operating expenses": h["Other_OpEx"],
        "General & administrative": 0.0,
        "Total operating expenses": h["Labor_Cost"] + other,
        "EBITDA": ebitda,
        "Depreciation": EXISTING_DEPRECIATION,
        "EBIT (operating income)": ebitda - EXISTING_DEPRECIATION,
        "Interest expense": interest,
        "Pre-tax income": ebt,
        "Income tax": tax,
        "Net income": ebt - tax,
    }

    sched, _ = debt_schedule()
    ar = rev / 365 * WORKING_CAPITAL["ar_days"]
    inv = cogs / 365 * WORKING_CAPITAL["inventory_days"]
    ap = cogs / 365 * WORKING_CAPITAL["ap_days"]
    accrued = h["Labor_Cost"] / 365 * WORKING_CAPITAL["accrued_payroll_days"]
    current_debt = sched[0]["principal"]
    ltd = OPENING_DEBT - current_debt
    total_assets = OPENING_CASH + ar + inv + OPENING_FIXED_ASSETS_NET
    total_liab = ap + accrued + current_debt + ltd
    bs = {
        "Cash": OPENING_CASH,
        "Accounts receivable": ar,
        "Inventory": inv,
        "Total current assets": OPENING_CASH + ar + inv,
        "Fixed assets, net": OPENING_FIXED_ASSETS_NET,
        "Total assets": total_assets,
        "Accounts payable": ap,
        "Accrued payroll": accrued,
        "Current portion of debt": current_debt,
        "Total current liabilities": ap + accrued + current_debt,
        "Long-term debt": ltd,
        "Total liabilities": total_liab,
        "Owner's equity": total_assets - total_liab,
        "Total liabilities & equity": total_assets,
        "Balance check (A - L - E)": 0.0,
    }
    return is_, bs


# ============================================================
# PROJECTION ENGINE
# ============================================================

def project(a, base_is, base_bs):
    """Project one scenario. `a` is a scenario assumption dict.

    Returns dict with DataFrames: income, balance, cashflow, ratios, debt.
    Columns are YEAR_LABELS (income/balance/ratios also carry BASE_LABEL).
    """
    n = len(PROJECTION_YEARS)
    sched, _ = debt_schedule()

    inc = {k: [] for k in base_is}
    bal = {k: [] for k in base_bs}
    cf_keys = [
        "Net income", "Depreciation", "(Increase) in accounts receivable",
        "(Increase) in inventory", "Increase in accounts payable",
        "Increase in accrued payroll", "Cash from operations",
        "Capital expenditures", "Cash from investing",
        "Loan principal repaid", "Owner distributions", "Cash from financing",
        "Net change in cash", "Beginning cash", "Ending cash",
        "Cash per balance sheet", "Difference (should be 0)",
        "Free cash flow (CFO - capex)", "Minimum cash per policy",
    ]
    cf = {k: [] for k in cf_keys}

    revenue = base_is["Revenue"]
    rent = a["rent_year1"]
    prev = dict(base_bs)
    equity = base_bs["Owner's equity"]
    fixed_assets = base_bs["Fixed assets, net"]
    cash = base_bs["Cash"]
    capex_history = []

    for i in range(n):
        # ---------------- Income statement ----------------
        revenue *= 1 + a["revenue_growth"][i]
        if i > 0:
            rent *= 1 + a["rent_escalation"]
        food = revenue * a["food_cost_pct"][i]
        bev = revenue * a["beverage_cost_pct"][i]
        cogs = food + bev
        labor = revenue * a["labor_cost_pct"][i]
        lines = {
            "Rent": rent,
            "Utilities": revenue * a["utilities_pct"],
            "Marketing": revenue * a["marketing_pct"],
            "Insurance": a["insurance_annual"],
            "Supplies": revenue * a["supplies_pct"],
            "Repairs & maintenance": revenue * a["repairs_pct"],
            "Credit card fees": revenue * a["cc_fees_pct"],
            "Other operating expenses": revenue * a["other_opex_pct"],
            "General & administrative": revenue * GA_PCT,
        }
        opex = labor + sum(lines.values())
        ebitda = revenue - cogs - opex

        capex = a["capex"][i]
        capex_history.append(capex)
        new_dep = sum(c / NEW_ASSET_LIFE_YEARS for c in capex_history[:-1]) \
            + capex / NEW_ASSET_LIFE_YEARS / 2
        dep = EXISTING_DEPRECIATION + new_dep
        ebit = ebitda - dep
        interest = sched[i]["interest"]
        ebt = ebit - interest
        tax = max(0.0, ebt * TAX_RATE)
        ni = ebt - tax

        row = {
            "Revenue": revenue, "Food cost": food, "Beverage cost": bev,
            "Cost of goods sold (COGS)": cogs, "Gross profit": revenue - cogs,
            "Labor": labor, **lines, "Total operating expenses": opex,
            "EBITDA": ebitda, "Depreciation": dep,
            "EBIT (operating income)": ebit, "Interest expense": interest,
            "Pre-tax income": ebt, "Income tax": tax, "Net income": ni,
        }
        for k in inc:
            inc[k].append(row[k])

        # ---------------- Working capital ----------------
        ar = revenue / 365 * WORKING_CAPITAL["ar_days"]
        inv = cogs / 365 * WORKING_CAPITAL["inventory_days"]
        ap = cogs / 365 * WORKING_CAPITAL["ap_days"]
        accrued = labor / 365 * WORKING_CAPITAL["accrued_payroll_days"]

        # ---------------- Cash flow statement ----------------
        d_ar = -(ar - prev["Accounts receivable"])
        d_inv = -(inv - prev["Inventory"])
        d_ap = ap - prev["Accounts payable"]
        d_acc = accrued - prev["Accrued payroll"]
        cfo = ni + dep + d_ar + d_inv + d_ap + d_acc
        cfi = -capex
        principal = sched[i]["principal"]

        cash_opex = revenue - ebitda          # all cash costs above EBITDA
        min_cash = MIN_CASH_DAYS * cash_opex / 365
        cash_before_dist = cash + cfo + cfi - principal
        if cash_before_dist < 0:
            raise ValueError("Cash would go negative before distributions; "
                             "the model has no revolver for this case.")
        distribution = max(0.0, cash_before_dist - min_cash)
        cff = -principal - distribution
        net_change = cfo + cfi + cff
        begin_cash = cash
        cash = begin_cash + net_change

        # ---------------- Balance sheet ----------------
        fixed_assets = fixed_assets + capex - dep
        debt_end = sched[i]["end"]
        current_debt = sched[i + 1]["principal"]  # principal due next year
        ltd = debt_end - current_debt
        equity = equity + ni - distribution

        tca = cash + ar + inv
        ta = tca + fixed_assets
        tcl = ap + accrued + current_debt
        tl = tcl + ltd
        brow = {
            "Cash": cash, "Accounts receivable": ar, "Inventory": inv,
            "Total current assets": tca, "Fixed assets, net": fixed_assets,
            "Total assets": ta, "Accounts payable": ap,
            "Accrued payroll": accrued, "Current portion of debt": current_debt,
            "Total current liabilities": tcl, "Long-term debt": ltd,
            "Total liabilities": tl, "Owner's equity": equity,
            "Total liabilities & equity": tl + equity,
            "Balance check (A - L - E)": ta - tl - equity,
        }
        for k in bal:
            bal[k].append(brow[k])

        crow = {
            "Net income": ni, "Depreciation": dep,
            "(Increase) in accounts receivable": d_ar,
            "(Increase) in inventory": d_inv,
            "Increase in accounts payable": d_ap,
            "Increase in accrued payroll": d_acc,
            "Cash from operations": cfo, "Capital expenditures": -capex,
            "Cash from investing": cfi, "Loan principal repaid": -principal,
            "Owner distributions": -distribution, "Cash from financing": cff,
            "Net change in cash": net_change, "Beginning cash": begin_cash,
            "Ending cash": cash, "Cash per balance sheet": brow["Cash"],
            "Difference (should be 0)": cash - brow["Cash"],
            "Free cash flow (CFO - capex)": cfo - capex,
            "Minimum cash per policy": min_cash,
        }
        for k in cf:
            cf[k].append(crow[k])
        prev = brow

    income = pd.DataFrame(inc, index=YEAR_LABELS).T
    income.insert(0, BASE_LABEL, pd.Series(base_is))
    balance = pd.DataFrame(bal, index=YEAR_LABELS).T
    balance.insert(0, BASE_LABEL, pd.Series(base_bs))
    cashflow = pd.DataFrame(cf, index=YEAR_LABELS).T
    ratios = build_ratios(income, balance)
    debt = pd.DataFrame(
        {lab: sched[i] for i, lab in enumerate(YEAR_LABELS)}
    ).rename(index={"begin": "Beginning balance", "interest": "Interest",
                    "principal": "Principal repaid", "end": "Ending balance"})
    return {"income": income, "balance": balance, "cashflow": cashflow,
            "ratios": ratios, "debt": debt}


# ============================================================
# RATIOS
# ============================================================

RATIO_DEFINITIONS = {
    "Gross margin": "(Revenue - food and beverage cost) / revenue",
    "Prime cost %": "(Food + beverage + labor) / revenue",
    "EBITDA margin": "Earnings before interest, tax, depreciation / revenue",
    "Net margin": "Net income / revenue",
    "Current ratio": "Current assets / current liabilities",
    "Quick ratio": "(Cash + receivables) / current liabilities",
    "Days cash on hand": "Cash / (cash operating costs / 365)",
    "Debt / EBITDA": "Total loan balance / EBITDA",
    "Interest coverage": "EBIT / interest expense (n/m when interest < $5K)",
    "Liabilities / equity": "Total liabilities / owner's equity",
    "Return on equity": "Net income / average owner's equity",
    "Return on assets": "Net income / average total assets",
}


def build_ratios(income, balance):
    out = {}
    cols = list(income.columns)
    for j, c in enumerate(cols):
        i_ = income[c]
        b = balance[c]
        rev = i_["Revenue"]
        cash_opex = rev - i_["EBITDA"]
        debt = b["Current portion of debt"] + b["Long-term debt"]
        interest = i_["Interest expense"]
        r = {
            "Gross margin": i_["Gross profit"] / rev,
            "Prime cost %": (i_["Cost of goods sold (COGS)"] + i_["Labor"]) / rev,
            "EBITDA margin": i_["EBITDA"] / rev,
            "Net margin": i_["Net income"] / rev,
            "Current ratio": b["Total current assets"] / b["Total current liabilities"],
            "Quick ratio": (b["Cash"] + b["Accounts receivable"]) / b["Total current liabilities"],
            "Days cash on hand": b["Cash"] / (cash_opex / 365),
            "Debt / EBITDA": debt / i_["EBITDA"],
            "Interest coverage": (i_["EBIT (operating income)"] / interest
                                  if interest >= INTEREST_COVERAGE_MIN_INTEREST
                                  else float("nan")),
            "Liabilities / equity": b["Total liabilities"] / b["Owner's equity"],
        }
        if j == 0:
            r["Return on equity"] = float("nan")
            r["Return on assets"] = float("nan")
        else:
            p = balance[cols[j - 1]]
            r["Return on equity"] = i_["Net income"] / ((b["Owner's equity"] + p["Owner's equity"]) / 2)
            r["Return on assets"] = i_["Net income"] / ((b["Total assets"] + p["Total assets"]) / 2)
        out[c] = r
    return pd.DataFrame(out)


# ============================================================
# SENSITIVITY (full model re-runs)
# ============================================================

def _flat(a, **overrides):
    s = dict(a)
    for k, v in overrides.items():
        s[k] = [v] * len(PROJECTION_YEARS)
    return s


def build_sensitivity(base_is, base_bs):
    base = SCENARIOS["Base"]
    last = YEAR_LABELS[-1]

    def y5(s):
        r = project(s, base_is, base_bs)
        return r["income"].loc["Net income", last], r["income"].loc["EBITDA", last]

    grids = {}
    gf_ni, gf_eb = {}, {}
    for f in SENS_FOOD:
        col_ni, col_eb = {}, {}
        for g in SENS_GROWTH:
            ni, eb = y5(_flat(base, revenue_growth=g, food_cost_pct=f))
            col_ni[g], col_eb[g] = ni, eb
        gf_ni[f], gf_eb[f] = col_ni, col_eb
    grids["growth_x_food_net_income"] = pd.DataFrame(gf_ni)
    grids["growth_x_food_ebitda"] = pd.DataFrame(gf_eb)

    gl_ni, gl_eb = {}, {}
    for lab in SENS_LABOR:
        col_ni, col_eb = {}, {}
        for g in SENS_GROWTH:
            ni, eb = y5(_flat(base, revenue_growth=g, labor_cost_pct=lab))
            col_ni[g], col_eb[g] = ni, eb
        gl_ni[lab], gl_eb[lab] = col_ni, col_eb
    grids["growth_x_labor_net_income"] = pd.DataFrame(gl_ni)
    grids["growth_x_labor_ebitda"] = pd.DataFrame(gl_eb)
    return grids


# ============================================================
# SUMMARY
# ============================================================

def summarize(results):
    rows = {}
    last = YEAR_LABELS[-1]
    n_periods = len(PROJECTION_YEARS)
    for name, r in results.items():
        inc, bal, cf, rat = r["income"], r["balance"], r["cashflow"], r["ratios"]
        proj = inc[YEAR_LABELS]
        rows[name] = {
            "Year 5 revenue": inc.loc["Revenue", last],
            f"Revenue CAGR ({BASE_LABEL} to Y5, {n_periods} yrs)":
                (inc.loc["Revenue", last] / inc.loc["Revenue", BASE_LABEL]) ** (1 / n_periods) - 1,
            "Year 5 EBITDA": inc.loc["EBITDA", last],
            "Year 5 EBITDA margin": rat.loc["EBITDA margin", last],
            "Year 5 net income": inc.loc["Net income", last],
            "Year 5 net margin": rat.loc["Net margin", last],
            "Year 5 prime cost %": rat.loc["Prime cost %", last],
            "5-year cumulative net income": proj.loc["Net income"].sum(),
            "5-year cumulative free cash flow": cf.loc["Free cash flow (CFO - capex)"].sum(),
            "5-year owner distributions": -cf.loc["Owner distributions"].sum(),
            "Year 5 ending cash": bal.loc["Cash", last],
            "Year 5 days cash on hand": rat.loc["Days cash on hand", last],
            "Year 5 current ratio": rat.loc["Current ratio", last],
            "Max |balance check|, all years": bal.loc["Balance check (A - L - E)"].abs().max(),
        }
    return pd.DataFrame(rows)


def run_model():
    """Run every scenario and the sensitivity grids. Returns a dict."""
    monthly = load_monthly()
    annual = load_annual(monthly)
    base_is, base_bs = base_year(annual)
    results = {name: project(SCENARIOS[name], base_is, base_bs)
               for name in SCENARIO_NAMES}
    _, payoff_month = debt_schedule()
    return {
        "monthly": monthly,
        "annual": annual,
        "results": results,
        "summary": summarize(results),
        "sensitivity": build_sensitivity(base_is, base_bs),
        "loan_payoff_month": payoff_month,
    }


# ============================================================
# EXCEL EXPORT
# ============================================================

PCT_ROWS = set(RATIO_DEFINITIONS) - {"Current ratio", "Quick ratio", "Days cash on hand",
                                     "Debt / EBITDA", "Interest coverage", "Liabilities / equity"}
X_ROWS = {"Current ratio", "Quick ratio", "Debt / EBITDA", "Interest coverage",
          "Liabilities / equity"}
TOTAL_ROWS = {"Cost of goods sold (COGS)", "Gross profit", "Total operating expenses",
              "EBITDA", "EBIT (operating income)", "Pre-tax income", "Net income",
              "Total current assets", "Total assets", "Total current liabilities",
              "Total liabilities", "Owner's equity", "Total liabilities & equity",
              "Cash from operations", "Cash from investing", "Cash from financing",
              "Ending cash"}


def _col(idx):
    s = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        s = chr(65 + rem) + s
    return s


def export_excel(model, path=OUTPUT_FILE):
    results = model["results"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        wb = writer.book
        f = {
            "title": wb.add_format({"bold": True, "font_size": 14}),
            "note": wb.add_format({"italic": True, "font_color": "#555555", "text_wrap": False}),
            "wrap": wb.add_format({"text_wrap": True, "valign": "top"}),
            "hdr": wb.add_format({"bold": True, "bg_color": "#4CAF50", "font_color": "white",
                                  "align": "center"}),
            "hdr_l": wb.add_format({"bold": True, "bg_color": "#4CAF50", "font_color": "white"}),
            "scn": wb.add_format({"bold": True, "font_size": 12, "font_color": "#2e7d32"}),
            "label": wb.add_format({}),
            "label_b": wb.add_format({"bold": True}),
            "usd": wb.add_format({"num_format": '$#,##0;-$#,##0'}),
            "usd_b": wb.add_format({"num_format": '$#,##0;-$#,##0', "bold": True, "top": 1}),
            "pct": wb.add_format({"num_format": "0.0%"}),
            "x": wb.add_format({"num_format": '0.00"x"'}),
            "days": wb.add_format({"num_format": "0"}),
            "check": wb.add_format({"num_format": '$#,##0.00;-$#,##0.00', "bold": True,
                                    "font_color": "#2e7d32"}),
            "nm": wb.add_format({"align": "right", "font_color": "#777777"}),
        }

        # ---- Read Me ----
        ws = wb.add_worksheet("Read Me")
        ws.set_column(0, 0, 110, f["wrap"])
        notes = [
            ("Urban Bistro: three-statement model with scenarios (illustrative case)", "title"),
            ("Urban Bistro is a FICTIONAL full-service restaurant. The FY2022-FY2023 monthly "
             "'historical' data is SYNTHETIC, generated for illustration with fixed cost ratios "
             "(food 32%, beverage 9%, labor 28%, card fees 3% of revenue every month). It is not "
             "the record of any real business. Projection years Y1-Y5 (FY2024-FY2028) are labels "
             "for an illustrative five-year plan built from that base year.", None),
            ("Values in this workbook are exported by src/financial_model.py (Python). The balance "
             "check rows and the cash tie-out rows are live Excel formulas so they can be audited "
             "here; other cells are values.", None),
            ("Linkage: cash comes from the cash flow statement. Equity = prior equity + net income "
             "- owner distributions. The balance check (assets - liabilities - equity) is computed "
             "independently and is 0 for every year and scenario.", None),
            (f"Owner distribution policy: keep minimum cash of {MIN_CASH_DAYS} days of cash "
             "operating costs (all costs above EBITDA); distribute any excess at year end.", None),
            (f"Tax: flat {TAX_RATE:.0%} on pre-tax income (C-corp-equivalent presentation; an "
             "LLC or S-corp would pay this at the owner level instead).", None),
            (f"Debt: ${OPENING_DEBT:,.0f} term loan at {DEBT_INTEREST_RATE:.0%}, "
             f"${MONTHLY_DEBT_PAYMENT:,.0f}/month, amortized monthly; paid off in month "
             f"{model['loan_payoff_month']} of the projection. Current portion = principal due in "
             "the next 12 months.", None),
            ("Sheets: Summary, Assumptions, Income Statement, Balance Sheet, Cash Flow, Ratios, "
             "Debt Schedule, Sensitivity, Historical (monthly, synthetic).", None),
        ]
        for r, (text, fmt) in enumerate(notes):
            ws.write(r * 2, 0, text, f[fmt] if fmt else f["wrap"])

        # ---- Summary ----
        summ = model["summary"]
        ws = wb.add_worksheet("Summary")
        ws.set_column(0, 0, 44)
        ws.set_column(1, 3, 16)
        ws.write(0, 0, "Scenario summary (fictional restaurant, synthetic base year)", f["title"])
        ws.write(2, 0, "Metric", f["hdr_l"])
        for j, c in enumerate(summ.columns):
            ws.write(2, j + 1, c, f["hdr"])
        for i, (k, row) in enumerate(summ.iterrows()):
            ws.write(3 + i, 0, k)
            for j, v in enumerate(row):
                if "margin" in k or "CAGR" in k or "%" in k:
                    fmt = f["pct"]
                elif "days" in k:
                    fmt = f["days"]
                elif "ratio" in k:
                    fmt = f["x"]
                elif "check" in k:
                    fmt = f["check"]
                else:
                    fmt = f["usd"]
                ws.write_number(3 + i, j + 1, v, fmt)

        # ---- Assumptions ----
        ws = wb.add_worksheet("Assumptions")
        ws.set_column(0, 0, 38)
        ws.set_column(1, 6, 14)
        ws.write(0, 0, "Assumptions", f["title"])
        r = 2
        global_rows = [
            ("Working capital: receivables (days of revenue)", WORKING_CAPITAL["ar_days"]),
            ("Working capital: inventory (days of COGS)", WORKING_CAPITAL["inventory_days"]),
            ("Working capital: payables (days of COGS)", WORKING_CAPITAL["ap_days"]),
            ("Working capital: accrued payroll (days of labor)", WORKING_CAPITAL["accrued_payroll_days"]),
            ("Opening cash (end FY2023)", OPENING_CASH),
            ("Opening fixed assets, net", OPENING_FIXED_ASSETS_NET),
            ("Opening term loan", OPENING_DEBT),
            ("Loan interest rate", DEBT_INTEREST_RATE),
            ("Loan payment per month", MONTHLY_DEBT_PAYMENT),
            ("Depreciation on opening assets, per year", EXISTING_DEPRECIATION),
            ("New capex: blended straight-line life (years, half-year convention)", NEW_ASSET_LIFE_YEARS),
            ("Tax rate (flat, on pre-tax income)", TAX_RATE),
            ("G&A allowance (% of revenue)", GA_PCT),
            ("Minimum cash (days of cash operating costs)", MIN_CASH_DAYS),
        ]
        ws.write(r, 0, "Global assumption", f["hdr_l"])
        ws.write(r, 1, "Value", f["hdr"])
        r += 1
        for k, v in global_rows:
            ws.write(r, 0, k)
            fmt = f["pct"] if isinstance(v, float) and v < 1 else (
                f["usd"] if v >= 1000 else f["days"])
            ws.write_number(r, 1, v, fmt)
            r += 1
        r += 1
        for name in SCENARIO_NAMES:
            a = SCENARIOS[name]
            ws.write(r, 0, f"{name}: {a['description']}", f["scn"])
            r += 1
            ws.write(r, 0, "Driver", f["hdr_l"])
            for j, lab in enumerate(YEAR_LABELS):
                ws.write(r, j + 1, lab, f["hdr"])
            r += 1
            per_year = [("Revenue growth", "revenue_growth", "pct"),
                        ("Food cost % of revenue", "food_cost_pct", "pct"),
                        ("Beverage cost % of revenue", "beverage_cost_pct", "pct"),
                        ("Labor cost % of revenue", "labor_cost_pct", "pct"),
                        ("Capital expenditures", "capex", "usd")]
            for lab, key, fmt in per_year:
                ws.write(r, 0, lab)
                for j, v in enumerate(a[key]):
                    ws.write_number(r, j + 1, v, f[fmt])
                r += 1
            flat = [("Rent, Year 1 (escalates)", a["rent_year1"], "usd"),
                    ("Rent escalation per year", a["rent_escalation"], "pct"),
                    ("Utilities % of revenue", a["utilities_pct"], "pct"),
                    ("Marketing % of revenue", a["marketing_pct"], "pct"),
                    ("Insurance per year", a["insurance_annual"], "usd"),
                    ("Supplies % of revenue", a["supplies_pct"], "pct"),
                    ("Repairs % of revenue", a["repairs_pct"], "pct"),
                    ("Credit card fees % of revenue", a["cc_fees_pct"], "pct"),
                    ("Other opex % of revenue", a["other_opex_pct"], "pct")]
            for lab, v, fmt in flat:
                ws.write(r, 0, lab)
                ws.write_number(r, 1, v, f[fmt])
                r += 1
            r += 1

        # ---- Statements (stacked scenario blocks) ----
        positions = {}  # (sheet, scenario, line) -> cell ref

        def write_statement(sheet, key, title, note):
            ws = wb.add_worksheet(sheet)
            ws.set_column(0, 0, 38)
            ws.set_column(1, 7, 14)
            ws.write(0, 0, title, f["title"])
            ws.write(1, 0, note, f["note"])
            r = 3
            for name in SCENARIO_NAMES:
                df = results[name][key]
                ws.write(r, 0, f"{name} case", f["scn"])
                r += 1
                ws.write(r, 0, "($)", f["hdr_l"])
                for j, c in enumerate(df.columns):
                    ws.write(r, j + 1, c, f["hdr"])
                r += 1
                for line, vals in df.iterrows():
                    bold = line in TOTAL_ROWS
                    ws.write(r, 0, line, f["label_b"] if bold else f["label"])
                    for j, v in enumerate(vals):
                        positions[(sheet, name, line, df.columns[j])] = f"{_col(j + 1)}{r + 1}"
                        fmt = f["usd_b"] if bold else f["usd"]
                        if "check" in line or "Difference" in line:
                            fmt = f["check"]
                        if pd.isna(v):
                            ws.write(r, j + 1, "n/a", f["nm"])
                        else:
                            ws.write_number(r, j + 1, v, fmt)
                    r += 1
                r += 1
            return ws

        write_statement("Income Statement", "income", "Income statement",
                        f"{BASE_LABEL} = synthetic base year. G&A allowance starts in Y1.")
        ws_bs = write_statement("Balance Sheet", "balance", "Balance sheet (year end)",
                                "Balance check row is a live formula: total assets - total "
                                "liabilities - owner's equity.")
        ws_cf = write_statement("Cash Flow", "cashflow", "Cash flow statement",
                                "'Cash per balance sheet' and 'Difference' are live formulas "
                                "linking to the Balance Sheet sheet.")

        # Overwrite check rows with live formulas (cached values supplied)
        EQUITY = "Owner's equity"
        for name in SCENARIO_NAMES:
            bdf = results[name]["balance"]
            for c in bdf.columns:
                p = lambda line: positions[("Balance Sheet", name, line, c)]
                ws_bs.write_formula(
                    p("Balance check (A - L - E)"),
                    f"={p('Total assets')}-{p('Total liabilities')}-{p(EQUITY)}",
                    f["check"], bdf.loc["Balance check (A - L - E)", c])
            cdf = results[name]["cashflow"]
            for c in cdf.columns:
                bs_cash = positions[("Balance Sheet", name, "Cash", c)]
                cell = positions[("Cash Flow", name, "Cash per balance sheet", c)]
                ws_cf.write_formula(cell, f"='Balance Sheet'!{bs_cash}", f["usd"],
                                    cdf.loc["Cash per balance sheet", c])
                diff = positions[("Cash Flow", name, "Difference (should be 0)", c)]
                end = positions[("Cash Flow", name, "Ending cash", c)]
                ws_cf.write_formula(diff, f"={end}-{cell}", f["check"],
                                    cdf.loc["Difference (should be 0)", c])

        # ---- Ratios ----
        ws = wb.add_worksheet("Ratios")
        ws.set_column(0, 0, 24)
        ws.set_column(1, 6, 13)
        ws.set_column(7, 7, 60)
        ws.write(0, 0, "Key ratios", f["title"])
        ws.write(1, 0, "n/m = not meaningful (interest coverage when interest expense is under "
                       "$5,000); n/a = needs a prior year.", f["note"])
        r = 3
        for name in SCENARIO_NAMES:
            df = results[name]["ratios"]
            ws.write(r, 0, f"{name} case", f["scn"])
            r += 1
            ws.write(r, 0, "Ratio", f["hdr_l"])
            for j, c in enumerate(df.columns):
                ws.write(r, j + 1, c, f["hdr"])
            ws.write(r, len(df.columns) + 1, "Definition", f["hdr_l"])
            r += 1
            for line, vals in df.iterrows():
                ws.write(r, 0, line)
                for j, v in enumerate(vals):
                    if pd.isna(v):
                        txt = "n/m" if line == "Interest coverage" else "n/a"
                        ws.write(r, j + 1, txt, f["nm"])
                    else:
                        fmt = f["pct"] if line in PCT_ROWS else (f["x"] if line in X_ROWS else f["days"])
                        ws.write_number(r, j + 1, v, fmt)
                ws.write(r, len(df.columns) + 1, RATIO_DEFINITIONS[line])
                r += 1
            r += 1

        # ---- Debt schedule ----
        debt = results["Base"]["debt"]
        ws = wb.add_worksheet("Debt Schedule")
        ws.set_column(0, 0, 24)
        ws.set_column(1, 6, 14)
        ws.write(0, 0, "Term loan schedule (same in every scenario)", f["title"])
        ws.write(1, 0, f"${OPENING_DEBT:,.0f} at {DEBT_INTEREST_RATE:.0%}, "
                       f"${MONTHLY_DEBT_PAYMENT:,.0f}/month, monthly amortization; paid off in "
                       f"projection month {model['loan_payoff_month']}.", f["note"])
        ws.write(3, 0, "($)", f["hdr_l"])
        for j, c in enumerate(debt.columns):
            ws.write(3, j + 1, c, f["hdr"])
        for i, (line, vals) in enumerate(debt.iterrows()):
            ws.write(4 + i, 0, line)
            for j, v in enumerate(vals):
                ws.write_number(4 + i, j + 1, v, f["usd"])

        # ---- Sensitivity ----
        ws = wb.add_worksheet("Sensitivity")
        ws.set_column(0, 0, 30)
        ws.set_column(1, 7, 14)
        ws.write(0, 0, "Sensitivity: Year 5 (FY2028) results from full model re-runs", f["title"])
        ws.write(1, 0, "Each cell re-runs the complete three-statement model using Base case "
                       "assumptions, with the two flexed drivers held flat in all five years.",
                 f["note"])
        r = 3
        titles = {
            "growth_x_food_net_income": ("Year 5 net income", "Annual revenue growth", "Food cost % of revenue"),
            "growth_x_food_ebitda": ("Year 5 EBITDA", "Annual revenue growth", "Food cost % of revenue"),
            "growth_x_labor_net_income": ("Year 5 net income", "Annual revenue growth", "Labor cost % of revenue"),
            "growth_x_labor_ebitda": ("Year 5 EBITDA", "Annual revenue growth", "Labor cost % of revenue"),
        }
        for key, grid in model["sensitivity"].items():
            metric, row_lab, col_lab = titles[key]
            ws.write(r, 0, f"{metric}: {row_lab} (rows) x {col_lab} (columns)", f["scn"])
            r += 1
            ws.write(r, 0, f"Growth \\ {col_lab.split(' %')[0]}", f["hdr_l"])
            for j, c in enumerate(grid.columns):
                ws.write_number(r, j + 1, c, wb.add_format({"num_format": "0.0%", "bold": True,
                                                            "bg_color": "#4CAF50",
                                                            "font_color": "white"}))
            r += 1
            for g, vals in grid.iterrows():
                ws.write_number(r, 0, g, f["pct"])
                for j, v in enumerate(vals):
                    ws.write_number(r, j + 1, v, f["usd"])
                r += 1
            r += 1

        # ---- Historical ----
        model["monthly"].to_excel(writer, sheet_name="Historical (synthetic)", index=False)
        writer.sheets["Historical (synthetic)"].set_column(0, len(model["monthly"].columns), 14)


# ============================================================
# MAIN
# ============================================================

def main():
    model = run_model()
    export_excel(model)
    summ = model["summary"]
    print(f"{COMPANY}: scenario summary (Y5 = FY{PROJECTION_YEARS[-1]})")
    print(summ.to_string(float_format=lambda v: f"{v:,.3f}"))
    worst = max(r["balance"].loc["Balance check (A - L - E)"].abs().max()
                for r in model["results"].values())
    print(f"\nLargest |balance check| across all years and scenarios: {worst:.6f}")
    print(f"Saved: {OUTPUT_FILE.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
