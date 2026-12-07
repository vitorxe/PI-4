"""
Dashboard Interativo — Análise e Modelagem Linear das Exportações Brasileiras (2018–2024)
Projeto Integrador IV — Ciência de Dados e Inteligência Artificial (IESB)

Design & Paleta de Cores:
- Tema Executivo Comércio Exterior / Logística Marítima (WCAG AAA contraste > 14:1)
- Par Complementar Principal (Colorblind-Safe): Azul Marítimo (#0F4C81) × Terracota (#C84B31)
- Apoio Semântico: Verde-Petróleo (#0D7A5F), Âmbar (#B45309) e Ardósia Neutro (#64748B)

Execução local:
    streamlit run app/dashboard.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE_DIR = Path(__file__).resolve().parents[1]
MODELING_DIR = BASE_DIR / "data" / "processed" / "modeling"

if str(BASE_DIR / "src") not in sys.path:
    sys.path.insert(0, str(BASE_DIR / "src"))

st.set_page_config(
    page_title="Exportações Brasileiras (2018–2024) — Dashboard P2",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =============================================================================
# PALETA SEMÂNTICA COMEX (COMPLEMENTAR AZUL MARÍTIMO × TERRACOTA | WCAG AA/AAA)
# =============================================================================
COR_MARITIMO = "#0F4C81"     # Azul Marítimo Profundo (Primária / Pós-Pandemia / Observado)
COR_TERRACOTA = "#C84B31"    # Terracota Queimado (Complementar / Choque Pandemia)
COR_ARDOSIA = "#475569"      # Cinza-Ardósia (Linha de Base / Pré-Pandemia / Contrafactual)
COR_TEAL = "#0D7A5F"         # Verde-Petróleo Marítimo (Volume Físico / Básicos / Positivo)
COR_AMBAR = "#B45309"        # Âmbar Escuro (Preço Unitário / Semimanufaturados)
COR_INDIGO = "#3B5998"       # Azul Aço (Manufaturados / Comparativo secundário)

PALETA_REGIMES = {
    "Pre_Pandemia": COR_ARDOSIA,
    "Pandemia": COR_TERRACOTA,
    "Pos_Pandemia": COR_MARITIMO,
}

PALETA_FATOR = {
    "Básicos": COR_TEAL,
    "Semimanufaturados": COR_AMBAR,
    "Manufaturados": COR_MARITIMO,
}

# Escala divergente Colorblind-Safe (Terracota <-> Neutro <-> Verde-Petróleo)
ESCALA_DIVERGENTE_CVD = [
    [0.0, "#A6321C"],
    [0.25, "#E07A5F"],
    [0.5, "#F8FAFC"],
    [0.75, "#48A999"],
    [1.0, "#0A5C47"],
]

NOMES_MESES = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr", 5: "Mai", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}

# CSS de alto contraste (WCAG AAA) — texto branco em fundos azul-marítimo e escuro em fundos claros
st.markdown(
    f"""
    <style>
    .stApp {{
        background-color: #F4F6F9;
        color: #0F172A;
    }}
    .block-container {{
        padding-top: 1.5rem;
        padding-bottom: 2.2rem;
    }}
    /* Banner superior executivo — título e subtítulo 100% brancos */
    .comex-banner {{
        background: linear-gradient(135deg, #0B355B 0%, {COR_MARITIMO} 65%, #165E99 100%);
        padding: 1.35rem 1.7rem;
        border-radius: 12px;
        margin-bottom: 1.15rem;
        box-shadow: 0 4px 14px rgba(15, 76, 129, 0.16);
    }}
    .comex-banner .comex-title {{
        color: #FFFFFF !important;
        font-size: 1.60rem !important;
        line-height: 1.25 !important;
        margin: 0 0 0.40rem 0 !important;
        font-weight: 700 !important;
        letter-spacing: -0.01em;
    }}
    .comex-banner .comex-subtitle {{
        color: #F1F5F9 !important;
        font-size: 0.93rem !important;
        margin: 0 !important;
    }}
    /* Cards KPI com alto contraste (contraste > 14:1) e sem truncamento */
    div[data-testid="stMetric"] {{
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        border-left: 5px solid {COR_MARITIMO} !important;
        border-radius: 10px !important;
        padding: 14px 16px !important;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05) !important;
    }}
    div[data-testid="stMetric"] label,
    div[data-testid="stMetricLabel"] p {{
        color: #334155 !important;
        font-weight: 600 !important;
        font-size: 0.84rem !important;
        white-space: normal !important;
    }}
    div[data-testid="stMetricValue"],
    div[data-testid="stMetricValue"] > div {{
        color: #0F172A !important;
        font-weight: 700 !important;
        font-size: 1.50rem !important;
        line-height: 1.25 !important;
        white-space: nowrap !important;
    }}
    div[data-testid="stMetricDelta"],
    div[data-testid="stMetricDelta"] > div {{
        font-size: 0.80rem !important;
        font-weight: 600 !important;
    }}
    /* Abas limpas com destaque marítimo */
    button[data-baseweb="tab"] {{
        font-weight: 600 !important;
        color: #334155 !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: {COR_MARITIMO} !important;
        border-bottom-color: {COR_TERRACOTA} !important;
    }}
    /* Sidebar e tags (chips) do multiselect com letra BRANCA nítida */
    section[data-testid="stSidebar"] {{
        background-color: #E9EEF5 !important;
        border-right: 1px solid #CBD5E1;
    }}
    span[data-baseweb="tag"] {{
        background-color: {COR_MARITIMO} !important;
        color: #FFFFFF !important;
    }}
    span[data-baseweb="tag"] span,
    span[data-baseweb="tag"] svg {{
        color: #FFFFFF !important;
        fill: #FFFFFF !important;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


def estilizar_plotly(fig: go.Figure, height: int = 400) -> go.Figure:
    """Aplica padrão visual executivo (alto contraste, grade suave, fonte legível) a gráficos Plotly."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Segoe UI, Arial, sans-serif", color="#0F172A", size=12),
        title_font=dict(size=14, color="#0B355B"),
        legend=dict(
            bgcolor="rgba(255,255,255,0.92)",
            bordercolor="#CBD5E1",
            borderwidth=1,
            font=dict(color="#0F172A", size=11),
        ),
        margin=dict(l=45, r=25, t=55, b=45),
    )
    fig.update_xaxes(showgrid=True, gridcolor="#E2E8F0", linecolor="#94A3B8", tickfont=dict(color="#1E293B"))
    fig.update_yaxes(showgrid=True, gridcolor="#E2E8F0", linecolor="#94A3B8", tickfont=dict(color="#1E293B"))
    return fig


def fmt_br(valor: float, casas: int = 2) -> str:
    """Formata número no padrão brasileiro (ponto para milhar, vírgula para decimal)."""
    s = f"{valor:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pvalor(p: float) -> str:
    if pd.isna(p):
        return "—"
    if p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.4f}".replace(".", ",")


@st.cache_data(show_spinner="Carregando artefatos da modelagem...")
def carregar_dados() -> dict:
    if not (MODELING_DIR / "m1_resumos.parquet").exists():
        from modeling import executar_pipeline_modelagem
        executar_pipeline_modelagem(verbose=False)

    dados = {
        "nacional": pd.read_parquet(MODELING_DIR / "base_nacional.parquet"),
        "fator": pd.read_parquet(MODELING_DIR / "base_fator.parquet"),
        "sh2_meta": pd.read_parquet(MODELING_DIR / "base_sh2_meta.parquet"),
        "sh2_mensal": pd.read_parquet(MODELING_DIR / "base_sh2_mensal.parquet"),
        "uf_ano": pd.read_parquet(MODELING_DIR / "base_uf_ano.parquet"),
        "painel": pd.read_parquet(MODELING_DIR / "base_painel_resumo.parquet"),
        "m1_resumos": pd.read_parquet(MODELING_DIR / "m1_resumos.parquet"),
        "m1_coefs": pd.read_parquet(MODELING_DIR / "m1_coefs.parquet"),
        "m1_series": pd.read_parquet(MODELING_DIR / "m1_series.parquet"),
        "m2a_resumo": pd.read_parquet(MODELING_DIR / "m2a_resumo.parquet"),
        "m2a_coefs": pd.read_parquet(MODELING_DIR / "m2a_coefs.parquet"),
        "m2a_heat": pd.read_parquet(MODELING_DIR / "m2a_efeitos_bloco_fator.parquet"),
        "m2b_comp": pd.read_parquet(MODELING_DIR / "m2b_comparativo.parquet"),
        "m2b_tuning": pd.read_parquet(MODELING_DIR / "m2b_tuning.parquet"),
        "m2b_pred": pd.read_parquet(MODELING_DIR / "m2b_pred_test_2024.parquet"),
        "m2b_coefs": pd.read_parquet(MODELING_DIR / "m2b_coefs_pred.parquet"),
    }
    with open(MODELING_DIR / "m2b_meta.json", encoding="utf-8") as f:
        dados["m2b_meta"] = json.load(f)

    for k in ("nacional", "fator", "sh2_mensal", "painel", "m1_series", "m2b_pred"):
        dados[k]["DATA_REF"] = pd.to_datetime(dados[k]["DATA_REF"])
    return dados


dados = carregar_dados()

# =============================================================================
# BANNER EXECUTIVO E SIDEBAR (FILTROS GLOBAIS)
# =============================================================================
st.markdown(
    """
    <div class="comex-banner">
        <div class="comex-title">Exportações Brasileiras &amp; Impacto da COVID-19 (2018–2024)</div>
        <div class="comex-subtitle">Dashboard Analítico Interativo (P2 — IESB) • Microdados MDIC / Comex Stat (10,01 mi registros) •
        Modelos Lineares Multivariados (OLS HAC, WLS com Interações e Regressão Ridge L₂)</div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Filtros Globais (Panorama)")
    regimes_sel = st.multiselect(
        "Regime Pandêmico",
        options=["Pre_Pandemia", "Pandemia", "Pos_Pandemia"],
        default=["Pre_Pandemia", "Pandemia", "Pos_Pandemia"],
    )
    fatores_sel = st.multiselect(
        "Fator Agregado",
        options=["Básicos", "Semimanufaturados", "Manufaturados"],
        default=["Básicos", "Semimanufaturados", "Manufaturados"],
    )
    blocos_disp = sorted(dados["painel"]["NO_BLOCO_ECONOMICO"].dropna().unique().tolist())
    blocos_sel = st.multiselect(
        "Blocos Econômicos de Destino",
        options=blocos_disp,
        default=blocos_disp,
    )

    st.divider()
    st.markdown(
        """
        **Regras de Qualidade (P1 $\\to$ P2):**
        - **96 capítulos `CO_SH2`** (99,89% do `VL_FOB`)
        - Preço: `SUM(VL_FOB) / SUM(KG_LIQUIDO)`
        - Geografia: `FL_UF_OFICIAL = TRUE` e `NOT FL_PAIS_ESPECIAL`
        """
    )

if not regimes_sel or not fatores_sel or not blocos_sel:
    st.warning("Selecione pelo menos um regime, um fator agregado e um bloco econômico na barra lateral.")
    st.stop()

df_pan_filt = dados["painel"][
    dados["painel"]["periodo_pandemia"].isin(regimes_sel)
    & dados["painel"]["FATOR_AGREGADO"].isin(fatores_sel)
    & dados["painel"]["NO_BLOCO_ECONOMICO"].isin(blocos_sel)
].copy()

# =============================================================================
# ABAS PRINCIPAIS
# =============================================================================
tab1, tab2, tab3, tab4 = st.tabs([
    "1. Panorama & Dinâmica",
    "2. Modelo 1 — Contrafactual & Preço vs. Volume",
    "3. Modelo 2 — Painel Setor × Bloco & OLS vs. Ridge",
    "4. Simulador What-If (Equação Linear)",
])

# -----------------------------------------------------------------------------
# ABA 1 — PANORAMA & DINÂMICA PANDÊMICA
# -----------------------------------------------------------------------------
with tab1:
    fob_tot_bi = df_pan_filt["VL_FOB"].sum() / 1e9
    kg_tot_mi = df_pan_filt["KG_LIQUIDO"].sum() / 1e9
    preco_ton = (df_pan_filt["VL_FOB"].sum() / df_pan_filt["KG_LIQUIDO"].sum() * 1000.0) if kg_tot_mi > 0 else 0.0

    anual_reg = (
        df_pan_filt.groupby("periodo_pandemia")
        .agg(fob=("VL_FOB", "sum"), n_meses=("ID_TEMPO", "nunique"))
    )
    delta_pos_pre = None
    if "Pre_Pandemia" in anual_reg.index and "Pos_Pandemia" in anual_reg.index:
        pre_anual = anual_reg.loc["Pre_Pandemia", "fob"] / (anual_reg.loc["Pre_Pandemia", "n_meses"] / 12)
        pos_anual = anual_reg.loc["Pos_Pandemia", "fob"] / (anual_reg.loc["Pos_Pandemia", "n_meses"] / 12)
        if pre_anual > 0:
            delta_pos_pre = (pos_anual / pre_anual - 1.0) * 100.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Valor Exportado (Recorte)", f"US$ {fmt_br(fob_tot_bi, 1)} bi")
    c2.metric("Volume Físico (Recorte)", f"{fmt_br(kg_tot_mi, 1)} mi t")
    c3.metric("Preço Unitário Ponderado", f"US$ {fmt_br(preco_ton, 2)}/t")
    c4.metric(
        "Pós-Pandemia vs. Pré (Anual)",
        f"{delta_pos_pre:+.1f}%".replace(".", ",") if delta_pos_pre is not None else "Selecione Pré e Pós",
    )

    df_mes_pan = (
        df_pan_filt.groupby(["DATA_REF", "periodo_pandemia"], as_index=False)
        .agg(VL_FOB=("VL_FOB", "sum"), KG_LIQUIDO=("KG_LIQUIDO", "sum"))
        .sort_values("DATA_REF")
    )
    df_mes_pan["VL_FOB_BI"] = df_mes_pan["VL_FOB"] / 1e9
    df_mes_pan["KG_MI_TON"] = df_mes_pan["KG_LIQUIDO"] / 1e9
    df_mes_pan["PRECO_TON"] = df_mes_pan["VL_FOB"] / df_mes_pan["KG_LIQUIDO"] * 1000.0

    metrica_pan = st.radio(
        "Métrica da Série Mensal",
        options=["VL_FOB_BI", "KG_MI_TON", "PRECO_TON"],
        format_func=lambda x: {
            "VL_FOB_BI": "Valor FOB (US$ bilhões)",
            "KG_MI_TON": "Volume Físico (milhões de toneladas)",
            "PRECO_TON": "Preço Unitário (US$/tonelada)",
        }[x],
        horizontal=True,
    )

    rotulo_y = {
        "VL_FOB_BI": "US$ bilhões",
        "KG_MI_TON": "Milhões de toneladas",
        "PRECO_TON": "US$ / tonelada",
    }[metrica_pan]

    fig_pan = px.line(
        df_mes_pan,
        x="DATA_REF",
        y=metrica_pan,
        color="periodo_pandemia",
        color_discrete_map=PALETA_REGIMES,
        markers=True,
        labels={"DATA_REF": "Mês de Referência", metrica_pan: rotulo_y, "periodo_pandemia": "Regime"},
        title="Evolução Mensal das Exportações no Recorte Selecionado (2018–2024)",
    )
    fig_pan.update_traces(line=dict(width=2.6), marker=dict(size=5))
    fig_pan.add_vrect(x0="2020-01-01", x1="2021-12-31", fillcolor=COR_TERRACOTA, opacity=0.07, line_width=0)
    fig_pan.add_vrect(x0="2022-01-01", x1="2024-12-31", fillcolor=COR_MARITIMO, opacity=0.06, line_width=0)
    fig_pan.update_layout(hovermode="x unified")
    st.plotly_chart(estilizar_plotly(fig_pan, height=390), width="stretch")

    col_l, col_r = st.columns(2)
    with col_l:
        top_sh2 = (
            df_pan_filt.groupby(["CO_SH2", "NO_SH2_POR", "FATOR_AGREGADO"], as_index=False)["VL_FOB"]
            .sum()
            .sort_values("VL_FOB", ascending=False)
            .head(10)
        )
        top_sh2["VL_FOB_BI"] = top_sh2["VL_FOB"] / 1e9
        top_sh2["ROTULO"] = top_sh2["CO_SH2"] + " - " + top_sh2["NO_SH2_POR"].str.slice(0, 30)
        fig_sh2 = px.bar(
            top_sh2.sort_values("VL_FOB_BI"),
            x="VL_FOB_BI",
            y="ROTULO",
            color="FATOR_AGREGADO",
            color_discrete_map=PALETA_FATOR,
            orientation="h",
            labels={"VL_FOB_BI": "US$ bilhões", "ROTULO": "Capítulo CO_SH2", "FATOR_AGREGADO": "Fator Agregado"},
            title="Top 10 Capítulos CO_SH2 no Recorte",
        )
        st.plotly_chart(estilizar_plotly(fig_sh2, height=410), width="stretch")

    with col_r:
        top_bl = (
            df_pan_filt.groupby(["NO_BLOCO_ECONOMICO", "periodo_pandemia"], as_index=False)["VL_FOB"]
            .sum()
        )
        top_bl["VL_FOB_BI"] = top_bl["VL_FOB"] / 1e9
        ordem_bl = top_bl.groupby("NO_BLOCO_ECONOMICO")["VL_FOB_BI"].sum().sort_values(ascending=True).index.tolist()
        fig_bl = px.bar(
            top_bl,
            x="VL_FOB_BI",
            y="NO_BLOCO_ECONOMICO",
            color="periodo_pandemia",
            color_discrete_map=PALETA_REGIMES,
            category_orders={"NO_BLOCO_ECONOMICO": ordem_bl},
            orientation="h",
            labels={"VL_FOB_BI": "US$ bilhões", "NO_BLOCO_ECONOMICO": "Bloco Econômico", "periodo_pandemia": "Regime"},
            title="Distribuição por Bloco Econômico e Regime",
        )
        fig_bl.update_layout(barmode="stack")
        st.plotly_chart(estilizar_plotly(fig_bl, height=410), width="stretch")


# -----------------------------------------------------------------------------
# ABA 2 — MODELO 1: CONTRAFACTUAL & DECOMPOSIÇÃO PREÇO VS. VOLUME
# -----------------------------------------------------------------------------
with tab2:
    st.subheader("Modelo 1 — Regressão Multilinear Temporal Log-Linear (OLS com Erros-Padrão Robustos HAC)")
    st.latex(r"\ln(Y_t) = \beta_0 + \sum_{m=2}^{12} \gamma_m M_{m,t} + \beta_{\text{Pand}} D_t^{\text{Pand}} + \beta_{\text{Pos}} D_t^{\text{Pos}} + \varepsilon_t")

    m1_res = dados["m1_resumos"]
    sh2_meta = dados["sh2_meta"]

    opcoes_serie = ["Brasil Total", "Fator: Básicos", "Fator: Semimanufaturados", "Fator: Manufaturados"]
    mapa_label_serie = {s: s for s in opcoes_serie}
    series_disp = set(m1_res["serie"].unique())
    for _, r in sh2_meta.iterrows():
        key = f"Cap. {r['CO_SH2']}"
        if key in series_disp:
            lbl = f"{key} — {r['NO_SH2_POR'][:48]} ({r['FATOR_AGREGADO']})"
            opcoes_serie.append(lbl)
            mapa_label_serie[lbl] = key

    col_s1, col_s2 = st.columns([2.2, 1.0])
    with col_s1:
        serie_lbl = st.selectbox("Selecione a Série Analisada (Brasil, Fator Agregado ou Capítulo CO_SH2):", opcoes_serie, index=0)
        serie_key = mapa_label_serie[serie_lbl]
    with col_s2:
        alvo_m1 = st.selectbox(
            "Variável Dependente (Y):",
            options=["VL_FOB", "KG_LIQUIDO", "preco_unitario"],
            format_func=lambda x: {
                "VL_FOB": "Valor Exportado (VL_FOB)",
                "KG_LIQUIDO": "Volume Físico (KG_LIQUIDO)",
                "preco_unitario": "Preço Unitário (US$/ton)",
            }[x],
        )

    r_sel = m1_res[(m1_res["serie"] == serie_key) & (m1_res["variavel_alvo"] == alvo_m1)].iloc[0]
    df_s_sel = dados["m1_series"][
        (dados["m1_series"]["serie"] == serie_key) & (dados["m1_series"]["variavel_alvo"] == alvo_m1)
    ].sort_values("DATA_REF")

    if alvo_m1 == "VL_FOB":
        escala, unid = (1e9, "US$ bi") if df_s_sel["observado"].max() >= 1e9 else (1e6, "US$ mi")
    elif alvo_m1 == "KG_LIQUIDO":
        escala, unid = (1e9, "mi t") if df_s_sel["observado"].max() >= 1e9 else (1e6, "mil t")
    else:
        escala, unid = (1e-3, "US$/t")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("R² Ajustado | MAPE", f"{fmt_br(r_sel['r2_ajustado'], 3)} | {fmt_br(r_sel['mape_nivel_pct'], 1)}%")
    k2.metric(
        "Efeito Pandemia (2020–21)",
        f"{r_sel['efeito_pandemia_pct']:+.2f}%".replace(".", ","),
        f"p-valor HAC = {fmt_pvalor(r_sel['p_pandemia'])}",
        delta_color="off",
    )
    k3.metric(
        "Efeito Pós-Pandemia (2022–24)",
        f"{r_sel['efeito_pos_pandemia_pct']:+.2f}%".replace(".", ","),
        f"p-valor HAC = {fmt_pvalor(r_sel['p_pos_pandemia'])}",
        delta_color="off",
    )
    if alvo_m1 in ("VL_FOB", "KG_LIQUIDO"):
        saldo_val = r_sel["saldo_cf_total_2020_2024"] / escala
        sinal = "+" if saldo_val >= 0 else ""
        k4.metric("Saldo vs. Contrafactual (20–24)", f"{sinal}{fmt_br(saldo_val, 1)} {unid}", f"Teste F p={fmt_pvalor(r_sel['p_quebra_estrutural'])}", delta_color="off")
    else:
        k4.metric("Teste F de Quebra Estrutural", f"F = {fmt_br(r_sel['f_quebra_estrutural'], 1)}", f"p = {fmt_pvalor(r_sel['p_quebra_estrutural'])}", delta_color="off")

    fig_cf = go.Figure()
    fig_cf.add_vrect(x0="2020-01-01", x1="2021-12-31", fillcolor=COR_TERRACOTA, opacity=0.08, line_width=0, annotation_text="Pandemia", annotation_position="top left", annotation_font_color=COR_TERRACOTA)
    fig_cf.add_vrect(x0="2022-01-01", x1="2024-12-31", fillcolor=COR_MARITIMO, opacity=0.06, line_width=0, annotation_text="Pós-Pandemia", annotation_position="top left", annotation_font_color=COR_MARITIMO)

    fig_cf.add_trace(go.Scatter(
        x=pd.concat([df_s_sel["DATA_REF"], df_s_sel["DATA_REF"][::-1]]),
        y=pd.concat([df_s_sel["contrafactual_ci_high"] / escala, (df_s_sel["contrafactual_ci_low"] / escala)[::-1]]),
        fill="toself",
        fillcolor="rgba(71, 85, 105, 0.18)",
        line=dict(color="rgba(255,255,255,0)"),
        name="IC 95% Contrafactual",
        hoverinfo="skip",
    ))
    fig_cf.add_trace(go.Scatter(
        x=df_s_sel["DATA_REF"],
        y=df_s_sel["contrafactual"] / escala,
        mode="lines",
        line=dict(color=COR_ARDOSIA, width=2.2, dash="dash"),
        name="Contrafactual (sem pandemia)",
    ))
    fig_cf.add_trace(go.Scatter(
        x=df_s_sel["DATA_REF"],
        y=df_s_sel["ajustado"] / escala,
        mode="lines",
        line=dict(color=COR_AMBAR, width=1.8, dash="dot"),
        name="Ajustado pelo Modelo (OLS)",
    ))
    fig_cf.add_trace(go.Scatter(
        x=df_s_sel["DATA_REF"],
        y=df_s_sel["observado"] / escala,
        mode="lines+markers",
        line=dict(color=COR_MARITIMO, width=2.7),
        marker=dict(size=4.5, color=COR_MARITIMO),
        name="Observado (Comex Stat)",
    ))
    fig_cf.update_layout(
        title=f"{serie_lbl} — Observado vs. Trajetória Contrafactual ({unid})",
        xaxis_title="Mês de Referência",
        yaxis_title=unid,
        hovermode="x unified",
    )
    st.plotly_chart(estilizar_plotly(fig_cf, height=430), width="stretch")

    col_d1, col_d2 = st.columns([1.2, 1.0])
    with col_d1:
        sub_dec = m1_res[m1_res["serie"] == serie_key].set_index("variavel_alvo")
        df_dec = pd.DataFrame({
            "Regime": ["Pandemia (2020–2021)", "Pós-Pandemia (2022–2024)"],
            "Efeito Volume (β_KG)": [sub_dec.loc["KG_LIQUIDO", "beta_pandemia"], sub_dec.loc["KG_LIQUIDO", "beta_pos_pandemia"]],
            "Efeito Preço (β_P)": [sub_dec.loc["preco_unitario", "beta_pandemia"], sub_dec.loc["preco_unitario", "beta_pos_pandemia"]],
            "Total FOB (β_FOB)": [sub_dec.loc["VL_FOB", "beta_pandemia"], sub_dec.loc["VL_FOB", "beta_pos_pandemia"]],
        })
        fig_dec = go.Figure()
        fig_dec.add_trace(go.Bar(name="Efeito Volume (β_KG)", x=df_dec["Regime"], y=df_dec["Efeito Volume (β_KG)"], marker_color=COR_TEAL))
        fig_dec.add_trace(go.Bar(name="Efeito Preço (β_P)", x=df_dec["Regime"], y=df_dec["Efeito Preço (β_P)"], marker_color=COR_AMBAR))
        fig_dec.add_trace(go.Scatter(
            name="Total FOB (β_FOB = β_KG + β_P)",
            x=df_dec["Regime"],
            y=df_dec["Total FOB (β_FOB)"],
            mode="markers+text",
            text=[f"β={v:+.3f}" for v in df_dec["Total FOB (β_FOB)"]],
            textposition="top center",
            textfont=dict(color="#0F172A", size=12),
            marker=dict(color=COR_MARITIMO, size=11, symbol="diamond"),
        ))
        fig_dec.update_layout(
            barmode="relative",
            title=f"Decomposição Log-Aditiva Exata: β_FOB = β_KG + β_P ({serie_key})",
            yaxis_title="Coeficiente Log-Linear (β)",
        )
        st.plotly_chart(estilizar_plotly(fig_dec, height=370), width="stretch")

    with col_d2:
        st.markdown("**Diagnósticos de Pressupostos (Modelo 1)**")
        diag_df = pd.DataFrame({
            "Diagnóstico": [
                "VIF (D_Pos_Pandemia) — modelo final sem tendência t",
                "VIF (D_Pos_Pandemia) — com tendência global t (rejeitado)",
                "Normalidade dos resíduos (Shapiro–Wilk p-valor)",
                "Homocedasticidade (Breusch–Pagan p-valor)",
                "Autocorrelação (Durbin–Watson)",
                "Fator de correção log-normal (Duan smearing)",
            ],
            "Valor": [
                f"{fmt_br(r_sel['vif_pos_sem_t'], 2)} (sem colinearidade)",
                f"{fmt_br(r_sel['vif_pos_com_t'], 2)} (>10: colinearidade severa)",
                fmt_pvalor(r_sel["shapiro_p"]),
                fmt_pvalor(r_sel["breusch_pagan_p"]),
                f"{fmt_br(r_sel['durbin_watson'], 3)} (corrigido via HAC)",
                fmt_br(r_sel["duan_smearing"], 4),
            ],
        })
        st.dataframe(diag_df, hide_index=True, width="stretch")

    with st.expander("Ver tabela completa de coeficientes estimados (OLS HAC) desta série"):
        coefs_sel = dados["m1_coefs"][
            (dados["m1_coefs"]["serie"] == serie_key) & (dados["m1_coefs"]["variavel_alvo"] == alvo_m1)
        ][["termo", "beta", "se_hac", "t_stat", "p_valor", "ci_low", "ci_high", "efeito_pct"]]
        st.dataframe(coefs_sel.round(4), hide_index=True, width="stretch")


# -----------------------------------------------------------------------------
# ABA 3 — MODELO 2: PAINEL SETOR × BLOCO (WLS) & PREDITIVO OLS VS. RIDGE
# -----------------------------------------------------------------------------
with tab3:
    st.subheader("Modelo 2A — Inferência Estrutural em Painel (WLS com Efeitos Fixos e Interações)")
    c_m2a1, c_m2a2 = st.columns(2)
    with c_m2a1:
        alvo_2a = st.selectbox(
            "Variável do Heatmap (Modelo 2A):",
            options=["VL_FOB", "KG_LIQUIDO", "preco_unitario"],
            format_func=lambda x: {"VL_FOB": "Valor FOB", "KG_LIQUIDO": "Volume (KG)", "preco_unitario": "Preço Unitário"}[x],
        )
    with c_m2a2:
        reg_2a = st.radio(
            "Regime Comparado ao Pré-Pandemia:",
            options=["Pandemia", "Pos_Pandemia"],
            format_func=lambda x: "Pandemia (2020–2021)" if x == "Pandemia" else "Pós-Pandemia (2022–2024)",
            index=1,
            horizontal=True,
        )

    piv_h = (
        dados["m2a_heat"][(dados["m2a_heat"]["variavel_alvo"] == alvo_2a) & (dados["m2a_heat"]["regime"] == reg_2a)]
        .pivot(index="BLOCO_MODELO", columns="FATOR_AGREGADO", values="efeito_total_pct")[["Básicos", "Semimanufaturados", "Manufaturados"]]
        .sort_values("Básicos", ascending=True)
    )
    fig_heat = px.imshow(
        piv_h,
        text_auto="+.1f",
        color_continuous_scale=ESCALA_DIVERGENTE_CVD,
        color_continuous_midpoint=0,
        aspect="auto",
        labels=dict(x="Fator Agregado", y="Bloco Econômico", color="Variação (%)"),
        title=f"Impacto Percentual Estimado vs. Pré-Pandemia ({alvo_2a} — {reg_2a}) | Escala Divergente Acessível (WLS, N = 80.646)",
    )
    st.plotly_chart(estilizar_plotly(fig_heat, height=430), width="stretch")

    with st.expander("Coeficientes das interações (WLS com erros-padrão clusterizados por CO_SH2)"):
        c2a = dados["m2a_coefs"][
            (dados["m2a_coefs"]["variavel_alvo"] == alvo_2a) & (~dados["m2a_coefs"]["termo"].str.startswith("FE_"))
        ][["termo", "beta", "se_cluster", "t_stat", "p_valor", "efeito_pct"]]
        st.dataframe(c2a.round(4), hide_index=True, width="stretch")

    st.divider()
    st.subheader("Modelo 2B — Benchmark Preditivo Supervisionado (Baseline Sazonal vs. OLS vs. Ridge L₂)")
    meta2b = dados["m2b_meta"]
    st.caption(
        f"Separação temporal estrita sem vazamento: Treino 2019–2022 (n={meta2b['n_train_2019_2022']:,}) • "
        f"Validação 2023 (n={meta2b['n_val_2023']:,}) • Teste Final 2024 (n={meta2b['n_test_2024']:,}) • "
        f"{meta2b['n_features_ohe']:,} features ({meta2b['n_pares_sh2_bloco']:,} pares CO_SH2 × Bloco)."
    )

    comp_te = dados["m2b_comp"][dados["m2b_comp"]["conjunto"] == "Teste (2024)"].reset_index(drop=True)
    m_base = comp_te.iloc[0]
    m_ols = comp_te.iloc[1]
    m_ridge = comp_te.iloc[2]

    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("R² (escala log) — Ridge", fmt_br(m_ridge["r2_log"], 4), f"{(m_ridge['r2_log'] - m_base['r2_log'])*100:+.2f} p.p. vs. Baseline")
    mc2.metric("R² (US$ milhões) — Ridge", fmt_br(m_ridge["r2_usd"], 4), f"{(m_ridge['r2_usd'] - m_ols['r2_usd'])*100:+.2f} p.p. vs. OLS")
    mc3.metric("WAPE (US$) — Ridge", f"{fmt_br(m_ridge['wape_usd_pct'], 2)}%", f"{m_ridge['wape_usd_pct'] - m_base['wape_usd_pct']:+.2f} p.p. vs. Baseline", delta_color="inverse")
    mc4.metric("RMSE (US$ mi) — Ridge", f"US$ {fmt_br(m_ridge['rmse_usd_mi'], 2)}M", f"{m_ridge['rmse_usd_mi'] - m_ols['rmse_usd_mi']:+.2f}M vs. OLS", delta_color="inverse")

    st.dataframe(dados["m2b_comp"].round(4), hide_index=True, width="stretch")

    col_p1, col_p2 = st.columns(2)
    with col_p1:
        fig_tun = px.line(
            dados["m2b_tuning"],
            x="alpha",
            y="val_rmse_log",
            markers=True,
            log_x=True,
            color_discrete_sequence=[COR_MARITIMO],
            labels={"alpha": "Hiperparâmetro α (escala log)", "val_rmse_log": "RMSE na Validação 2023 (ln VL_FOB)"},
            title=f"Curva de Regularização Ridge (α ótimo = {meta2b['best_alpha_ridge']:g})",
        )
        fig_tun.update_traces(line=dict(width=2.6), marker=dict(size=7))
        fig_tun.add_vline(x=meta2b["best_alpha_ridge"], line_dash="dash", line_color=COR_TERRACOTA, line_width=2)
        st.plotly_chart(estilizar_plotly(fig_tun, height=390), width="stretch")

    with col_p2:
        fator_diag = st.multiselect(
            "Filtrar Fator Agregado no Diagnóstico (Teste 2024):",
            options=["Básicos", "Semimanufaturados", "Manufaturados"],
            default=["Básicos", "Semimanufaturados", "Manufaturados"],
        )
        df_pr = dados["m2b_pred"][dados["m2b_pred"]["FATOR_AGREGADO"].isin(fator_diag)]
        df_pr_plot = df_pr.sample(min(len(df_pr), 3500), random_state=42)
        fig_sc = px.scatter(
            df_pr_plot,
            x="ln_fob",
            y="pred_ridge_log",
            color="FATOR_AGREGADO",
            color_discrete_map=PALETA_FATOR,
            opacity=0.45,
            hover_data=["ANO_MES", "CO_SH2", "NO_BLOCO_ECONOMICO", "VL_FOB_MI", "pred_ridge_mi"],
            labels={"ln_fob": "ln(VL_FOB) Observado (2024)", "pred_ridge_log": "ln(VL_FOB) Previsto pelo Ridge", "FATOR_AGREGADO": "Fator Agregado"},
            title="Previsto vs. Observado no Teste 2024 (Ridge α=2)",
        )
        mn = float(min(df_pr_plot["ln_fob"].min(), df_pr_plot["pred_ridge_log"].min()))
        mx = float(max(df_pr_plot["ln_fob"].max(), df_pr_plot["pred_ridge_log"].max()))
        fig_sc.add_trace(go.Scatter(x=[mn, mx], y=[mn, mx], mode="lines", line=dict(color=COR_TERRACOTA, dash="dash", width=2), name="Identidade (y=ŷ)"))
        st.plotly_chart(estilizar_plotly(fig_sc, height=390), width="stretch")


# -----------------------------------------------------------------------------
# ABA 4 — SIMULADOR INTERATIVO WHAT-IF (BASEADO NA EQUAÇÃO LINEAR DO MODELO 1)
# -----------------------------------------------------------------------------
with tab4:
    st.subheader("Simulador de Cenários (What-If) — Decomposição Linear Preço × Volume")
    st.markdown(
        "Simule choques hipotéticos de **preço unitário** e **volume físico** sobre os coeficientes estimados "
        "pelo **Modelo 1** (incluindo o padrão sazonal mensal $\\hat{\\gamma}_m$ real da série selecionada)."
    )

    col_w1, col_w2 = st.columns([2, 1])
    with col_w1:
        sim_serie_lbl = st.selectbox("Série para Simulação:", opcoes_serie, index=0, key="sim_serie")
        sim_key = mapa_label_serie[sim_serie_lbl]
    with col_w2:
        sim_regime_base = st.selectbox(
            "Patamar Base da Simulação:",
            options=["Pos_Pandemia", "Pandemia", "Pre_Pandemia"],
            format_func=lambda x: {
                "Pos_Pandemia": "Pós-Pandemia (2022–2024)",
                "Pandemia": "Pandemia (2020–2021)",
                "Pre_Pandemia": "Pré-Pandemia (2018–2019)",
            }[x],
        )

    sl1, sl2 = st.columns(2)
    with sl1:
        choque_preco_pct = st.slider("Choque Hipotético no Preço Unitário (ΔP %)", min_value=-40, max_value=60, value=10, step=1)
    with sl2:
        choque_vol_pct = st.slider("Choque Hipotético no Volume Físico (ΔQ %)", min_value=-40, max_value=60, value=5, step=1)

    c_sim = dados["m1_coefs"][
        (dados["m1_coefs"]["serie"] == sim_key) & (dados["m1_coefs"]["variavel_alvo"] == "VL_FOB")
    ].set_index("termo")["beta"]
    r_sim = dados["m1_resumos"][
        (dados["m1_resumos"]["serie"] == sim_key) & (dados["m1_resumos"]["variavel_alvo"] == "VL_FOB")
    ].iloc[0]

    b0 = float(c_sim["const"])
    b_reg = 0.0
    if sim_regime_base == "Pandemia":
        b_reg = float(c_sim["D_Pandemia"])
    elif sim_regime_base == "Pos_Pandemia":
        b_reg = float(c_sim["D_Pos_Pandemia"])
    smear_sim = float(r_sim["duan_smearing"])

    delta_ln_p = np.log1p(choque_preco_pct / 100.0)
    delta_ln_q = np.log1p(choque_vol_pct / 100.0)
    delta_ln_fob = delta_ln_p + delta_ln_q
    efeito_combinado_pct = (np.exp(delta_ln_fob) - 1.0) * 100.0

    meses_rows = []
    for m in range(1, 13):
        g_m = float(c_sim.get(f"mes_{m:02d}", 0.0)) if m > 1 else 0.0
        ln_base = b0 + g_m + b_reg
        ln_sim = ln_base + delta_ln_fob
        meses_rows.append({
            "CO_MES": m,
            "Mês": NOMES_MESES[m],
            "Base_USD": np.exp(ln_base) * smear_sim,
            "Simulado_USD": np.exp(ln_sim) * smear_sim,
        })
    df_sim = pd.DataFrame(meses_rows)

    tot_base = df_sim["Base_USD"].sum()
    tot_sim = df_sim["Simulado_USD"].sum()
    diff_usd = tot_sim - tot_base
    esc_s, unid_s = (1e9, "US$ bi") if max(tot_base, tot_sim) >= 1e9 else (1e6, "US$ mi")

    sk1, sk2, sk3, sk4 = st.columns(4)
    sk1.metric("Exportação Anual — Base", f"{fmt_br(tot_base / esc_s, 2)} {unid_s}")
    sinal_d = "+" if diff_usd >= 0 else ""
    sk2.metric("Exportação Anual — Simulado", f"{fmt_br(tot_sim / esc_s, 2)} {unid_s}", f"{sinal_d}{fmt_br(diff_usd / esc_s, 2)} {unid_s}")
    sk3.metric("Impacto Combinado (P × Q)", f"{efeito_combinado_pct:+.2f}%".replace(".", ","))
    sk4.metric("Decomposição Log (Δln P + Δln Q)", f"{delta_ln_fob:+.4f}".replace(".", ","), f"P: {delta_ln_p:+.3f} | Q: {delta_ln_q:+.3f}", delta_color="off")

    cor_sim = COR_TEAL if diff_usd >= 0 else COR_TERRACOTA
    fig_sim = go.Figure()
    fig_sim.add_trace(go.Bar(name="Cenário Base (Modelo 1)", x=df_sim["Mês"], y=df_sim["Base_USD"] / esc_s, marker_color=COR_ARDOSIA))
    fig_sim.add_trace(go.Bar(name="Cenário Simulado (What-If)", x=df_sim["Mês"], y=df_sim["Simulado_USD"] / esc_s, marker_color=cor_sim))
    fig_sim.update_layout(
        barmode="group",
        title=f"Projeção Mensal Sazonal (12 meses) — {sim_serie_lbl}",
        xaxis_title="Mês do Ano (efeitos sazonais γ_m estimados)",
        yaxis_title=f"Valor Exportado ({unid_s})",
    )
    st.plotly_chart(estilizar_plotly(fig_sim, height=400), width="stretch")

    st.info(
        f"**Equação linear aplicada nesta simulação:** "
        f"`ln(VL_FOB_sim,m) = {b0:.4f} + γ_m + ({b_reg:+.4f}) + ({delta_ln_p:+.4f}) [ΔP={choque_preco_pct:+d}%] + ({delta_ln_q:+.4f}) [ΔQ={choque_vol_pct:+d}%]`  \n"
        f"Como `VL_FOB = KG_LIQUIDO × Preço`, um choque simultâneo de `{choque_preco_pct:+d}%` no preço e `{choque_vol_pct:+d}%` no volume "
        f"resulta em impacto multiplicativo líquido de **`{efeito_combinado_pct:+.2f}%`** (`{sinal_d}{fmt_br(diff_usd / esc_s, 2)} {unid_s}/ano`)."
    )

    csv_sim = df_sim.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Exportar tabela da simulação (CSV)",
        data=csv_sim,
        file_name=f"simulacao_{sim_key.replace(' ', '_').replace(':', '')}.csv",
        mime="text/csv",
    )
