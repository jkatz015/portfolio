"""
AP Invoice Anomaly Detector
===========================
Rule-based screening of accounts payable (AP) invoices. Each rule looks for
one warning sign (a possible duplicate payment, an unusual amount, odd
timing, unusual vendor activity). Flags add up to a points score, and the
score puts each invoice in a review band (HIGH / MEDIUM / LOW / CLEAN).

The script also measures how well the rules work, using a labelled copy of
the data in which known anomalies were planted, and writes the project web
page (index.html) from those results so the page never drifts from the code.

Usage (from the repository root):

    # Full run: score the 50,000 invoices, evaluate on the labelled copy,
    # write output CSVs and regenerate index.html
    python projects/project-02-ap-automation/src/ap_anomaly_detector.py

    # Score your own file only (CSV or CSV.GZ), no evaluation, no web page
    python projects/project-02-ap-automation/src/ap_anomaly_detector.py my_invoices.csv --no-report -o my_output/

Required columns: INVOICE_ID, VENDOR_NUMBER, INVOICE_DATE, INVOICE_AMOUNT, CURRENCY
"""

import argparse
import html
import re
import sys
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA = PROJECT_DIR / "data" / "ap_invoices.csv"
DEFAULT_LABELED = PROJECT_DIR / "data" / "ap_invoices_labeled.csv"
DEFAULT_OUTPUT = PROJECT_DIR / "output"
DEFAULT_HTML = PROJECT_DIR / "index.html"

# ============================================================
# CONFIGURATION
# ============================================================
# Column names in the input file.
COLS = {
    "invoice_id": "INVOICE_ID",
    # VENDOR_NUMBER is the vendor account. VENDOR_ID in this dataset is
    # different on almost every row (it behaves like an invoice-level ID),
    # and VENDOR_NAME is a small set of generic names shared by many vendor
    # numbers. See vendor_key_evidence() for the numbers behind this choice.
    "vendor": "VENDOR_NUMBER",
    "invoice_date": "INVOICE_DATE",
    "amount": "INVOICE_AMOUNT",
    "currency": "CURRENCY",
}
REQUIRED_COLUMNS = list(COLS.values())
LABEL_COLUMN = "PLANTED_ANOMALY"  # only in the labelled evaluation file

THRESHOLDS = {
    # Duplicate: same vendor, same currency, same amount, dated within N days.
    "duplicate_days": 7,
    # Recurring charge: if a vendor billed the exact same amount on this many
    # invoices or more in the data (more than once a month on average over the
    # roughly five-month extract), treat it as a recurring charge, not a duplicate.
    # Set to None to switch the exclusion off.
    "recurring_count": 6,
    # Unusual amount: more than N standard deviations from the vendor's average,
    # only for vendors with at least `outlier_min_invoices` invoices in the same
    # currency. (With fewer than 11 invoices a 3-standard-deviation result is
    # mathematically impossible, and small histories give unstable averages.)
    "outlier_std": 3,
    "outlier_min_invoices": 20,
    # Round amount: an exact multiple of 1,000, at least 1,000, in the
    # invoice's own currency (roundness is a property of the number as billed).
    "round_multiple": 1000,
    # Large first invoice: a vendor's first invoice in the data is above this
    # many US dollars. Applied to USD invoices only (no exchange rates are used).
    "new_vendor_usd": 5000,
    # Vendors whose first invoice falls in the first N days of the data are
    # not treated as new: without a vendor master file we cannot tell a new
    # vendor from an existing one that simply had no earlier invoice in the extract.
    "new_vendor_warmup_days": 30,
    # Dormant vendor: an invoice arrives after the vendor has had no invoices
    # for at least N days. The data covers about five months, so the usual
    # 12-month dormancy test is impossible; 60 days = two missed monthly cycles.
    "inactive_days": 60,
}

# Points each flag adds to an invoice's score.
POINTS = {
    "FLAG_DUPLICATE": 3,
    "FLAG_INACTIVE_VENDOR": 3,
    "FLAG_OUTLIER": 2,
    "FLAG_HOLIDAY": 2,
    "FLAG_WEEKEND": 2,
    "FLAG_NEW_VENDOR_LARGE": 2,
    "FLAG_ROUND_NUMBER": 1,
}

# Total score -> review band.
BANDS = [(5, "HIGH"), (3, "MEDIUM"), (1, "LOW"), (0, "CLEAN")]

RULE_LABELS = {
    "FLAG_DUPLICATE": "Possible duplicate",
    "FLAG_OUTLIER": "Unusual amount for this vendor",
    "FLAG_ROUND_NUMBER": "Round amount",
    "FLAG_WEEKEND": "Dated on a weekend",
    "FLAG_HOLIDAY": "Dated on a US federal holiday",
    "FLAG_NEW_VENDOR_LARGE": "Large first invoice from a vendor",
    "FLAG_INACTIVE_VENDOR": "Vendor billing again after going quiet",
}

# Which rule is expected to catch each planted anomaly type.
PLANTED_TO_RULE = {
    "DUPLICATE": "FLAG_DUPLICATE",
    "ROUND_NUMBER": "FLAG_ROUND_NUMBER",
    "WEEKEND": "FLAG_WEEKEND",
    "INACTIVE_VENDOR": "FLAG_INACTIVE_VENDOR",
}

CURRENCY_CODE = re.compile(r"^[A-Z]{3}$")


# ============================================================
# LOADING AND VALIDATION
# ============================================================

