"""Clean raw customer data. Each step returns a new DataFrame and records what it changed in `log`."""
from __future__ import annotations

import pandas as pd
import re

from src.profiling import VALID_STATUSES, missing_mask
from src.validation import EMAIL_REGEX, NAME_REGEX

NAME_COLUMNS = ["first_name", "last_name"]


def _changed(before: pd.Series, after: pd.Series) -> int:
    """Count values that changed (two NaNs count as unchanged)."""
    return int(((before != after) & ~(before.isna() & after.isna())).sum())


def _log_changes(log: list, step: str, before: pd.DataFrame, after: pd.DataFrame) -> None:
    for col in after.columns:
        n = _changed(before[col], after[col])
        if n:
            log.append({"step": step, "column": col, "rows_changed": n})


def strip_whitespace(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.apply(lambda s: s.str.strip())
    _log_changes(log, "strip_whitespace", df, out)
    return out


def standardize_missing(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.mask(missing_mask(df))
    _log_changes(log, "standardize_missing", df, out)
    return out


def title_case_names(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    out[NAME_COLUMNS] = out[NAME_COLUMNS].apply(lambda s: s.str.title())
    _log_changes(log, "title_case_names", df, out)
    return out

FLAG_COL = "dq_flags"


def add_flag(df: pd.DataFrame, mask: pd.Series, flag: str, log: list, column: str) -> pd.DataFrame:
    """Append `flag` to dq_flags for rows where mask is True."""
    out = df.copy()
    if FLAG_COL not in out.columns:
        out[FLAG_COL] = ""
    out.loc[mask, FLAG_COL] += flag + ";"
    if mask.any():
        log.append({"step": f"flag:{flag}", "column": column, "rows_changed": int(mask.sum())})
    return out


def _format_phone(value):
    """Keep digits only. 10 digits -> XXX-XXX-XXXX, 11 starting with 1 -> drop the 1, else None."""
    if pd.isna(value):
        return value
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
    return None


def normalize_phone(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    out["phone"] = df["phone"].map(_format_phone)
    _log_changes(log, "normalize_phone", df[["phone"]], out[["phone"]])
    invalid = df["phone"].notna() & out["phone"].isna()
    return add_flag(out, invalid, "phone_invalid", log, "phone")

DATE_COLUMNS = ["date_of_birth", "created_date"]
# Assumption (documented in 2.3): "/" = US MM/DD/YYYY, "-" with year last = DD-MM-YYYY
DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y", "%B %d, %Y"]


def _parse_dates(s: pd.Series) -> pd.Series:
    """Try each known format; keep the first one that works per value."""
    result = None
    for fmt in DATE_FORMATS:
        parsed = pd.to_datetime(s, format=fmt, errors="coerce")
        result = parsed if result is None else result.combine_first(parsed)
    return result


def normalize_dates(df: pd.DataFrame, log: list, today: pd.Timestamp | None = None) -> pd.DataFrame:
    today = today or pd.Timestamp.today().normalize()
    out = df.copy()
    parsed = {col: _parse_dates(df[col]) for col in DATE_COLUMNS}

    for col in DATE_COLUMNS:
        invalid = df[col].notna() & parsed[col].isna()
        out = add_flag(out, invalid, f"{col}_invalid", log, col)

    dob = parsed["date_of_birth"]
    age = (today - dob).dt.days / 365.25
    dob_bad = (age > 150) | (dob > today)
    out = add_flag(out, dob_bad, "dob_out_of_range", log, "date_of_birth")
    parsed["date_of_birth"] = dob.mask(dob_bad)

    created = parsed["created_date"]
    out = add_flag(out, created > today, "created_date_future", log, "created_date")
    parsed["created_date"] = created.mask(created > today)

    for col in DATE_COLUMNS:
        out[col] = parsed[col].dt.strftime("%Y-%m-%d")
    _log_changes(log, "normalize_dates", df[DATE_COLUMNS], out[DATE_COLUMNS])
    return out

def clean_email(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    out["email"] = df["email"].str.lower()
    invalid = out["email"].notna() & ~out["email"].str.fullmatch(EMAIL_REGEX).fillna(False)
    out["email"] = out["email"].mask(invalid)
    _log_changes(log, "clean_email", df[["email"]], out[["email"]])
    return add_flag(out, invalid, "email_invalid", log, "email")


def clean_status(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    out["account_status"] = df["account_status"].str.lower()
    invalid = out["account_status"].notna() & ~out["account_status"].isin(VALID_STATUSES)
    out["account_status"] = out["account_status"].mask(invalid)
    _log_changes(log, "clean_status", df[["account_status"]], out[["account_status"]])
    return add_flag(out, invalid, "status_invalid", log, "account_status")


def clean_income(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    income = pd.to_numeric(df["income"], errors="coerce")
    invalid = income.notna() & ~income.between(0, 10_000_000)
    out["income"] = income.mask(invalid)
    log.append({"step": "clean_income", "column": "income", "rows_changed": int(invalid.sum())})
    return add_flag(out, invalid, "income_out_of_range", log, "income")

def clean_names(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    for col in NAME_COLUMNS:
        s = out[col]
        invalid = s.notna() & ~(s.str.fullmatch(NAME_REGEX).fillna(False) & s.str.len().between(2, 50))
        out[col] = s.mask(invalid)
        out = add_flag(out, invalid, f"{col}_invalid", log, col)
    return out


def clean_address(df: pd.DataFrame, log: list) -> pd.DataFrame:
    out = df.copy()
    invalid = out["address"].notna() & ~out["address"].str.len().between(10, 200)
    out["address"] = out["address"].mask(invalid)
    return add_flag(out, invalid, "address_invalid", log, "address")


def flag_duplicate_ids(df: pd.DataFrame, log: list) -> pd.DataFrame:
    dup = df["customer_id"].duplicated(keep=False)
    return add_flag(df, dup, "duplicate_id", log, "customer_id")


def flag_missing(df: pd.DataFrame, raw: pd.DataFrame, log: list) -> pd.DataFrame:
    """Flag values that were missing in the raw data (not ones we set to NaN)."""
    out = df
    raw_missing = missing_mask(raw)
    for col in raw.columns:
        out = add_flag(out, raw_missing[col], f"{col}_missing", log, col)
    return out


def finalize_flags(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out[FLAG_COL] = out[FLAG_COL].str.rstrip(";")
    out["needs_review"] = out[FLAG_COL] != ""
    return out


def clean_data(raw: pd.DataFrame, today: pd.Timestamp | None = None) -> tuple[pd.DataFrame, list]:
    """Run every cleaning step in order. Returns (cleaned_df, log)."""
    log: list = []
    df = strip_whitespace(raw, log)
    df = standardize_missing(df, log)
    df = title_case_names(df, log)
    df = normalize_phone(df, log)
    df = normalize_dates(df, log, today)
    df = clean_email(df, log)
    df = clean_status(df, log)
    df = clean_income(df, log)
    df = clean_names(df, log)
    df = clean_address(df, log)
    df = flag_duplicate_ids(df, log)
    df = assign_new_ids(df, log)        # ← was: df = flag_duplicate_ids(df, log)
    df = flag_missing(df, raw, log)
    return finalize_flags(df), log

def assign_new_ids(df: pd.DataFrame, log: list) -> pd.DataFrame:
    """Add a unique `new_customer_id` (surrogate key). It equals customer_id, except later
    duplicates get max_id + 1, +2, ... The original customer_id is left unchanged."""
    out = df.copy()
    ids = pd.to_numeric(out["customer_id"])
    later = ids.duplicated(keep="first")
    next_id = int(ids.max()) + 1
    new_ids = ids.copy()
    new_ids[later] = range(next_id, next_id + int(later.sum()))
    out.insert(1, "new_customer_id", new_ids.astype(int))
    out = add_flag(out, ids.duplicated(keep=False), "duplicate_id", log, "customer_id")
    return add_flag(out, later, "new_id_assigned", log, "new_customer_id")