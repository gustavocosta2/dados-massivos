"""Observatorio ENEM 2020-2023 — Dashboard Analitico (Camada Gold)."""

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

# Paleta sobria (BI minimalista)
PRIMARY = "#1E293B"
ACCENT = "#2563EB"
TEAL = "#0D9488"
RISK = "#DC2626"
MUTED = "#CBD5E1"
TEXT_MUTED = "#64748B"

REGION_COLORS = {
    "NORTE": "#DC2626",
    "NORDESTE": "#EA580C",
    "CENTRO-OESTE": "#7C3AED",
    "SUDESTE": "#1E293B",
    "SUL": "#0D9488",
}

st.set_page_config(
    page_title="Observatorio ENEM 2020-2023",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
  .block-container {
    padding-top: 1.5rem;
    padding-bottom: 2.5rem;
    max-width: 1360px;
  }
  header[data-testid="stHeader"] {
    background: transparent;
  }
  .page-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    border-bottom: 1px solid #E2E8F0;
    padding-bottom: 0.75rem;
    margin-bottom: 1.25rem;
  }
  .page-title {
    font-size: 1.5rem;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.02em;
    margin: 0;
  }
  .page-meta {
    font-size: 0.84rem;
    color: #64748B;
    margin: 0;
  }
  .kpi-card {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 0.95rem 1.1rem;
  }
  .kpi-label {
    font-size: 0.75rem;
    font-weight: 500;
    color: #64748B;
    margin-bottom: 0.35rem;
  }
  .kpi-value {
    font-size: 1.65rem;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.02em;
    line-height: 1.15;
  }
  .kpi-sub {
    font-size: 0.78rem;
    color: #64748B;
    margin-top: 0.3rem;
  }
  .kpi-sub.pos { color: #0D9488; font-weight: 500; }
  .kpi-sub.neg { color: #DC2626; font-weight: 500; }
  .stTabs [data-baseweb="tab-list"] {
    gap: 1.5rem;
    border-bottom: 1px solid #E2E8F0;
    background: transparent;
  }
  .stTabs [data-baseweb="tab"] {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 0.6rem 0.1rem;
    font-size: 0.9rem;
    font-weight: 500;
    color: #64748B;
  }
  .stTabs [aria-selected="true"] {
    background: transparent !important;
    color: #0F172A !important;
    border-bottom: 2px solid #0F172A !important;
    font-weight: 600;
  }
  div[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #E5E7EB;
  }
</style>
"""


def fmt_int(value: int | float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def fmt_pct(value: float) -> str:
    return f"{value:.2f}%".replace(".", ",")


def fmt_dec(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def kpi_html(label: str, value: str, sub: str, tone: str = "") -> str:
    return f"""
    <div class="kpi-card">
      <div class="kpi-label">{label}</div>
      <div class="kpi-value">{value}</div>
      <div class="kpi-sub {tone}">{sub}</div>
    </div>
    """


def clean_fig(fig: go.Figure, height: int = 380, show_legend: bool = True) -> go.Figure:
    """Layout minimalista de BI sem poluicao visual."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=16, r=16, t=48, b=32),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(
            family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
            size=12,
            color="#334155",
        ),
        title=dict(font=dict(size=14, color="#0F172A"), x=0.0, xanchor="left"),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            title_text="",
            font=dict(size=11),
        ),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#FFFFFF", font_size=12),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E2E8F0", tickfont=dict(size=11))
    fig.update_yaxes(gridcolor="#F1F5F9", zeroline=False, tickfont=dict(size=11))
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
        st.error("Camada Gold vazia em s3://gold/dashboard/.")
        return

    with st.sidebar:
        st.markdown("#### Filtros")
        mode = st.selectbox(
            "Base",
            options=available_modes,
            format_func=lambda m: "Completa (16,58M)" if m == "full" else "Amostra (200k)",
        )
        tables = fetch_all_tables(mode)
        anos = sorted(tables["resumo_anual"]["NU_ANO"].unique().tolist())
        ano_sel = st.selectbox("Edição (recortes)", options=anos, index=len(anos) - 1)
        regioes_disp = sorted(tables["abstencao_uf_ano"]["DS_REGIAO_PROVA"].dropna().unique().tolist())
        reg_sel = st.multiselect("Regiões (UF)", options=regioes_disp, default=regioes_disp)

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

    st.markdown(
        f"""
        <div class="page-header">
          <h1 class="page-title">ENEM 2020–2023</h1>
          <span class="page-meta">{fmt_int(total_inscritos)} inscrições &middot; Camada Gold (Apache Iceberg)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    delta_abs = float(r2023["PCT_AUSENTE_TOTAL"] - r2020["PCT_AUSENTE_TOTAL"])
    delta_med = float(r2023["MEDIA_GERAL"] - r2020["MEDIA_GERAL"])
    with k1:
        st.markdown(kpi_html("Total de inscrições", fmt_int(total_inscritos), "2020–2023"), unsafe_allow_html=True)
    with k2:
        st.markdown(
            kpi_html("Abstenção total (2020)", fmt_pct(float(r2020["PCT_AUSENTE_TOTAL"])), f"{fmt_int(r2020['TOTAL_AUSENTES_TOTAIS'])} ausentes", "neg"),
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            kpi_html("Abstenção total (2023)", fmt_pct(float(r2023["PCT_AUSENTE_TOTAL"])), f"{delta_abs:+.2f} p.p. vs. 2020".replace(".", ","), "pos"),
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            kpi_html(
                "Média geral (2023) / AUC-ROC",
                f"{fmt_dec(float(r2023['MEDIA_GERAL']))}  ·  {fmt_dec(best_auc, 3)}",
                f"{delta_med:+.1f} pts vs. 2020 | MLlib ({fmt_int(test_rows_ml)} teste)".replace(".", ","),
            ),
            unsafe_allow_html=True,
        )

    st.write("")

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Visão Geral", "Desigualdades", "Regional (UF)", "Modelo Preditivo"]
    )

    # -------------------- TAB 1: VISAO GERAL --------------------
    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            fig_combo = make_subplots(specs=[[{"secondary_y": True}]])
            fig_combo.add_trace(
                go.Bar(
                    x=resumo["NU_ANO"],
                    y=resumo["TOTAL_INSCRITOS"] / 1_000_000 if mode == "full" else resumo["TOTAL_INSCRITOS"],
                    name="Inscritos (M)" if mode == "full" else "Inscritos",
                    marker_color="#E2E8F0",
                    hovertemplate="Edição %{x}<br>Inscritos: %{y:.2f}M<extra></extra>"
                    if mode == "full"
                    else "Edição %{x}<br>Inscritos: %{y:,}<extra></extra>",
                ),
                secondary_y=False,
            )
            fig_combo.add_trace(
                go.Scatter(
                    x=resumo["NU_ANO"],
                    y=resumo["PCT_AUSENTE_TOTAL"],
                    name="Ausente total (%)",
                    mode="lines+markers+text",
                    text=[f"{v:.1f}%" for v in resumo["PCT_AUSENTE_TOTAL"]],
                    textposition="bottom center",
                    line=dict(color=RISK, width=2.5),
                    marker=dict(size=7),
                ),
                secondary_y=True,
            )
            fig_combo.add_trace(
                go.Scatter(
                    x=resumo["NU_ANO"],
                    y=resumo["PCT_AUSENTE_QUALQUER"],
                    name="Ausente ≥ 1 dia (%)",
                    mode="lines+markers",
                    line=dict(color=TEXT_MUTED, width=2, dash="dot"),
                    marker=dict(size=6),
                ),
                secondary_y=True,
            )
            fig_combo.update_layout(title="Inscritos e taxa de abstenção")
            fig_combo.update_xaxes(dtick=1)
            fig_combo.update_yaxes(title_text="Milhões" if mode == "full" else "Inscritos", secondary_y=False)
            fig_combo.update_yaxes(title_text="%", range=[0, 65], secondary_y=True, showgrid=False)
            st.plotly_chart(clean_fig(fig_combo, height=390), width="stretch")

        with c2:
            areas = [
                ("MEDIA_REDACAO", "Redação", PRIMARY, 2.8),
                ("MEDIA_MT", "Matemática", ACCENT, 2.0),
                ("MEDIA_CH", "Humanas", TEAL, 2.0),
                ("MEDIA_LC", "Linguagens", "#64748B", 1.8),
                ("MEDIA_CN", "Natureza", "#94A3B8", 1.8),
            ]
            fig_notas = go.Figure()
            for col, label, color, width in areas:
                fig_notas.add_trace(
                    go.Scatter(
                        x=resumo["NU_ANO"],
                        y=resumo[col],
                        name=label,
                        mode="lines+markers",
                        line=dict(color=color, width=width),
                        marker=dict(size=6),
                    )
                )
            fig_notas.update_layout(
                title="Média das notas por área (presentes)",
                xaxis=dict(dtick=1),
                yaxis=dict(range=[470, 640]),
            )
            st.plotly_chart(clean_fig(fig_notas, height=390), width="stretch")

        with st.expander("Tabela anual"):
            st.dataframe(resumo, width="stretch", hide_index=True)

    # -------------------- TAB 2: DESIGUALDADES --------------------
    with tab2:
        renda_ano = renda_df[
            (renda_df["NU_ANO"] == ano_sel) & (renda_df["DS_FAIXA_RENDA_SM"] != "NAO INFORMADO")
        ].sort_values("ORDEM_RENDA")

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
                color_discrete_map={"2020": MUTED, str(ano_sel): PRIMARY},
                title=f"Abstenção por faixa de renda (2020 vs. {ano_sel})",
                labels={"DS_FAIXA_RENDA_SM": "", "PCT_AUSENTE_TOTAL": "%"},
            )
            fig_r_abs.update_traces(texttemplate="%{y:.1f}%", textposition="outside", textfont_size=10)
            fig_r_abs.update_yaxes(range=[0, 70])
            st.plotly_chart(clean_fig(fig_r_abs, height=370), width="stretch")

        with r2:
            fig_r_nota = go.Figure()
            fig_r_nota.add_trace(
                go.Bar(
                    x=renda_ano["DS_FAIXA_RENDA_SM"],
                    y=renda_ano["MEDIA_GERAL"],
                    name="Média geral",
                    marker_color=ACCENT,
                    text=[f"{v:.0f}" for v in renda_ano["MEDIA_GERAL"]],
                    textposition="outside",
                    textfont=dict(size=10),
                )
            )
            fig_r_nota.add_trace(
                go.Bar(
                    x=renda_ano["DS_FAIXA_RENDA_SM"],
                    y=renda_ano["MEDIA_REDACAO"],
                    name="Redação",
                    marker_color=PRIMARY,
                    text=[f"{v:.0f}" for v in renda_ano["MEDIA_REDACAO"]],
                    textposition="outside",
                    textfont=dict(size=10),
                )
            )
            fig_r_nota.update_layout(
                barmode="group",
                title=f"Notas médias por faixa de renda ({ano_sel})",
                yaxis=dict(range=[0, 860]),
            )
            st.plotly_chart(clean_fig(fig_r_nota, height=370), width="stretch")

        p1, p2 = st.columns(2)
        with p1:
            metrica = st.segmented_control(
                "Métrica",
                options=["PCT_AUSENTE_TOTAL", "MEDIA_GERAL", "MEDIA_REDACAO"],
                default="PCT_AUSENTE_TOTAL",
                format_func=lambda m: {
                    "PCT_AUSENTE_TOTAL": "Abstenção (%)",
                    "MEDIA_GERAL": "Média geral",
                    "MEDIA_REDACAO": "Redação",
                }[m],
                label_visibility="collapsed",
            ) or "PCT_AUSENTE_TOTAL"
            perfil_ano = perfil_df[
                (perfil_df["NU_ANO"] == ano_sel) & (perfil_df["DS_COR_RACA"] != "NAO DECLARADO")
            ]
            order_raca = (
                perfil_ano.groupby("DS_COR_RACA")[metrica].mean().sort_values(ascending=False).index.tolist()
            )
            fig_p = px.bar(
                perfil_ano,
                x="DS_COR_RACA",
                y=metrica,
                color="DS_SEXO",
                barmode="group",
                category_orders={"DS_COR_RACA": order_raca},
                color_discrete_map={"FEMININO": TEAL, "MASCULINO": PRIMARY},
                title=f"Cor/raça e sexo ({ano_sel})",
                labels={"DS_COR_RACA": "", metrica: ""},
            )
            st.plotly_chart(clean_fig(fig_p, height=340), width="stretch")

        with p2:
            esc_raw = escola_df[
                (escola_df["NU_ANO"] == ano_sel)
                & (escola_df["DS_TIPO_ESCOLA"].isin(["PUBLICA", "PRIVADA", "NAO RESPONDEU"]))
            ]
            esc_rows = []
            for tipo, grp in esc_raw.groupby("DS_TIPO_ESCOLA"):
                tot = grp["TOTAL_INSCRITOS"].sum()
                esc_rows.append(
                    {
                        "DS_TIPO_ESCOLA": tipo,
                        "PCT_AUSENTE_TOTAL": (grp["PCT_AUSENTE_TOTAL"] * grp["TOTAL_INSCRITOS"]).sum() / tot,
                        "MEDIA_GERAL": (grp["MEDIA_GERAL"] * grp["TOTAL_INSCRITOS"]).sum() / tot,
                    }
                )
            esc_agg = pd.DataFrame(esc_rows).sort_values("MEDIA_GERAL", ascending=False)
            fig_esc = make_subplots(specs=[[{"secondary_y": True}]])
            fig_esc.add_trace(
                go.Bar(
                    x=esc_agg["DS_TIPO_ESCOLA"],
                    y=esc_agg["MEDIA_GERAL"],
                    name="Média geral",
                    marker_color=PRIMARY,
                    text=[f"{v:.0f}" for v in esc_agg["MEDIA_GERAL"]],
                    textposition="outside",
                    textfont=dict(size=10),
                ),
                secondary_y=False,
            )
            fig_esc.add_trace(
                go.Scatter(
                    x=esc_agg["DS_TIPO_ESCOLA"],
                    y=esc_agg["PCT_AUSENTE_TOTAL"],
                    name="Abstenção (%)",
                    mode="lines+markers+text",
                    text=[f"{v:.1f}%" for v in esc_agg["PCT_AUSENTE_TOTAL"]],
                    textposition="top center",
                    line=dict(color=RISK, width=2.5),
                    marker=dict(size=8),
                ),
                secondary_y=True,
            )
            fig_esc.update_layout(title=f"Tipo de escola: nota vs. abstenção ({ano_sel})")
            fig_esc.update_yaxes(range=[0, 720], secondary_y=False)
            fig_esc.update_yaxes(range=[0, 42], secondary_y=True, showgrid=False)
            st.plotly_chart(clean_fig(fig_esc, height=385), width="stretch")

    # -------------------- TAB 3: REGIONAL (UF) --------------------
    with tab3:
        uf_ano = uf_df[
            (uf_df["NU_ANO"] == ano_sel) & (uf_df["DS_REGIAO_PROVA"].isin(reg_sel))
        ].sort_values("PCT_AUSENTE_TOTAL", ascending=True)

        u1, u2 = st.columns([1.1, 1])
        with u1:
            fig_uf = px.bar(
                uf_ano,
                x="PCT_AUSENTE_TOTAL",
                y="SG_UF_PROVA",
                color="DS_REGIAO_PROVA",
                orientation="h",
                color_discrete_map=REGION_COLORS,
                title=f"Abstenção total por UF ({ano_sel})",
                labels={"PCT_AUSENTE_TOTAL": "%", "SG_UF_PROVA": ""},
            )
            fig_uf.update_traces(texttemplate="%{x:.1f}%", textposition="outside", textfont_size=10)
            if not uf_ano.empty:
                fig_uf.update_xaxes(range=[0, float(uf_ano["PCT_AUSENTE_TOTAL"].max()) + 7])
            st.plotly_chart(clean_fig(fig_uf, height=560), width="stretch")

        with u2:
            fig_sc = px.scatter(
                uf_ano,
                x="PCT_AUSENTE_TOTAL",
                y="MEDIA_GERAL",
                size="TOTAL_INSCRITOS",
                color="DS_REGIAO_PROVA",
                text="SG_UF_PROVA",
                color_discrete_map=REGION_COLORS,
                size_max=36,
                title=f"Abstenção × Média geral por UF ({ano_sel})",
                labels={"PCT_AUSENTE_TOTAL": "Abstenção (%)", "MEDIA_GERAL": "Média geral"},
            )
            fig_sc.update_traces(textposition="top center", textfont=dict(size=10, color="#334155"))
            st.plotly_chart(clean_fig(fig_sc, height=560), width="stretch")

        with st.expander("Tabela por UF"):
            st.dataframe(
                uf_ano.sort_values("PCT_AUSENTE_TOTAL", ascending=False),
                width="stretch",
                hide_index=True,
            )

    # -------------------- TAB 4: MODELO PREDITIVO --------------------
    with tab4:
        m1, m2 = st.columns([1.25, 1])
        with m1:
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
                color_discrete_map={"LOGISTIC_REGRESSION": PRIMARY, "RANDOM_FOREST": ACCENT},
                title="Métricas no teste temporal (2023)",
                labels={"METRICA": "", "VALOR": ""},
            )
            fig_m.update_traces(texttemplate="%{y:.3f}", textposition="outside", textfont_size=10)
            fig_m.update_yaxes(range=[0, 0.85])
            st.plotly_chart(clean_fig(fig_m, height=360), width="stretch")

        with m2:
            modelo_sel = st.selectbox(
                "Matriz de confusão",
                options=ml_metricas["MODELO"].tolist(),
                label_visibility="collapsed",
            )
            row_cm = ml_metricas[ml_metricas["MODELO"] == modelo_sel].iloc[0]
            cm_z = [[int(row_cm["TN"]), int(row_cm["FP"])], [int(row_cm["FN"]), int(row_cm["TP"])]]
            cm_text = [
                [f"TN<br>{fmt_int(row_cm['TN'])}", f"FP<br>{fmt_int(row_cm['FP'])}"],
                [f"FN<br>{fmt_int(row_cm['FN'])}", f"TP<br>{fmt_int(row_cm['TP'])}"],
            ]
            fig_cm = go.Figure(
                data=go.Heatmap(
                    z=cm_z,
                    x=["Previsto: 0", "Previsto: 1"],
                    y=["Real: 0", "Real: 1"],
                    text=cm_text,
                    texttemplate="%{text}",
                    colorscale=[[0, "#F1F5F9"], [1, "#1E293B"]],
                    showscale=False,
                )
            )
            fig_cm.update_layout(title=f"Matriz de confusão — {modelo_sel}")
            st.plotly_chart(clean_fig(fig_cm, height=305, show_legend=False), width="stretch")

        b1, b2 = st.columns([1.15, 1])
        with b1:
            top_fi = ml_fi.head(10).sort_values("IMPORTANCIA_PCT", ascending=True)
            fig_fi = px.bar(
                top_fi,
                x="IMPORTANCIA_PCT",
                y="DESCRICAO_FEATURE",
                orientation="h",
                color_discrete_sequence=[PRIMARY],
                title="Top 10 fatores de risco (Random Forest)",
                labels={"IMPORTANCIA_PCT": "%", "DESCRICAO_FEATURE": ""},
            )
            fig_fi.update_traces(texttemplate="%{x:.1f}%", textposition="outside", textfont_size=10)
            fig_fi.update_xaxes(range=[0, float(top_fi["IMPORTANCIA_PCT"].max()) * 1.18])
            st.plotly_chart(clean_fig(fig_fi, height=400, show_legend=False), width="stretch")

        with b2:
            fig_cal = px.scatter(
                ml_uf,
                x="RISCO_MEDIO_PREVISTO_PCT",
                y="TAXA_REAL_AUSENCIA_PCT",
                size="TOTAL_INSCRITOS_TESTE",
                color="DS_REGIAO_PROVA",
                text="SG_UF_PROVA",
                color_discrete_map=REGION_COLORS,
                size_max=30,
                title="Risco previsto vs. taxa real por UF (2023)",
                labels={"RISCO_MEDIO_PREVISTO_PCT": "Previsto (%)", "TAXA_REAL_AUSENCIA_PCT": "Real (%)"},
            )
            fig_cal.update_traces(textposition="top center", textfont=dict(size=10, color="#334155"))
            st.plotly_chart(clean_fig(fig_cal, height=400), width="stretch")


if __name__ == "__main__":
    main()
