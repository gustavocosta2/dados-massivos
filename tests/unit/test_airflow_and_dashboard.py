"""Testes unitarios para Spark Job Runner, contrato da DAG Airflow e loader do Dashboard."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from typing import Any

import pytest


def _load_module_from_path(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_spark_job_runner_allowlist_contem_todos_jobs() -> None:
    runner = _load_module_from_path("spark_job_runner", Path("docker/spark/spark_job_runner.py"))
    expected = {
        "bronze_to_silver",
        "silver_to_gold_analytics",
        "silver_to_gold_ml",
        "smoke_test_lakehouse",
    }
    assert set(runner.ALLOWED_JOBS.keys()) == expected
    for script_path in runner.ALLOWED_JOBS.values():
        assert script_path.startswith("/opt/enem/src/spark/")
        assert script_path.endswith(".py")


def test_dag_airflow_sintaxe_valida_e_tarefas_esperadas() -> None:
    dag_path = Path("airflow/dags/enem_lakehouse_dag.py")
    source = dag_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert tree is not None

    for expected_token in (
        'dag_id="enem_lakehouse_pipeline"',
        'task_id="ingestao_bronze"',
        'task_id="spark_bronze_to_silver"',
        'task_id="spark_gold_analytics"',
        'task_id="spark_gold_ml"',
        "ingestao_bronze >> spark_bronze_to_silver >> [spark_gold_analytics, spark_gold_ml]",
    ):
        assert expected_token in source


def test_dashboard_data_loader_modos_disponiveis() -> None:
    # Testa list_available_modes sem precisar de pandas instalado no host
    loader_src = Path("src/dashboard/data_loader.py").read_text(encoding="utf-8")
    assert '"resumo_anual"' in loader_src
    assert '"ml_metricas"' in loader_src
    assert '"ml_feature_importance"' in loader_src
    assert '"ml_risco_por_uf"' in loader_src


def test_dashboard_app_sintaxe_valida() -> None:
    app_src = Path("src/dashboard/app.py").read_text(encoding="utf-8")
    ast.parse(app_src)
    assert "Observatorio ENEM 2020-2023" in app_src
