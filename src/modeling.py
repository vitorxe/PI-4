"""
Módulo de Modelagem Estatística e Aprendizado Supervisionado Linear (Parte 2 — P2)
Projeto Integrador IV — Impacto da Pandemia da COVID-19 nas Exportações Brasileiras (2018–2024).

Abordagem metodológica (Plano A — 100% Modelos Lineares e Multilineares):
1. Modelo 1 — Regressão Multilinear Temporal Log-Linear com Sazonalidade Mensal e
   Intervenção em Dois Estágios (OLS com erros-padrão robustos HAC / Newey-West):
   - Estima o impacto líquido da Pandemia (2020–2021) e Pós-Pandemia (2022–2024) vs. Pré-Pandemia (2018–2019).
   - Decompõe o impacto em Efeito Preço vs. Efeito Volume (Quantum):
     ln(VL_FOB) = ln(KG_LIQUIDO) + ln(P_unitario)  =>  beta_FOB = beta_KG + beta_P.
   - Gera série contrafactual sem pandemia (com correção de viés de Jensen / Duan smearing).
   - Executado para Brasil Total, Fatores Agregados (Básicos, Semimanufaturados, Manufaturados)
     e para todos os 96 capítulos mercantis contínuos CO_SH2 (01–97, exceto 99).

2. Modelo 2 — Regressão Multilinear em Painel (CO_SH2 × Bloco Econômico × Mês):
   - 2A (Inferência com Interações): OLS com efeitos fixos de capítulo, bloco e mês,
     interações Regime × Fator Agregado e Regime × Bloco Econômico (erros-padrão clusterizados por CO_SH2).
   - 2B (Preditivo Supervisionado): Comparativo Baseline Sazonal (lag 12) vs. OLS vs. Ridge (L2)
     com separação temporal estrita (Treino: 2019–2022 | Validação: 2023 | Teste: 2024).

Artefatos salvos em `data/processed/modeling/` para garantir 100% de consistência entre
Notebook (`03_modelagem_validacao.ipynb`), Dashboard Streamlit (`app/dashboard.py`) e Artigo LaTeX.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any, Dict, List, Tuple

import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson

warnings.filterwarnings("ignore", category=FutureWarning)

BASE_DIR = Path(__file__).resolve().parents[1]
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DUCKDB_PATH = PROCESSED_DIR / "comex.duckdb"
MODELING_DIR = PROCESSED_DIR / "modeling"

MAPA_FATOR_AGREGADO = {
    "01": "Básicos",
    "02": "Semimanufaturados",
    "03": "Manufaturados",
}


# =============================================================================
# 1. MÉTRICAS PADRONIZADAS (MESMAS FÓRMULAS DO ARTIGO E DO DASHBOARD)
# =============================================================================
def calcular_metricas(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Calcula R², RMSE, MAE, MAPE (%) e WAPE (%) de forma consistente."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = np.isfinite(y_true) & np.isfinite(y_pred)
    y_true, y_pred = y_true[mask], y_pred[mask]

    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mae = float(mean_absolute_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))

    nonzero = np.abs(y_true) > 1e-9
    mape = float(np.mean(np.abs((y_true[nonzero] - y_pred[nonzero]) / y_true[nonzero])) * 100.0)
    denom_wape = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(np.abs(y_true - y_pred)) / denom_wape * 100.0) if denom_wape > 0 else np.nan

    return {
        "r2": r2,
        "rmse": rmse,
        "mae": mae,
        "mape_pct": mape,
        "wape_pct": wape,
    }


def pct_from_log_beta(beta: float) -> float:
    """Converte coeficiente em escala log-natural para variação percentual exata: 100 * (exp(beta) - 1)."""
    return float((np.exp(beta) - 1.0) * 100.0)


# =============================================================================
# 2. EXTRAÇÃO DE BASES ANALÍTICAS DO DUCKDB (RESPEITANDO REGRAS DA PARTE 1)
# =============================================================================
def extrair_bases_duckdb(db_path: Path = DUCKDB_PATH) -> Dict[str, pd.DataFrame]:
    """
    Extrai do Modelo Estrela (`comex.duckdb`) todas as tabelas agregadas necessárias
    para a modelagem linear e para o dashboard, aplicando estritamente as regras de
    qualidade validadas na Parte 1.
    """
    if not db_path.exists():
        raise FileNotFoundError(
            f"Banco DuckDB não encontrado em {db_path}. Execute `python src/etl.py --from-parquet`."
        )

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        # 2.1 Série mensal nacional agregada (todos os registros + recorte válido para preço/volume)
        df_nacional = con.execute("""
            SELECT
                ID_TEMPO,
                DATA_REF,
                CO_ANO,
                CO_MES,
                ANO_MES,
                periodo_pandemia,
                SUM(VL_FOB)::DOUBLE AS VL_FOB_TOTAL,
                SUM(KG_LIQUIDO)::DOUBLE AS KG_LIQUIDO_TOTAL,
                SUM(CASE WHEN NOT FL_KG_ZERO_ESTRUTURAL AND NOT FL_VL_FOB_ZERO THEN VL_FOB ELSE 0 END)::DOUBLE AS VL_FOB,
                SUM(CASE WHEN NOT FL_KG_ZERO_ESTRUTURAL AND NOT FL_VL_FOB_ZERO THEN KG_LIQUIDO ELSE 0 END)::DOUBLE AS KG_LIQUIDO,
                COUNT(*)::BIGINT AS N_REGISTROS
            FROM vw_exportacoes_estrela
            GROUP BY 1, 2, 3, 4, 5, 6
            ORDER BY ID_TEMPO
        """).fetchdf()
        df_nacional["DATA_REF"] = pd.to_datetime(df_nacional["DATA_REF"])
        df_nacional["preco_unitario"] = df_nacional["VL_FOB"] / df_nacional["KG_LIQUIDO"]
        df_nacional["t"] = np.arange(len(df_nacional), dtype=int)

        # 2.2 Série mensal por Fator Agregado oficial (CO_FAT_AGREG em dim_produto: 01, 02, 03)
        df_fator = con.execute("""
            SELECT
                f.ID_TEMPO,
                f.DATA_REF,
                f.CO_ANO,
                f.CO_MES,
                t.ANO_MES,
                f.periodo_pandemia,
                p.CO_FAT_AGREG,
                SUM(f.VL_FOB)::DOUBLE AS VL_FOB,
                SUM(f.KG_LIQUIDO)::DOUBLE AS KG_LIQUIDO
            FROM fato_exportacoes f
            JOIN dim_tempo t ON f.ID_TEMPO = t.ID_TEMPO
            JOIN dim_produto p ON f.CO_NCM = p.CO_NCM
            WHERE p.CO_FAT_AGREG IN ('01', '02', '03')
              AND NOT f.FL_KG_ZERO_ESTRUTURAL
              AND NOT f.FL_VL_FOB_ZERO
            GROUP BY 1, 2, 3, 4, 5, 6, 7
            ORDER BY p.CO_FAT_AGREG, f.ID_TEMPO
        """).fetchdf()
        df_fator["DATA_REF"] = pd.to_datetime(df_fator["DATA_REF"])
        df_fator["FATOR_AGREGADO"] = df_fator["CO_FAT_AGREG"].map(MAPA_FATOR_AGREGADO)
        df_fator["preco_unitario"] = df_fator["VL_FOB"] / df_fator["KG_LIQUIDO"]

        # 2.3 Catálogo dos 96 capítulos mercantis contínuos CO_SH2 (Fator Agregado predominante por VL_FOB)
        df_sh2_meta = con.execute("""
            WITH base_fob AS (
                SELECT
                    f.CO_SH2,
                    ANY_VALUE(p.NO_SH2_POR) AS NO_SH2_POR,
                    ANY_VALUE(p.CO_NCM_SECROM) AS CO_NCM_SECROM,
                    ANY_VALUE(p.NO_SEC_POR) AS NO_SEC_POR,
                    p.CO_FAT_AGREG,
                    SUM(f.VL_FOB)::DOUBLE AS fob_fat
                FROM fato_exportacoes f
                JOIN dim_produto p ON f.CO_NCM = p.CO_NCM
                WHERE f.CO_SH2 != '99'
                  AND p.CO_FAT_AGREG IN ('01', '02', '03')
                GROUP BY f.CO_SH2, p.CO_FAT_AGREG
            ),
            ranked AS (
                SELECT
                    *,
                    ROW_NUMBER() OVER (PARTITION BY CO_SH2 ORDER BY fob_fat DESC) AS rn,
                    SUM(fob_fat) OVER (PARTITION BY CO_SH2) AS fob_total_sh2
                FROM base_fob
            )
            SELECT
                CO_SH2,
                NO_SH2_POR,
                CO_NCM_SECROM,
                NO_SEC_POR,
                CO_FAT_AGREG AS CO_FAT_AGREG_DOM,
                fob_total_sh2 AS VL_FOB_2018_2024
            FROM ranked
            WHERE rn = 1
            ORDER BY VL_FOB_2018_2024 DESC
        """).fetchdf()
        df_sh2_meta["FATOR_AGREGADO"] = df_sh2_meta["CO_FAT_AGREG_DOM"].map(MAPA_FATOR_AGREGADO)

        # 2.4 Série mensal por Capítulo CO_SH2 (96 capítulos contínuos)
        df_sh2_mensal = con.execute("""
            SELECT
                f.ID_TEMPO,
                f.DATA_REF,
                f.CO_ANO,
                f.CO_MES,
                t.ANO_MES,
                f.periodo_pandemia,
                f.CO_SH2,
                SUM(f.VL_FOB)::DOUBLE AS VL_FOB,
                SUM(f.KG_LIQUIDO)::DOUBLE AS KG_LIQUIDO
            FROM fato_exportacoes f
            JOIN dim_tempo t ON f.ID_TEMPO = t.ID_TEMPO
            WHERE f.CO_SH2 != '99'
              AND NOT f.FL_KG_ZERO_ESTRUTURAL
              AND NOT f.FL_VL_FOB_ZERO
            GROUP BY 1, 2, 3, 4, 5, 6, 7
            ORDER BY f.CO_SH2, f.ID_TEMPO
        """).fetchdf()
        df_sh2_mensal["DATA_REF"] = pd.to_datetime(df_sh2_mensal["DATA_REF"])
        df_sh2_mensal["preco_unitario"] = df_sh2_mensal["VL_FOB"] / df_sh2_mensal["KG_LIQUIDO"]
        df_sh2_mensal = df_sh2_mensal.merge(
            df_sh2_meta[["CO_SH2", "NO_SH2_POR", "FATOR_AGREGADO", "VL_FOB_2018_2024"]],
            on="CO_SH2",
            how="left",
        )

        # 2.5 Painel CO_SH2 × Bloco Econômico × Mês (regras geográficas oficiais: FL_UF_OFICIAL e NOT FL_PAIS_ESPECIAL)
        df_painel = con.execute("""
            SELECT
                v.ID_TEMPO,
                v.DATA_REF,
                v.CO_ANO,
                v.CO_MES,
                v.ANO_MES,
                v.periodo_pandemia,
                v.CO_SH2,
                v.NO_BLOCO_ECONOMICO,
                SUM(v.VL_FOB)::DOUBLE AS VL_FOB,
                SUM(v.KG_LIQUIDO)::DOUBLE AS KG_LIQUIDO,
                SUM(CASE WHEN v.CO_VIA = '01' THEN v.VL_FOB ELSE 0 END)::DOUBLE
                    / NULLIF(SUM(v.VL_FOB)::DOUBLE, 0) AS SHARE_MARITIMA,
                SUM(CASE WHEN v.CO_VIA = '04' THEN v.VL_FOB ELSE 0 END)::DOUBLE
                    / NULLIF(SUM(v.VL_FOB)::DOUBLE, 0) AS SHARE_AEREA,
                COUNT(DISTINCT v.SG_UF_NCM)::INTEGER AS N_UFS,
                COUNT(DISTINCT v.CO_PAIS)::INTEGER AS N_PAISES
            FROM vw_exportacoes_estrela v
            WHERE v.CO_SH2 != '99'
              AND v.FL_UF_OFICIAL = TRUE
              AND NOT v.FL_PAIS_ESPECIAL
              AND NOT v.FL_KG_ZERO_ESTRUTURAL
              AND NOT v.FL_VL_FOB_ZERO
              AND v.NO_BLOCO_ECONOMICO != 'Não Classificado / Provisão Especial'
            GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
            HAVING SUM(v.VL_FOB) > 0 AND SUM(v.KG_LIQUIDO) > 0
            ORDER BY v.CO_SH2, v.NO_BLOCO_ECONOMICO, v.ID_TEMPO
        """).fetchdf()
        df_painel["DATA_REF"] = pd.to_datetime(df_painel["DATA_REF"])
        df_painel["preco_unitario"] = df_painel["VL_FOB"] / df_painel["KG_LIQUIDO"]
        df_painel = df_painel.merge(
            df_sh2_meta[["CO_SH2", "NO_SH2_POR", "FATOR_AGREGADO"]],
            on="CO_SH2",
            how="left",
        )

        # 2.6 Resumo por UF × Regime (para visualização complementar no Dashboard)
        df_uf_ano = con.execute("""
            SELECT
                CO_ANO,
                periodo_pandemia,
                SG_UF_NCM,
                NO_UF,
                NO_REGIAO,
                SUM(VL_FOB)::DOUBLE AS VL_FOB,
                SUM(KG_LIQUIDO)::DOUBLE AS KG_LIQUIDO
            FROM vw_exportacoes_estrela
            WHERE FL_UF_OFICIAL = TRUE
              AND NOT FL_PAIS_ESPECIAL
            GROUP BY 1, 2, 3, 4, 5
            ORDER BY CO_ANO, VL_FOB DESC
        """).fetchdf()

    finally:
        con.close()

    return {
        "nacional": df_nacional,
        "fator": df_fator,
        "sh2_meta": df_sh2_meta,
        "sh2_mensal": df_sh2_mensal,
        "painel": df_painel,
        "uf_ano": df_uf_ano,
    }


# =============================================================================
# 3. MODELO 1 — REGRESSÃO MULTILINEAR TEMPORAL COM SAZONALIDADE E INTERVENÇÃO
# =============================================================================
def _montar_matriz_temporal(df: pd.DataFrame, incluir_tendencia: bool = False) -> pd.DataFrame:
    """
    Constrói a matriz de projeto X para a regressão log-linear temporal:
      constante + 11 dummies mensais (ref: Jan) + D_Pandemia + D_Pos_Pandemia
      (opcionalmente com tendência linear `t` apenas para auditoria de VIF/multicolinearidade).
    """
    X = pd.DataFrame(index=df.index)
    X["const"] = 1.0
    if incluir_tendencia:
        X["t"] = df["t"].astype(float)
    for m in range(2, 13):
        X[f"mes_{m:02d}"] = (df["CO_MES"] == m).astype(float)
    X["D_Pandemia"] = (df["periodo_pandemia"] == "Pandemia").astype(float)
    X["D_Pos_Pandemia"] = (df["periodo_pandemia"] == "Pos_Pandemia").astype(float)
    return X


def ajustar_regressao_temporal(
    df_serie: pd.DataFrame,
    coluna_alvo: str,
    nome_serie: str,
    hac_maxlags: int = 3,
) -> Dict[str, Any]:
    """
    Ajusta regressão multilinear log-linear temporal com erros-padrão robustos
    de Newey-West (HAC), calcula série contrafactual sem pandemia (com correção
    de Duan smearing), diagnósticos de pressupostos e validação TimeSeriesSplit.
    """
    df = df_serie.sort_values("ID_TEMPO").reset_index(drop=True).copy()
    if "t" not in df.columns:
        df["t"] = (df["CO_ANO"] - 2018) * 12 + (df["CO_MES"] - 1)

    y_nivel = df[coluna_alvo].astype(float).values
    y_log = np.log(y_nivel)
    X = _montar_matriz_temporal(df, incluir_tendencia=False)
    X_com_t = _montar_matriz_temporal(df, incluir_tendencia=True)

    # Auditoria de multicolinearidade (VIF) com e sem tendência linear global `t`
    vif_pos_sem_t = float(variance_inflation_factor(X.values, list(X.columns).index("D_Pos_Pandemia")))
    vif_pos_com_t = float(variance_inflation_factor(X_com_t.values, list(X_com_t.columns).index("D_Pos_Pandemia")))

    # Ajuste OLS com covariância robusta HAC (Newey-West)
    ols_raw = sm.OLS(y_log, X).fit()
    ols_hac = ols_raw.get_robustcov_results(cov_type="HAC", maxlags=hac_maxlags)

    # Previsão ajustada e correção de viés de retransformação (Duan smearing)
    y_log_hat = ols_raw.fittedvalues.values
    residuos = y_log - y_log_hat
    smearing = float(np.mean(np.exp(residuos)))
    y_nivel_hat = np.exp(y_log_hat) * smearing

    # Série Contrafactual (sem pandemia: D_Pandemia = 0 e D_Pos_Pandemia = 0)
    X_cf = X.copy()
    X_cf["D_Pandemia"] = 0.0
    X_cf["D_Pos_Pandemia"] = 0.0
    pred_cf = ols_hac.get_prediction(X_cf)
    cf_summary = pred_cf.summary_frame(alpha=0.05)

    y_log_cf = cf_summary["mean"].values
    y_nivel_cf = np.exp(y_log_cf) * smearing
    y_nivel_cf_low = np.exp(cf_summary["mean_ci_lower"].values) * smearing
    y_nivel_cf_high = np.exp(cf_summary["mean_ci_upper"].values) * smearing

    # Teste F conjunto para quebra estrutural: H0: beta_Pandemia = beta_Pos_Pandemia = 0
    wald_res = ols_hac.f_test("D_Pandemia = 0, D_Pos_Pandemia = 0")
    f_quebra = float(np.asarray(wald_res.fvalue).squeeze())
    p_quebra = float(np.asarray(wald_res.pvalue).squeeze())

    # Diagnóstico de pressupostos dos resíduos
    shapiro_stat, shapiro_p = stats.shapiro(residuos)
    bp_lm, bp_p, _, _ = het_breuschpagan(residuos, X)
    dw_stat = float(durbin_watson(residuos))

    # Validação temporal fora da amostra (TimeSeriesSplit em 4 dobras expansivas)
    # Comparamos modelo com dummies de regime vs. Baseline Ingênuo Sazonal (Y_{t-12})
    # Para evitar colinearidade quando D_Pos_Pandemia é toda zero nos folds iniciais, usamos lstsq/pinv.
    cv_preds_ols, cv_preds_naive, cv_trues = [], [], []
    if len(df) >= 48:
        tscv = TimeSeriesSplit(n_splits=4, test_size=12)
        for train_idx, test_idx in tscv.split(X):
            X_tr, y_tr = X.iloc[train_idx].values, y_log[train_idx]
            X_te, y_te = X.iloc[test_idx].values, y_log[test_idx]
            # Remover colunas constantes no treino (ex.: D_Pos_Pandemia antes de 2022)
            active = np.std(X_tr, axis=0) > 0
            active[0] = True  # manter intercepto
            beta_cv, *_ = np.linalg.lstsq(X_tr[:, active], y_tr, rcond=None)
            pred_log_cv = X_te[:, active] @ beta_cv
            smear_cv = float(np.mean(np.exp(y_tr - X_tr[:, active] @ beta_cv)))
            cv_preds_ols.extend(np.exp(pred_log_cv) * smear_cv)
            cv_preds_naive.extend(y_nivel[test_idx - 12])
            cv_trues.extend(y_nivel[test_idx])

    metricas_in_log = calcular_metricas(y_log, y_log_hat)
    metricas_in_nivel = calcular_metricas(y_nivel, y_nivel_hat)
    metricas_cv_ols = calcular_metricas(cv_trues, cv_preds_ols) if cv_trues else {}
    metricas_cv_naive = calcular_metricas(cv_trues, cv_preds_naive) if cv_trues else {}

    # Tabela de coeficientes
    params = pd.Series(ols_hac.params, index=X.columns)
    bse = pd.Series(ols_hac.bse, index=X.columns)
    tvals = pd.Series(ols_hac.tvalues, index=X.columns)
    pvals = pd.Series(ols_hac.pvalues, index=X.columns)
    ci = pd.DataFrame(ols_hac.conf_int(), index=X.columns, columns=["ci_low", "ci_high"])

    coefs = []
    for var in X.columns:
        b = float(params[var])
        coefs.append({
            "serie": nome_serie,
            "variavel_alvo": coluna_alvo,
            "termo": var,
            "beta": b,
            "se_hac": float(bse[var]),
            "t_stat": float(tvals[var]),
            "p_valor": float(pvals[var]),
            "ci_low": float(ci.loc[var, "ci_low"]),
            "ci_high": float(ci.loc[var, "ci_high"]),
            "efeito_pct": pct_from_log_beta(b) if var in ("D_Pandemia", "D_Pos_Pandemia", "t") or var.startswith("mes_") else np.nan,
        })

    # Saldo líquido acumulado vs. contrafactual (apenas 2020–2024)
    df_out = df[["ID_TEMPO", "DATA_REF", "CO_ANO", "CO_MES", "ANO_MES", "periodo_pandemia", "t"]].copy()
    df_out["serie"] = nome_serie
    df_out["variavel_alvo"] = coluna_alvo
    df_out["observado"] = y_nivel
    df_out["ajustado"] = y_nivel_hat
    df_out["contrafactual"] = y_nivel_cf
    df_out["contrafactual_ci_low"] = y_nivel_cf_low
    df_out["contrafactual_ci_high"] = y_nivel_cf_high
    df_out["diferenca_cf"] = y_nivel - y_nivel_cf
    df_out["residuo_log"] = residuos

    mask_pand = df_out["periodo_pandemia"] == "Pandemia"
    mask_pos = df_out["periodo_pandemia"] == "Pos_Pandemia"

    resumo = {
        "serie": nome_serie,
        "variavel_alvo": coluna_alvo,
        "n_obs": int(len(df)),
        "r2": float(ols_raw.rsquared),
        "r2_ajustado": float(ols_raw.rsquared_adj),
        "f_global": float(ols_hac.fvalue),
        "p_global": float(ols_hac.f_pvalue),
        "aic": float(ols_raw.aic),
        "bic": float(ols_raw.bic),
        "vif_pos_sem_t": vif_pos_sem_t,
        "vif_pos_com_t": vif_pos_com_t,
        "beta_pandemia": float(params["D_Pandemia"]),
        "se_pandemia": float(bse["D_Pandemia"]),
        "p_pandemia": float(pvals["D_Pandemia"]),
        "efeito_pandemia_pct": pct_from_log_beta(float(params["D_Pandemia"])),
        "beta_pos_pandemia": float(params["D_Pos_Pandemia"]),
        "se_pos_pandemia": float(bse["D_Pos_Pandemia"]),
        "p_pos_pandemia": float(pvals["D_Pos_Pandemia"]),
        "efeito_pos_pandemia_pct": pct_from_log_beta(float(params["D_Pos_Pandemia"])),
        "f_quebra_estrutural": f_quebra,
        "p_quebra_estrutural": p_quebra,
        "shapiro_stat": float(shapiro_stat),
        "shapiro_p": float(shapiro_p),
        "breusch_pagan_lm": float(bp_lm),
        "breusch_pagan_p": float(bp_p),
        "durbin_watson": dw_stat,
        "duan_smearing": smearing,
        "rmse_log": metricas_in_log["rmse"],
        "mae_log": metricas_in_log["mae"],
        "rmse_nivel": metricas_in_nivel["rmse"],
        "mae_nivel": metricas_in_nivel["mae"],
        "mape_nivel_pct": metricas_in_nivel["mape_pct"],
        "wape_nivel_pct": metricas_in_nivel["wape_pct"],
        "cv_ols_mape_pct": metricas_cv_ols.get("mape_pct", np.nan),
        "cv_ols_wape_pct": metricas_cv_ols.get("wape_pct", np.nan),
        "cv_ols_rmse": metricas_cv_ols.get("rmse", np.nan),
        "cv_naive_mape_pct": metricas_cv_naive.get("mape_pct", np.nan),
        "cv_naive_wape_pct": metricas_cv_naive.get("wape_pct", np.nan),
        "cv_naive_rmse": metricas_cv_naive.get("rmse", np.nan),
        "saldo_cf_pandemia": float(df_out.loc[mask_pand, "diferenca_cf"].sum()),
        "saldo_cf_pos_pandemia": float(df_out.loc[mask_pos, "diferenca_cf"].sum()),
        "saldo_cf_total_2020_2024": float(df_out.loc[mask_pand | mask_pos, "diferenca_cf"].sum()),
    }

    return {
        "resumo": resumo,
        "coefs": pd.DataFrame(coefs),
        "serie": df_out,
    }


def executar_modelo_1(bases: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    """Executa o Modelo 1 para Brasil Total, 3 Fatores Agregados e todos os 96 capítulos CO_SH2."""
    resumos: List[Dict[str, Any]] = []
    coefs_list: List[pd.DataFrame] = []
    series_list: List[pd.DataFrame] = []

    alvos = ["VL_FOB", "KG_LIQUIDO", "preco_unitario"]

    # 1) Brasil Total
    for alvo in alvos:
        res = ajustar_regressao_temporal(bases["nacional"], alvo, "Brasil Total")
        resumos.append(res["resumo"])
        coefs_list.append(res["coefs"])
        series_list.append(res["serie"])

    # 2) Fatores Agregados (Básicos, Semimanufaturados, Manufaturados)
    for fator in ["Básicos", "Semimanufaturados", "Manufaturados"]:
        sub = bases["fator"][bases["fator"]["FATOR_AGREGADO"] == fator].copy()
        for alvo in alvos:
            res = ajustar_regressao_temporal(sub, alvo, f"Fator: {fator}")
            resumos.append(res["resumo"])
            coefs_list.append(res["coefs"])
            series_list.append(res["serie"])

    # 3) Todos os 96 capítulos contínuos CO_SH2 (apenas capítulos com >= 72 meses válidos)
    sh2_meta = bases["sh2_meta"].set_index("CO_SH2")
    df_sh2 = bases["sh2_mensal"]
    for sh2, grp in df_sh2.groupby("CO_SH2"):
        if len(grp) < 72:
            continue
        nome_curto = f"Cap. {sh2}"
        for alvo in alvos:
            res = ajustar_regressao_temporal(grp, alvo, nome_curto)
            r = res["resumo"]
            r["CO_SH2"] = sh2
            r["NO_SH2_POR"] = sh2_meta.loc[sh2, "NO_SH2_POR"] if sh2 in sh2_meta.index else ""
            r["FATOR_AGREGADO"] = sh2_meta.loc[sh2, "FATOR_AGREGADO"] if sh2 in sh2_meta.index else ""
            r["VL_FOB_2018_2024"] = float(sh2_meta.loc[sh2, "VL_FOB_2018_2024"]) if sh2 in sh2_meta.index else np.nan
            resumos.append(r)
            coefs_list.append(res["coefs"])
            series_list.append(res["serie"])

    df_resumos = pd.DataFrame(resumos)
    df_coefs = pd.concat(coefs_list, ignore_index=True)
    df_series = pd.concat(series_list, ignore_index=True)

    return {
        "m1_resumos": df_resumos,
        "m1_coefs": df_coefs,
        "m1_series": df_series,
    }


# =============================================================================
# 4. MODELO 2 — PAINEL SETOR × BLOCO × MÊS (INTERAÇÕES OLS + PREDITIVO OLS VS RIDGE)
# =============================================================================
def preparar_features_painel(df_painel: pd.DataFrame) -> pd.DataFrame:
    """
    Constrói variáveis defasadas (sem vazamento temporal) e aplica winsorização
    de log10(preco_unitario) em [P01, P99] por capítulo CO_SH2 (regra da Parte 1).
    """
    df = df_painel.sort_values(["CO_SH2", "NO_BLOCO_ECONOMICO", "ID_TEMPO"]).copy()
    df["ln_fob"] = np.log(df["VL_FOB"])
    df["ln_kg"] = np.log(df["KG_LIQUIDO"])
    df["ln_preco"] = np.log(df["preco_unitario"])
    df["log10_preco"] = np.log10(df["preco_unitario"])
    df["ln_n_ufs"] = np.log1p(df["N_UFS"])
    df["SHARE_MARITIMA"] = df["SHARE_MARITIMA"].fillna(0.0)
    df["SHARE_AEREA"] = df["SHARE_AEREA"].fillna(0.0)

    # Winsorização de log10(preco_unitario) em [P01, P99] intra-CO_SH2
    p01 = df.groupby("CO_SH2")["log10_preco"].transform(lambda s: s.quantile(0.01))
    p99 = df.groupby("CO_SH2")["log10_preco"].transform(lambda s: s.quantile(0.99))
    df["log10_preco_wins"] = df["log10_preco"].clip(lower=p01, upper=p99)

    # Índice de mês consecutivo para garantir lags exatos (mesmo se houver lacuna de mês em pares menores)
    df["t"] = (df["CO_ANO"] - 2018) * 12 + (df["CO_MES"] - 1)

    # Criar lags exatos por (CO_SH2, NO_BLOCO_ECONOMICO) via merge em t - lag
    chave = df[["CO_SH2", "NO_BLOCO_ECONOMICO", "t", "ln_fob", "ln_kg", "log10_preco_wins", "SHARE_MARITIMA", "ln_n_ufs"]].copy()

    for lag in (1, 2, 3, 12):
        lag_df = chave.copy()
        lag_df["t"] = lag_df["t"] + lag
        rename_map = {
            "ln_fob": f"ln_fob_lag{lag}",
            "ln_kg": f"ln_kg_lag{lag}",
            "log10_preco_wins": f"log10_preco_lag{lag}",
            "SHARE_MARITIMA": f"share_mar_lag{lag}",
            "ln_n_ufs": f"ln_n_ufs_lag{lag}",
        }
        cols_keep = ["CO_SH2", "NO_BLOCO_ECONOMICO", "t", "ln_fob"]
        if lag == 1:
            cols_keep += ["ln_kg", "log10_preco_wins", "SHARE_MARITIMA", "ln_n_ufs"]
        lag_df = lag_df[cols_keep].rename(columns=rename_map)
        df = df.merge(lag_df, on=["CO_SH2", "NO_BLOCO_ECONOMICO", "t"], how="left")

    df["ln_fob_ma3"] = df[["ln_fob_lag1", "ln_fob_lag2", "ln_fob_lag3"]].mean(axis=1)
    return df


def executar_modelo_2a_inferencia(df_painel: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """
    Modelo 2A — Inferência Estrutural em Painel (CO_SH2 × Bloco Econômico × Mês):
    Regressão multilinear por Mínimos Quadrados Ponderados (WLS — pesos exógenos iguais
    à média mensal pré-pandemia de VL_FOB em 2018–2019 de cada par setor-bloco) com
    efeitos fixos de capítulo (CO_SH2), bloco econômico e mês (sazonalidade), mais
    termos de interação:
      - Regime × Fator Agregado (Básicos e Semimanufaturados vs. Manufaturados)
      - Regime × Bloco Econômico (vs. Mercosul)
    Erros-padrão clusterizados por CO_SH2 (robustos a correlação intra-setorial).
    """
    df = df_painel.dropna(subset=["FATOR_AGREGADO", "NO_BLOCO_ECONOMICO"]).copy()

    top_blocos = [
        "Ásia (Exclusive Oriente Médio)",
        "América do Norte",
        "União Europeia - UE",
        "Mercado Comum do Sul - Mercosul",
        "Associação de Nações do Sudeste Asiático - ASEAN",
        "América do Sul",
        "Oriente Médio",
        "África",
    ]
    df["BLOCO_MODELO"] = np.where(
        df["NO_BLOCO_ECONOMICO"].isin(top_blocos),
        df["NO_BLOCO_ECONOMICO"],
        "Outros Blocos (Europa/Caribe/Oceania)",
    )

    # Pesos exógenos: importância média mensal pré-pandemia (2018–2019) por par (CO_SH2, BLOCO_MODELO)
    pesos_pre = (
        df[df["periodo_pandemia"] == "Pre_Pandemia"]
        .groupby(["CO_SH2", "BLOCO_MODELO"])["VL_FOB"]
        .mean()
        .rename("peso_pre")
    )
    df = df.merge(pesos_pre, on=["CO_SH2", "BLOCO_MODELO"], how="inner")
    df["peso_pre"] = df["peso_pre"] / df["peso_pre"].mean()

    # Referências claras para interpretação econômica:
    # - Regime base: Pre_Pandemia
    # - Fator Agregado base: Manufaturados
    # - Bloco base: Mercado Comum do Sul - Mercosul
    d_pand = (df["periodo_pandemia"] == "Pandemia").astype(float)
    d_pos = (df["periodo_pandemia"] == "Pos_Pandemia").astype(float)

    X_parts = [pd.DataFrame({"const": 1.0, "D_Pandemia": d_pand, "D_Pos_Pandemia": d_pos}, index=df.index)]

    # Interações Regime × Fator Agregado (ref: Manufaturados)
    inter_fat = {}
    for fat in ["Básicos", "Semimanufaturados"]:
        is_fat = (df["FATOR_AGREGADO"] == fat).astype(float)
        inter_fat[f"Pandemia_x_{fat}"] = d_pand * is_fat
        inter_fat[f"Pos_Pandemia_x_{fat}"] = d_pos * is_fat
    X_parts.append(pd.DataFrame(inter_fat, index=df.index))

    # Interações Regime × Bloco Econômico (ref: Mercosul)
    blocos_nao_ref = [b for b in sorted(df["BLOCO_MODELO"].unique()) if b != "Mercado Comum do Sul - Mercosul"]
    inter_bloco = {}
    for bl in blocos_nao_ref:
        is_bl = (df["BLOCO_MODELO"] == bl).astype(float)
        inter_bloco[f"Pandemia_x_{bl}"] = d_pand * is_bl
        inter_bloco[f"Pos_Pandemia_x_{bl}"] = d_pos * is_bl
    X_parts.append(pd.DataFrame(inter_bloco, index=df.index))

    # Efeitos fixos exógenos: Bloco, Mês e Capítulo CO_SH2
    dummies_bloco = pd.get_dummies(df["BLOCO_MODELO"], prefix="FE_Bloco", dtype=float)
    dummies_bloco = dummies_bloco.drop(columns=["FE_Bloco_Mercado Comum do Sul - Mercosul"])
    dummies_mes = pd.get_dummies(df["CO_MES"].astype(int), prefix="FE_Mes", drop_first=True, dtype=float)
    dummies_sh2 = pd.get_dummies(df["CO_SH2"], prefix="FE_SH2", drop_first=True, dtype=float)
    X_parts.extend([dummies_bloco, dummies_mes, dummies_sh2])

    X = pd.concat(X_parts, axis=1)

    resultados_coefs = []
    resultados_resumo = []
    heatmap_rows = []

    for alvo_col, alvo_nome in [("ln_fob", "VL_FOB"), ("ln_kg", "KG_LIQUIDO"), ("ln_preco", "preco_unitario")]:
        y = df[alvo_col].astype(float)
        mod = sm.WLS(y, X, weights=df["peso_pre"]).fit(cov_type="cluster", cov_kwds={"groups": df["CO_SH2"]})

        # Métricas ponderadas consistentes com WLS
        w = df["peso_pre"].values
        resid = mod.resid.values
        w_rmse = float(np.sqrt(np.average(resid ** 2, weights=w)))
        w_mae = float(np.average(np.abs(resid), weights=w))

        resultados_resumo.append({
            "modelo": "Modelo 2A (WLS Efeitos Fixos + Interações)",
            "variavel_alvo": alvo_nome,
            "n_obs": int(mod.nobs),
            "n_parametros": int(len(X.columns)),
            "n_clusters_sh2": int(df["CO_SH2"].nunique()),
            "r2": float(mod.rsquared),
            "r2_ajustado": float(mod.rsquared_adj),
            "rmse_log": w_rmse,
            "mae_log": w_mae,
        })

        termos_interesse = [
            c for c in X.columns
            if not c.startswith("FE_SH2_") and not c.startswith("FE_Mes_")
        ]
        ci = mod.conf_int()
        for termo in termos_interesse:
            b = float(mod.params[termo])
            resultados_coefs.append({
                "variavel_alvo": alvo_nome,
                "termo": termo,
                "beta": b,
                "se_cluster": float(mod.bse[termo]),
                "t_stat": float(mod.tvalues[termo]),
                "p_valor": float(mod.pvalues[termo]),
                "ci_low": float(ci.loc[termo, 0]),
                "ci_high": float(ci.loc[termo, 1]),
                "efeito_pct": pct_from_log_beta(b) if termo != "const" else np.nan,
            })

        # Efeito total estimado (%) para cada combinação (Fator Agregado × Bloco × Regime)
        for regime, base_col, pref in [
            ("Pandemia", "D_Pandemia", "Pandemia_x_"),
            ("Pos_Pandemia", "D_Pos_Pandemia", "Pos_Pandemia_x_"),
        ]:
            b_base = float(mod.params[base_col])
            for fat in ["Básicos", "Semimanufaturados", "Manufaturados"]:
                b_fat = float(mod.params.get(f"{pref}{fat}", 0.0))
                for bl in sorted(df["BLOCO_MODELO"].unique()):
                    b_bl = float(mod.params.get(f"{pref}{bl}", 0.0))
                    b_total = b_base + b_fat + b_bl
                    heatmap_rows.append({
                        "variavel_alvo": alvo_nome,
                        "regime": regime,
                        "FATOR_AGREGADO": fat,
                        "BLOCO_MODELO": bl,
                        "beta_total": b_total,
                        "efeito_total_pct": pct_from_log_beta(b_total),
                    })

    return {
        "m2a_resumo": pd.DataFrame(resultados_resumo),
        "m2a_coefs": pd.DataFrame(resultados_coefs),
        "m2a_efeitos_bloco_fator": pd.DataFrame(heatmap_rows),
    }


def executar_modelo_2b_preditivo(df_painel: pd.DataFrame) -> Dict[str, Any]:
    """
    Modelo 2B — Benchmark Preditivo Supervisionado (Baseline Sazonal vs. OLS vs. Ridge L2)
    no grão CO_SH2 × Bloco Econômico × Mês com efeitos de par (`PAR_SH2_BLOCO`) e
    divisão temporal estrita:
      - Treino: 2019–2022 (lags completos a partir de 2018)
      - Validação (seleção de alpha do Ridge): 2023
      - Teste final (out-of-sample intocado): 2024
    Na retransformação log -> US$ milhões utiliza-se a mediana condicional exp(y_hat),
    evitando a amplificação por heterocedasticidade de cauda de um fator smearing global
    sobre pares de grande porte.
    """
    features_num = [
        "ln_fob_lag1",
        "ln_fob_lag3",
        "ln_fob_lag12",
        "ln_fob_ma3",
        "ln_kg_lag1",
        "log10_preco_lag1",
        "share_mar_lag1",
        "ln_n_ufs_lag1",
    ]
    features_cat = ["PAR_SH2_BLOCO", "FATOR_AGREGADO", "CO_MES", "periodo_pandemia"]

    df_mod = df_painel.copy()
    df_mod["PAR_SH2_BLOCO"] = df_mod["CO_SH2"].astype(str) + "__" + df_mod["NO_BLOCO_ECONOMICO"].astype(str)
    df_mod = df_mod.dropna(subset=features_num + features_cat + ["ln_fob"]).copy()
    df_mod["CO_MES"] = df_mod["CO_MES"].astype(int).astype(str)

    # Divisão temporal rigorosa (zero vazamento de futuro)
    train = df_mod[df_mod["CO_ANO"].between(2019, 2022)].copy()
    val = df_mod[df_mod["CO_ANO"] == 2023].copy()
    test = df_mod[df_mod["CO_ANO"] == 2024].copy()

    preproc = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), features_num),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=True), features_cat),
        ]
    )

    X_tr, y_tr = train[features_num + features_cat], train["ln_fob"].values
    X_val, y_val = val[features_num + features_cat], val["ln_fob"].values
    X_te, y_te = test[features_num + features_cat], test["ln_fob"].values

    # 1) Baseline Ingênuo Sazonal: prevê ln_fob(t) = ln_fob(t-12)
    pred_val_naive_log = val["ln_fob_lag12"].values
    pred_te_naive_log = test["ln_fob_lag12"].values

    # 2) Regressão Linear Múltipla (OLS)
    pipe_ols = Pipeline([("prep", clone(preproc)), ("model", LinearRegression())])
    pipe_ols.fit(X_tr, y_tr)
    pred_val_ols_log = pipe_ols.predict(X_val)

    # 3) Regressão Ridge (Regularização L2) — busca de alpha na validação 2023
    alphas = [0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0]
    tuning_rows = []
    best_alpha = 1.0
    best_val_rmse = np.inf

    for a in alphas:
        pipe_r = Pipeline([("prep", clone(preproc)), ("model", Ridge(alpha=a))])
        pipe_r.fit(X_tr, y_tr)
        p_val = pipe_r.predict(X_val)
        m_val = calcular_metricas(y_val, p_val)
        m_val_usd = calcular_metricas(val["VL_FOB"].values / 1e6, np.exp(p_val) / 1e6)
        tuning_rows.append({
            "alpha": a,
            "val_r2_log": m_val["r2"],
            "val_rmse_log": m_val["rmse"],
            "val_mae_log": m_val["mae"],
            "val_r2_usd": m_val_usd["r2"],
            "val_wape_usd_pct": m_val_usd["wape_pct"],
        })
        if m_val["rmse"] < best_val_rmse:
            best_val_rmse = m_val["rmse"]
            best_alpha = a

    # Re-treinar OLS e Ridge (com best_alpha) em Treino + Validação (2019–2023) e avaliar no Teste 2024
    train_full = pd.concat([train, val], ignore_index=True)
    X_full, y_full = train_full[features_num + features_cat], train_full["ln_fob"].values

    pipe_ols_final = Pipeline([("prep", clone(preproc)), ("model", LinearRegression())])
    pipe_ols_final.fit(X_full, y_full)
    pred_te_ols_log = pipe_ols_final.predict(X_te)

    pipe_ridge_final = Pipeline([("prep", clone(preproc)), ("model", Ridge(alpha=best_alpha))])
    pipe_ridge_final.fit(X_full, y_full)
    pred_te_ridge_log = pipe_ridge_final.predict(X_te)

    # Predição na validação 2023 para o melhor Ridge
    pipe_ridge_val = Pipeline([("prep", clone(preproc)), ("model", Ridge(alpha=best_alpha))])
    pipe_ridge_val.fit(X_tr, y_tr)
    pred_val_ridge_log = pipe_ridge_val.predict(X_val)

    # Tabela comparativa consolidada (escala log e escala monetária US$ milhões via mediana condicional)
    comparativo = []
    avaliacoes = [
        ("Validação (2023)", "Baseline Sazonal (t-12)", y_val, pred_val_naive_log, val["VL_FOB"].values / 1e6, np.exp(pred_val_naive_log) / 1e6),
        ("Validação (2023)", "Regressão Linear (OLS)", y_val, pred_val_ols_log, val["VL_FOB"].values / 1e6, np.exp(pred_val_ols_log) / 1e6),
        ("Validação (2023)", f"Regressão Ridge (α={best_alpha:g})", y_val, pred_val_ridge_log, val["VL_FOB"].values / 1e6, np.exp(pred_val_ridge_log) / 1e6),
        ("Teste (2024)", "Baseline Sazonal (t-12)", y_te, pred_te_naive_log, test["VL_FOB"].values / 1e6, np.exp(pred_te_naive_log) / 1e6),
        ("Teste (2024)", "Regressão Linear (OLS)", y_te, pred_te_ols_log, test["VL_FOB"].values / 1e6, np.exp(pred_te_ols_log) / 1e6),
        ("Teste (2024)", f"Regressão Ridge (α={best_alpha:g})", y_te, pred_te_ridge_log, test["VL_FOB"].values / 1e6, np.exp(pred_te_ridge_log) / 1e6),
    ]
    for split, nome_mod, yt_log, yp_log, yt_usd, yp_usd in avaliacoes:
        ml = calcular_metricas(yt_log, yp_log)
        mu = calcular_metricas(yt_usd, yp_usd)
        comparativo.append({
            "conjunto": split,
            "modelo": nome_mod,
            "n_obs": int(len(yt_log)),
            "r2_log": ml["r2"],
            "rmse_log": ml["rmse"],
            "mae_log": ml["mae"],
            "r2_usd": mu["r2"],
            "rmse_usd_mi": mu["rmse"],
            "mae_usd_mi": mu["mae"],
            "wape_usd_pct": mu["wape_pct"],
        })

    # Predições detalhadas no Teste 2024 (para diagnóstico visual e Dashboard)
    df_pred_test = test[[
        "ID_TEMPO", "DATA_REF", "CO_ANO", "CO_MES", "ANO_MES", "CO_SH2", "NO_SH2_POR",
        "FATOR_AGREGADO", "NO_BLOCO_ECONOMICO", "VL_FOB", "ln_fob"
    ]].copy()
    df_pred_test["pred_naive_log"] = pred_te_naive_log
    df_pred_test["pred_ols_log"] = pred_te_ols_log
    df_pred_test["pred_ridge_log"] = pred_te_ridge_log
    df_pred_test["VL_FOB_MI"] = df_pred_test["VL_FOB"] / 1e6
    df_pred_test["pred_naive_mi"] = np.exp(pred_te_naive_log) / 1e6
    df_pred_test["pred_ols_mi"] = np.exp(pred_te_ols_log) / 1e6
    df_pred_test["pred_ridge_mi"] = np.exp(pred_te_ridge_log) / 1e6
    df_pred_test["residuo_ridge_log"] = df_pred_test["ln_fob"] - df_pred_test["pred_ridge_log"]

    # Coeficientes padronizados (Ridge vs. OLS) para interpretabilidade
    prep_fit = pipe_ridge_final.named_steps["prep"]
    feat_names = list(prep_fit.get_feature_names_out())
    coefs_ridge = pipe_ridge_final.named_steps["model"].coef_
    coefs_ols = pipe_ols_final.named_steps["model"].coef_
    df_coefs_pred = pd.DataFrame({
        "feature": feat_names,
        "coef_ols": coefs_ols,
        "coef_ridge": coefs_ridge,
    })

    meta = {
        "n_train_2019_2022": int(len(train)),
        "n_val_2023": int(len(val)),
        "n_test_2024": int(len(test)),
        "best_alpha_ridge": float(best_alpha),
        "n_features_ohe": int(len(feat_names)),
        "n_pares_sh2_bloco": int(df_mod["PAR_SH2_BLOCO"].nunique()),
    }

    return {
        "m2b_comparativo": pd.DataFrame(comparativo),
        "m2b_tuning": pd.DataFrame(tuning_rows),
        "m2b_pred_test_2024": df_pred_test,
        "m2b_coefs_pred": df_coefs_pred,
        "m2b_meta": meta,
    }


# =============================================================================
# 5. PIPELINE COMPLETO E PERSISTÊNCIA DE ARTEFATOS EM `data/processed/modeling/`
# =============================================================================
def executar_pipeline_modelagem(
    db_path: Path = DUCKDB_PATH,
    out_dir: Path = MODELING_DIR,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Executa toda a modelagem do Plano A e salva artefatos leves em Parquet/JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)

    if verbose:
        print("[Modelagem P2] 1/4 Extraindo bases agregadas do DuckDB...")
    bases = extrair_bases_duckdb(db_path)

    if verbose:
        print("[Modelagem P2] 2/4 Ajustando Modelo 1 (Regressão Multilinear Temporal + Contrafactual)...")
    res_m1 = executar_modelo_1(bases)

    if verbose:
        print("[Modelagem P2] 3/4 Preparando painel CO_SH2 × Bloco × Mês e ajustando Modelo 2A (Interações OLS)...")
    df_painel_feat = preparar_features_painel(bases["painel"])
    res_m2a = executar_modelo_2a_inferencia(df_painel_feat)

    if verbose:
        print("[Modelagem P2] 4/4 Treinando e validando Modelo 2B (Baseline vs. OLS vs. Ridge L2)...")
    res_m2b = executar_modelo_2b_preditivo(df_painel_feat)

    # Persistência em Parquet e JSON (leitura instantânea pelo Dashboard Streamlit e Notebook)
    tabelas_salvar = {
        "base_nacional": bases["nacional"],
        "base_fator": bases["fator"],
        "base_sh2_meta": bases["sh2_meta"],
        "base_sh2_mensal": bases["sh2_mensal"],
        "base_uf_ano": bases["uf_ano"],
        "base_painel_resumo": bases["painel"],
        "m1_resumos": res_m1["m1_resumos"],
        "m1_coefs": res_m1["m1_coefs"],
        "m1_series": res_m1["m1_series"],
        "m2a_resumo": res_m2a["m2a_resumo"],
        "m2a_coefs": res_m2a["m2a_coefs"],
        "m2a_efeitos_bloco_fator": res_m2a["m2a_efeitos_bloco_fator"],
        "m2b_comparativo": res_m2b["m2b_comparativo"],
        "m2b_tuning": res_m2b["m2b_tuning"],
        "m2b_pred_test_2024": res_m2b["m2b_pred_test_2024"],
        "m2b_coefs_pred": res_m2b["m2b_coefs_pred"],
    }
    for nome, df in tabelas_salvar.items():
        df.to_parquet(out_dir / f"{nome}.parquet", index=False)

    with open(out_dir / "m2b_meta.json", "w", encoding="utf-8") as f:
        json.dump(res_m2b["m2b_meta"], f, indent=2, ensure_ascii=False)

    if verbose:
        print(f"[Modelagem P2] Concluído! {len(tabelas_salvar)} tabelas salvas em {out_dir}.")

    return {
        "bases": bases,
        "m1": res_m1,
        "m2a": res_m2a,
        "m2b": res_m2b,
    }


if __name__ == "__main__":
    resultado = executar_pipeline_modelagem(verbose=True)

    print("\n================ RESUMO MODELO 1 — BRASIL TOTAL ================")
    m1_br = resultado["m1"]["m1_resumos"]
    cols_br = [
        "variavel_alvo", "r2_ajustado", "efeito_pandemia_pct", "p_pandemia",
        "efeito_pos_pandemia_pct", "p_pos_pandemia", "p_quebra_estrutural",
        "mape_nivel_pct", "cv_ols_mape_pct", "cv_naive_mape_pct"
    ]
    print(m1_br[m1_br["serie"] == "Brasil Total"][cols_br].to_string(index=False))

    print("\n================ RESUMO MODELO 1 — FATORES AGREGADOS (VL_FOB) ================")
    m1_fat = m1_br[m1_br["serie"].str.startswith("Fator:") & (m1_br["variavel_alvo"] == "VL_FOB")]
    print(m1_fat[["serie", "r2_ajustado", "efeito_pandemia_pct", "p_pandemia", "efeito_pos_pandemia_pct", "p_pos_pandemia"]].to_string(index=False))

    print("\n================ RESUMO MODELO 2A — PAINEL INTERAÇÕES ================")
    print(resultado["m2a"]["m2a_resumo"].to_string(index=False))

    print("\n================ RESUMO MODELO 2B — COMPARATIVO PREDITIVO ================")
    print(resultado["m2b"]["m2b_comparativo"].to_string(index=False))
    print("Meta 2B:", resultado["m2b"]["m2b_meta"])