def load_invoices(path):
    """Read a CSV or gzip-compressed CSV and validate it."""
    path = Path(path)
    name = path.name.lower()
    if not (name.endswith(".csv") or name.endswith(".csv.gz")):
        raise ValueError(f"Unsupported file type for {path.name}: use .csv or .csv.gz")
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")
    df = pd.read_csv(path)  # compression is inferred from the .gz extension
    return prepare(df)


def prepare(df):
    """Check required columns and convert types. Returns a new DataFrame."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            "Input is missing required column(s): " + ", ".join(missing)
            + ". Required: " + ", ".join(REQUIRED_COLUMNS)
        )
    df = df.copy().reset_index(drop=True)
    df[COLS["invoice_date"]] = pd.to_datetime(df[COLS["invoice_date"]], errors="coerce")
    df[COLS["amount"]] = pd.to_numeric(df[COLS["amount"]], errors="coerce")
    df[COLS["currency"]] = df[COLS["currency"]].astype("string").str.strip().str.upper()
    df["VALID_CURRENCY"] = df[COLS["currency"]].fillna("").str.match(CURRENCY_CODE).astype(bool)
    return df


# ============================================================
# DETECTION RULES  (each adds one 0/1 column)
# ============================================================

def detect_duplicates(df, t=THRESHOLDS):
    """Same vendor + currency + amount, dated within `duplicate_days` of another.

    Every invoice in a matching pair is flagged: a reviewer needs to see both
    the earlier and the later invoice to decide which (if either) to pay.
    Amounts the vendor bills over and over (`recurring_count` times or more)
    are treated as recurring charges and skipped.
    """
    v, d, a, c = COLS["vendor"], COLS["invoice_date"], COLS["amount"], COLS["currency"]
    ok = df[d].notna() & df[a].notna()
    work = df.loc[ok, [v, c, d]].copy()
    work["_cents"] = (df.loc[ok, a] * 100).round().astype("int64")
    work = work.sort_values([v, c, "_cents", d], kind="mergesort")
    keys = [v, c, "_cents"]
    gap_prev = work.groupby(keys, dropna=False)[d].diff().dt.days
    gap_next = work.groupby(keys, dropna=False)[d].diff(-1).dt.days.abs()
    hit = (gap_prev <= t["duplicate_days"]) | (gap_next <= t["duplicate_days"])
    if t.get("recurring_count"):
        repeats = work.groupby(keys, dropna=False)[d].transform("size")
        hit &= repeats < t["recurring_count"]
    df["FLAG_DUPLICATE"] = 0
    df.loc[hit[hit].index, "FLAG_DUPLICATE"] = 1
    return df


def detect_outliers(df, t=THRESHOLDS):
    """Amount more than `outlier_std` standard deviations from the vendor's average."""
    v, a, c = COLS["vendor"], COLS["amount"], COLS["currency"]
    g = df.groupby([v, c], dropna=False)[a]
    mean, std, n = g.transform("mean"), g.transform("std"), g.transform("count")
    hit = (n >= t["outlier_min_invoices"]) & (std > 0) & ((df[a] - mean).abs() > t["outlier_std"] * std)
    df["FLAG_OUTLIER"] = hit.astype(int)
    return df


def detect_round_numbers(df, t=THRESHOLDS):
    """Amount is an exact multiple of `round_multiple` (and at least that much)."""
    a = COLS["amount"]
    cents = (df[a] * 100).round()
    step = t["round_multiple"] * 100
    hit = df[a].notna() & (cents >= step) & (cents % step == 0)
    df["FLAG_ROUND_NUMBER"] = hit.astype(int)
    return df


def detect_weekend(df, t=THRESHOLDS):
    """Invoice dated Saturday or Sunday."""
    df["FLAG_WEEKEND"] = df[COLS["invoice_date"]].dt.weekday.isin([5, 6]).astype(int)
    return df


def us_federal_holidays(dates):
    """US federal holidays (actual and observed dates) covering the given dates."""
    years = dates.dropna().dt.year
    if years.empty:
        return set()
    cal = holidays.US(years=range(int(years.min()) - 1, int(years.max()) + 2), observed=True)
    return set(cal.keys())


def detect_holidays(df, t=THRESHOLDS):
    """Invoice dated on a US federal holiday (actual or observed date)."""
    d = COLS["invoice_date"]
    hols = us_federal_holidays(df[d])
    df["FLAG_HOLIDAY"] = df[d].dt.date.isin(hols).astype(int)
    return df


def _vendor_order(df):
    """Rows sorted by vendor, then date (then time of day if available, then file order)."""
    keys = [COLS["vendor"], COLS["invoice_date"]]
    if "INVOICE_TIME" in df.columns:
        keys.append("INVOICE_TIME")
    return df.loc[df[COLS["invoice_date"]].notna()].sort_values(keys, kind="mergesort")


def detect_new_vendor_large(df, t=THRESHOLDS):
    """A vendor's first invoice in the data is a large USD amount.

    Only vendors first seen after the warm-up period count as new, and only
    USD invoices are checked, because the threshold is in dollars and no
    exchange rates are applied.
    """
    v, d, a, c = COLS["vendor"], COLS["invoice_date"], COLS["amount"], COLS["currency"]
    ordered = _vendor_order(df)
    first_idx = ordered.groupby(v, dropna=False).head(1).index
    start = df[d].min()
    warm_end = start + pd.Timedelta(days=t["new_vendor_warmup_days"])
    first = df.loc[first_idx]
    hit = (first[d] > warm_end) & (first[c] == "USD") & (first[a] > t["new_vendor_usd"])
    df["FLAG_NEW_VENDOR_LARGE"] = 0
    df.loc[hit[hit].index, "FLAG_NEW_VENDOR_LARGE"] = 1
    return df


