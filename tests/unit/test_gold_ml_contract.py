"""Testes unitarios de contrato anti-leakage, metricas ML e queries Gold Analytics."""

from __future__ import annotations

import pytest

from src.spark.common.harmonization import LEAKAGE_COLUMNS
from src.spark.common.ml_contract import (
    CATEGORICAL_FEATURES,
    FEATURE_LABELS,
    NUMERIC_FEATURES,
    TEST_YEARS,
    TRAIN_YEARS,
    compute_auc_from_histogram,
    compute_binary_metrics,
    validate_no_leakage,
    validate_target_column,
)
from src.spark.jobs.silver_to_gold_analytics import build_gold_queries


def test_features_ml_livres_de_data_leakage() -> None:
    all_features = [*NUMERIC_FEATURES, *CATEGORICAL_FEATURES]
    validated = validate_no_leakage(all_features)
    assert len(validated) == len(all_features)
    assert set(validated).isdisjoint(LEAKAGE_COLUMNS)


@pytest.mark.parametrize(
    "bad_col",
    [
        "NU_NOTA_CN",
        "NU_NOTA_MT",
        "NU_NOTA_REDACAO",
        "TP_STATUS_REDACAO",
        "TP_PRESENCA_CN",
        "IN_AUSENTE_TOTAL",
        "NU_MEDIA_GERAL",
    ],
)
def test_regressao_bloqueia_colunas_de_leakage(bad_col: str) -> None:
    with pytest.raises(ValueError, match="Data leakage detectado"):
        validate_no_leakage([*NUMERIC_FEATURES, bad_col])


def test_split_temporal_sem_sobreposicao() -> None:
    assert TRAIN_YEARS == (2020, 2021, 2022)
    assert TEST_YEARS == (2023,)
    assert set(TRAIN_YEARS).isdisjoint(set(TEST_YEARS))


def test_feature_labels_completos_maiusculos_sem_acentos() -> None:
    all_features = [*NUMERIC_FEATURES, *CATEGORICAL_FEATURES]
    for feat in all_features:
        assert feat in FEATURE_LABELS, f"Falta descricao para {feat}"
        label = FEATURE_LABELS[feat]
        assert label == label.upper(), f"Label deve ser maiusculo: {label}"
        assert label.isascii(), f"Label deve ser sem acentos (ASCII): {label}"


def test_validate_target_column() -> None:
    assert validate_target_column("IN_AUSENTE_TOTAL") == "IN_AUSENTE_TOTAL"
    assert validate_target_column("IN_AUSENTE_QUALQUER") == "IN_AUSENTE_QUALQUER"
    with pytest.raises(ValueError, match="Coluna alvo invalida"):
        validate_target_column("NU_NOTA_REDACAO")


def test_compute_binary_metrics_e_edge_cases() -> None:
    m = compute_binary_metrics(tp=60, fp=40, tn=80, fn=20)
    assert m["accuracy"] == 0.7
    assert m["precision"] == 0.6
    assert m["recall"] == 0.75
    assert m["f1_score"] == 0.6667

    zeros = compute_binary_metrics(tp=0, fp=0, tn=0, fn=0)
    assert zeros == {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0}


def test_build_gold_queries_gera_todas_as_tabelas_esperadas() -> None:
    queries = build_gold_queries("iceberg.enem_silver.participantes")
    expected_tables = {
        "resumo_anual",
        "abstencao_uf_ano",
        "desempenho_renda",
        "desempenho_perfil",
        "desempenho_trajetoria_escolar",
    }
    assert set(queries.keys()) == expected_tables
    for name, sql in queries.items():
        assert "FROM iceberg.enem_silver.participantes" in sql, f"Query {name} sem tabela Silver"
        assert "TP_PRESENCA_CN = 1" in sql or name == "desempenho_trajetoria_escolar"


def test_regressao_ml_job_sem_cache_em_ram_para_evitar_oom_16m() -> None:
    """Regressao: evita .cache() em 12,6M linhas de treino no executor de 1,5-2 GB (OOM 137)."""
    from pathlib import Path

    ml_src = Path("src/spark/jobs/silver_to_gold_ml.py").read_text(encoding="utf-8")
    assert ".cache()" not in ml_src
    assert "BinaryClassificationEvaluator" not in ml_src


def test_compute_auc_from_histogram_perfeito_e_aleatorio() -> None:
    # Separacao perfeita: todos positivos no bin 900, todos negativos no bin 100
    auc_roc, auc_pr = compute_auc_from_histogram([(900, 50, 0), (100, 0, 50)])
    assert auc_roc == 1.0
    assert auc_pr == 1.0

    # Separacao aleatoria (mesma proporcao em todos os bins) -> AUC-ROC = 0.5
    auc_roc_rand, auc_pr_rand = compute_auc_from_histogram([(800, 25, 25), (200, 25, 25)])
    assert auc_roc_rand == 0.5
    assert auc_pr_rand == 0.5

    # Caso vazio
    assert compute_auc_from_histogram([]) == (0.0, 0.0)

