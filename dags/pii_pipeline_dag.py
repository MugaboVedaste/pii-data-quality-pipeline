"""Run the PII & data quality pipeline every day at 02:00 UTC."""
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag

PROJECT_DIR = "/opt/airflow/project"
PIPELINE_PYTHON = "/opt/pipeline-venv/bin/python"


@dag(
    dag_id="pii_data_quality_pipeline",
    schedule="0 2 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["data-quality", "pii"],
)
def pii_data_quality_pipeline():
    BashOperator(
        task_id="run_pipeline",
        bash_command=f"cd {PROJECT_DIR} && {PIPELINE_PYTHON} main.py",
    )


pii_data_quality_pipeline()