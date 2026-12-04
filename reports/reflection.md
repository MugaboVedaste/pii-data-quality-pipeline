# Reflection & Governance

## 1. Top 5 Data Quality Issues

| # | Issue | How I fixed it | Impact if left unfixed |
|---|---|---|---|
| 1 | **Broken and inconsistent dates.** 8 calendar-impossible dates (`2024-02-30`, `1990-13-05`, `13/40/2026`, `not-a-date`), 4 DOBs in other formats (`March 25, 1972`, `12/18/1995`, `21-04-1964`), 4 ages over 150 and 4 birth dates in the future. | Parsed a fixed list of known formats into `YYYY-MM-DD`. Unparseable or impossible dates set to NaN and flagged (`date_of_birth_invalid`, `dob_out_of_range`). | Wrong ages break KYC checks, age-based products and any customer-tenure analysis. |
| 2 | **Duplicate `customer_id`.** 4 IDs (31, 57, 61, 64) each used by two *different* customers. | Kept `customer_id` unchanged and added a unique **surrogate key**, `new_customer_id`: the second occurrence of each duplicate gets a new ID (221–224). Both rows flagged `duplicate_id`. I did not use `drop_duplicates()` or overwrite the source ID. | Dropping would delete real customers; merging would mix two people's financial data, which is both a quality and a privacy failure. |
| 3 | **Phone numbers.** 4 valid numbers in other formats (`(XXX) XXX-XXXX`, `+1-…`, dots) and 4 invalid (`555-CALL-NOW`, `12345`, `000-000-0000000`). | Kept digits only; 10 digits (or 11 starting with `1`) formatted as `XXX-XXX-XXXX`, everything else set to NaN and flagged. | Failed customer contact and failed joins with other systems that store phones in one format. |
| 4 | **Income out of range.** 4 negative values and 4 above $10M. | Set to NaN and flagged `income_out_of_range`. | A few extreme values distort averages and credit or risk models. |
| 5 | **Inconsistent `account_status`.** 8 fixable values (`SUSPENDED`, `' inactive '`) and 4 invalid (`closed`, `unknown`, `ACTIVE-ish`). | Stripped and lowercased; values outside `active / inactive / suspended` set to NaN and flagged. | Group-by counts split into duplicate categories, and suspended customers could be treated as active. |

Other issues fixed: whitespace and wrong casing in names (Title Case), 3 placeholder addresses (`1 A St`), corrupted names (`O'Br13n`, `123456`), 4 malformed emails, and missing values (1.8–2.3% in 5 columns).

**Result:** validation failures dropped from **80 to 32**, with **no rows deleted**. The 32 remaining failures are values that cleaning cannot recover (e.g. a missing name) plus the 8 source rows with colliding `customer_id`. I kept those visible on purpose because the source system still has the problem, while `new_customer_id` passes its uniqueness check. Every remaining issue is recorded in `dq_flags`, and 76 of 220 rows are marked `needs_review`.

**Why a surrogate key instead of fixing `customer_id`?** A data engineer never changes the source's business key: other systems (accounts, transactions) use it to join. Overwriting it would break those links and hide the problem. Keeping the original and adding our own unique key gives both traceability and a safe join key.

## 2. Risk Assessment

The file holds names, email, phone, address, date of birth and income for 220 customers. **211 of them (95.9%) are fully identifiable**: they have name + date of birth + address, which is enough for identity theft or to open accounts in someone else's name.

- **High sensitivity:** email, phone, address and DOB (contact and identity), income (financial).
- **Medium sensitivity:** first and last name. Alone they identify little, but combined with the fields above they identify almost everyone.

