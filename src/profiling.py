"""Data profiling: understand data quality issues in the raw data."""
from __future__ import annotations

import pandas as pd

# Values treated as "missing" (compared after strip + lowercase)
MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan"}


def missing_mask(df: pd.DataFrame, tokens: set[str] = MISSING_TOKENS) -> pd.DataFrame:
    """Return a True/False DataFrame: True where a value counts as missing."""
    return df.apply(lambda s: s.isna() | s.astype(str).str.strip().str.lower().isin(tokens))


def completeness_report(df: pd.DataFrame, tokens: set[str] = MISSING_TOKENS) -> pd.DataFrame:
    """Missing count and % per column, sorted worst first."""
    mask = missing_mask(df, tokens)
    return (
        pd.DataFrame({
            "missing_count": mask.sum(),
            "missing_pct": (mask.mean() * 100).round(2),
        })
        .sort_values("missing_pct", ascending=False)
    )

EXPECTED_TYPES = {
    "customer_id": "integer",
    "first_name": "string",
    "last_name": "string",
    "email": "string",
    "phone": "string",
    "date_of_birth": "date",
    "address": "string",
    "income": "numeric",
    "account_status": "string",
    "created_date": "date",
}


def type_conversion_report(
    df: pd.DataFrame, expected_types: dict[str, str] = EXPECTED_TYPES
) -> pd.DataFrame:
    """Try converting each non-string column to its expected type.

    Counts values that are present but fail conversion, with up to 5 examples.
    """
    missing = missing_mask(df)
    rows = []

    for col, expected in expected_types.items():
        if expected == "string" or col not in df.columns:
            continue

        present = ~missing[col]
        values = df[col]

        if expected in ("integer", "numeric"):
            converted = pd.to_numeric(values, errors="coerce")
            failed = present & converted.isna()
            if expected == "integer":
                failed |= present & converted.notna() & (converted % 1 != 0)
        else:  # date
            converted = pd.to_datetime(values, errors="coerce", format="mixed")
            failed = present & converted.isna()

        rows.append({
            "column": col,
            "expected": expected,
            "present": int(present.sum()),
            "failed_conversion": int(failed.sum()),
            "sample_bad_values": values[failed].unique()[:5].tolist(),
        })

    return pd.DataFrame(rows)