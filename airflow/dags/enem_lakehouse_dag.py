"""DAG Apache Airflow para orquestracao ponta a ponta do Lakehouse ENEM (2020-2023)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import requests
from airflow import DAG
from airflow.models.param import Param
from airflow.operators.python import PythonOperator

SPARK_RUNNER_URL = os.environ.get("SPARK_RUNNER_URL", "http://enem-spark-master:8090")


def run_bronze_ingestion(**context: Any) -> None:
    """Executa ingestao Python para a camada Bronze no MinIO."""
    from src.ingestion.enem_bronze import build_s3_client, ingest_years

    params = context["params"]
    mode = str(params["mode"])
    years = [int(y) for y in params["years"]]
    sample_rows = int(params["sample_rows"])
    no_verify_ssl = bool(params["no_verify_ssl"])

    client = build_s3_client(
        endpoint_url=os.environ.get("MINIO_ENDPOINT", "http://enem-minio:9000"),
        access_key=os.environ.get("MINIO_ROOT_USER", "enem_minio"),
        secret_key=os.environ.get("MINIO_ROOT_PASSWORD", "enem_minio_pass"),
    )
    results = ingest_years(
        years=years,
        raw_dir=Path("/opt/enem/data/raw"),
        work_dir=Path("/opt/enem/data/work"),
        mode=mode,
        sample_rows=sample_rows,
        bucket=os.environ.get("BRONZE_BUCKET", "bronze"),
        verify_ssl=not no_verify_ssl,
        s3_client=client,
    )
    for item in results:
        print(
            f"[Airflow][Bronze] ano={item.year} modo={item.mode} "
            f"cols={item.columns_count} bytes={item.size_bytes} key={item.s3_key}"
        )


def submit_spark_job(job_name: str, extra_args: list[str] | None = None, **context: Any) -> None:
    """Submete um job PySpark ao enem-spark-master via HTTP Job Runner."""
    params = context["params"]
    mode = str(params["mode"])
    args = ["--mode", mode, *(extra_args or [])]

    if job_name == "silver_to_gold_ml":
        args.extend(
            [
                "--num-trees",
                str(params["num_trees"]),
                "--max-depth",
                str(params["max_depth"]),
            ]
        )

    print(f"[Airflow][Spark] Submetendo job={job_name} args={args} em {SPARK_RUNNER_URL}/submit")
    response = requests.post(
        f"{SPARK_RUNNER_URL}/submit",
        json={"job": job_name, "args": args},
        timeout=3600,
    )
    data = response.json()
    if data.get("stdout"):
        print(data["stdout"])
    if response.status_code != 200 or data.get("returncode") != 0:
        if data.get("stderr"):
            print(data["stderr"])
        raise RuntimeError(
            f"Falha no job Spark '{job_name}' (HTTP {response.status_code}, rc={data.get('returncode')})"
        )


default_args = {
    "owner": "gustavo-joao",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="enem_lakehouse_pipeline",
    description="Pipeline ponta a ponta ENEM 2020-2023 (Bronze -> Silver Iceberg -> Gold SQL e MLlib)",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["enem", "lakehouse", "spark", "iceberg", "mllib"],
    params={
        "mode": Param("sample", type="string", enum=["sample", "full"]),
        "years": Param([2020, 2021, 2022, 2023], type="array"),
        "sample_rows": Param(50000, type="integer"),
        "no_verify_ssl": Param(True, type="boolean"),
        "num_trees": Param(40, type="integer"),
        "max_depth": Param(8, type="integer"),
    },
) as dag:
    ingestao_bronze = PythonOperator(
        task_id="ingestao_bronze",
        python_callable=run_bronze_ingestion,
    )

    spark_bronze_to_silver = PythonOperator(
        task_id="spark_bronze_to_silver",
        python_callable=submit_spark_job,
        op_kwargs={"job_name": "bronze_to_silver"},
    )

    spark_gold_analytics = PythonOperator(
        task_id="spark_gold_analytics",
        python_callable=submit_spark_job,
        op_kwargs={"job_name": "silver_to_gold_analytics"},
    )

    spark_gold_ml = PythonOperator(
        task_id="spark_gold_ml",
        python_callable=submit_spark_job,
        op_kwargs={"job_name": "silver_to_gold_ml"},
    )

    ingestao_bronze >> spark_bronze_to_silver >> [spark_gold_analytics, spark_gold_ml]