The risk comes from the **combination** of fields, not any single column. For a fintech company a leak would mean regulatory exposure under data protection laws (such as Rwanda's Law No. 058/2021 on personal data and privacy, or GDPR for EU customers), customer fraud, and loss of trust.

I also scanned **every** column with regex, not just `email` and `phone`, to check that PII hadn't leaked into unexpected fields. None had.

## 3. Masking Trade-offs: Utility vs Privacy

| Field | Masked as | What analysts keep | What is lost |
|---|---|---|---|
| Name | `J***` | Almost nothing | Identity |
| Email | `j***@gmail.com` | Email provider | Contact |
| Phone | `***-***-4567` | Last 4 digits (support verification) | Contact |
| Address | `[MASKED ADDRESS]` | Nothing | Regional analysis |
| DOB | `1985-**-**` | Birth year (age groups) | Exact age |

Masking is not anonymisation. Initial + birth year + email domain + last 4 phone digits can still narrow down a person, especially in a small dataset like this one. Improvements I would make:

- **Address:** keep the city or state instead of masking it fully, so regional analysis is still possible.
- **`customer_id` / `new_customer_id`:** replace them with hashed IDs in the shared file. They are still keys that link back to the raw data.
- **Income:** it is not masked, but it is sensitive. Income bands (e.g. 50–100k) would keep it useful for analysis without exposing exact salaries.

## 4. Validation Strategy

I used **Pandera** with `lazy=True`, so one run reports every failure instead of stopping at the first. The same schema validates the raw data and the cleaned data, which gives a direct before/after comparison.

What worked:
- **Real date parsing instead of only a regex.** `2024-02-30` matches `YYYY-MM-DD` but is not a real date; only a parser catches it.
- **`fullmatch` instead of `contains`.** During PII detection, `contains` accepted `spaced name@example.com` and `000-000-0000000`. Validation uses full matches.
- **`nullable` per column** separates "missing" from "invalid".

What I changed: the brief says names must be "alphabetic". That rule would reject real names like `O'Brien` or `Mary-Kate`, so I allowed `'`, `-` and spaces between letters. A rule that rejects real customers is a bad rule.

Limitations: the schema cannot detect values that are well-formed but wrong (a real-looking phone number that belongs to someone else), and the age range check currently lives in cleaning, not in the schema. I would add it to the schema so validation alone catches it.

## 5. Production Operations

- **Entry point:** `python main.py` runs the full pipeline in Docker and exits with `0` on success, `1` on failure, so a scheduler can detect failed runs.
- **Scheduling with Airflow:** a DAG (`pii_data_quality_pipeline`) runs the pipeline every day at 02:00 UTC with `catchup=False` (no backfilling missed days) and 2 retries, 5 minutes apart. Airflow runs `main.py` with a `BashOperator`, so the exit code I designed earlier is exactly what Airflow uses to mark a task failed and retry it. The pipeline's packages live in a separate venv inside the Airflow image, so Airflow's dependencies and mine can't conflict.
- **Failure handling:** `load_raw` fails fast on a missing file, missing columns or an empty file. Each step is logged with its timing, and `pipeline_execution_report.txt` is written in a `finally` block, so it exists even when a step crashes. Each run writes its own timestamped log file, in UTC.
- **Real failures I hit:**
  - The `save` step failed with `PermissionError` because the output CSV was open on Windows. The pipeline logged it, reported `FAILED` and exited with `1`.
  - The first Airflow run failed for the same error, but for a different reason: the `app` container ran as root and the `airflow` container as user 50000, so Airflow could not overwrite root's files. Airflow marked the task failed and scheduled a retry, which proved the failure handling works end to end. I fixed it by running both containers as the same non-root user (UID 50000), which is also better for security.

Next improvements: run Airflow as separate services (scheduler, API server, Postgres) instead of `standalone` mode, which is meant for local development; generate `new_customer_id` from a separate range or format (e.g. `C-000001` or a UUID), because new IDs like 221 could collide with IDs the source system issues later; report ID collisions to the data owner so the source gets fixed; alert by email or Slack on failure; fail the run if more than a set percentage of rows are flagged (a sign the source system broke); write outputs to timestamped folders instead of overwriting.

## 6. Lessons Learned

- **Complete ≠ valid.** `date_of_birth` was 100% complete but contained impossible dates.
- **Profile before cleaning.** Every cleaning rule came from something profiling found. Without it I would have guessed.
- **Flag, don't delete, and don't overwrite source keys.** The duplicate IDs looked like duplicates but were different people. The right fix was a surrogate key next to the original ID, not deleting rows or changing `customer_id`.
- **PII leaks in unexpected places:** notebook outputs, report examples and git history. I cleared notebook outputs before each commit and kept raw values out of the reports.
- **One code path.** The notebook and `main.py` call the same functions in `src/`, so what I explored is exactly what runs in production.
- **Shared folders need shared users.** Two containers writing to the same files must run as the same user, and that user should not be root.
- **Testable code needs fixed inputs.** Passing `today` as a parameter keeps age-based tests from breaking next year.