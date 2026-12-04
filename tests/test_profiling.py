import pandas as pd

from src.profiling import (
    categorical_report,
    completeness_report,
    invalid_value_masks,
    to_pattern,
    uniqueness_report,
)

TODAY = pd.Timestamp("2026-12-04")


def test_completeness_counts_placeholders_as_missing():
    df = pd.DataFrame({"email": ["a@b.com", "", "N/A", " null "]}, dtype="str")
    report = completeness_report(df)
    assert report.loc["email", "missing_count"] == 3
    assert report.loc["email", "missing_pct"] == 75.0


def test_to_pattern():
    s = pd.Series(["(555) 123-4567", "March 5, 1990"], dtype="str")
    assert to_pattern(s).tolist() == ["(999) 999-9999", "AAAAA 9, 9999"]


def test_uniqueness_report_finds_duplicate_ids():
    df = pd.DataFrame({"customer_id": ["1", "2", "2"], "name": ["A", "B", "C"]}, dtype="str")
    report = uniqueness_report(df)
    assert report["is_unique"] is False
    assert report["duplicate_id_values"] == [2]
    assert report["rows_affected"] == 2
    assert report["fully_duplicated_rows"] == 0


def test_invalid_value_masks():
    df = pd.DataFrame({
        "date_of_birth": ["1990-01-01", "1850-01-01", "2030-01-01"],
        "created_date": ["2020-01-01", "2020-01-01", "2020-01-01"],
        "income": ["100", "-5", "20000000"],
    }, dtype="str")
    masks = invalid_value_masks(df, today=TODAY)
    assert masks["income < 0"].tolist() == [False, True, False]
    assert masks["income > 10M"].tolist() == [False, False, True]
    assert masks["age > 150"].tolist() == [False, True, False]
    assert masks["DOB in future"].tolist() == [False, False, True]


def test_categorical_report_marks_fixable_values():
    df = pd.DataFrame({"account_status": ["active", "ACTIVE", " inactive ", "closed"]}, dtype="str")
    report = categorical_report(df).set_index("value")
    assert report.loc["active", "is_valid"]
    assert report.loc["ACTIVE", "fixable"]
    assert report.loc[" inactive ", "fixable"]
    assert not report.loc["closed", "fixable"]