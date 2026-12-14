"""Dashboard Executivo Streamlit — Lakehouse ENEM 2020-2023 (Camada Gold)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from src.dashboard.data_loader import (
    GOLD_TABLES,
    build_gold_s3_client,
    list_available_modes,
    load_gold_table,
)

# Paleta executiva consistente com o Relatorio Tecnico
NAVY = "#12284C"
TEAL = "#0F766E"
BLUE = "#2563EB"
AMBER = "#D97706"
CORAL = "#DC2626"
SLATE = "#475569"
MUTED = "#94A3B8"

REGION_COLORS = {
    "NORTE": "#DC2626",
    "NORDESTE": "#D97706",
    "CENTRO-OESTE": "#7C3AED",
    "SUDESTE": "#12284C",
    "SUL": "#0F766E",
}

st.set_page_config(
    page_title="Observatorio ENEM 2020-2023 | Dados Massivos",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
  .block-container {
    padding-top: 1.4rem;
    padding-bottom: 2rem;
    max-width: 1400px;
  }
  .hero-banner {
    background: linear-gradient(125deg, #0D1E3A 0%, #12284C 55%, #0F5E56 100%);
    color: #FFFFFF;
    padding: 1.6rem 2rem;
    border-radius: 14px;
    margin-bottom: 1.25rem;
    box-shadow: 0 8px 24px rgba(18, 40, 76, 0.14);
  }
  .hero-badge {
    display: inline-block;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.25);
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    margin-bottom: 0.55rem;
  }
  .hero-title {
    font-size: 1.75rem;
    font-weight: 700;
    margin: 0 0 0.3rem 0;
    line-height: 1.2;
    color: #FFFFFF;
  }
  .hero-sub {
    font-size: 0.94rem;
    color: #CBD5E1;
    margin: 0;
  }
  .kpi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-top: 4px solid #12284C;
    border-radius: 12px;
    padding: 1rem 1.15rem;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    height: 100%;
  }
  .kpi-card.teal { border-top-color: #0F766E; }
  .kpi-card.coral { border-top-color: #DC2626; }
  .kpi-card.amber { border-top-color: #D97706; }
  .kpi-label {
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #64748B;
    margin-bottom: 0.35rem;
  }
  .kpi-value {
    font-size: 1.7rem;
    font-weight: 800;
    color: #0F172A;
    line-height: 1.1;
    margin-bottom: 0.3rem;
  }
  .kpi-delta {
    font-size: 0.8rem;
    font-weight: 600;
    color: #0F766E;
  }
  .kpi-delta.warn { color: #DC2626; }
  .kpi-delta.muted { color: #475569; }
  .insight-box {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-left: 4px solid #0F766E;
    border-radius: 10px;
    padding: 0.85rem 1.1rem;
    margin: 0.5rem 0 1.1rem 0;
    color: #1E293B;
    font-size: 0.91rem;
    box-shadow: 0 1px 6px rgba(15, 23, 42, 0.03);
  }
  .insight-box strong { color: #12284C; }
  .section-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 1rem 1.2rem;
    margin-bottom: 1rem;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
  }
  .stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background-color: transparent;
    border-bottom: 1px solid #CBD5E1;
    padding-bottom: 2px;
  }
  .stTabs [data-baseweb="tab"] {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px 8px 0 0;
    padding: 0.55rem 1rem;
    font-weight: 600;
    color: #334155;
  }
  .stTabs [aria-selected="true"] {
    background-color: #12284C !important;
    color: #FFFFFF !important;
    border-color: #12284C !important;
  }
  div[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #E2E8F0;
  }
</style>
"""


def fmt_int(value: int | float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def fmt_pct(value: float) -> str:
    return f"{value:.2f}%".replace(".", ",")


def fmt_dec(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def render_kpi(
    label: str, value: str, sub: str, accent: str = "", delta_cls: str = ""
) -> str:
    return f"""
    <div class="kpi-card {accent}">
      <div class="kpi-label">{label}</div>
      <div class="kpi-value">{value}</div>
      <div class="kpi-delta {delta_cls}">{sub}</div>
    </div>
    """


def style_fig(fig: go.Figure, height: int = 410, legend_top: bool = True) -> go.Figure:
    """Aplica estilo executivo uniforme em todos os graficos Plotly."""
    layout_kwargs: dict = dict(
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=58, b=36),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", size=12, color="#1E293B"),
        title=dict(font=dict(size=15, color=NAVY), x=0.01, xanchor="left"),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#FFFFFF", font_size=12),
    )
    if legend_top:
        layout_kwargs["legend"] = dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            title_text="",
            bgcolor="rgba(255,255,255,0)",
        )
    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#EEF2F6", zerolinecolor="#CBD5E1")
    return fig


