"""Job PySpark Bronze -> Silver: limpeza, tipagem, harmonizacao e escrita em Apache Iceberg."""

from __future__ import annotations

import argparse
from typing import Mapping, Sequence

from pyspark.sql import Column, DataFrame, SparkSession, functions as F
from pyspark.sql.types import DoubleType, IntegerType, LongType

from src.spark.common.harmonization import (
    ACCENTED_UPPER,
    COR_RACA_MAP,
    DEPENDENCIA_ADM_MAP,
    DROPPED_RAW_COLUMNS,
    PLAIN_UPPER,
    Q006_FAIXA_SM,
    Q006_ORDINAL,
    Q006_PONTO_MEDIO_SM,
    SALARIO_MINIMO_POR_ANO,
    SEXO_MAP,
    SITUACAO_CONCLUSAO_MAP,
    TIPO_ESCOLA_MAP,
    UF_REGIAO_MAP,
)

INT_COLUMNS: tuple[str, ...] = (
    "NU_ANO",
    "TP_FAIXA_ETARIA",
    "TP_ESTADO_CIVIL",
    "TP_COR_RACA",
    "TP_NACIONALIDADE",
    "TP_ST_CONCLUSAO",
    "TP_ANO_CONCLUIU",
    "TP_ESCOLA",
    "TP_ENSINO",
    "IN_TREINEIRO",
    "CO_MUNICIPIO_ESC",
    "CO_UF_ESC",
    "TP_DEPENDENCIA_ADM_ESC",
    "TP_LOCALIZACAO_ESC",
    "TP_SIT_FUNC_ESC",
    "CO_MUNICIPIO_PROVA",
    "CO_UF_PROVA",
    "TP_PRESENCA_CN",
    "TP_PRESENCA_CH",
    "TP_PRESENCA_LC",
    "TP_PRESENCA_MT",
    "CO_PROVA_CN",
    "CO_PROVA_CH",
    "CO_PROVA_LC",
    "CO_PROVA_MT",
    "TP_LINGUA",
    "TP_STATUS_REDACAO",
    "Q005",
)

DOUBLE_COLUMNS: tuple[str, ...] = (
    "NU_NOTA_CN",
    "NU_NOTA_CH",
    "NU_NOTA_LC",
    "NU_NOTA_MT",
    "NU_NOTA_COMP1",
    "NU_NOTA_COMP2",
    "NU_NOTA_COMP3",
    "NU_NOTA_COMP4",
    "NU_NOTA_COMP5",
    "NU_NOTA_REDACAO",
)

QUESTIONNAIRE_STR_COLUMNS: tuple[str, ...] = tuple(
    f"Q{i:03d}" for i in range(1, 26) if i != 5
)


def _map_column(col: Column, mapping: Mapping[object, object], default: object = None) -> Column:
    """Cria expressao SQL nativa de mapeamento (create_map) sem UDF Python."""
    kv_literals = []
    for key, val in mapping.items():
        kv_literals.append(F.lit(key))
        kv_literals.append(F.lit(val))
    mapped = F.create_map(*kv_literals)[col]
    if default is not None:
        return F.coalesce(mapped, F.lit(default))
    return mapped


def _normalize_text_col(col: Column) -> Column:
    """Normaliza coluna textual para MAIUSCULO sem acentos usando funcoes nativas Spark."""
    trimmed = F.trim(col)
    return F.when(trimmed == "", F.lit(None)).otherwise(
        F.translate(F.upper(trimmed), ACCENTED_UPPER, PLAIN_UPPER)
    )


