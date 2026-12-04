import pandas as pd
import pytest

from src.cleaning import _format_phone, clean_data

TODAY = pd.Timestamp("2026-12-04")


@pytest.fixture
def raw():
    """Three messy rows covering the main problems found in profiling."""
    return pd.DataFrame({
        "customer_id": ["1", "2", "2"],
        "first_name": ["  john ", "MARY", "O'Br13n"],
        "last_name": ["doe", "smith", "lee"],
        "email": ["John@X.com", "bad", "N/A"],
        "phone": ["(555) 123-4567", "+1-555-123-4567", "12345"],
        "date_of_birth": ["12/18/1995", "2024-02-30", "1850-01-01"],
        "address": ["1 Main Street, Town", "1 A St", ""],
        "income": ["100", "-5", "20000000"],
        "account_status": [" ACTIVE ", "closed", "suspended"],
        "created_date": ["2020-01-01", "2020-01-01", "2020-01-01"],
    }, dtype="str")


@pytest.fixture
def cleaned(raw):
    df, _ = clean_data(raw, today=TODAY)
    return df


@pytest.mark.parametrize("raw_phone, expected", [
    ("555-123-4567", "555-123-4567"),
    ("(555) 123-4567", "555-123-4567"),
    ("555.123.4567", "555-123-4567"),
    ("+1-555-123-4567", "555-123-4567"),
    ("12345", None),
    ("555-CALL-NOW", None),
])
def test_format_phone(raw_phone, expected):
    assert _format_phone(raw_phone) == expected


def test_no_rows_are_dropped(raw, cleaned):
    assert len(cleaned) == len(raw)


def test_input_is_not_changed(raw):
    original = raw.copy()
    clean_data(raw, today=TODAY)
    pd.testing.assert_frame_equal(raw, original)


def test_names_are_stripped_and_title_cased(cleaned):
    assert cleaned.loc[0, "first_name"] == "John"
    assert cleaned.loc[1, "first_name"] == "Mary"


def test_dates_are_normalized(cleaned):
    assert cleaned.loc[0, "date_of_birth"] == "1995-12-18"


def test_status_is_lowercased(cleaned):
    assert cleaned.loc[0, "account_status"] == "active"


def test_invalid_values_become_missing_and_flagged(cleaned):
    row = cleaned.loc[1]
    assert pd.isna(row["email"]) and "email_invalid" in row["dq_flags"]
    assert pd.isna(row["date_of_birth"]) and "date_of_birth_invalid" in row["dq_flags"]
    assert pd.isna(row["income"]) and "income_out_of_range" in row["dq_flags"]
    assert pd.isna(row["account_status"]) and "status_invalid" in row["dq_flags"]


def test_impossible_age_is_flagged(cleaned):
    assert "dob_out_of_range" in cleaned.loc[2, "dq_flags"]


def test_duplicate_ids_are_flagged_not_dropped(cleaned):
    assert cleaned["dq_flags"].str.contains("duplicate_id").sum() == 2


def test_clean_row_needs_no_review(cleaned):
    assert cleaned.loc[0, "dq_flags"] == ""
    assert not cleaned.loc[0, "needs_review"]

def test_new_ids_are_unique_and_original_kept(cleaned):
    assert cleaned["new_customer_id"].is_unique
    assert cleaned["customer_id"].tolist() == ["1", "2", "2"]
    assert cleaned["new_customer_id"].tolist() == [1, 2, 3]
    assert "new_id_assigned" in cleaned.loc[2, "dq_flags"]
    assert "new_id_assigned" not in cleaned.loc[1, "dq_flags"]