"""End-to-end pipeline: Load → Profile → Validate → Clean → Re-validate → Detect PII → Mask → Save → Report."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from src import reporting
from src.cleaning import clean_data
from src.masking import MASKED_COLUMNS, mask_pii
from src.pii_detection import detect_pii
from src.profiling import profile_data
from src.validation import CUSTOMER_SCHEMA, validate

logger = logging.getLogger("pipeline")
EXPECTED_COLUMNS = [name for name, col in CUSTOMER_SCHEMA.columns.items() if col.required]


class PipelineError(Exception):
    """Raised when the input can't be processed (missing file, wrong schema, empty)."""


def setup_logging(log_dir: Path) -> Path:
    """Log to console and to a timestamped file (one file per run)."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"pipeline_{datetime.now():%Y%m%d_%H%M%S}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler()],
        force=True,
    )
    return log_file


def load_raw(path: Path) -> pd.DataFrame:
    """Load the CSV as strings and fail fast if it's unusable."""
    if not path.exists():
        raise PipelineError(f"Input file not found: {path}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = sorted(set(EXPECTED_COLUMNS) - set(df.columns))
    if missing:
        raise PipelineError(f"Missing columns: {missing}")
    if df.empty:
        raise PipelineError("Input file has no rows")
    return df


def run_pipeline(raw_path: Path, project_root: Path) -> dict:
    """Run every step. Always writes pipeline_execution_report.txt, even on failure."""
    reports_dir = project_root / "reports"
    processed_dir = project_root / "data" / "processed"
    run = {
        "status": "SUCCESS", "error": None, "input": str(raw_path), "steps": [], "metrics": {},
        "started": datetime.now(), "log_file": str(setup_logging(project_root / "logs")),
    }

    def step(name, func, *args):
        start = time.perf_counter()
        logger.info("START %s", name)
        try:
            result = func(*args)
        except Exception:
            run["steps"].append({"step": name, "status": "FAILED", "seconds": round(time.perf_counter() - start, 3)})
            logger.exception("FAILED %s", name)
            raise
        seconds = round(time.perf_counter() - start, 3)
        run["steps"].append({"step": name, "status": "OK", "seconds": seconds})
        logger.info("DONE  %s (%.3fs)", name, seconds)
        return result

    try:
        raw = step("load", load_raw, Path(raw_path))
        profile = step("profile", profile_data, raw)
        failures_before = step("validate_raw", validate, raw)
        cleaned, log = step("clean", clean_data, raw)
        failures_after = step("validate_cleaned", validate, cleaned)
        pii = step("detect_pii", detect_pii, raw)
        masked = step("mask", mask_pii, cleaned)

        def save():
            processed_dir.mkdir(parents=True, exist_ok=True)
            cleaned.to_csv(processed_dir / "customers_cleaned.csv", index=False)
            masked.to_csv(processed_dir / "customers_masked.csv", index=False)

        def write_reports():
            reporting.write_data_quality_report(profile, reports_dir / "data_quality_report.txt", source=Path(raw_path).name)
            reporting.write_pii_report(pii, reports_dir / "pii_detection_report.txt")
            reporting.write_validation_report(failures_before, reports_dir / "validation_results.txt", rows=len(raw))
            reporting.write_cleaning_log(log, failures_before, failures_after, cleaned, reports_dir / "cleaning_log.txt")
            reporting.write_masked_sample(cleaned, masked, MASKED_COLUMNS, reports_dir / "masked_sample.txt")

        step("save", save)
        step("write_reports", write_reports)

        run["metrics"] = {
            "rows_in": len(raw),
            "rows_out": len(cleaned),
            "validation_failures_before": len(failures_before),
            "validation_failures_after": len(failures_after),
            "rows_needing_review": int(cleaned["needs_review"].sum()),
            "fully_identifiable_rows": pii["fully_identifiable"],
        }
    except Exception as exc:
        run["status"] = "FAILED"
        run["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        run["finished"] = datetime.now()
        reporting.write_execution_report(run, reports_dir / "pipeline_execution_report.txt")
        logger.info("Pipeline %s", run["status"])

    return run