def vendor_gaps(df):
    """Days since the same vendor's previous invoice (NaN for a vendor's first)."""
    v, d = COLS["vendor"], COLS["invoice_date"]
    ordered = _vendor_order(df)
    gaps = ordered.groupby(v, dropna=False)[d].diff().dt.days
    return gaps.reindex(df.index)


def detect_inactive_vendors(df, t=THRESHOLDS):
    """Invoice arrives after the vendor had no invoices for `inactive_days` or more."""
    df["FLAG_INACTIVE_VENDOR"] = (vendor_gaps(df) >= t["inactive_days"]).astype(int)
    return df


RULES = [
    detect_duplicates,
    detect_outliers,
    detect_round_numbers,
    detect_weekend,
    detect_holidays,
    detect_new_vendor_large,
    detect_inactive_vendors,
]


def band_for(score):
    for floor, name in BANDS:
        if score >= floor:
            return name
    return "CLEAN"


def score(df):
    """Add ANOMALY_SCORE, ANOMALY_TYPES and RISK_BAND."""
    flags = list(POINTS)
    df["ANOMALY_SCORE"] = sum(df[f] * p for f, p in POINTS.items())
    df["ANOMALY_TYPES"] = df[flags].apply(
        lambda r: "; ".join(RULE_LABELS[f] for f in flags if r[f] == 1), axis=1
    )
    df["RISK_BAND"] = df["ANOMALY_SCORE"].apply(band_for)
    return df


def run_rules(df, t=THRESHOLDS):
    for rule in RULES:
        df = rule(df, t)
    return score(df)


# ============================================================
# SUMMARIES AND EVALUATION
# ============================================================

def data_profile(df):
    """Facts about the dataset shown on the page."""
    v, d, a, c, i = (COLS[k] for k in ("vendor", "invoice_date", "amount", "currency", "invoice_id"))
    cur = df[c].value_counts()
    usd = int(cur.get("USD", 0))
    prof = {
        "rows": len(df),
        "columns": list(df.columns.drop(["VALID_CURRENCY"], errors="ignore")),
        "date_min": df[d].min(),
        "date_max": df[d].max(),
        "vendors": int(df[v].nunique()),
        "currencies": cur,
        "usd_rows": usd,
        "non_usd_rows": len(df) - usd,
        "invalid_currency": df.loc[~df["VALID_CURRENCY"], c].value_counts(),
        "repeated_invoice_ids": int(df[i].duplicated(keep=False).sum()),
        "repeated_ids_same_vendor_amount": int(df[[i, v, a]].duplicated(keep=False).sum()),
        "unreadable_dates": int(df[d].isna().sum()),
        "unreadable_amounts": int(df[a].isna().sum()),
        "amount_median": float(df[a].median()),
        "amount_max": float(df[a].max()),
        "weekday_counts": df[d].dt.weekday.value_counts().reindex(range(7), fill_value=0),
    }
    if "DUE_DATE" in df.columns:
        due = pd.to_datetime(df["DUE_DATE"], errors="coerce")
        prof["due_before_invoice"] = int((due < df[d]).sum())
    return prof


def vendor_key_evidence(df):
    """Numbers that justify using VENDOR_NUMBER as the vendor key."""
    out = {"rows": len(df), "vendor_number": int(df["VENDOR_NUMBER"].nunique())}
    if "VENDOR_ID" in df.columns:
        out["vendor_id"] = int(df["VENDOR_ID"].nunique())
    if "VENDOR_NAME" in df.columns:
        out["vendor_name"] = int(df["VENDOR_NAME"].nunique())
        per_name = df.groupby("VENDOR_NAME")["VENDOR_NUMBER"].nunique()
        out["numbers_per_name_median"] = float(per_name.median())
    one_cur = df.groupby("VENDOR_NUMBER")[COLS["currency"]].nunique()
    out["vendors_one_currency"] = int((one_cur == 1).sum())
    return out


def operational_summary(df):
    n = len(df)
    flagged = int((df["ANOMALY_SCORE"] > 0).sum())
    bands = df["RISK_BAND"].value_counts().reindex(["HIGH", "MEDIUM", "LOW", "CLEAN"], fill_value=0)
    rules = {f: int(df[f].sum()) for f in POINTS}
    return {"rows": n, "flagged": flagged, "bands": bands, "rules": rules}