def transform_bronze_to_silver(df: DataFrame) -> DataFrame:
    """Aplica limpeza, tipagem, harmonizacao entre edicoes e flags de abstencao."""
    # Remove colunas de gabarito/respostas item-a-item para otimizar armazenamento/memoria
    cols_to_drop = [c for c in DROPPED_RAW_COLUMNS if c in df.columns]
    clean = df.drop(*cols_to_drop)

    # Tipagem segura de identificador, inteiros e notas
    if "NU_INSCRICAO" in clean.columns:
        clean = clean.withColumn("NU_INSCRICAO", F.col("NU_INSCRICAO").cast(LongType()))

    for col_name in INT_COLUMNS:
        if col_name in clean.columns:
            clean = clean.withColumn(col_name, F.col(col_name).cast(IntegerType()))

    for col_name in DOUBLE_COLUMNS:
        if col_name in clean.columns:
            clean = clean.withColumn(col_name, F.col(col_name).cast(DoubleType()))

    # Normaliza TODAS as colunas textuais para MAIUSCULO sem acentos
    text_columns = (
        "TP_SEXO",
        "SG_UF_PROVA",
        "SG_UF_ESC",
        "NO_MUNICIPIO_PROVA",
        "NO_MUNICIPIO_ESC",
        *QUESTIONNAIRE_STR_COLUMNS,
    )
    for col_name in text_columns:
        if col_name in clean.columns:
            clean = clean.withColumn(col_name, _normalize_text_col(F.col(col_name)))

    # Harmonizacao de TP_ANO_CONCLUIU (codigo maximo 'ANTES DE 2007' = NU_ANO - 2006)
    sentinel_code = F.col("NU_ANO") - F.lit(2006)
    ano_concluiu = F.col("TP_ANO_CONCLUIU")

    nu_ano_conclusao = (
        F.when(ano_concluiu.isNull() | (ano_concluiu <= 0), F.lit(None).cast(IntegerType()))
        .when(ano_concluiu >= sentinel_code, F.lit(2006))
        .otherwise(F.col("NU_ANO") - ano_concluiu)
    )

    ds_tempo_conclusao = (
        F.when(ano_concluiu.isNull() | (ano_concluiu <= 0), F.lit("NAO INFORMADO"))
        .when(ano_concluiu >= sentinel_code, F.lit("ANTES DE 2007"))
        .when(ano_concluiu == 1, F.lit("1 ANO"))
        .when(ano_concluiu <= 3, F.lit("2 A 3 ANOS"))
        .when(ano_concluiu <= 5, F.lit("4 A 5 ANOS"))
        .when(ano_concluiu <= 10, F.lit("6 A 10 ANOS"))
        .otherwise(F.lit("MAIS DE 10 ANOS"))
    )

    # Flags de presenca e abstencao (Dia 1 = CH + LC; Dia 2 = CN + MT)
    p_cn = F.coalesce(F.col("TP_PRESENCA_CN"), F.lit(-1))
    p_ch = F.coalesce(F.col("TP_PRESENCA_CH"), F.lit(-1))
    p_lc = F.coalesce(F.col("TP_PRESENCA_LC"), F.lit(-1))
    p_mt = F.coalesce(F.col("TP_PRESENCA_MT"), F.lit(-1))

    in_presente_dia1 = F.when((p_ch == 1) & (p_lc == 1), F.lit(1)).otherwise(F.lit(0))
    in_presente_dia2 = F.when((p_cn == 1) & (p_mt == 1), F.lit(1)).otherwise(F.lit(0))
    in_presente_todos = F.when(
        (p_cn == 1) & (p_ch == 1) & (p_lc == 1) & (p_mt == 1), F.lit(1)
    ).otherwise(F.lit(0))
    in_ausente_total = F.when(
        (p_cn == 0) & (p_ch == 0) & (p_lc == 0) & (p_mt == 0), F.lit(1)
    ).otherwise(F.lit(0))
    in_ausente_qualquer = F.when(
        (p_cn == 0) | (p_ch == 0) | (p_lc == 0) | (p_mt == 0), F.lit(1)
    ).otherwise(F.lit(0))
    in_ausente_parcial = F.when(
        (in_ausente_qualquer == 1) & (in_ausente_total == 0), F.lit(1)
    ).otherwise(F.lit(0))

    # Medias de notas apenas para participantes presentes em todas as objetivas
    nu_media_objetivas = F.when(
        (in_presente_todos == 1)
        & F.col("NU_NOTA_CN").isNotNull()
        & F.col("NU_NOTA_CH").isNotNull()
        & F.col("NU_NOTA_LC").isNotNull()
        & F.col("NU_NOTA_MT").isNotNull(),
        (
            F.col("NU_NOTA_CN")
            + F.col("NU_NOTA_CH")
            + F.col("NU_NOTA_LC")
            + F.col("NU_NOTA_MT")
        )
        / F.lit(4.0),
    )

    nu_media_geral = F.when(
        nu_media_objetivas.isNotNull() & F.col("NU_NOTA_REDACAO").isNotNull(),
        (
            F.col("NU_NOTA_CN")
            + F.col("NU_NOTA_CH")
            + F.col("NU_NOTA_LC")
            + F.col("NU_NOTA_MT")
            + F.col("NU_NOTA_REDACAO")
        )
        / F.lit(5.0),
    )

    return (
        clean.withColumn(
            "DS_PERIODO_PANDEMIA",
            F.when(F.col("NU_ANO").isin(2020, 2021), F.lit("RUPTURA (2020-2021)")).otherwise(
                F.lit("RETOMADA (2022-2023)")
            ),
        )
        .withColumn("DS_SEXO", _map_column(F.col("TP_SEXO"), SEXO_MAP, default="NAO INFORMADO"))
        .withColumn(
            "DS_COR_RACA", _map_column(F.col("TP_COR_RACA"), COR_RACA_MAP, default="NAO DECLARADO")
        )
        .withColumn(
            "DS_TIPO_ESCOLA",
            _map_column(F.col("TP_ESCOLA"), TIPO_ESCOLA_MAP, default="NAO RESPONDEU"),
        )
        .withColumn(
            "DS_DEPENDENCIA_ADM_ESC",
            _map_column(F.col("TP_DEPENDENCIA_ADM_ESC"), DEPENDENCIA_ADM_MAP, default="NAO INFORMADO"),
        )
        .withColumn(
            "DS_ST_CONCLUSAO",
            _map_column(F.col("TP_ST_CONCLUSAO"), SITUACAO_CONCLUSAO_MAP, default="NAO INFORMADO"),
        )
        .withColumn(
            "DS_REGIAO_PROVA",
            _map_column(F.col("SG_UF_PROVA"), UF_REGIAO_MAP, default="NAO INFORMADO"),
        )
        .withColumn("NU_ANO_CONCLUSAO", nu_ano_conclusao)
        .withColumn("DS_TEMPO_CONCLUSAO", ds_tempo_conclusao)
        .withColumn(
            "VL_SALARIO_MINIMO_ANO", _map_column(F.col("NU_ANO"), SALARIO_MINIMO_POR_ANO)
        )
        .withColumn("NR_FAIXA_RENDA_ORD", _map_column(F.col("Q006"), Q006_ORDINAL))
        .withColumn(
            "DS_FAIXA_RENDA_SM",
            _map_column(F.col("Q006"), Q006_FAIXA_SM, default="NAO INFORMADO"),
        )
        .withColumn("VL_RENDA_ESTIMADA_SM", _map_column(F.col("Q006"), Q006_PONTO_MEDIO_SM))
        .withColumn("IN_PRESENTE_DIA1", in_presente_dia1)
        .withColumn("IN_PRESENTE_DIA2", in_presente_dia2)
        .withColumn("IN_PRESENTE_TODOS", in_presente_todos)
        .withColumn("IN_AUSENTE_TOTAL", in_ausente_total)
        .withColumn("IN_AUSENTE_PARCIAL", in_ausente_parcial)
        .withColumn("IN_AUSENTE_QUALQUER", in_ausente_qualquer)
        .withColumn("NU_MEDIA_OBJETIVAS", F.round(nu_media_objetivas, 2))
        .withColumn("NU_MEDIA_GERAL", F.round(nu_media_geral, 2))
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Interpreta argumentos de linha de comando para o job Bronze -> Silver."""
    parser = argparse.ArgumentParser(
        description="Job PySpark Bronze -> Silver em Apache Iceberg para Microdados do ENEM."
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "full"),
        default="sample",
        help="Define se le de s3a://bronze/enem_sample ou s3a://bronze/enem.",
    )
    parser.add_argument(
        "--bronze-path",
        default=None,
        help="Caminho S3A customizado de leitura na Bronze (sobrescreve --mode).",
    )
    parser.add_argument(
        "--namespace",
        default="iceberg.enem_silver",
        help="Namespace Iceberg de destino (padrao: iceberg.enem_silver).",
    )
    parser.add_argument(
        "--table-name",
        default=None,
        help="Nome da tabela de destino (padrao: participantes_sample ou participantes).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Ponto de entrada do job PySpark Bronze -> Silver."""
    args = parse_args(argv)
    bronze_path = args.bronze_path or (
        "s3a://bronze/enem_sample/ano=*/MICRODADOS_ENEM_*.csv"
        if args.mode == "sample"
        else "s3a://bronze/enem/ano=*/MICRODADOS_ENEM_*.csv"
    )
    table_name = args.table_name or (
        "participantes_sample" if args.mode == "sample" else "participantes"
    )
    full_table = f"{args.namespace}.{table_name}"

    spark = SparkSession.builder.appName(f"enem-bronze-to-silver-{args.mode}").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    print(f"[Silver] Lendo Bronze de: {bronze_path}")
    bronze_df = (
        spark.read.option("header", True)
        .option("sep", ";")
        .option("encoding", "latin1")
        .csv(bronze_path)
    )

    silver_df = transform_bronze_to_silver(bronze_df)

    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {args.namespace}")
    print(f"[Silver] Gravando tabela Iceberg: {full_table} (particionada por NU_ANO)")
    (
        silver_df.writeTo(full_table)
        .using("iceberg")
        .partitionedBy("NU_ANO")
        .tableProperty("write.format.default", "parquet")
        .tableProperty("write.parquet.compression-codec", "snappy")
        .createOrReplace()
    )

    summary = spark.sql(
        f"""
        SELECT
            NU_ANO,
            DS_PERIODO_PANDEMIA,
            COUNT(*) AS total_inscritos,
            ROUND(AVG(IN_AUSENTE_TOTAL) * 100, 2) AS pct_ausente_total,
            ROUND(AVG(IN_AUSENTE_QUALQUER) * 100, 2) AS pct_ausente_qualquer,
            ROUND(AVG(NU_MEDIA_GERAL), 2) AS media_geral
        FROM {full_table}
        GROUP BY NU_ANO, DS_PERIODO_PANDEMIA
        ORDER BY NU_ANO
        """
    )
    summary.show(truncate=False)

    snapshots = spark.sql(f"SELECT snapshot_id, operation FROM {full_table}.snapshots")
    print(f"[Silver] Snapshots registrados em {full_table}: {snapshots.count()}")
    spark.stop()


if __name__ == "__main__":
    main()
