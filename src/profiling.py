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

# Expected "shape" of correctly formatted values
STANDARD_PATTERNS = {
    "phone": "999-999-9999",
    "date_of_birth": "9999-99-99",
    "created_date": "9999-99-99",
}


def to_pattern(s: pd.Series) -> pd.Series:
    """Turn values into shape patterns: digits -> 9, letters -> A."""
    return (
        s.astype(str)
        .str.replace(r"\d", "9", regex=True)
        .str.replace(r"[A-Za-z]", "A", regex=True)
    )


def format_pattern_report(
    df: pd.DataFrame, standard_patterns: dict[str, str] = STANDARD_PATTERNS
) -> pd.DataFrame:
    """Count value patterns per column, with an example and whether it's the standard format."""
    missing = missing_mask(df)
    frames = []

    for col, standard in standard_patterns.items():
        if col not in df.columns:
            continue
        present = df.loc[~missing[col], col]
        patterns = to_pattern(present)

        summary = (
            present.groupby(patterns)
            .agg(count="size", example="first")
            .reset_index(names="pattern")
        )
        summary.insert(0, "column", col)
        summary["is_standard"] = summary["pattern"] == standard
        frames.append(summary.sort_values("count", ascending=False))

    return pd.concat(frames, ignore_index=True)

    
def uniqueness_report(df: pd.DataFrame, id_col: str = "customer_id") -> dict:
    """Check ID uniqueness/positivity and fully duplicated rows."""
    ids = pd.to_numeric(df[id_col], errors="coerce")
    dup = ids.duplicated(keep=False)
    return {
        "is_unique": bool(ids.is_unique),
        "duplicate_id_values": sorted(ids[dup].unique().astype(int).tolist()),
        "rows_affected": int(dup.sum()),
        "non_positive_ids": int((ids <= 0).sum()),
        "fully_duplicated_rows": int(df.duplicated().sum()),
    }

def invalid_value_masks(df: pd.DataFrame, today: pd.Timestamp | None = None) -> dict[str, pd.Series]:
    """Return one True/False mask per invalid-value check."""
    today = today or pd.Timestamp.today().normalize()
    dob = pd.to_datetime(df["date_of_birth"], errors="coerce", format="mixed")
    created = pd.to_datetime(df["created_date"], errors="coerce", format="mixed")
    income = pd.to_numeric(df["income"], errors="coerce")
    age = (today - dob).dt.days / 365.25

    return {
        "income < 0": income < 0,
        "income > 10M": income > 10_000_000,
        "age > 150": age > 150,
        "age < 18": age < 18,
        "DOB in future": dob > today,
        "created_date in future": created > today,
        "created before DOB": created < dob,
    }


def invalid_values_report(df: pd.DataFrame, today: pd.Timestamp | None = None) -> pd.DataFrame:
    """Count invalid values per check, with the affected customer_ids."""
    masks = invalid_value_masks(df, today)
    return pd.DataFrame([
        {
            "check": name,
            "count": int(mask.sum()),
            "customer_ids": df.loc[mask, "customer_id"].tolist(),
        }
        for name, mask in masks.items()
    ])

VALID_STATUSES = {"active", "inactive", "suspended"}


def categorical_report(df: pd.DataFrame, col: str = "account_status",
                       allowed: set[str] = VALID_STATUSES) -> pd.DataFrame:
    """Count each value in a categorical column; mark valid and fixable values."""
    counts = df[col].value_counts(dropna=False).rename_axis("value").reset_index(name="count")
    counts["is_valid"] = counts["value"].isin(allowed)
    counts["fixable"] = ~counts["is_valid"] & counts["value"].str.strip().str.lower().isin(allowed)
    counts["raw"] = counts["value"].map(repr)   # shows quotes, so spaces are visible
    return counts

def profile_data(df: pd.DataFrame, today: pd.Timestamp | None = None) -> dict:
    """Run all profiling checks and return the results in one dict."""
    return {
        "rows": len(df),
        "columns": len(df.columns),
        "completeness": completeness_report(df),
        "types": type_conversion_report(df),
        "formats": format_pattern_report(df),
        "uniqueness": uniqueness_report(df),
        "invalid_values": invalid_values_report(df, today),
        "categorical": categorical_report(df),
    }