def evaluate(df):
    """Compare rule flags with the planted anomaly labels."""
    lab = df[LABEL_COLUMN].fillna("NONE")
    planted_any = lab != "NONE"
    rows = []
    for ptype, flag in PLANTED_TO_RULE.items():
        is_type = lab == ptype
        flagged = df[flag] == 1
        rows.append({
            "type": ptype,
            "rule": flag,
            "planted": int(is_type.sum()),
            "caught": int((is_type & flagged).sum()),
            "rule_flags": int(flagged.sum()),
            "flags_on_type": int((is_type & flagged).sum()),
            "flags_on_unplanted": int((~planted_any & flagged).sum()),
        })
    ev = pd.DataFrame(rows)
    ev["recall"] = ev["caught"] / ev["planted"]
    ev["precision"] = ev["flags_on_type"] / ev["rule_flags"].where(ev["rule_flags"] > 0)

    # Duplicate flags on the original invoice each planted copy was made from.
    v, a, c, d = COLS["vendor"], COLS["amount"], COLS["currency"], COLS["invoice_date"]
    copies = df.loc[lab == "DUPLICATE", [v, a, c]].drop_duplicates()
    partner = df.loc[(lab != "DUPLICATE") & (df["FLAG_DUPLICATE"] == 1)].merge(copies, on=[v, a, c], how="inner")
    dup_partner_flags = len(partner)
    # Planted copies with no other invoice of the same vendor, currency and amount
    # left in the file (their original was itself changed by another planted
    # anomaly), so no duplicate rule could find them.
    same = df.groupby([v, c, a], dropna=False)[COLS["invoice_id"]].transform("size")
    dup_orphans = int(((lab == "DUPLICATE") & (same == 1)).sum())
    dup_sensitivity = []
    for rc in (None, 11, 6, 3):
        f = detect_duplicates(df[[COLS["invoice_id"], v, d, a, c]].copy(), {**THRESHOLDS, "recurring_count": rc})["FLAG_DUPLICATE"] == 1
        dup_sensitivity.append({"recurring_count": rc, "caught": int((f & (lab == "DUPLICATE")).sum()), "flags": int(f.sum())})
    # Planted round amounts the rule missed, by amount.
    rmiss = df.loc[(lab == "ROUND_NUMBER") & (df["FLAG_ROUND_NUMBER"] == 0), a].value_counts().sort_index()

    # Any-flag and band view: what a reviewer working the queue would see.
    band_by_planted = pd.crosstab(lab.where(planted_any, "NONE"), df["RISK_BAND"]).reindex(
        columns=["HIGH", "MEDIUM", "LOW", "CLEAN"], fill_value=0)

    # Inactive-vendor details: how long the planted reactivations were quiet.
    gaps = vendor_gaps(df)
    inactive_gaps = gaps[lab == "INACTIVE_VENDOR"].dropna()
    inactive_dates = df.loc[lab == "INACTIVE_VENDOR", d]
    sensitivity = []
    for days in (30, 45, 60, 90):
        hit = gaps >= days
        sensitivity.append({
            "days": days,
            "caught": int((hit & (lab == "INACTIVE_VENDOR")).sum()),
            "flags": int(hit.sum()),
        })
    return {
        "table": ev,
        "planted_total": int(planted_any.sum()),
        "planted_any_flag": int((planted_any & (df["ANOMALY_SCORE"] > 0)).sum()),
        "dup_partner_flags": dup_partner_flags,
        "dup_orphans": dup_orphans,
        "dup_sensitivity": pd.DataFrame(dup_sensitivity),
        "round_missed": rmiss,
        "band_by_planted": band_by_planted,
        "inactive_gap_median": float(inactive_gaps.median()) if len(inactive_gaps) else float("nan"),
        "inactive_gap_min": float(inactive_gaps.min()) if len(inactive_gaps) else float("nan"),
        "inactive_gap_max": float(inactive_gaps.max()) if len(inactive_gaps) else float("nan"),
        "inactive_date_min": inactive_dates.min(),
        "inactive_date_max": inactive_dates.max(),
        "inactive_sensitivity": pd.DataFrame(sensitivity),
        "base_date_max": df.loc[~planted_any, d].max(),
    }


# ============================================================
# WEB PAGE
# ============================================================

GITHUB = "https://github.com/jkatz015/portfolio"
CODE_URL = f"{GITHUB}/blob/main/projects/project-02-ap-automation/src/ap_anomaly_detector.py"
README_URL = f"{GITHUB}/tree/main/projects/project-02-ap-automation"
TESTS_URL = f"{GITHUB}/blob/main/projects/project-02-ap-automation/tests/test_rules.py"

CSS = """
body { font-family: Arial, sans-serif; background: #f5f5f5; color: #333; margin: 0; padding: 20px; line-height: 1.55; }
.wrap { max-width: 1000px; margin: 0 auto; }
.back { display: inline-block; margin-bottom: 15px; color: #388e3c; text-decoration: none; font-weight: bold; }
.back:hover { text-decoration: underline; }
.card { background: #fff; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); padding: 25px; margin-bottom: 20px; }
h1 { margin: 0 0 6px 0; font-size: 1.9em; }
.byline { color: #666; margin: 0 0 4px 0; }
h2 { border-bottom: 2px solid #4CAF50; padding-bottom: 8px; margin-top: 0; font-size: 1.35em; }
h3 { font-size: 1.05em; margin-bottom: 6px; }
table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 0.95em; }
th, td { padding: 9px 10px; text-align: left; border-bottom: 1px solid #ddd; vertical-align: top; }
th { background: #4CAF50; color: #fff; }
td.num, th.num { text-align: right; white-space: nowrap; }
.stats { display: flex; flex-wrap: wrap; gap: 12px; margin: 10px 0; }
.stat { flex: 1 1 180px; background: #e8f5e9; border-radius: 8px; padding: 14px; }
.stat .big { font-size: 1.6em; font-weight: bold; display: block; }
.note { color: #555; font-size: 0.92em; }
a { color: #388e3c; }
code { background: #f0f0f0; padding: 1px 4px; border-radius: 3px; }
@media (max-width: 600px) { body { padding: 10px; } .card { padding: 16px; } table { font-size: 0.85em; } }
"""


def _n(x):
    return f"{int(x):,}"


def _pct(x, digits=1):
    return "n/a" if pd.isna(x) else f"{x * 100:.{digits}f}%"


def _d(ts):
    ts = pd.Timestamp(ts)
    return f"{ts.strftime('%B')} {ts.day}, {ts.year}"


