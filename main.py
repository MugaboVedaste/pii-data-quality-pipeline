"""Run the PII & data quality pipeline: python main.py [--input PATH]"""
import argparse
import sys
from pathlib import Path

from src.pipeline import run_pipeline

PROJECT_ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=PROJECT_ROOT / "data" / "raw" / "customers_raw.csv")
    args = parser.parse_args()

    result = run_pipeline(args.input, PROJECT_ROOT)
    sys.exit(0 if result["status"] == "SUCCESS" else 1)