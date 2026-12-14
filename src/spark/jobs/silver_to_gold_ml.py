"""Job Spark MLlib Silver -> Gold: modelagem preditiva de risco de abstencao (2020-2022 -> 2023)."""

from __future__ import annotations

import argparse
from typing import Sequence

from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.functions import vector_to_array
from pyspark.sql import DataFrame, SparkSession, functions as F
from pyspark.sql.types import DoubleType

from src.spark.common.ml_contract import (
    CATEGORICAL_FEATURES,
    FEATURE_LABELS,
    NUMERIC_FEATURES,
    TARGET_DEFAULT,
    TEST_YEARS,
    TRAIN_YEARS,
    compute_auc_from_histogram,
    compute_binary_metrics,
    validate_no_leakage,
    validate_target_column,
)


def prepare_ml_dataframe(df: DataFrame, target_col: str) -> DataFrame:
    """Seleciona exclusivamente features previas a prova, trata nulos e cria coluna label."""
    validate_target_column(target_col)
    all_features = validate_no_leakage([*NUMERIC_FEATURES, *CATEGORICAL_FEATURES])

    selected_cols = ["NU_ANO", "SG_UF_PROVA", "DS_REGIAO_PROVA", target_col, *all_features]
    unique_cols = list(dict.fromkeys(selected_cols))
    ml_df = df.select(*unique_cols)

    for num_col in NUMERIC_FEATURES:
        ml_df = ml_df.withColumn(
            num_col, F.coalesce(F.col(num_col).cast(DoubleType()), F.lit(-1.0))
        )

    for cat_col in CATEGORICAL_FEATURES:
        ml_df = ml_df.withColumn(
            cat_col,
            F.coalesce(F.col(cat_col).cast("string"), F.lit("NAO INFORMADO")),
        )

    return ml_df.withColumn("label", F.col(target_col).cast(DoubleType()))