def build_page(op_df, lab_df, ops, ev, prof, keyev):
    e = html.escape
    t = THRESHOLDS
    evt = ev["table"].set_index("type")
    cur = prof["currencies"]
    cur_list = ", ".join(f"{e(str(k))} ({_n(v)})" for k, v in cur.items())
    bad_cur = prof["invalid_currency"]
    bad_cur_text = ", ".join(f"&ldquo;{e(str(k))}&rdquo; ({_n(v)} rows)" for k, v in bad_cur.items()) or "none"
    wk = prof["weekday_counts"]
    weekend_share = (wk[5] + wk[6]) / prof["rows"]

    # Evaluation table rows
    names = {
        "DUPLICATE": "Duplicate invoice",
        "ROUND_NUMBER": "Round amount",
        "WEEKEND": "Weekend date",
        "INACTIVE_VENDOR": "Dormant vendor billing again",
    }
    eval_rows = ""
    for ptype in PLANTED_TO_RULE:
        r = evt.loc[ptype]
        eval_rows += (
            f"<tr><td>{names[ptype]}</td><td>{RULE_LABELS[r['rule']]}</td>"
            f"<td class='num'>{_n(r['planted'])}</td><td class='num'>{_n(r['caught'])}</td>"
            f"<td class='num'><strong>{_pct(r['recall'])}</strong></td>"
            f"<td class='num'>{_n(r['rule_flags'])}</td>"
            f"<td class='num'>{_pct(r['precision'])}</td></tr>"
        )
    caught_total = int(evt["caught"].sum())

    dup, rnd, wkd, ina = (evt.loc[k] for k in ("DUPLICATE", "ROUND_NUMBER", "WEEKEND", "INACTIVE_VENDOR"))
    dup_other = int(dup["rule_flags"] - dup["flags_on_type"] - ev["dup_partner_flags"])

    def _rc_label(rc):
        if rc is None or pd.isna(rc):
            return "No recurring-charge exclusion"
        used = " (used)" if int(rc) == t["recurring_count"] else ""
        return f"Skip amounts billed {int(rc)}+ times{used}"

    dup_sens_rows = "".join(
        f"<tr><td>{_rc_label(s.recurring_count)}</td>"
        f"<td class='num'>{_n(s.caught)} of {_n(dup['planted'])}</td><td class='num'>{_n(s.flags)}</td></tr>"
        for s in ev["dup_sensitivity"].itertuples()
    )
    rmiss = ev["round_missed"]
    rmiss_text = ", ".join(f"{amt:,.0f} ({_n(cnt)})" for amt, cnt in rmiss.items()) or "none"

    sens_rows = "".join(
        f"<tr><td class='num'>{int(s.days)} days{' (used)' if s.days == t['inactive_days'] else ''}</td>"
        f"<td class='num'>{_n(s.caught)} of {_n(ina['planted'])}</td><td class='num'>{_n(s.flags)}</td></tr>"
        for s in ev["inactive_sensitivity"].itertuples()
    )

    bbp = ev["band_by_planted"]
    planted_rows = bbp.drop(index="NONE", errors="ignore").sum()
    unplanted_rows = bbp.loc["NONE"] if "NONE" in bbp.index else pd.Series(0, index=bbp.columns)
    queue_planted = int(planted_rows["HIGH"] + planted_rows["MEDIUM"])
    queue_total = int(queue_planted + unplanted_rows["HIGH"] + unplanted_rows["MEDIUM"])
    band_rows = (
        f"<tr><td>Planted anomalies ({_n(planted_rows.sum())})</td>"
        + "".join(f"<td class='num'>{_n(planted_rows[b])}</td>" for b in ["HIGH", "MEDIUM", "LOW", "CLEAN"])
        + f"</tr><tr><td>All other invoices ({_n(unplanted_rows.sum())})</td>"
        + "".join(f"<td class='num'>{_n(unplanted_rows[b])}</td>" for b in ["HIGH", "MEDIUM", "LOW", "CLEAN"])
        + "</tr>"
    )

    # Rules table
    rule_text = {
        "FLAG_DUPLICATE": f"Same vendor, same currency and the exact same amount, dated within {t['duplicate_days']} days of each other. Both invoices in the pair are flagged so the reviewer sees them side by side. Amounts the vendor billed {t['recurring_count']} or more times in the data (more than once a month on average) are treated as recurring charges and skipped.",
        "FLAG_INACTIVE_VENDOR": f"The vendor had no invoices for {t['inactive_days']} days or more, then bills again. (The usual test is a year or more, but this data covers only about five months; {t['inactive_days']} days means two missed monthly billing cycles.)",
        "FLAG_OUTLIER": f"The amount is more than {t['outlier_std']} standard deviations away from that vendor's average, for vendors with at least {t['outlier_min_invoices']} invoices in the same currency.",
        "FLAG_HOLIDAY": "Dated on a US federal holiday, including the weekday a holiday is observed on (calendar from the <code>holidays</code> Python package).",
        "FLAG_WEEKEND": "Dated on a Saturday or Sunday.",
        "FLAG_NEW_VENDOR_LARGE": f"The vendor's first invoice in the data is over ${t['new_vendor_usd']:,}. Checked on US-dollar invoices only, and only for vendors first seen after the first {t['new_vendor_warmup_days']} days of the data (earlier ones are probably existing vendors).",
        "FLAG_ROUND_NUMBER": f"The amount is an exact multiple of {t['round_multiple']:,} (for example 5,000.00), in the invoice's own currency.",
    }
    rules_rows = "".join(
        f"<tr><td>{RULE_LABELS[f]}</td><td>{rule_text[f]}</td><td class='num'>{POINTS[f]}</td></tr>"
        for f in POINTS
    )

    ops_rule_rows = "".join(
        f"<tr><td>{RULE_LABELS[f]}</td><td class='num'>{_n(ops['rules'][f])}</td>"
        f"<td class='num'>{_pct(ops['rules'][f] / ops['rows'])}</td></tr>"
        for f in POINTS
    )
    ob = ops["bands"]
    ops_band_rows = "".join(
        f"<tr><td>{b}</td><td>{rng}</td><td class='num'>{_n(ob[b])}</td><td class='num'>{_pct(ob[b] / ops['rows'])}</td></tr>"
        for b, rng in [("HIGH", "5 or more points"), ("MEDIUM", "3 to 4 points"), ("LOW", "1 to 2 points"), ("CLEAN", "0 points")]
    )

    repeat_note = ("Because the vendor or amount differs, these are reported here rather than scored as duplicates."
                   if prof["repeated_ids_same_vendor_amount"] == 0 else
                   "Rows that also share the vendor and amount should be reviewed as duplicates.")
    queue_rate = queue_planted / queue_total if queue_total else float("nan")
    base_rate = ev["planted_total"] / len(lab_df)

    columns = ", ".join(f"<code>{e(c)}</code>" for c in prof["columns"])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Accounts Payable Invoice Anomaly Detection | Jonathan Katzmark</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<a class="back" href="../../">&larr; Back to portfolio</a>

