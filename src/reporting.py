"""Write pipeline results to text reports."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import pandas as pd


def _header(title: str) -> str:
    return f"\n{title}\n{'-' * len(title)}"


def write_data_quality_report(profile: dict, path: Path, source: str = "") -> Path:
    """Write the Part 1 profiling results to a text file."""
    lines = [
        "DATA QUALITY REPORT",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Source:    {source}",
        f"Rows: {profile['rows']}   Columns: {profile['columns']}",

        _header("1. Completeness"),
        profile["completeness"].to_string(),

        _header("2. Data types (failed conversions)"),
        profile["types"].to_string(index=False),

        _header("3. Format patterns"),
        profile["formats"].drop(columns="example").to_string(index=False),

        _header("4. Uniqueness (customer_id)"),
        *[f"{k}: {v}" for k, v in profile["uniqueness"].items()],

        _header("5. Invalid values"),
        profile["invalid_values"].to_string(index=False),

        _header("6. Categorical validity (account_status)"),
        profile["categorical"][["raw", "count", "is_valid", "fixable"]].to_string(index=False),
    ]

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

def write_pii_report(pii: dict, path: Path) -> Path:
    """Write the Part 2 PII detection results to a text file."""
    rows, full = pii["rows"], pii["fully_identifiable"]
    lines = [
        "PII DETECTION REPORT",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Rows scanned: {rows}",

        _header("1. PII inventory"),
        pii["inventory"].to_string(index=False),

        _header("2. Regex scan (all columns)"),
        pii["pattern_scan"].to_string(index=False),

        _header("3. Breach impact"),
        f"Fully identifiable rows (name + DOB + address): {full} / {rows} ({full / rows:.1%})",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

def write_validation_report(failures, path: Path, rows: int, title: str = "VALIDATION RESULTS") -> Path:
    """Write validation failures: summary by rule, then each row/column failure (no values = no PII)."""
    failed_rows = failures["index"].nunique()
    lines = [
        title,
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Rows: {rows}   Failures: {len(failures)}   Rows with >=1 failure: {failed_rows}",
        _header("1. Failures by rule"),
        failures.groupby(["column", "check"]).size().to_string(),
        _header("2. Failures by row"),
        failures.sort_values(["index", "column"])[["index", "column", "check"]].to_string(index=False),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_cleaning_log(log: list, before, after, cleaned, path: Path) -> Path:
    """Write cleaning steps, flag counts and before/after validation summary."""
    lines = [
        "CLEANING LOG",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "Strategy: normalize formats; set invalid values to NaN and flag them; keep all rows.",
        _header("1. Steps"),
        pd.DataFrame(log).to_string(index=False),
        _header("2. Rows needing review"),
        f"{int(cleaned['needs_review'].sum())} / {len(cleaned)}",
        _header("3. Validation before vs after"),
        f"Failures before cleaning: {len(before)}",
        f"Failures after cleaning:  {len(after)}",
        after.groupby(["column", "check"]).size().to_string() if len(after) else "All checks passed.",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

def write_masked_sample(before, after, columns: list, path: Path, n: int = 5) -> Path:
    """Before/after comparison for n complete rows."""
    rows = before.dropna(subset=columns).head(n).index
    lines = [
        "MASKED SAMPLE (before / after)",
        "=" * 60,
        _header("Before"),
        before.loc[rows, ["customer_id", *columns]].to_string(index=False),
        _header("After"),
        after.loc[rows, ["customer_id", *columns]].to_string(index=False),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

def write_execution_report(run: dict, path: Path) -> Path:
    """Summary of one pipeline run: status, timing per step, key metrics, errors."""
    lines = [
        "PIPELINE EXECUTION REPORT",
        "=" * 60,
        f"Status:   {run['status']}",
        f"Started:  {run['started']:%Y-%m-%d %H:%M:%S}",
        f"Finished: {run['finished']:%Y-%m-%d %H:%M:%S}",
        f"Duration: {(run['finished'] - run['started']).total_seconds():.2f}s",
        f"Input:    {run['input']}",
        f"Log file: {run['log_file']}",
        _header("Steps"),
        pd.DataFrame(run["steps"]).to_string(index=False) if run["steps"] else "No steps ran.",
        _header("Metrics"),
        *[f"{k}: {v}" for k, v in run["metrics"].items()],
    ]
    if run["error"]:
        lines += [_header("Error"), run["error"]]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path