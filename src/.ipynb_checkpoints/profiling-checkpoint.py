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