<div class="card">
<h1>Accounts Payable Invoice Anomaly Detection</h1>
<p class="byline">Jonathan Katzmark &middot; Completed December 2025, revised December 2026</p>
<p>A Python tool that screens accounts payable invoices with seven plain business rules and ranks them for review.
I tested it on a copy of the data with {_n(ev['planted_total'])} known problems planted in it.</p>
<div class="stats">
<div class="stat"><span class="big">{_pct(dup['recall'], 0)}</span>of planted duplicate invoices caught ({_n(dup['caught'])} of {_n(dup['planted'])})</div>
<div class="stat"><span class="big">{_pct(rnd['recall'], 0)}</span>of planted round amounts caught ({_n(rnd['caught'])} of {_n(rnd['planted'])})</div>
<div class="stat"><span class="big">{_pct(ina['recall'], 0)}</span>of planted dormant-vendor invoices caught ({_n(ina['caught'])} of {_n(ina['planted'])})</div>
<div class="stat"><span class="big">{_n(ops['flagged'])}</span>of {_n(ops['rows'])} invoices flagged; {_n(ob['HIGH'] + ob['MEDIUM'])} in the HIGH and MEDIUM review bands</div>
</div>
</div>

<div class="card">
<h2>The business problem</h2>
<p>An accounts payable team pays the invoices that vendors send. Mistakes and fraud tend to show up in a few familiar ways:
the same invoice paid twice, an amount far out of line with what the vendor usually bills, suspiciously round amounts,
invoices dated on weekends or holidays when nobody should be issuing them, a brand-new vendor whose first bill is large,
or a vendor that went quiet and suddenly starts billing again. Checking tens of thousands of invoices by hand is not practical,
so the goal is a repeatable screen that puts the riskiest invoices at the top of a reviewer's list.</p>
</div>

<div class="card">
<h2>The data</h2>
<p><strong>This is a synthetic (made-up) dataset, not real company data.</strong> Where it was originally generated is not recorded in the project files.
It contains {_n(prof['rows'])} invoices with {len(prof['columns'])} columns, dated {_d(prof['date_min'])} to {_d(prof['date_max'])}
(about five months), from {_n(prof['vendors'])} vendors.</p>
<p class="note">Columns: {columns}.</p>
<h3>Which column identifies the vendor?</h3>
<p>I use <code>VENDOR_NUMBER</code>. <code>VENDOR_ID</code> has {_n(keyev['vendor_id'])} different values in {_n(keyev['rows'])} rows, so it changes on almost every invoice
and cannot be a vendor account. <code>VENDOR_NAME</code> has only {_n(keyev['vendor_name'])} generic names, and each name is shared by a median of {keyev['numbers_per_name_median']:.0f} different vendor numbers.
<code>VENDOR_NUMBER</code> gives {_n(keyev['vendor_number'])} vendors, and {_n(keyev['vendors_one_currency'])} of them always bill in a single currency, which is how a real vendor account behaves.
(The first version of this project grouped by <code>VENDOR_ID</code>, which silently stopped the duplicate, unusual-amount and dormant-vendor rules from ever firing. Fixing that is the main change in this revision.)</p>
<h3>Currencies</h3>
<p>Invoices are in {len(cur)} currency codes: {cur_list}. {_n(prof['usd_rows'])} rows ({_pct(prof['usd_rows'] / prof['rows'])}) are in US dollars.
No exchange rates are applied. Rules that compare amounts within one vendor (duplicates, unusual amounts) or look at how round the number is work in the invoice's own currency,
which is valid because each comparison stays inside one currency. The only rule with a dollar threshold (large first invoice) is applied to US-dollar invoices only.</p>
<h3>Data quality notes</h3>
<ul>
<li>Currency codes that are not a valid three-letter code: {bad_cur_text}. These rows are kept and still checked by every rule that does not need a currency.</li>
<li>{_n(prof['repeated_invoice_ids'])} rows share an invoice number with another row; {_n(prof['repeated_ids_same_vendor_amount'])} of them also share the vendor and amount. {repeat_note}</li>
<li>{_n(prof.get('due_before_invoice', 0))} invoices have a due date earlier than the invoice date.</li>
<li>Weekend dates are common in the base data: {_pct(weekend_share)} of invoices fall on a Saturday or Sunday ({_n(wk[5])} Saturdays, {_n(wk[6])} Sundays). That matters for the weekend rule below.</li>
</ul>
</div>

