"""Mask PII before sharing data."""
from __future__ import annotations

import pandas as pd

MASKED_COLUMNS = ["first_name", "last_name", "email", "phone", "address", "date_of_birth"]


def mask_name(s: pd.Series) -> pd.Series:
    return s.str[0] + "***"                                             # John -> J***


def mask_email(s: pd.Series) -> pd.Series:
    return s.str.replace(r"^(.)[^@]*@", r"\1***@", regex=True)          # john.doe@gmail.com -> j***@gmail.com


def mask_phone(s: pd.Series) -> pd.Series:
    return s.str.replace(r"^\d{3}-\d{3}-", "***-***-", regex=True)      # 555-123-4567 -> ***-***-4567


def mask_address(s: pd.Series) -> pd.Series:
    return s.mask(s.notna(), "[MASKED ADDRESS]")


def mask_dob(s: pd.Series) -> pd.Series:
    return s.str[:4] + "-**-**"                                         # 1985-03-15 -> 1985-**-**


def mask_pii(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df with all PII columns masked. Missing values stay missing."""
    out = df.copy()
    out["first_name"] = mask_name(df["first_name"])
    out["last_name"] = mask_name(df["last_name"])
    out["email"] = mask_email(df["email"])
    out["phone"] = mask_phone(df["phone"])
    out["address"] = mask_address(df["address"])
    out["date_of_birth"] = mask_dob(df["date_of_birth"])
    return out