def evaluate_predictions(
    predictions: DataFrame,
    model_name: str,
    target_col: str,
    train_rows: int,
    test_rows: int,
) -> dict[str, object]:
    """Calcula AUC-ROC, AUC-PR (via histograma em 1000 bins), Accuracy, Precision, Recall e F1."""
    scored = predictions.select(
        F.col("label"),
        F.col("prediction"),
        vector_to_array(F.col("probability"))[1].alias("prob_pos"),
    )

    # Histograma de 1000 bins evita sortByKey distribuido sobre milhoes de linhas (evita OOM 137)
    hist_rows = (
        scored.withColumn("prob_bin", F.floor(F.col("prob_pos") * F.lit(1000)).cast("int"))
        .groupBy("prob_bin")
        .agg(
            F.sum(F.when(F.col("label") == 1.0, 1).otherwise(0)).alias("pos"),
            F.sum(F.when(F.col("label") == 0.0, 1).otherwise(0)).alias("neg"),
            F.sum(F.when((F.col("label") == 1.0) & (F.col("prediction") == 1.0), 1).otherwise(0)).alias("tp"),
            F.sum(F.when((F.col("label") == 0.0) & (F.col("prediction") == 1.0), 1).otherwise(0)).alias("fp"),
            F.sum(F.when((F.col("label") == 0.0) & (F.col("prediction") == 0.0), 1).otherwise(0)).alias("tn"),
            F.sum(F.when((F.col("label") == 1.0) & (F.col("prediction") == 0.0), 1).otherwise(0)).alias("fn"),
        )
        .collect()
    )

    bins = [(int(r["prob_bin"]), int(r["pos"]), int(r["neg"])) for r in hist_rows]
    auc_roc, auc_pr = compute_auc_from_histogram(bins)

    tp = sum(int(r["tp"]) for r in hist_rows)
    fp = sum(int(r["fp"]) for r in hist_rows)
    tn = sum(int(r["tn"]) for r in hist_rows)
    fn = sum(int(r["fn"]) for r in hist_rows)
    binary_metrics = compute_binary_metrics(tp=tp, fp=fp, tn=tn, fn=fn)
    positive_rate = (tp + fn) / test_rows if test_rows else 0.0

    return {
        "MODELO": model_name,
        "ALVO": target_col,
        "TREINO_ANOS": "2020-2022",
        "TESTE_ANOS": "2023",
        "LINHAS_TREINO": train_rows,
        "LINHAS_TESTE": test_rows,
        "TAXA_POSITIVO_TESTE": round(positive_rate, 4),
        "AUC_ROC": round(auc_roc, 4),
        "AUC_PR": round(auc_pr, 4),
        "ACCURACY": binary_metrics["accuracy"],
        "PRECISION": binary_metrics["precision"],
        "RECALL": binary_metrics["recall"],
        "F1_SCORE": binary_metrics["f1_score"],
        "TP": tp,
        "FP": fp,
        "TN": tn,
        "FN": fn,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Interpreta argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Job Spark MLlib para predicao de risco de abstencao no ENEM."
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "full"),
        default="sample",
        help="Define sufixo _sample ou tabelas finais de producao.",
    )
    parser.add_argument(
        "--silver-table",
        default=None,
        help="Tabela Iceberg de origem na Silver (sobrescreve --mode).",
    )
    parser.add_argument(
        "--gold-namespace",
        default="iceberg.enem_gold",
        help="Namespace Iceberg de destino (padrao: iceberg.enem_gold).",
    )
    parser.add_argument(
        "--target-col",
        default=TARGET_DEFAULT,
        help=f"Coluna alvo de abstencao (padrao: {TARGET_DEFAULT}).",
    )
    parser.add_argument(
        "--num-trees",
        type=int,
        default=40,
        help="Numero de arvores do Random Forest (padrao: 40).",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=8,
        help="Profundidade maxima do Random Forest (padrao: 8).",
    )
    parser.add_argument(
        "--max-train-rows",
        type=int,
        default=0,
        help="Limite opcional de linhas no treino para ambientes com pouca RAM (0 = 100%% da base).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Executa split temporal, treina LogisticRegression e RandomForest e grava na Gold."""
    args = parse_args(argv)
    target_col = validate_target_column(args.target_col)
    suffix = "_sample" if args.mode == "sample" else ""
    silver_table = args.silver_table or f"iceberg.enem_silver.participantes{suffix}"

    spark = SparkSession.builder.appName(f"enem-silver-to-gold-ml-{args.mode}").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {args.gold_namespace}")

    print(f"[Gold ML] Lendo Silver: {silver_table} | Alvo: {target_col}")
    raw_df = spark.table(silver_table)
    ml_df = prepare_ml_dataframe(raw_df, target_col=target_col)

    train_df = ml_df.filter(F.col("NU_ANO").isin(*TRAIN_YEARS))
    test_df = ml_df.filter(F.col("NU_ANO").isin(*TEST_YEARS))

    total_train_pool = train_df.count()
    if args.max_train_rows > 0 and total_train_pool > args.max_train_rows:
        fraction = min(1.0, args.max_train_rows / float(total_train_pool))
        print(
            f"[Gold ML] Amostrando treino reprodutivel (seed=42, frac={fraction:.4f}) "
            f"de {total_train_pool} -> ~{args.max_train_rows} linhas para estabilidade em VM 8 GB."
        )
        train_df = train_df.sample(withReplacement=False, fraction=fraction, seed=42)

    train_stats = train_df.agg(
        F.count("*").alias("total"),
        F.sum(F.when(F.col("label") == 1.0, 1).otherwise(0)).alias("positives"),
    ).collect()[0]
    train_rows = int(train_stats["total"])
    pos_train = int(train_stats["positives"])
    test_rows = test_df.count()
    print(
        f"[Gold ML] Split temporal -> Treino (2020-2022): {train_rows} "
        f"(pool={total_train_pool}) | Teste (2023, 100%): {test_rows}"
    )

    # Peso de classe para balancear recall/F1 sem distorcer probabilidade relativa
    neg_train = train_rows - pos_train
    pos_weight = (neg_train / pos_train) if pos_train > 0 else 1.0
    train_weighted = train_df.withColumn(
        "class_weight",
        F.when(F.col("label") == 1.0, F.lit(pos_weight)).otherwise(F.lit(1.0)),
    )

    # Indexador multi-coluna (1 unica varredura em vez de 13 scans separados)
    indexed_cols = [f"{col}_IDX" for col in CATEGORICAL_FEATURES]
    multi_indexer = StringIndexer(
        inputCols=list(CATEGORICAL_FEATURES),
        outputCols=indexed_cols,
        handleInvalid="keep",
    )

    # 1) Baseline Linear: Regressao Logistica com OneHotEncoder
    ohe = OneHotEncoder(
        inputCols=indexed_cols,
        outputCols=[f"{col}_OHE" for col in CATEGORICAL_FEATURES],
        handleInvalid="keep",
    )
    lr_assembler = VectorAssembler(
        inputCols=[*NUMERIC_FEATURES, *[f"{col}_OHE" for col in CATEGORICAL_FEATURES]],
        outputCol="features",
        handleInvalid="keep",
    )
    lr = LogisticRegression(
        featuresCol="features",
        labelCol="label",
        weightCol="class_weight",
        maxIter=15,
        regParam=0.05,
        aggregationDepth=3,
    )
    lr_pipeline = Pipeline(stages=[multi_indexer, ohe, lr_assembler, lr])
    print("[Gold ML] Treinando LOGISTIC_REGRESSION...")
    lr_model = lr_pipeline.fit(train_weighted)
    lr_preds = lr_model.transform(test_df)
    lr_metrics = evaluate_predictions(
        lr_preds, "LOGISTIC_REGRESSION", target_col, train_rows, test_rows
    )

    # 2) Ensemble Nao Linear: Random Forest (permite Feature Importance direto por atributo)
    rf_feature_order = [*NUMERIC_FEATURES, *CATEGORICAL_FEATURES]
    rf_assembler = VectorAssembler(
        inputCols=[*NUMERIC_FEATURES, *indexed_cols],
        outputCol="features",
        handleInvalid="keep",
    )
    subsampling = 0.3 if train_rows > 5_000_000 else (0.5 if train_rows > 500_000 else 1.0)
    rf = RandomForestClassifier(
        featuresCol="features",
        labelCol="label",
        weightCol="class_weight",
        numTrees=args.num_trees,
        maxDepth=args.max_depth,
        maxBins=64,
        subsamplingRate=subsampling,
        seed=42,
    )
    rf_pipeline = Pipeline(stages=[multi_indexer, rf_assembler, rf])
    print(
        f"[Gold ML] Treinando RANDOM_FOREST (trees={args.num_trees}, "
        f"depth={args.max_depth}, subsampling={subsampling})..."
    )
    rf_model = rf_pipeline.fit(train_weighted)
    rf_preds = rf_model.transform(test_df)
    rf_metrics = evaluate_predictions(
        rf_preds, "RANDOM_FOREST", target_col, train_rows, test_rows
    )

    # Grava tabela de comparacao de metricas
    metrics_table = f"{args.gold_namespace}.ml_metricas{suffix}"
    metrics_df = spark.createDataFrame([lr_metrics, rf_metrics])
    metrics_df.writeTo(metrics_table).using("iceberg").createOrReplace()
    spark.table(metrics_table).coalesce(1).write.mode("overwrite").parquet(
        f"s3a://gold/dashboard/{args.mode}/ml_metricas"
    )
    print(f"[Gold ML] Metricas salvas em {metrics_table}:")
    spark.table(metrics_table).select(
        "MODELO", "AUC_ROC", "AUC_PR", "ACCURACY", "PRECISION", "RECALL", "F1_SCORE"
    ).show(truncate=False)

    # Grava ranking de importancia das variaveis (Random Forest)
    rf_stage = rf_model.stages[-1]
    importances = rf_stage.featureImportances.toArray().tolist()
    fi_rows = sorted(
        [
            {
                "MODELO": "RANDOM_FOREST",
                "FEATURE": feat,
                "DESCRICAO_FEATURE": FEATURE_LABELS.get(feat, feat),
                "IMPORTANCIA": round(float(score), 6),
                "IMPORTANCIA_PCT": round(float(score) * 100, 2),
            }
            for feat, score in zip(rf_feature_order, importances)
        ],
        key=lambda item: item["IMPORTANCIA"],
        reverse=True,
    )
    for rank, item in enumerate(fi_rows, start=1):
        item["RANKING"] = rank

    fi_table = f"{args.gold_namespace}.ml_feature_importance{suffix}"
    fi_df = spark.createDataFrame(fi_rows)
    fi_df.writeTo(fi_table).using("iceberg").createOrReplace()
    spark.table(fi_table).coalesce(1).write.mode("overwrite").parquet(
        f"s3a://gold/dashboard/{args.mode}/ml_feature_importance"
    )
    print(f"[Gold ML] Top 10 fatores de risco em {fi_table}:")
    spark.table(fi_table).select("RANKING", "FEATURE", "DESCRICAO_FEATURE", "IMPORTANCIA_PCT").orderBy(
        "RANKING"
    ).show(10, truncate=False)

    # Grava calibracao / risco previsto vs taxa real por UF em 2023 (usando melhor modelo por AUC_ROC)
    best_preds = rf_preds if rf_metrics["AUC_ROC"] >= lr_metrics["AUC_ROC"] else lr_preds
    best_name = "RANDOM_FOREST" if rf_metrics["AUC_ROC"] >= lr_metrics["AUC_ROC"] else "LOGISTIC_REGRESSION"

    risco_uf_table = f"{args.gold_namespace}.ml_risco_por_uf{suffix}"
    risco_uf_df = (
        best_preds.withColumn("PROB_AUSENCIA", vector_to_array(F.col("probability"))[1])
        .groupBy("DS_REGIAO_PROVA", "SG_UF_PROVA")
        .agg(
            F.lit(best_name).alias("MODELO"),
            F.lit(2023).alias("NU_ANO_TESTE"),
            F.count("*").alias("TOTAL_INSCRITOS_TESTE"),
            F.round(F.avg("label") * 100, 2).alias("TAXA_REAL_AUSENCIA_PCT"),
            F.round(F.avg("PROB_AUSENCIA") * 100, 2).alias("RISCO_MEDIO_PREVISTO_PCT"),
            F.round(F.avg("prediction") * 100, 2).alias("TAXA_CLASSIFICADA_RISCO_PCT"),
        )
        .orderBy(F.desc("TAXA_REAL_AUSENCIA_PCT"))
    )
    risco_uf_df.writeTo(risco_uf_table).using("iceberg").createOrReplace()
    spark.table(risco_uf_table).coalesce(1).write.mode("overwrite").parquet(
        f"s3a://gold/dashboard/{args.mode}/ml_risco_por_uf"
    )
    print(f"[Gold ML] Risco por UF salvo em {risco_uf_table} (melhor modelo: {best_name}).")

    spark.stop()


if __name__ == "__main__":
    main()
