# PII Detection & Data Quality Validation Pipeline

A Python pipeline that profiles messy customer data, detects PII, validates it against schema rules, cleans it, and masks sensitive fields before sharing.

**Flow:** Load → Profile → Validate → Clean → Re-validate → Detect PII → Mask → Save → Report

📄 **Reflection & governance:** [reports/reflection.md](reports/reflection.md)

> **Note:** The dataset is fictional course data, so it is committed for grading.
> With real customer data, `data/` and `reports/masked_sample.txt` would be excluded from git.

---

## Results

| Metric | Value |
|---|---|
| Rows in / out | 220 / 220 (no rows dropped) |
| Validation failures before cleaning | 80 |
| Validation failures after cleaning | 32 (all flagged, none are format errors; 8 are the source's duplicate IDs, resolved by `new_customer_id`) |
| Rows flagged for review | 76 |
| Fully identifiable rows (name + DOB + address) | 211 (95.9%) |

---

## Project Structure

```
pii-data-quality-pipeline/
├── data/
│   ├── raw/customers_raw.csv
│   └── processed/                 # customers_cleaned.csv, customers_masked.csv
├── dags/
│   └── pii_pipeline_dag.py        # Airflow DAG: daily run at 02:00 UTC
├── notebooks/
│   └── pipeline_walkthrough.ipynb # step-by-step walkthrough using src/
├── reports/                       # all generated reports + reflection.md
├── src/
│   ├── profiling.py               # Part 1: completeness, types, formats, uniqueness, invalid values
│   ├── pii_detection.py           # Part 2: regex scan, PII inventory, breach impact
│   ├── validation.py              # Part 3: Pandera schema
│   ├── cleaning.py                # Part 4: normalize, flag, clean_data()
│   ├── masking.py                 # Part 5: PII masking
│   ├── reporting.py               # writes all .txt reports
│   └── pipeline.py                # Part 6: orchestration, logging, error handling
├── tests/                         # pytest tests (35)
├── logs/                          # one log file per pipeline run
├── main.py                        # entry point
├── Dockerfile                     # app image: notebook + pipeline
├── Dockerfile.airflow             # Airflow image with a separate pipeline venv
├── docker-compose.yml             # services: app, airflow
├── requirements.txt
└── pytest.ini
```

---

## Setup

Requires **Git** and **Docker**. The notebook and the pipeline both run in the same container.

```bash
git clone https://github.com/MugaboVedaste/pii-data-quality-pipeline.git
cd pii-data-quality-pipeline
docker compose build
docker compose up -d app
```

Jupyter Lab runs at `http://127.0.0.1:8888`. Get the token with:

```bash
docker compose exec app jupyter server list
```

## Usage

**Run the pipeline**
```bash
docker compose exec app python main.py
docker compose exec app python main.py --input path/to/file.csv
```
Exit code is `0` on success and `1` on failure, so schedulers can detect failed runs.

**Run the tests**
```bash
docker compose exec app pytest -v
```

**Schedule with Airflow**

The `airflow` service runs the pipeline every day at **02:00 UTC**, with 2 retries (5 minutes apart) if a run fails.

```bash
docker compose build airflow
docker compose up -d airflow
docker compose exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Open `http://localhost:8080` and log in as `admin` with the password above. Unpause `pii_data_quality_pipeline`, and click **Trigger** to run it immediately.

The DAG runs `python main.py`, so a non-zero exit code marks the task as failed in Airflow and triggers a retry.

**Stop**
```bash
docker compose down
```

---

## Outputs

| File | Description |
|---|---|
| `reports/data_quality_report.txt` | Profiling results on raw data |
| `reports/pii_detection_report.txt` | PII inventory, regex scan, breach impact |
| `reports/validation_results.txt` | Every validation failure by row and column |
| `reports/cleaning_log.txt` | Cleaning steps, flags, validation before vs after |
| `reports/masked_sample.txt` | Before/after masking comparison |
| `reports/pipeline_execution_report.txt` | Status, step timings and metrics of the last run |
| [`reports/reflection.md`](reports/reflection.md) | Reflection and governance |
| `data/processed/customers_cleaned.csv` | Cleaned data with `new_customer_id`, `dq_flags` and `needs_review` |
| `data/processed/customers_masked.csv` | Cleaned data with PII masked |

---

## Design Decisions

- **Flag, don't delete.** Invalid values are set to NaN and recorded in a `dq_flags` column; no customer rows are dropped.
- **Duplicate IDs → surrogate key.** 4 IDs are shared by different customers. `customer_id` is kept exactly as in the source (so it still links to other systems), and a unique `new_customer_id` is added: the second occurrence of each duplicate gets a new ID (221–224). Both rows are flagged `duplicate_id`, and the re-keyed row is also flagged `new_id_assigned`.
- **Raw data is loaded as strings** so pandas doesn't hide problems (e.g. silently converting `"N/A"` to NaN).
- **Pandera** is used for validation. Dates are checked with a real parser, because values like `2024-02-30` match the `YYYY-MM-DD` pattern but are not real dates.
- **Name rule allows `'`, `-` and spaces between letters** so real names like `O'Brien` pass. This is a deliberate change from the brief's "alphabetic only" rule.
- **Ambiguous date formats:** `/` is read as `MM/DD/YYYY`, and `-` with the year last as `DD-MM-YYYY`.
- **Reports contain no raw PII values**, only counts, patterns and row numbers (except `masked_sample.txt`, which needs a before/after comparison).
- **Logs use UTC** (container time), which is standard for production systems.
- **Airflow and the pipeline have separate dependencies.** The Airflow image installs pandas and Pandera into their own venv (`/opt/pipeline-venv`), so pipeline packages never conflict with Airflow's.
- **Containers run as a non-root user (UID 50000).** Both `app` and `airflow` use the same user, so either one can overwrite the outputs the other created. Running as non-root is also a security best practice.