<div class="card">
<h2>How the screen works</h2>
<p>Each rule either flags an invoice or not. Each flag adds points, and the total decides the review band.
Points are not risk levels on their own: a weekend date alone (2 points) lands in LOW, while a weekend date plus a round amount (3 points) lands in MEDIUM.
A single strong signal (a possible duplicate or a dormant vendor, 3 points) is enough for MEDIUM. HIGH needs two or more flags that add up to 5 or more.</p>
<table>
<tr><th>Rule</th><th>What it checks</th><th class="num">Points</th></tr>
{rules_rows}
</table>
<table>
<tr><th>Band</th><th>Total points</th><th>Suggested handling</th></tr>
<tr><td>HIGH</td><td>5 or more</td><td>Hold payment and review first</td></tr>
<tr><td>MEDIUM</td><td>3 to 4</td><td>Review before payment</td></tr>
<tr><td>LOW</td><td>1 to 2</td><td>Spot-check</td></tr>
<tr><td>CLEAN</td><td>0</td><td>No rule fired</td></tr>
</table>
</div>

<div class="card">
<h2>Does it work? Testing against planted anomalies</h2>
<p>A second copy of the data ({_n(len(lab_df))} rows) has {_n(ev['planted_total'])} anomalies planted in it and labelled, so the results can be checked against an answer key.
Comparing it with the original file shows how they were made: existing invoices had their amount changed to a round figure, their date moved to a weekend,
or their date moved to {_d(ev['inactive_date_min'])} to {_d(ev['inactive_date_max'])} (after the base data ends on {_d(ev['base_date_max'])}) to look like a dormant vendor returning;
duplicates were added as near-copies of existing invoices. I set the thresholds on business grounds and did not tune them to the labels.</p>
<p><strong>Caught</strong> is the share of planted anomalies of that type that the matching rule flagged.
<strong>Flags that were planted</strong> is the share of that rule's flags that were planted anomalies of that type; the rest are invoices the answer key does not mark.</p>
<table>
<tr><th>Planted anomaly</th><th>Rule expected to catch it</th><th class="num">Planted</th><th class="num">Caught</th><th class="num">Caught %</th><th class="num">Rule's total flags</th><th class="num">Flags that were planted</th></tr>
{eval_rows}
</table>
<h3>Reading the results</h3>
<ul>
<li><strong>Duplicates:</strong> {_n(dup['caught'])} of {_n(dup['planted'])} caught. Of the rule's {_n(dup['rule_flags'])} flags, {_n(dup['flags_on_type'])} are the planted copies and {_n(ev['dup_partner_flags'])} are the original invoices they were copied from
(flagged on purpose so both sides of the pair are reviewed). The remaining {_n(dup_other)} are same-vendor, same-amount pairs already present in the base data, which the answer key does not mark.
{_n(ev['dup_orphans'])} planted copy has no matching original left in the file (the original was itself changed by another planted anomaly), so no duplicate check could find it.
The base data has high-volume vendors that bill the same small amounts again and again, so without the recurring-charge exclusion the rule floods the review queue.
The exclusion is what costs most of the missed duplicates: copies of an amount the vendor bills all the time are treated as recurring.</li>
</ul>
<table>
<tr><th>Duplicate rule setting</th><th class="num">Planted duplicates caught</th><th class="num">Total invoices flagged by this rule</th></tr>
{dup_sens_rows}
</table>
<ul>
<li><strong>Round amounts:</strong> {_n(rnd['caught'])} of {_n(rnd['planted'])} caught; {_n(rnd['rule_flags'] - rnd['flags_on_type'])} other invoices in the base data also have round amounts.
The misses are planted amounts of {rmiss_text}: round, but multiples of 500 rather than 1,000. I left the rule at multiples of 1,000 (its original definition) rather than widen it after seeing the answer key.</li>
<li><strong>Weekend dates:</strong> the rule catches {_n(wkd['caught'])} of {_n(wkd['planted'])}, but only {_pct(wkd['precision'])} of its flags are planted, because the base data already has thousands of weekend-dated invoices.
Those are genuinely weekend-dated; they are just not in the answer key. In this dataset a weekend date on its own is a weak signal. It scores 2 points, which lands in LOW, and reaches MEDIUM only together with another flag.</li>
<li><strong>Dormant vendors:</strong> only {_n(ina['caught'])} of {_n(ina['planted'])} caught. The planted invoices came a median of {ev['inactive_gap_median']:.0f} days after the same vendor's previous invoice
(range {ev['inactive_gap_min']:.0f} to {ev['inactive_gap_max']:.0f} days), shorter than the {t['inactive_days']}-day threshold. Lowering the threshold catches more but floods the queue:</li>
</ul>
<table>
<tr><th class="num">Quiet period threshold</th><th class="num">Planted dormant-vendor invoices caught</th><th class="num">Total invoices flagged by this rule</th></tr>
{sens_rows}
</table>
<p class="note">I kept {t['inactive_days']} days rather than lowering it to match the answer key. A gap of a few weeks is normal for many vendors, and a five-month extract is too short for a proper dormancy test.
The planted invoices are also all dated after the rest of the data ends, which a simple "invoice dated outside the reporting period" check would catch; that check is not part of this screen.</p>
<h3>Where the planted anomalies land in the review bands</h3>
<table>
<tr><th>Invoices</th><th class="num">HIGH</th><th class="num">MEDIUM</th><th class="num">LOW</th><th class="num">CLEAN</th></tr>
{band_rows}
</table>
<p>Any rule flagged {_n(ev['planted_any_flag'])} of the {_n(ev['planted_total'])} planted anomalies. A reviewer who works only the HIGH and MEDIUM bands would look at {_n(queue_total)} invoices and find {_n(queue_planted)} planted anomalies among them:
{_pct(queue_rate)} of that queue, against {_pct(base_rate)} of all invoices, so the bands concentrate the planted problems about {queue_rate / base_rate:.0f} times.
The planted unusual-amount, holiday and large-first-invoice cases do not exist in the answer key, so those three rules are not tested here.</p>
</div>

