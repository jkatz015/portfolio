"""
Tests for each detection rule, on tiny hand-made invoice tables.

Run from the repository root with either:
    python projects/project-02-ap-automation/tests/test_rules.py
    python -m pytest projects/project-02-ap-automation/tests
"""

import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import ap_anomaly_detector as det  # noqa: E402


def make(rows):
    """Build a prepared invoice table from (vendor, date, amount, currency) tuples."""
    df = pd.DataFrame(rows, columns=["VENDOR_NUMBER", "INVOICE_DATE", "INVOICE_AMOUNT", "CURRENCY"])
    df.insert(0, "INVOICE_ID", range(1, len(df) + 1))
    return det.prepare(df)


# ---------- input validation ----------

def test_missing_column_gives_clear_error():
    df = pd.DataFrame({"INVOICE_ID": [1], "VENDOR_NUMBER": [10], "INVOICE_DATE": ["2022-01-03"]})
    try:
        det.prepare(df)
    except ValueError as err:
        assert "INVOICE_AMOUNT" in str(err) and "CURRENCY" in str(err)
    else:
        raise AssertionError("expected ValueError for missing columns")


def test_unsupported_file_type_rejected():
    try:
        det.load_invoices("invoices.xlsx")
    except ValueError as err:
        assert ".csv" in str(err)
    else:
        raise AssertionError("expected ValueError for .xlsx")


def test_reads_gzip_csv_and_marks_invalid_currency():
    df = pd.DataFrame({
        "INVOICE_ID": [1, 2], "VENDOR_NUMBER": [10, 10], "INVOICE_DATE": ["2022-01-03", "2022-01-04"],
        "INVOICE_AMOUNT": [100.0, 200.0], "CURRENCY": ["usd", "HU1"],
    })
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "inv.csv.gz"
        df.to_csv(path, index=False)
        out = det.load_invoices(path)
    assert len(out) == 2
    assert list(out["CURRENCY"]) == ["USD", "HU1"]
    assert list(out["VALID_CURRENCY"]) == [True, False]


# ---------- duplicates ----------

def test_duplicate_same_vendor_amount_within_window():
    df = det.detect_duplicates(make([
        (10, "2022-02-01", 500.00, "USD"),
        (10, "2022-02-04", 500.00, "USD"),   # 3 days later: duplicate pair
        (10, "2022-03-01", 500.00, "USD"),   # 25 days after the last one: not a duplicate
        (11, "2022-02-02", 500.00, "USD"),   # different vendor
        (10, "2022-02-02", 500.00, "EUR"),   # different currency
        (10, "2022-02-02", 500.01, "USD"),   # different amount
    ]))
    assert list(df["FLAG_DUPLICATE"]) == [1, 1, 0, 0, 0, 0]


def test_recurring_amount_not_flagged_as_duplicate():
    n = det.THRESHOLDS["recurring_count"]
    rows = [(10, f"2022-01-{d:02d}", 25.00, "USD") for d in range(1, n + 1)]
    rows += [(20, "2022-01-01", 25.00, "USD"), (20, "2022-01-02", 25.00, "USD")]
    df = det.detect_duplicates(make(rows))
    assert df["FLAG_DUPLICATE"].iloc[:n].sum() == 0      # billed n times: recurring
    assert df["FLAG_DUPLICATE"].iloc[n:].sum() == 2      # billed twice: duplicate pair


# ---------- unusual amounts ----------

def test_outlier_against_vendor_history():
    rows = [(10, "2022-01-03", 100.0 + i % 3, "USD") for i in range(25)]
    rows.append((10, "2022-01-20", 10_000.0, "USD"))
    rows += [(11, "2022-01-03", 100.0, "USD")] * 4 + [(11, "2022-01-04", 10_000.0, "USD")]  # too little history
    df = det.detect_outliers(make(rows))
    assert df["FLAG_OUTLIER"].iloc[25] == 1
    assert df["FLAG_OUTLIER"].iloc[:25].sum() == 0
    assert df["FLAG_OUTLIER"].iloc[26:].sum() == 0


# ---------- round amounts ----------

def test_round_amounts():
    df = det.detect_round_numbers(make([
        (10, "2022-01-03", 5000.00, "USD"),
        (10, "2022-01-03", 1000.00, "EUR"),
        (10, "2022-01-03", 5000.01, "USD"),
        (10, "2022-01-03", 2500.00, "USD"),
        (10, "2022-01-03", 0.00, "USD"),
    ]))
    assert list(df["FLAG_ROUND_NUMBER"]) == [1, 1, 0, 0, 0]


# ---------- timing ----------