@st.cache_data(ttl=60)
def fetch_all_tables(mode: str) -> dict[str, pd.DataFrame]:
    client = build_gold_s3_client()
    return {name: load_gold_table(name, mode=mode, s3_client=client) for name in GOLD_TABLES}


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    client = build_gold_s3_client()
    available_modes = list_available_modes(client)
    if not available_modes:
        st.warning(
            "Nenhuma tabela Gold encontrada em `s3://gold/dashboard/`. "
            "Execute a DAG `enem_lakehouse_pipeline` no Airflow primeiro."
        )
        return

    with st.sidebar:
        st.markdown("### 🎓 ENEM Lakehouse")
        st.caption("PUC Minas • Dados Massivos\nGustavo Costa & João Paulo")
        st.divider()

        mode = st.selectbox(
            "Camada Gold ativa",
            options=available_modes,
            format_func=lambda m: "Base Completa (16,58M)" if m == "full" else "Amostra Rápida (200k)",
        )

        st.markdown("#### Stack em Execução")
        st.markdown(
            """
            - **Armazenamento:** MinIO (S3)
            - **Tabelas:** Apache Iceberg + Postgres
            - **Motor:** Apache Spark 3.5.3
            - **ML:** Spark MLlib (LR & RF)
            - **Orquestração:** Airflow Standalone
            """
        )
        st.divider()
        st.info(
            "Análise **descritiva** entre Ruptura (2020–2021) e Retomada (2022–2023). "
            "Modelos treinados em 2020–2022 e testados em **100% de 2023** sem variáveis de nota."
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

    total_inscritos = int(resumo["TOTAL_INSCRITOS"].sum())
    r2020 = resumo.loc[resumo["NU_ANO"] == 2020].iloc[0]
    r2023 = resumo.loc[resumo["NU_ANO"] == 2023].iloc[0]
    best_auc = float(ml_metricas["AUC_ROC"].max()) if not ml_metricas.empty else 0.0
    test_rows_ml = int(ml_metricas["LINHAS_TESTE"].max()) if not ml_metricas.empty else 0

    dataset_pill = (
        f"BASE COMPLETA • {fmt_int(total_inscritos)} INSCRIÇÕES (~6,88 GB)"
        if mode == "full"
        else f"AMOSTRA DE DESENVOLVIMENTO • {fmt_int(total_inscritos)} INSCRIÇÕES"
    )

    st.markdown(
        f"""
        <div class="hero-banner">
          <div class="hero-badge">PUC MINAS • PROCESSAMENTO DE DADOS MASSIVOS • {dataset_pill}</div>
          <div class="hero-title">Observatório ENEM 2020–2023: Abstenção, Desempenho e Risco Preditivo</div>
          <p class="hero-sub">
            Pipeline Lakehouse ponta a ponta (Bronze &rarr; Silver Iceberg &rarr; Gold Spark SQL &amp; MLlib) orquestrado pelo Apache Airflow.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # KPI Row
    k1, k2, k3, k4 = st.columns(4)
    delta_abs = float(r2023["PCT_AUSENTE_TOTAL"] - r2020["PCT_AUSENTE_TOTAL"])
    delta_media = float(r2023["MEDIA_GERAL"] - r2020["MEDIA_GERAL"])
    with k1:
        st.markdown(
            render_kpi(
                "Inscrições Processadas",
                fmt_int(total_inscritos),
                "4 edições harmonizadas (2020–2023)",
                accent="",
                delta_cls="muted",
            ),
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            render_kpi(
                "Abstenção Total — 2020 (Pico)",
                fmt_pct(float(r2020["PCT_AUSENTE_TOTAL"])),
                f"{fmt_int(r2020['TOTAL_AUSENTES_TOTAIS'])} ausentes nos 2 dias",
                accent="coral",
                delta_cls="warn",
            ),
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            render_kpi(
                "Abstenção Total — 2023",
                fmt_pct(float(r2023["PCT_AUSENTE_TOTAL"])),
                f"{delta_abs:+.2f} p.p. vs. 2020 • Média {fmt_dec(float(r2023['MEDIA_GERAL']))} ({delta_media:+.1f} pts)".replace(".", ","),
                accent="teal",
            ),
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            render_kpi(
                "Melhor AUC-ROC (Spark MLlib)",
                fmt_dec(best_auc, 4),
                f"Teste temporal 2023 ({fmt_int(test_rows_ml)} inscritos)",
                accent="amber",
                delta_cls="muted",
            ),
            unsafe_allow_html=True,
        )

    st.write("")

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "📈 1. Panorama 2020–2023",
            "⚖️ 2. Desigualdades",
            "🗺️ 3. Mapa Regional / UF",
            "🤖 4. Modelo Preditivo (MLlib)",
            "🏗️ 5. Arquitetura & Engenharia",
        ]
    )

    # ==================== TAB 1: PANORAMA ====================
    with tab1:
        st.markdown(
            f"""
            <div class="insight-box">
              <strong>Síntese da Evolução (Ruptura &rarr; Retomada):</strong> Em <strong>2020</strong> (aplicado em jan/2021),
              a abstenção total atingiu <strong>{fmt_pct(float(r2020['PCT_AUSENTE_TOTAL']))}</strong> ({fmt_pct(float(r2020['PCT_AUSENTE_QUALQUER']))} em &ge;1 dia).
              Em <strong>2022–2023</strong>, a abstenção estabilizou em torno de <strong>{fmt_pct(float(r2023['PCT_AUSENTE_TOTAL']))}</strong>
              e a média de Redação avançou <strong>+{fmt_dec(float(r2023['MEDIA_REDACAO'] - r2020['MEDIA_REDACAO']), 1)} pontos</strong>.
            </div>
            """,
            unsafe_allow_html=True,
        )

        col1, col2 = st.columns(2)
        with col1:
            fig_combo = make_subplots(specs=[[{"secondary_y": True}]])
            fig_combo.add_vrect(
                x0=2019.55, x1=2021.48, fillcolor="#FEF2F2", opacity=0.55, layer="below", line_width=0,
                annotation_text="Ruptura (2020–2021)", annotation_position="top left",
                annotation_font=dict(size=11, color="#991B1B"),
            )
            fig_combo.add_vrect(
                x0=2021.52, x1=2023.45, fillcolor="#F0FDF4", opacity=0.55, layer="below", line_width=0,
                annotation_text="Retomada (2022–2023)", annotation_position="top right",
                annotation_font=dict(size=11, color="#065F46"),
            )
            fig_combo.add_trace(
                go.Bar(
                    x=resumo["NU_ANO"],
                    y=resumo["TOTAL_INSCRITOS"] / 1_000_000 if mode == "full" else resumo["TOTAL_INSCRITOS"],
                    name="Inscritos (M)" if mode == "full" else "Inscritos",
                    marker_color="#CBD5E1",
                    opacity=0.85,
                ),
                secondary_y=False,
            )
            fig_combo.add_trace(
                go.Scatter(
                    x=resumo["NU_ANO"],
                    y=resumo["PCT_AUSENTE_TOTAL"],
                    name="Ausente Total (%)",
                    mode="lines+markers+text",
                    text=[f"{v:.1f}%" for v in resumo["PCT_AUSENTE_TOTAL"]],
                    textposition="bottom center",
                    line=dict(color=CORAL, width=3),
                    marker=dict(size=9),
                ),
                secondary_y=True,
            )
            fig_combo.add_trace(
                go.Scatter(
                    x=resumo["NU_ANO"],
                    y=resumo["PCT_AUSENTE_QUALQUER"],
                    name="Ausente ≥ 1 Dia (%)",
                    mode="lines+markers+text",
                    text=[f"{v:.1f}%" for v in resumo["PCT_AUSENTE_QUALQUER"]],
                    textposition="top center",
                    line=dict(color=AMBER, width=2.5, dash="dot"),
                    marker=dict(size=8),
                ),
                secondary_y=True,
            )
            fig_combo.update_layout(title="Volume de Inscritos e Taxa de Abstenção (2020–2023)")
            fig_combo.update_xaxes(dtick=1, title="Edição")
            fig_combo.update_yaxes(title_text="Inscritos (milhões)" if mode == "full" else "Inscritos", secondary_y=False)
            fig_combo.update_yaxes(title_text="Abstenção (%)", range=[0, 68], secondary_y=True, showgrid=False)
            st.plotly_chart(style_fig(fig_combo, height=430), width="stretch")

        with col2:
            area_map = {
                "MEDIA_REDACAO": ("Redação", NAVY),
                "MEDIA_MT": ("Matemática", TEAL),
                "MEDIA_CH": ("Ciências Humanas", BLUE),
                "MEDIA_LC": ("Linguagens", AMBER),
                "MEDIA_CN": ("Ciências da Natureza", CORAL),
            }
            fig_notas = go.Figure()
            for col_name, (label, color) in area_map.items():
                fig_notas.add_trace(
                    go.Scatter(
                        x=resumo["NU_ANO"],
                        y=resumo[col_name],
                        name=label,
                        mode="lines+markers+text" if col_name in ("MEDIA_REDACAO", "MEDIA_CN") else "lines+markers",
                        text=[f"{v:.0f}" for v in resumo[col_name]] if col_name in ("MEDIA_REDACAO", "MEDIA_CN") else None,
                        textposition="top center" if col_name == "MEDIA_REDACAO" else "bottom center",
                        line=dict(color=color, width=3 if col_name == "MEDIA_REDACAO" else 2.2),
                        marker=dict(size=8),
                    )
                )
            fig_notas.update_layout(
                title="Evolução das Notas Médias por Área (Apenas Presentes)",
                yaxis=dict(title="Nota Média", range=[460, 650]),
                xaxis=dict(dtick=1, title="Edição"),
            )
            st.plotly_chart(style_fig(fig_notas, height=430), width="stretch")

        with st.expander("📋 Ver tabela consolidada anual (camada Gold — resumo_anual)"):
            st.dataframe(resumo, width="stretch", hide_index=True)

    # ==================== TAB 2: DESIGUALDADES ====================
    with tab2:
        ctrl1, ctrl2, ctrl3 = st.columns([1.2, 1.4, 2.4])
        anos = sorted(renda_df["NU_ANO"].unique())
        ano_sel = ctrl1.selectbox("Edição em foco", anos, index=len(anos) - 1)
        metrica_perfil = ctrl2.radio(
            "Métrica em Cor/Raça e Sexo",
            options=["PCT_AUSENTE_TOTAL", "MEDIA_GERAL", "MEDIA_REDACAO"],
            format_func=lambda m: {
                "PCT_AUSENTE_TOTAL": "Abstenção Total (%)",
                "MEDIA_GERAL": "Média Geral",
                "MEDIA_REDACAO": "Redação",
            }[m],
            horizontal=True,
        )

        renda_ano = renda_df[
            (renda_df["NU_ANO"] == ano_sel) & (renda_df["DS_FAIXA_RENDA_SM"] != "NAO INFORMADO")
        ].sort_values("ORDEM_RENDA")

        if not renda_ano.empty:
            low_inc = renda_ano.iloc[0]
            high_inc = renda_ano.iloc[-1]
            st.markdown(
                f"""
                <div class="insight-box">
                  <strong>Gap Socioeconômico ({ano_sel}):</strong> Candidatos em <strong>{low_inc['DS_FAIXA_RENDA_SM']}</strong>
                  registraram <strong>{fmt_pct(float(low_inc['PCT_AUSENTE_TOTAL']))}</strong> de abstenção e média <strong>{fmt_dec(float(low_inc['MEDIA_GERAL']))}</strong>,
                  contra <strong>{fmt_pct(float(high_inc['PCT_AUSENTE_TOTAL']))}</strong> e <strong>{fmt_dec(float(high_inc['MEDIA_GERAL']))}</strong> em
                  <strong>{high_inc['DS_FAIXA_RENDA_SM']}</strong> — uma diferença de <strong>+{fmt_dec(float(high_inc['MEDIA_GERAL'] - low_inc['MEDIA_GERAL']), 1)} pontos</strong> na média geral
                  e <strong>+{fmt_dec(float(high_inc['MEDIA_REDACAO'] - low_inc['MEDIA_REDACAO']), 1)} pontos</strong> na Redação.
                </div>
                """,
                unsafe_allow_html=True,
            )

        r1, r2 = st.columns(2)
        with r1:
            renda_cmp = renda_df[
                renda_df["NU_ANO"].isin([2020, ano_sel])
                & (renda_df["DS_FAIXA_RENDA_SM"] != "NAO INFORMADO")
            ].sort_values(["ORDEM_RENDA", "NU_ANO"])
            renda_cmp["EDICAO"] = renda_cmp["NU_ANO"].astype(str)
            fig_r_abs = px.bar(
                renda_cmp,
                x="DS_FAIXA_RENDA_SM",
                y="PCT_AUSENTE_TOTAL",
                color="EDICAO",
                barmode="group",
                text_auto=".1f",
                color_discrete_map={"2020": "#94A3B8", str(ano_sel): NAVY},
                title=f"Abstenção Total (%) por Faixa de Renda (2020 vs. {ano_sel})",
                labels={"DS_FAIXA_RENDA_SM": "Faixa de Renda (SM)", "PCT_AUSENTE_TOTAL": "Abstenção (%)"},
            )
            fig_r_abs.update_traces(texttemplate="%{y:.1f}%", textposition="outside")
            fig_r_abs.update_yaxes(range=[0, 70])
            st.plotly_chart(style_fig(fig_r_abs, height=400), width="stretch")

        with r2:
            fig_r_nota = go.Figure()
            fig_r_nota.add_trace(
                go.Bar(
                    x=renda_ano["DS_FAIXA_RENDA_SM"],
                    y=renda_ano["MEDIA_GERAL"],
                    name="Média Geral",
                    marker_color=TEAL,
                    text=[f"{v:.0f}" for v in renda_ano["MEDIA_GERAL"]],
                    textposition="outside",
                )
            )
            fig_r_nota.add_trace(
                go.Bar(
                    x=renda_ano["DS_FAIXA_RENDA_SM"],
                    y=renda_ano["MEDIA_REDACAO"],
                    name="Redação",
                    marker_color=NAVY,
                    text=[f"{v:.0f}" for v in renda_ano["MEDIA_REDACAO"]],
                    textposition="outside",
                )
            )
            fig_r_nota.update_layout(
                barmode="group",
                title=f"Desempenho Médio por Faixa de Renda Harmonizada ({ano_sel})",
                xaxis_title="Faixa de Renda (SM)",
                yaxis=dict(title="Nota Média", range=[0, 880]),
            )
            st.plotly_chart(style_fig(fig_r_nota, height=400), width="stretch")

        p1, p2 = st.columns(2)
        with p1:
            perfil_ano = perfil_df[
                (perfil_df["NU_ANO"] == ano_sel) & (perfil_df["DS_COR_RACA"] != "NAO DECLARADO")
            ].copy()
            order_raca = (
                perfil_ano.groupby("DS_COR_RACA")[metrica_perfil]
                .mean()
                .sort_values(ascending=False)
                .index.tolist()
            )
            fig_perfil = px.bar(
                perfil_ano,
                x="DS_COR_RACA",
                y=metrica_perfil,
                color="DS_SEXO",
                barmode="group",
                category_orders={"DS_COR_RACA": order_raca},
                color_discrete_map={"FEMININO": TEAL, "MASCULINO": NAVY},
                title=f"Recorte por Cor/Raça e Sexo ({ano_sel})",
                labels={
                    "DS_COR_RACA": "Cor / Raça",
                    "PCT_AUSENTE_TOTAL": "Abstenção Total (%)",
                    "MEDIA_GERAL": "Média Geral",
                    "MEDIA_REDACAO": "Redação",
                },
            )
            fmt_tpl = "%{y:.1f}%" if metrica_perfil == "PCT_AUSENTE_TOTAL" else "%{y:.0f}"
            fig_perfil.update_traces(texttemplate=fmt_tpl, textposition="outside")
            st.plotly_chart(style_fig(fig_perfil, height=400), width="stretch")

        with p2:
            esc_raw = escola_df[
                (escola_df["NU_ANO"] == ano_sel) & (escola_df["DS_TIPO_ESCOLA"].isin(["PUBLICA", "PRIVADA", "NAO RESPONDEU"]))
            ].copy()
            # Media ponderada real por TOTAL_INSCRITOS
            esc_rows = []
            for tipo, grp in esc_raw.groupby("DS_TIPO_ESCOLA"):
                tot = grp["TOTAL_INSCRITOS"].sum()
                esc_rows.append(
                    {
                        "DS_TIPO_ESCOLA": tipo,
                        "TOTAL_INSCRITOS": tot,
                        "PCT_AUSENTE_TOTAL": (grp["PCT_AUSENTE_TOTAL"] * grp["TOTAL_INSCRITOS"]).sum() / tot,
                        "MEDIA_GERAL": (grp["MEDIA_GERAL"] * grp["TOTAL_INSCRITOS"]).sum() / tot,
                        "MEDIA_REDACAO": (grp["MEDIA_REDACAO"] * grp["TOTAL_INSCRITOS"]).sum() / tot,
                    }
                )
            esc_agg = pd.DataFrame(esc_rows).sort_values("MEDIA_GERAL", ascending=False)
            fig_esc = make_subplots(specs=[[{"secondary_y": True}]])
            fig_esc.add_trace(
                go.Bar(
                    x=esc_agg["DS_TIPO_ESCOLA"],
                    y=esc_agg["MEDIA_GERAL"],
                    name="Média Geral",
                    marker_color=NAVY,
                    text=[f"{v:.1f}" for v in esc_agg["MEDIA_GERAL"]],
                    textposition="outside",
                ),
                secondary_y=False,
            )
            fig_esc.add_trace(
                go.Scatter(
                    x=esc_agg["DS_TIPO_ESCOLA"],
                    y=esc_agg["PCT_AUSENTE_TOTAL"],
                    name="Abstenção Total (%)",
                    mode="lines+markers+text",
                    text=[f"{v:.1f}%" for v in esc_agg["PCT_AUSENTE_TOTAL"]],
                    textposition="top center",
                    line=dict(color=CORAL, width=3),
                    marker=dict(size=10),
                ),
                secondary_y=True,
            )
            fig_esc.update_layout(title=f"Rede Escolar: Média Geral vs. Abstenção ({ano_sel})")
            fig_esc.update_yaxes(title_text="Média Geral", range=[0, 730], secondary_y=False)
            fig_esc.update_yaxes(title_text="Abstenção (%)", range=[0, 45], secondary_y=True, showgrid=False)
            st.plotly_chart(style_fig(fig_esc, height=400), width="stretch")

    # ==================== TAB 3: REGIONAL / UF ====================
    with tab3:
        f1, f2 = st.columns([1, 2])
        ano_uf = f1.selectbox("Edição (UF)", anos, index=len(anos) - 1, key="ano_uf")
        regioes = ["TODAS"] + sorted(uf_df["DS_REGIAO_PROVA"].dropna().unique().tolist())
        reg_sel = f2.multiselect("Filtrar Regiões", regioes[1:], default=regioes[1:])

        uf_ano = uf_df[
            (uf_df["NU_ANO"] == ano_uf) & (uf_df["DS_REGIAO_PROVA"].isin(reg_sel))
        ].sort_values("PCT_AUSENTE_TOTAL", ascending=True)

        if not uf_ano.empty:
            worst = uf_ano.iloc[-1]
            best = uf_ano.iloc[0]
            st.markdown(
                f"""
                <div class="insight-box">
                  <strong>Desigualdade Territorial ({ano_sel if ano_uf == ano_sel else ano_uf}):</strong>
                  Maior abstenção em <strong>{worst['SG_UF_PROVA']} ({worst['DS_REGIAO_PROVA']})</strong> com
                  <strong>{fmt_pct(float(worst['PCT_AUSENTE_TOTAL']))}</strong>; menor em
                  <strong>{best['SG_UF_PROVA']} ({best['DS_REGIAO_PROVA']})</strong> com
                  <strong>{fmt_pct(float(best['PCT_AUSENTE_TOTAL']))}</strong>.
                </div>
                """,
                unsafe_allow_html=True,
            )

        u1, u2 = st.columns([1.15, 1])
        with u1:
            fig_uf = px.bar(
                uf_ano,
                x="PCT_AUSENTE_TOTAL",
                y="SG_UF_PROVA",
                color="DS_REGIAO_PROVA",
                orientation="h",
                color_discrete_map=REGION_COLORS,
                title=f"Ranking de Abstenção Total (%) por UF ({ano_uf})",
                labels={"PCT_AUSENTE_TOTAL": "Abstenção Total (%)", "SG_UF_PROVA": "UF"},
            )
            fig_uf.update_traces(texttemplate="%{x:.1f}%", textposition="outside")
            fig_uf.update_xaxes(range=[0, max(50, float(uf_ano["PCT_AUSENTE_TOTAL"].max()) + 8)] if not uf_ano.empty else [0, 50])
            st.plotly_chart(style_fig(fig_uf, height=580), width="stretch")

        with u2:
            fig_scatter = px.scatter(
                uf_ano,
                x="PCT_AUSENTE_TOTAL",
                y="MEDIA_GERAL",
                size="TOTAL_INSCRITOS",
                color="DS_REGIAO_PROVA",
                text="SG_UF_PROVA",
                color_discrete_map=REGION_COLORS,
                size_max=42,
                title=f"Relação Abstenção × Média Geral por UF ({ano_uf})",
                labels={
                    "PCT_AUSENTE_TOTAL": "Abstenção Total (%)",
                    "MEDIA_GERAL": "Média Geral",
                    "TOTAL_INSCRITOS": "Inscritos",
                },
            )
            fig_scatter.update_traces(textposition="top center", textfont=dict(size=10, color="#0F172A"))
            st.plotly_chart(style_fig(fig_scatter, height=580), width="stretch")

        with st.expander("📋 Ver tabela completa por UF"):
            st.dataframe(
                uf_ano.sort_values("PCT_AUSENTE_TOTAL", ascending=False),
                width="stretch",
                hide_index=True,
            )

    # ==================== TAB 4: SPARK MLLIB ====================
    with tab4:
        st.markdown(
            f"""
            <div class="insight-box">
              <strong>Modelagem Distribuída Anti-Leakage (Spark MLlib):</strong>
              Split temporal estrito com treino em <strong>2020–2022</strong> e avaliação em
              <strong>100% dos {fmt_int(test_rows_ml)} inscritos de 2023</strong>, usando exclusivamente
              <strong>18 atributos prévios à prova</strong> (perfil, escolaridade, local e questionário socioeconômico).
              Nenhuma nota ou status de prova entra no modelo.
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Comparacao grafica dos modelos
        m_top1, m_top2 = st.columns([1.2, 1])
        with m_top1:
            metric_cols = ["AUC_ROC", "AUC_PR", "ACCURACY", "PRECISION", "RECALL", "F1_SCORE"]
            melted = ml_metricas.melt(
                id_vars=["MODELO"], value_vars=metric_cols, var_name="METRICA", value_name="VALOR"
            )
            fig_m = px.bar(
                melted,
                x="METRICA",
                y="VALOR",
                color="MODELO",
                barmode="group",
                color_discrete_map={"LOGISTIC_REGRESSION": NAVY, "RANDOM_FOREST": TEAL},
                title="Comparação de Desempenho no Teste Temporal (2023)",
                labels={"METRICA": "Métrica", "VALOR": "Score (0 a 1)"},
            )
            fig_m.update_traces(texttemplate="%{y:.3f}", textposition="outside")
            fig_m.update_yaxes(range=[0, 0.85])
            st.plotly_chart(style_fig(fig_m, height=370), width="stretch")

        with m_top2:
            modelo_cm = st.selectbox(
                "Matriz de Confusão (Teste 2023)",
                options=ml_metricas["MODELO"].tolist(),
            )
            row_cm = ml_metricas[ml_metricas["MODELO"] == modelo_cm].iloc[0]
            cm_z = [[int(row_cm["TN"]), int(row_cm["FP"])], [int(row_cm["FN"]), int(row_cm["TP"])]]
            cm_text = [
                [f"TN<br>{fmt_int(row_cm['TN'])}", f"FP<br>{fmt_int(row_cm['FP'])}"],
                [f"FN<br>{fmt_int(row_cm['FN'])}", f"TP<br>{fmt_int(row_cm['TP'])}"],
            ]
            fig_cm = go.Figure(
                data=go.Heatmap(
                    z=cm_z,
                    x=["Previsto: Presente (0)", "Previsto: Ausente (1)"],
                    y=["Real: Presente (0)", "Real: Ausente (1)"],
                    text=cm_text,
                    texttemplate="%{text}",
                    colorscale=[[0, "#EEF4F8"], [1, "#12284C"]],
                    showscale=False,
                )
            )
            fig_cm.update_layout(title=f"Matriz de Confusão — {modelo_cm}")
            st.plotly_chart(style_fig(fig_cm, height=315, legend_top=False), width="stretch")

        m_bot1, m_bot2 = st.columns([1.15, 1])
        with m_bot1:
            top_fi = ml_fi.head(10).sort_values("IMPORTANCIA_PCT", ascending=True).copy()
            top_fi["GRUPO"] = top_fi["FEATURE"].apply(
                lambda f: "TRAJETORIA / IDADE"
                if f in {"TP_FAIXA_ETARIA", "DS_ST_CONCLUSAO", "DS_TEMPO_CONCLUSAO", "DS_TIPO_ESCOLA", "IN_TREINEIRO"}
                else "SOCIOECONOMICO / PERFIL"
            )
            fig_fi = px.bar(
                top_fi,
                x="IMPORTANCIA_PCT",
                y="DESCRICAO_FEATURE",
                color="GRUPO",
                orientation="h",
                color_discrete_map={"TRAJETORIA / IDADE": NAVY, "SOCIOECONOMICO / PERFIL": TEAL},
                title="Top 10 Fatores de Risco de Abstenção (Random Forest)",
                labels={"IMPORTANCIA_PCT": "Importância (%)", "DESCRICAO_FEATURE": ""},
            )
            fig_fi.update_traces(texttemplate="%{x:.1f}%", textposition="outside")
            fig_fi.update_xaxes(range=[0, float(top_fi["IMPORTANCIA_PCT"].max()) * 1.18])
            st.plotly_chart(style_fig(fig_fi, height=430), width="stretch")

        with m_bot2:
            fig_cal = px.scatter(
                ml_uf,
                x="RISCO_MEDIO_PREVISTO_PCT",
                y="TAXA_REAL_AUSENCIA_PCT",
                size="TOTAL_INSCRITOS_TESTE",
                color="DS_REGIAO_PROVA",
                text="SG_UF_PROVA",
                color_discrete_map=REGION_COLORS,
                size_max=34,
                title="Risco Médio Previsto vs. Taxa Real por UF (2023)",
                labels={
                    "RISCO_MEDIO_PREVISTO_PCT": "Risco Médio Previsto (%)",
                    "TAXA_REAL_AUSENCIA_PCT": "Taxa Real de Abstenção (%)",
                },
            )
            fig_cal.update_traces(textposition="top center", textfont=dict(size=10))
            st.plotly_chart(style_fig(fig_cal, height=430), width="stretch")

    # ==================== TAB 5: ARQUITETURA & ENGENHARIA ====================
    with tab5:
        st.markdown(
            """
            <div class="insight-box">
              <strong>Engenharia de Dados Massivos:</strong> Toda a infraestrutura roda em containers Docker nomeados
              (<code>enem-postgres</code>, <code>enem-minio</code>, <code>enem-spark-master</code>, <code>enem-spark-worker</code>,
              <code>enem-airflow</code> e <code>enem-streamlit</code>), com <strong>53 testes automatizados</strong> em <code>pytest</code>.
            </div>
            """,
            unsafe_allow_html=True,
        )
        a1, a2 = st.columns(2)
        with a1:
            st.markdown("#### Camadas do Lakehouse Medalhão")
            st.dataframe(
                pd.DataFrame(
                    [
                        ("Bronze", "MinIO (S3)", "CSVs brutos (6,88 GB), dicionários e _manifest.json sem alterações."),
                        ("Silver", "Apache Iceberg + MinIO", "16,58M registros tipados, MAIÚSCULO sem acentos, Q006 em SM e particionado por NU_ANO."),
                        ("Gold Analytics", "Spark SQL → Iceberg", "5 tabelas agregadas (anual, UF, renda, perfil e trajetória escolar)."),
                        ("Gold MLlib", "Spark MLlib → Iceberg", "Logistic Regression & Random Forest anti-leakage + Feature Importance."),
                        ("Orquestração", "Airflow Standalone", "DAG enem_lakehouse_pipeline automatizando toda a esteira."),
                    ],
                    columns=["Camada", "Tecnologia", "Responsabilidade"],
                ),
                width="stretch",
                hide_index=True,
            )
        with a2:
            st.markdown("#### Principais Desafios Técnicos Resolvidos")
            st.dataframe(
                pd.DataFrame(
                    [
                        ("Harmonização 2020–2023", "Q006 em salários mínimos, deslocamento anual de TP_ANO_CONCLUIU e código 6 de raça/cor em 2023."),
                        ("TLS INEP (RNP ICPEdu)", "Suporte explícito a --ca-bundle e --no-verify-ssl coberto por teste de regressão."),
                        ("Python 3.11 vs. 3.8", "Spark Job Runner HTTP com allowlist fixa no Spark Master acionado pelo Airflow."),
                        ("OOM 137 em 16,58M linhas", "StringIndexer multi-coluna, sem .cache() em RAM e AUC via histograma de 1.000 bins no Spark SQL."),
                    ],
                    columns=["Desafio", "Solução Aplicada"],
                ),
                width="stretch",
                hide_index=True,
            )


if __name__ == "__main__":
    main()
