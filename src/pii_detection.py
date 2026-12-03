"""Detect personally identifiable information (PII)."""
from __future__ import annotations

import re

import pandas as pd

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_PATTERN = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")


def scan_pii_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """Count values matching email/phone patterns in every column."""
    rows = []
    for col in df.columns:
        values = df[col].astype(str)
        rows.append({
            "column": col,
            "email_matches": int(values.str.contains(EMAIL_PATTERN).sum()),
            "phone_matches": int(values.str.contains(PHONE_PATTERN).sum()),
        })
    return pd.DataFrame(rows)

from src.profiling import missing_mask

# column -> (category, sensitivity)
PII_COLUMNS = {
    "first_name": ("Name", "Medium"),
    "last_name": ("Name", "Medium"),
    "email": ("Contact", "High"),
    "phone": ("Contact", "High"),
    "address": ("Location", "High"),
    "date_of_birth": ("Sensitive personal", "High"),
    "income": ("Financial", "High"),
}


def pii_inventory(df: pd.DataFrame) -> pd.DataFrame:
    """List PII columns with category, sensitivity and how many records hold a value."""
    present = ~missing_mask(df)
    return pd.DataFrame([
        {
            "column": col,
            "category": category,
            "sensitivity": sensitivity,
            "records": int(present[col].sum()),
            "pct_of_rows": round(present[col].mean() * 100, 2),
        }
        for col, (category, sensitivity) in PII_COLUMNS.items()
        if col in df.columns
    ])


def fully_identifiable_rows(df: pd.DataFrame) -> int:
    """Rows with name + DOB + address: enough to steal someone's identity."""
    present = ~missing_mask(df)
    cols = ["first_name", "last_name", "date_of_birth", "address"]
    return int(present[cols].all(axis=1).sum())

def detect_pii(df: pd.DataFrame) -> dict:
    """Run all PII checks and return the results in one dict."""
    return {
        "rows": len(df),
        "inventory": pii_inventory(df),
        "pattern_scan": scan_pii_patterns(df),
        "fully_identifiable": fully_identifiable_rows(df),
    }