<div class="card">
<h2>Results on the {_n(ops['rows'])} invoices</h2>
<p>Running the screen on the original, unlabelled file:</p>
<table>
<tr><th>Band</th><th>Total points</th><th class="num">Invoices</th><th class="num">Share</th></tr>
{ops_band_rows}
</table>
<table>
<tr><th>Rule</th><th class="num">Invoices flagged</th><th class="num">Share</th></tr>
{ops_rule_rows}
</table>
<p class="note">An invoice can be flagged by more than one rule, so the rule counts add up to more than the number of flagged invoices.
Most LOW flags come from the weekend rule, for the reason described above.</p>
</div>

<div class="card">
<h2>Limitations</h2>
<ul>
<li>The data is synthetic. Results show that the rules work as designed, not how often these problems happen in a real AP department.</li>
<li>The answer key covers only four of the seven rules. Unusual amounts, holidays and large first invoices are not tested against planted cases.</li>
<li>Five months of data is too short for a meaningful dormant-vendor test, and without a vendor master file the tool cannot tell a truly new vendor from an existing one.</li>
<li>No exchange rates are used, so the large-first-invoice rule ignores the {_pct(prof['non_usd_rows'] / prof['rows'])} of invoices not in US dollars.</li>
<li>The duplicate rule needs the exact same amount. A duplicate with a small change (for example, a different cent value or a split invoice) would be missed, and so would a duplicate of an amount the vendor bills regularly. A real system would also match on the vendor's own invoice reference number, which this data does not have.</li>
<li>Point values and thresholds are judgment calls, chosen to be easy to explain. They are set in one place at the top of the script and can be changed.</li>
</ul>
</div>

<div class="card">
<h2>Code and data</h2>
<ul>
<li><a href="{CODE_URL}">Detector code</a> (Python: pandas, numpy, holidays). The same script produced every number on this page.</li>
<li><a href="{TESTS_URL}">Rule tests</a> on small hand-made examples.</li>
<li><a href="{README_URL}">Project README</a> with how to run it.</li>
<li>Data: <a href="data/ap_invoices.csv">ap_invoices.csv</a> ({_n(prof['rows'])} invoices) and
<a href="data/ap_invoices_labeled.csv">ap_invoices_labeled.csv</a> ({_n(len(lab_df))} rows with the <code>{LABEL_COLUMN}</code> answer-key column).</li>
</ul>
</div>
</div>
</body>
</html>
"""


# ============================================================
# MAIN
# ============================================================

def print_summary(title, ops):
    print(f"\n{title}")
    print(f"  Invoices:  {ops['rows']:,}")
    print(f"  Flagged:   {ops['flagged']:,} ({ops['flagged'] / ops['rows'] * 100:.1f}%)")
    for b, n in ops["bands"].items():
        print(f"  {b:<7}    {n:,}")
    for f, n in ops["rules"].items():
        print(f"  {RULE_LABELS[f]:<42} {n:,}")


def main(argv=None):
    p = argparse.ArgumentParser(description="AP invoice anomaly detector")
    p.add_argument("input_file", nargs="?", default=str(DEFAULT_DATA),
                   help="Invoices to screen (.csv or .csv.gz). Default: the project's 50,000-row file.")
    p.add_argument("--labeled", default=str(DEFAULT_LABELED),
                   help="Labelled file with planted anomalies, used for evaluation.")
    p.add_argument("-o", "--output-dir", default=str(DEFAULT_OUTPUT),
                   help="Where to write flagged_invoices.csv and invoices_with_flags.csv.")
    p.add_argument("--html", default=str(DEFAULT_HTML), help="Where to write the web page.")
    p.add_argument("--no-report", action="store_true",
                   help="Only screen the input file; skip evaluation and the web page.")
    args = p.parse_args(argv)

    try:
        ops_raw = load_invoices(args.input_file)
        profile = data_profile(ops_raw)
        ops_df = run_rules(ops_raw.copy())
    except (ValueError, FileNotFoundError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ops_df.drop(columns=["VALID_CURRENCY"]).to_csv(out / "invoices_with_flags.csv", index=False)
    flagged = ops_df[ops_df["ANOMALY_SCORE"] > 0].sort_values("ANOMALY_SCORE", ascending=False)
    flagged.drop(columns=["VALID_CURRENCY"]).to_csv(out / "flagged_invoices.csv", index=False)
    ops = operational_summary(ops_df)
    print_summary(f"Screened {Path(args.input_file).name}", ops)
    print(f"  Wrote {out / 'flagged_invoices.csv'} and {out / 'invoices_with_flags.csv'}")

    if args.no_report:
        return 0

    try:
        lab_df = run_rules(load_invoices(args.labeled))
    except (ValueError, FileNotFoundError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2
    if LABEL_COLUMN not in lab_df.columns:
        print(f"Error: labelled file has no {LABEL_COLUMN} column", file=sys.stderr)
        return 2
    ev = evaluate(lab_df)
    print(f"\nEvaluation on {Path(args.labeled).name} ({ev['planted_total']:,} planted anomalies)")
    print(ev["table"][["type", "planted", "caught", "recall", "rule_flags", "precision"]].to_string(index=False))
    print(ev["inactive_sensitivity"].to_string(index=False))

    page = build_page(ops_df, lab_df, ops, ev, profile, vendor_key_evidence(ops_df))
    Path(args.html).write_text(page, encoding="utf-8")
    print(f"\nWrote {args.html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
