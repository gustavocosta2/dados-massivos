"""Dashboard interativo Streamlit — Lakehouse ENEM 2020-2023 (Camada Gold)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard.data_loader import (
    GOLD_TABLES,
    build_gold_s3_client,
    list_available_modes,
    load_gold_table,
)

st.set_page_config(
    page_title="Observatorio ENEM 2020-2023 | Dados Massivos",
    layout="wide",
)


@st.cache_data(ttl=60)
def fetch_all_tables(mode: str) -> dict[str, pd.DataFrame]:
    client = build_gold_s3_client()
    return {name: load_gold_table(name, mode=mode, s3_client=client) for name in GOLD_TABLES}


def main() -> None:
    st.title("Observatorio ENEM 2020-2023 — Lakehouse e Risco de Abstencao")
    st.caption(
        "PUC Minas | Processamento de Dados Massivos | Apache Spark + Apache Iceberg + MinIO + Airflow"
    )

    client = build_gold_s3_client()
    available_modes = list_available_modes(client)
    if not available_modes:
        st.warning(
            "Nenhuma tabela Gold encontrada em `s3://gold/dashboard/`. "
            "Execute a DAG `enem_lakehouse_pipeline` no Airflow primeiro."
        )
        return

    with st.sidebar:
        st.header("Configuracoes")
        mode = st.selectbox(
            "Dataset da camada Gold",
            options=available_modes,
            format_func=lambda m: "Base Completa (16,58M)" if m == "full" else "Amostra (200k)",
        )
        st.info(
            "Comparacao descritiva entre Ruptura (2020-2021) e Retomada (2022-2023). "
            "Modelo MLlib treinado em 2020-2022 e testado em 2023 sem variaveis de nota."
        )

    tables = fetch_all_tables(mode)
    resumo = tables["resumo_anual"].sort_values("NU_ANO")
    uf_df = tables["abstencao_uf_ano"]
    renda_df = tables["desempenho_renda"]
    perfil_df = tables["desempenho_perfil"]
    escola_df = tables["desempenho_trajetoria_escolar"]
    ml_metricas = tables["ml_metricas"]
    ml_fi = tables["ml_feature_importance"].sort_values("RANKING")
    ml_uf = tables["ml_risco_por_uf"]

    # KPIs globais
    total_inscritos = int(resumo["TOTAL_INSCRITOS"].sum())
    taxa_abs_2020 = float(resumo.loc[resumo["NU_ANO"] == 2020, "PCT_AUSENTE_TOTAL"].iloc[0])
    taxa_abs_2023 = float(resumo.loc[resumo["NU_ANO"] == 2023, "PCT_AUSENTE_TOTAL"].iloc[0])
    media_2023 = float(resumo.loc[resumo["NU_ANO"] == 2023, "MEDIA_GERAL"].iloc[0])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Inscricoes Processadas (2020-2023)", f"{total_inscritos:,}".replace(",", "."))
    c2.metric("Abstencao Total (2020)", f"{taxa_abs_2020:.2f}%")
    c3.metric(
        "Abstencao Total (2023)",
        f"{taxa_abs_2023:.2f}%",
        delta=f"{taxa_abs_2023 - taxa_abs_2020:+.2f} p.p.",
        delta_color="inverse",
    )
    c4.metric("Media Geral (2023)", f"{media_2023:.2f}")

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Evolucao 2020-2023",
            "2. Desigualdades (Renda, Perfil, Escola)",
            "3. Recorte Regional / UF",
            "4. Modelo Preditivo (Spark MLlib)",
        ]
    )

    with tab1:
        col_a, col_b = st.columns(2)
        with col_a:
            fig_abs = px.bar(
                resumo,
                x="NU_ANO",
                y=["PCT_AUSENTE_TOTAL", "PCT_AUSENTE_PARCIAL"],
                barmode="stack",
                title="Taxa de Abstencao por Edicao (%)",
                labels={"value": "Percentual (%)", "NU_ANO": "Edicao", "variable": "Tipo"},
            )
            st.plotly_chart(fig_abs, use_container_width=True)
        with col_b:
            fig_notas = px.line(
                resumo,
                x="NU_ANO",
                y=["MEDIA_CN", "MEDIA_CH", "MEDIA_LC", "MEDIA_MT", "MEDIA_REDACAO"],
                markers=True,
                title="Evolucao das Medias por Area e Redacao (Presentes)",
                labels={"value": "Nota Media", "NU_ANO": "Edicao", "variable": "Area"},
            )
            st.plotly_chart(fig_notas, use_container_width=True)
        st.dataframe(resumo, use_container_width=True, hide_index=True)

    with tab2:
        ano_sel = st.selectbox("Filtrar Edicao", sorted(renda_df["NU_ANO"].unique()), index=3)
        renda_ano = renda_df[renda_df["NU_ANO"] == ano_sel].sort_values("ORDEM_RENDA")
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            fig_r_abs = px.bar(
                renda_ano,
                x="DS_FAIXA_RENDA_SM",
                y="PCT_AUSENTE_TOTAL",
                color="PCT_AUSENTE_TOTAL",
                title=f"Abstencao Total (%) por Faixa de Renda em SM ({ano_sel})",
            )
            st.plotly_chart(fig_r_abs, use_container_width=True)
        with col_r2:
            fig_r_nota = px.bar(
                renda_ano,
                x="DS_FAIXA_RENDA_SM",
                y=["MEDIA_GERAL", "MEDIA_REDACAO"],
                barmode="group",
                title=f"Media Geral e Redacao por Faixa de Renda ({ano_sel})",
            )
            st.plotly_chart(fig_r_nota, use_container_width=True)

        perfil_ano = perfil_df[perfil_df["NU_ANO"] == ano_sel]
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            fig_raca = px.bar(
                perfil_ano,
                x="DS_COR_RACA",
                y="MEDIA_GERAL",
                color="DS_SEXO",
                barmode="group",
                title=f"Media Geral por Cor/Raca e Sexo ({ano_sel})",
            )
            st.plotly_chart(fig_raca, use_container_width=True)
        with col_p2:
            escola_agg = (
                escola_df[escola_df["NU_ANO"] == ano_sel]
                .groupby("DS_TIPO_ESCOLA", as_index=False)
                .agg(
                    TOTAL_INSCRITOS=("TOTAL_INSCRITOS", "sum"),
                    PCT_AUSENTE_TOTAL=("PCT_AUSENTE_TOTAL", "mean"),
                    MEDIA_GERAL=("MEDIA_GERAL", "mean"),
                )
            )
            fig_esc = px.bar(
                escola_agg,
                x="DS_TIPO_ESCOLA",
                y="MEDIA_GERAL",
                color="PCT_AUSENTE_TOTAL",
                title=f"Media Geral e Abstencao por Tipo de Escola ({ano_sel})",
            )
            st.plotly_chart(fig_esc, use_container_width=True)

    with tab3:
        ano_uf = st.selectbox(
            "Edicao (Recorte UF)", sorted(uf_df["NU_ANO"].unique()), index=3, key="ano_uf"
        )
        uf_ano = uf_df[uf_df["NU_ANO"] == ano_uf].sort_values("PCT_AUSENTE_TOTAL", ascending=False)
        fig_uf = px.bar(
            uf_ano,
            x="SG_UF_PROVA",
            y="PCT_AUSENTE_TOTAL",
            color="DS_REGIAO_PROVA",
            title=f"Taxa de Abstencao Total (%) por UF ({ano_uf})",
        )
        st.plotly_chart(fig_uf, use_container_width=True)
        st.dataframe(uf_ano, use_container_width=True, hide_index=True)

    with tab4:
        st.subheader("Comparacao de Modelos (Treino 2020-2022 -> Teste 2023)")
        st.dataframe(ml_metricas, use_container_width=True, hide_index=True)

        col_m1, col_m2 = st.columns(2)
        with col_m1:
            fig_fi = px.bar(
                ml_fi.head(12).sort_values("IMPORTANCIA_PCT"),
                x="IMPORTANCIA_PCT",
                y="DESCRICAO_FEATURE",
                orientation="h",
                title="Top 12 Fatores de Risco de Abstencao (Random Forest)",
                labels={"IMPORTANCIA_PCT": "Importancia (%)", "DESCRICAO_FEATURE": "Atributo Pre-Prova"},
            )
            st.plotly_chart(fig_fi, use_container_width=True)
        with col_m2:
            fig_cal = px.scatter(
                ml_uf,
                x="RISCO_MEDIO_PREVISTO_PCT",
                y="TAXA_REAL_AUSENCIA_PCT",
                color="DS_REGIAO_PROVA",
                text="SG_UF_PROVA",
                title="Risco Medio Previsto vs. Taxa Real de Abstencao por UF (2023)",
                labels={
                    "RISCO_MEDIO_PREVISTO_PCT": "Risco Medio Previsto (%)",
                    "TAXA_REAL_AUSENCIA_PCT": "Taxa Real de Abstencao (%)",
                },
            )
            fig_cal.update_traces(textposition="top center")
            st.plotly_chart(fig_cal, use_container_width=True)


if __name__ == "__main__":
    main()