def test_weekend():
    df = det.detect_weekend(make([
        (10, "2022-01-08", 1.0, "USD"),  # Saturday
        (10, "2022-01-09", 1.0, "USD"),  # Sunday
        (10, "2022-01-10", 1.0, "USD"),  # Monday
    ]))
    assert list(df["FLAG_WEEKEND"]) == [1, 1, 0]


def test_holidays_use_correct_federal_calendar():
    df = det.detect_holidays(make([
        (10, "2022-05-30", 1.0, "USD"),  # Memorial Day (last Monday of May)
        (10, "2022-05-29", 1.0, "USD"),  # the Sunday before: not a holiday
        (10, "2022-01-17", 1.0, "USD"),  # Martin Luther King Jr. Day
        (10, "2022-06-20", 1.0, "USD"),  # Juneteenth, observed Monday
        (10, "2021-12-31", 1.0, "USD"),  # New Year's Day 2022 observed (Jan 1 was a Saturday)
        (10, "2023-12-31", 1.0, "USD"),  # Dec 31 is not a holiday on its own
        (10, "2022-03-15", 1.0, "USD"),  # ordinary day
    ]))
    assert list(df["FLAG_HOLIDAY"]) == [1, 0, 1, 1, 1, 0, 0]


# ---------- vendor activity ----------

def test_large_first_invoice_from_new_vendor():
    df = det.detect_new_vendor_large(make([
        (1, "2022-01-01", 10.0, "USD"),      # sets the start of the data
        (2, "2022-03-01", 6000.0, "USD"),    # new vendor, large USD first invoice
        (2, "2022-03-05", 9000.0, "USD"),    # second invoice: not a first invoice
        (3, "2022-03-01", 6000.0, "EUR"),    # not USD: not checked
        (4, "2022-01-05", 6000.0, "USD"),    # first seen during warm-up: probably existing
        (5, "2022-03-01", 4000.0, "USD"),    # under the threshold
    ]))
    assert list(df["FLAG_NEW_VENDOR_LARGE"]) == [0, 1, 0, 0, 0, 0]


def test_inactive_vendor():
    days = det.THRESHOLDS["inactive_days"]
    start = pd.Timestamp("2022-01-03")
    df = det.detect_inactive_vendors(make([
        (10, start, 1.0, "USD"),
        (10, start + pd.Timedelta(days=days), 1.0, "USD"),      # quiet exactly the threshold: flagged
        (11, start, 1.0, "USD"),
        (11, start + pd.Timedelta(days=days - 1), 1.0, "USD"),  # one day short: not flagged
    ]))
    assert list(df["FLAG_INACTIVE_VENDOR"]) == [0, 1, 0, 0]


# ---------- scoring ----------

def test_points_and_bands():
    assert det.band_for(0) == "CLEAN"
    assert det.band_for(det.POINTS["FLAG_WEEKEND"]) == "LOW"
    assert det.band_for(det.POINTS["FLAG_DUPLICATE"]) == "MEDIUM"
    assert det.band_for(det.POINTS["FLAG_DUPLICATE"] + det.POINTS["FLAG_WEEKEND"]) == "HIGH"


def test_full_run_scores_combined_flags():
    df = det.run_rules(make([
        (10, "2022-01-08", 700.00, "USD"),   # Saturday, and a duplicate of the next row
        (10, "2022-01-10", 700.00, "USD"),
        (11, "2022-01-11", 42.00, "USD"),    # nothing unusual
    ]))
    assert list(df["ANOMALY_SCORE"]) == [5, 3, 0]
    assert list(df["RISK_BAND"]) == ["HIGH", "MEDIUM", "CLEAN"]


def test_evaluation_counts():
    df = make([
        (10, "2022-02-01", 500.0, "USD"),
        (10, "2022-02-02", 500.0, "USD"),
        (11, "2022-02-03", 3000.0, "USD"),
        (12, "2022-02-03", 123.45, "USD"),
    ])
    df["PLANTED_ANOMALY"] = ["NONE", "DUPLICATE", "ROUND_NUMBER", "ROUND_NUMBER"]
    ev = det.evaluate(det.run_rules(df))
    t = ev["table"].set_index("type")
    assert t.loc["DUPLICATE", "caught"] == 1 and t.loc["DUPLICATE", "rule_flags"] == 2
    assert ev["dup_partner_flags"] == 1
    assert t.loc["ROUND_NUMBER", "caught"] == 1 and t.loc["ROUND_NUMBER", "recall"] == 0.5


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as err:  # report every failure, then exit non-zero
            failed += 1
            print(f"FAIL  {name}: {err!r}")
    print(f"\n{len(tests) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
