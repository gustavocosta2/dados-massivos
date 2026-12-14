"""Job PySpark Silver -> Gold Analitica (Spark SQL -> Apache Iceberg)."""

from __future__ import annotations

import argparse
from typing import Sequence


def build_gold_queries(silver_table: str) -> dict[str, str]:
    """Retorna o dicionario de consultas Spark SQL que compoem a camada Gold Analitica."""
    return {
        "resumo_anual": f"""
            SELECT
                NU_ANO,
                DS_PERIODO_PANDEMIA,
                COUNT(*) AS TOTAL_INSCRITOS,
                SUM(IN_PRESENTE_TODOS) AS TOTAL_PRESENTES_TODOS,
                SUM(IN_AUSENTE_TOTAL) AS TOTAL_AUSENTES_TOTAIS,
                SUM(IN_AUSENTE_PARCIAL) AS TOTAL_AUSENTES_PARCIAIS,
                ROUND(AVG(IN_AUSENTE_TOTAL) * 100, 2) AS PCT_AUSENTE_TOTAL,
                ROUND(AVG(IN_AUSENTE_PARCIAL) * 100, 2) AS PCT_AUSENTE_PARCIAL,
                ROUND(AVG(IN_AUSENTE_QUALQUER) * 100, 2) AS PCT_AUSENTE_QUALQUER,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CN = 1 THEN NU_NOTA_CN END), 2) AS MEDIA_CN,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CH = 1 THEN NU_NOTA_CH END), 2) AS MEDIA_CH,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_LC END), 2) AS MEDIA_LC,
                ROUND(AVG(CASE WHEN TP_PRESENCA_MT = 1 THEN NU_NOTA_MT END), 2) AS MEDIA_MT,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_REDACAO END), 2) AS MEDIA_REDACAO,
                ROUND(AVG(NU_MEDIA_GERAL), 2) AS MEDIA_GERAL,
                ROUND(PERCENTILE_APPROX(NU_MEDIA_GERAL, 0.5), 2) AS MEDIANA_GERAL
            FROM {silver_table}
            GROUP BY NU_ANO, DS_PERIODO_PANDEMIA
            ORDER BY NU_ANO
        """,
        "abstencao_uf_ano": f"""
            SELECT
                NU_ANO,
                DS_PERIODO_PANDEMIA,
                DS_REGIAO_PROVA,
                SG_UF_PROVA,
                COUNT(*) AS TOTAL_INSCRITOS,
                ROUND(AVG(IN_AUSENTE_TOTAL) * 100, 2) AS PCT_AUSENTE_TOTAL,
                ROUND(AVG(IN_AUSENTE_PARCIAL) * 100, 2) AS PCT_AUSENTE_PARCIAL,
                ROUND(AVG(IN_AUSENTE_QUALQUER) * 100, 2) AS PCT_AUSENTE_QUALQUER,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CN = 1 THEN NU_NOTA_CN END), 2) AS MEDIA_CN,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CH = 1 THEN NU_NOTA_CH END), 2) AS MEDIA_CH,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_LC END), 2) AS MEDIA_LC,
                ROUND(AVG(CASE WHEN TP_PRESENCA_MT = 1 THEN NU_NOTA_MT END), 2) AS MEDIA_MT,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_REDACAO END), 2) AS MEDIA_REDACAO,
                ROUND(AVG(NU_MEDIA_GERAL), 2) AS MEDIA_GERAL
            FROM {silver_table}
            GROUP BY NU_ANO, DS_PERIODO_PANDEMIA, DS_REGIAO_PROVA, SG_UF_PROVA
            ORDER BY NU_ANO, SG_UF_PROVA
        """,
        "desempenho_renda": f"""
            SELECT
                NU_ANO,
                DS_PERIODO_PANDEMIA,
                DS_FAIXA_RENDA_SM,
                COALESCE(MIN(NR_FAIXA_RENDA_ORD), 99) AS ORDEM_RENDA,
                COUNT(*) AS TOTAL_INSCRITOS,
                ROUND(AVG(IN_AUSENTE_TOTAL) * 100, 2) AS PCT_AUSENTE_TOTAL,
                ROUND(AVG(IN_AUSENTE_QUALQUER) * 100, 2) AS PCT_AUSENTE_QUALQUER,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CN = 1 THEN NU_NOTA_CN END), 2) AS MEDIA_CN,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CH = 1 THEN NU_NOTA_CH END), 2) AS MEDIA_CH,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_LC END), 2) AS MEDIA_LC,
                ROUND(AVG(CASE WHEN TP_PRESENCA_MT = 1 THEN NU_NOTA_MT END), 2) AS MEDIA_MT,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_REDACAO END), 2) AS MEDIA_REDACAO,
                ROUND(AVG(NU_MEDIA_GERAL), 2) AS MEDIA_GERAL
            FROM {silver_table}
            GROUP BY NU_ANO, DS_PERIODO_PANDEMIA, DS_FAIXA_RENDA_SM
            ORDER BY NU_ANO, ORDEM_RENDA
        """,
        "desempenho_perfil": f"""
            SELECT
                NU_ANO,
                DS_PERIODO_PANDEMIA,
                DS_COR_RACA,
                DS_SEXO,
                COUNT(*) AS TOTAL_INSCRITOS,
                ROUND(AVG(IN_AUSENTE_TOTAL) * 100, 2) AS PCT_AUSENTE_TOTAL,
                ROUND(AVG(IN_AUSENTE_QUALQUER) * 100, 2) AS PCT_AUSENTE_QUALQUER,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CN = 1 THEN NU_NOTA_CN END), 2) AS MEDIA_CN,
                ROUND(AVG(CASE WHEN TP_PRESENCA_CH = 1 THEN NU_NOTA_CH END), 2) AS MEDIA_CH,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_LC END), 2) AS MEDIA_LC,
                ROUND(AVG(CASE WHEN TP_PRESENCA_MT = 1 THEN NU_NOTA_MT END), 2) AS MEDIA_MT,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_REDACAO END), 2) AS MEDIA_REDACAO,
                ROUND(AVG(NU_MEDIA_GERAL), 2) AS MEDIA_GERAL
            FROM {silver_table}
            GROUP BY NU_ANO, DS_PERIODO_PANDEMIA, DS_COR_RACA, DS_SEXO
            ORDER BY NU_ANO, DS_COR_RACA, DS_SEXO
        """,
        "desempenho_trajetoria_escolar": f"""
            SELECT
                NU_ANO,
                DS_PERIODO_PANDEMIA,
                DS_TIPO_ESCOLA,
                DS_DEPENDENCIA_ADM_ESC,
                DS_ST_CONCLUSAO,
                DS_TEMPO_CONCLUSAO,
                COUNT(*) AS TOTAL_INSCRITOS,
                ROUND(AVG(IN_AUSENTE_TOTAL) * 100, 2) AS PCT_AUSENTE_TOTAL,
                ROUND(AVG(IN_AUSENTE_QUALQUER) * 100, 2) AS PCT_AUSENTE_QUALQUER,
                ROUND(AVG(CASE WHEN TP_PRESENCA_LC = 1 THEN NU_NOTA_REDACAO END), 2) AS MEDIA_REDACAO,
                ROUND(AVG(NU_MEDIA_GERAL), 2) AS MEDIA_GERAL
            FROM {silver_table}
            GROUP BY
                NU_ANO,
                DS_PERIODO_PANDEMIA,
                DS_TIPO_ESCOLA,
                DS_DEPENDENCIA_ADM_ESC,
                DS_ST_CONCLUSAO,
                DS_TEMPO_CONCLUSAO
            ORDER BY NU_ANO, TOTAL_INSCRITOS DESC
        """,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Interpreta argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Job Spark SQL Silver -> Gold Analitica em Apache Iceberg."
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
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Executa todas as agregacoes analiticas Gold e grava em Apache Iceberg."""
    from pyspark.sql import SparkSession

    args = parse_args(argv)
    suffix = "_sample" if args.mode == "sample" else ""
    silver_table = args.silver_table or f"iceberg.enem_silver.participantes{suffix}"

    spark = SparkSession.builder.appName(f"enem-silver-to-gold-analytics-{args.mode}").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {args.gold_namespace}")

    queries = build_gold_queries(silver_table)
    for base_name, sql_query in queries.items():
        target_table = f"{args.gold_namespace}.{base_name}{suffix}"
        print(f"[Gold Analytics] Gerando {target_table} a partir de {silver_table}")
        df = spark.sql(sql_query)
        df.writeTo(target_table).using("iceberg").createOrReplace()
        saved_df = spark.table(target_table)
        row_count = saved_df.count()
        export_path = f"s3a://gold/dashboard/{args.mode}/{base_name}"
        saved_df.coalesce(1).write.mode("overwrite").parquet(export_path)
        print(f"[Gold Analytics] {target_table}: {row_count} linhas gravadas (+ export {export_path}).")

    print("[Gold Analytics] Preview resumo_anual:")
    spark.table(f"{args.gold_namespace}.resumo_anual{suffix}").show(truncate=False)

    print("[Gold Analytics] Preview desempenho_renda (2023):")
    spark.sql(
        f"""
        SELECT NU_ANO, DS_FAIXA_RENDA_SM, TOTAL_INSCRITOS, PCT_AUSENTE_TOTAL, MEDIA_REDACAO, MEDIA_GERAL
        FROM {args.gold_namespace}.desempenho_renda{suffix}
        WHERE NU_ANO = 2023
        ORDER BY ORDEM_RENDA
        """
    ).show(truncate=False)

    spark.stop()


if __name__ == "__main__":
    main()
