"""Contrato de features e blindagem anti-leakage para o modelo Spark MLlib de abstencao."""

from __future__ import annotations

from typing import Iterable

from src.spark.common.harmonization import LEAKAGE_COLUMNS

TARGET_DEFAULT = "IN_AUSENTE_TOTAL"
ALLOWED_TARGETS: frozenset[str] = frozenset({"IN_AUSENTE_TOTAL", "IN_AUSENTE_QUALQUER"})

TRAIN_YEARS: tuple[int, ...] = (2020, 2021, 2022)
TEST_YEARS: tuple[int, ...] = (2023,)

NUMERIC_FEATURES: tuple[str, ...] = (
    "TP_FAIXA_ETARIA",
    "IN_TREINEIRO",
    "Q005",
    "NR_FAIXA_RENDA_ORD",
    "VL_RENDA_ESTIMADA_SM",
)

CATEGORICAL_FEATURES: tuple[str, ...] = (
    "DS_SEXO",
    "DS_COR_RACA",
    "DS_REGIAO_PROVA",
    "SG_UF_PROVA",
    "DS_TIPO_ESCOLA",
    "DS_ST_CONCLUSAO",
    "DS_TEMPO_CONCLUSAO",
    "TP_ESTADO_CIVIL",
    "TP_LINGUA",
    "Q001",
    "Q002",
    "Q024",
    "Q025",
)

FEATURE_LABELS: dict[str, str] = {
    "TP_FAIXA_ETARIA": "FAIXA ETARIA",
    "IN_TREINEIRO": "INDICADOR DE TREINEIRO",
    "Q005": "PESSOAS NA RESIDENCIA (Q005)",
    "NR_FAIXA_RENDA_ORD": "FAIXA DE RENDA ORDINAL (Q006)",
    "VL_RENDA_ESTIMADA_SM": "RENDA ESTIMADA EM SM (Q006)",
    "DS_SEXO": "SEXO",
    "DS_COR_RACA": "COR / RACA",
    "DS_REGIAO_PROVA": "REGIAO DA PROVA",
    "SG_UF_PROVA": "UF DA PROVA",
    "DS_TIPO_ESCOLA": "TIPO DE ESCOLA",
    "DS_ST_CONCLUSAO": "SITUACAO DE CONCLUSAO DO EM",
    "DS_TEMPO_CONCLUSAO": "TEMPO DESDE CONCLUSAO DO EM",
    "TP_ESTADO_CIVIL": "ESTADO CIVIL",
    "TP_LINGUA": "LINGUA ESTRANGEIRA",
    "Q001": "ESCOLARIDADE DO PAI (Q001)",
    "Q002": "ESCOLARIDADE DA MAE (Q002)",
    "Q024": "COMPUTADOR EM CASA (Q024)",
    "Q025": "ACESSO A INTERNET (Q025)",
}


def validate_no_leakage(features: Iterable[str]) -> list[str]:
    """Valida que nenhuma coluna de vazamento (notas/presenca/alvo) entrou nas features."""
    feature_list = list(features)
    leaking = sorted(set(feature_list) & LEAKAGE_COLUMNS)
    if leaking:
        raise ValueError(
            f"Data leakage detectado nas features do modelo MLlib: {leaking}"
        )
    return feature_list


def validate_target_column(target_col: str) -> str:
    """Garante que a coluna alvo escolhida e um indicador valido de abstencao."""
    if target_col not in ALLOWED_TARGETS:
        raise ValueError(
            f"Coluna alvo invalida: {target_col}. Valores permitidos: {sorted(ALLOWED_TARGETS)}"
        )
    return target_col


def compute_binary_metrics(tp: int, fp: int, tn: int, fn: int) -> dict[str, float]:
    """Calcula accuracy, precision, recall e F1-score a partir da matriz de confusao."""
    total = tp + fp + tn + fn
    accuracy = (tp + tn) / total if total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
    }


def compute_auc_from_histogram(
    bins: Iterable[tuple[int, int, int]],
) -> tuple[float, float]:
    """Calcula AUC-ROC e AUC-PR via histograma ordenado por probabilidade decrescente.

    Cada tupla em `bins` tem formato `(bin_id, positives, negatives)`.
    Permite avaliar milhoes de predicoes em O(num_bins) sem sortByKey distribuido.
    """
    ordered = sorted(bins, key=lambda item: item[0], reverse=True)
    total_pos = sum(p for _, p, _ in ordered)
    total_neg = sum(n for _, _, n in ordered)
    if total_pos == 0 or total_neg == 0:
        return 0.0, 0.0

    cum_tp = 0
    cum_fp = 0
    prev_fpr = 0.0
    prev_tpr = 0.0
    prev_rec = 0.0
    auc_roc = 0.0
    auc_pr = 0.0

    for _, pos, neg in ordered:
        cum_tp += pos
        cum_fp += neg
        tpr = cum_tp / total_pos
        fpr = cum_fp / total_neg
        prec = cum_tp / (cum_tp + cum_fp) if (cum_tp + cum_fp) else 0.0

        # Trapezio ROC
        auc_roc += (fpr - prev_fpr) * (tpr + prev_tpr) / 2.0
        # Integracao degrau PR (Average Precision)
        auc_pr += (tpr - prev_rec) * prec

        prev_fpr = fpr
        prev_tpr = tpr
        prev_rec = tpr

    return round(auc_roc, 4), round(auc_pr, 4)
