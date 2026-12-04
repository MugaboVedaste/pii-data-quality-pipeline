"""Data validation with Pandera."""
from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from src.profiling import VALID_STATUSES, missing_mask

EMAIL_REGEX = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
PHONE_REGEX = r"^\d{3}-\d{3}-\d{4}$"
NAME_REGEX = r"^[A-Za-z]+(?:[ '-][A-Za-z]+)*$"


def _is_iso_date(s: pd.Series) -> pd.Series:
    """True where the value is a real date in YYYY-MM-DD format."""
    return pd.to_datetime(s, format="%Y-%m-%d", errors="coerce").notna()


ISO_DATE = pa.Check(_is_iso_date, name="valid_date_YYYY-MM-DD")
NAME_CHECKS = [pa.Check.str_length(2, 50), pa.Check.str_matches(NAME_REGEX)]

CUSTOMER_SCHEMA = pa.DataFrameSchema({
    "customer_id": pa.Column(int, pa.Check.gt(0), unique=True, coerce=True),
    "new_customer_id": pa.Column(int, pa.Check.gt(0), unique=True, coerce=True, required=False),
    "first_name": pa.Column(str, NAME_CHECKS),
    "last_name": pa.Column(str, NAME_CHECKS),
    "email": pa.Column(str, pa.Check.str_matches(EMAIL_REGEX), nullable=True),
    "phone": pa.Column(str, pa.Check.str_matches(PHONE_REGEX), nullable=True),
    "date_of_birth": pa.Column(str, ISO_DATE, nullable=True),
    "address": pa.Column(str, pa.Check.str_length(10, 200)),
    "income": pa.Column(float, pa.Check.in_range(0, 10_000_000), nullable=True, coerce=True),
    "account_status": pa.Column(str, pa.Check.isin(sorted(VALID_STATUSES))),
    "created_date": pa.Column(str, ISO_DATE, nullable=True),
})


def validate(df: pd.DataFrame, schema: pa.DataFrameSchema = CUSTOMER_SCHEMA) -> pd.DataFrame:
    """Validate df against the schema. Returns one row per failure (empty = all passed)."""
    df = df.mask(missing_mask(df))  # "N/A", "" -> NaN so nullable rules work
    try:
        schema.validate(df, lazy=True)
        return pd.DataFrame(columns=["column", "check", "index", "failure_case"])
    except pa.errors.SchemaErrors as e:
        return e.failure_cases[["column", "check", "index", "failure_case"]].reset_index(drop=True)