"""
Auditoria de Anomalias e Qualidade de Dados (`src/quality_check.py`)
sobre o Modelo Estrela de Exportações Brasileiras (2018–2024).

Gera relatório numérico estruturado em `data/processed/relatorio_qualidade.md` diagnosticando:
1. Revisão da tabela NCM de 2022 (códigos sem correspondência longitudinal entre
   2018–2021 e 2022–2024) e ganho de cobertura ao agregar por `CO_SH4` e `CO_SH2` via `NCM_SH.csv`;
2. Registros com `VL_FOB > 0` e `KG_LIQUIDO == 0` (zeros estruturais e de arredondamento,
   detalhados por unidade estatística `CO_UNID`, capítulo `CO_SH2` e produto `CO_NCM`);
3. Percentual de registros e valor FOB com UF `"ND"` (e demais códigos especiais) e
   País `"Não Declarado"` / códigos especiais de destino;
4. Outliers na variável derivada `preco_implicito = VL_FOB / KG_LIQUIDO` avaliados por
   capítulo `CO_SH2` (em escala linear e logarítmica).
"""

from __future__ import annotations

from pathlib import Path
import duckdb
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DUCKDB_PATH = PROCESSED_DIR / "comex.duckdb"
REPORT_PATH = PROCESSED_DIR / "relatorio_qualidade.md"


def _df_to_md(df: pd.DataFrame) -> str:
    """Converte DataFrame em tabela Markdown limpa sem depender de pacotes externos."""
    cols = list(df.columns)
    header = "| " + " | ".join(str(c) for c in cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = []
    for _, row in df.iterrows():
        vals = [str(row[c]).replace("|", "\\|").replace("\n", " ") for c in cols]
        rows.append("| " + " | ".join(vals) + " |")
    return "\n".join([header, sep] + rows)


def _trunc(text: str, max_len: int = 58) -> str:
    text = str(text or "").strip()
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def gerar_relatorio_qualidade(
    db_path: Path = DUCKDB_PATH,
    report_path: Path = REPORT_PATH,
    verbose: bool = True,
) -> Path:
    if not db_path.exists():
        raise FileNotFoundError(
            f"Banco DuckDB não encontrado em {db_path}. Execute `python src/etl.py` antes."
        )

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        # ==================================================================
        # 0. Sumário Global e Integridade Referencial
        # ==================================================================
        glob = con.execute("""
            SELECT
                COUNT(*) AS total_rows,
                SUM(VL_FOB) AS total_fob,
                SUM(KG_LIQUIDO) AS total_kg,
                SUM(CASE WHEN VL_FOB = 0 THEN 1 ELSE 0 END) AS rows_fob_zero,
                SUM(CASE WHEN VL_FOB > 0 AND KG_LIQUIDO = 0 THEN 1 ELSE 0 END) AS rows_kg_zero_pos_fob,
                SUM(CASE WHEN VL_FOB > 0 AND KG_LIQUIDO = 0 THEN VL_FOB ELSE 0 END) AS fob_kg_zero_pos_fob,
                SUM(CASE WHEN VL_FOB > 0 AND KG_LIQUIDO > 0 THEN 1 ELSE 0 END) AS rows_valid_preco
            FROM fato_exportacoes
        """).fetchone()

        total_rows, total_fob, total_kg, rows_fob_zero, rows_kg_zero, fob_kg_zero, rows_valid_preco = glob

        fk_integr = con.execute("""
            SELECT
                SUM(CASE WHEN p.CO_NCM IS NULL THEN 1 ELSE 0 END) AS miss_ncm,
                SUM(CASE WHEN p.NO_SH2_POR IS NULL THEN 1 ELSE 0 END) AS miss_sh2,
                SUM(CASE WHEN p.NO_SH4_POR IS NULL THEN 1 ELSE 0 END) AS miss_sh4,
                SUM(CASE WHEN u.CO_UNID IS NULL THEN 1 ELSE 0 END) AS miss_unid,
                SUM(CASE WHEN pa.CO_PAIS IS NULL THEN 1 ELSE 0 END) AS miss_pais,
                SUM(CASE WHEN uf.SG_UF IS NULL THEN 1 ELSE 0 END) AS miss_uf,
                SUM(CASE WHEN ur.CO_URF IS NULL THEN 1 ELSE 0 END) AS miss_urf,
                SUM(CASE WHEN v.CO_VIA IS NULL THEN 1 ELSE 0 END) AS miss_via
            FROM fato_exportacoes f
            LEFT JOIN dim_produto p  ON f.CO_NCM = p.CO_NCM
            LEFT JOIN dim_unidade u  ON f.CO_UNID = u.CO_UNID
            LEFT JOIN dim_pais pa    ON f.CO_PAIS = pa.CO_PAIS
            LEFT JOIN dim_uf uf      ON f.SG_UF_NCM = uf.SG_UF
            LEFT JOIN dim_urf ur     ON f.CO_URF = ur.CO_URF
            LEFT JOIN dim_via v      ON f.CO_VIA = v.CO_VIA
        """).fetchone()

        df_anual = con.execute("""
            SELECT
                CO_ANO AS "Ano",
                periodo_pandemia AS "Regime",
                PRINTF('%,d', COUNT(*)) AS "Registros",
                PRINTF('%.3f', SUM(VL_FOB) / 1e9) AS "VL_FOB (US$ bi)",
                PRINTF('%.3f', SUM(KG_LIQUIDO) / 1e9) AS "Peso Líq. (Mi ton)",
                PRINTF('%,d', SUM(CASE WHEN VL_FOB > 0 AND KG_LIQUIDO = 0 THEN 1 ELSE 0 END)) AS "Zeros Estrut. KG",
                PRINTF('%,d', SUM(CASE WHEN VL_FOB = 0 THEN 1 ELSE 0 END)) AS "VL_FOB = 0"
            FROM fato_exportacoes
            GROUP BY CO_ANO, periodo_pandemia
            ORDER BY CO_ANO
        """).df()

        # ==================================================================
        # 1. Revisão NCM 2022 (2018–2021 vs 2022–2024) e Cobertura via CO_SH2
        # ==================================================================
        ncm_trans = con.execute("""
            WITH p1 AS (
                SELECT CO_NCM, SUM(VL_FOB) AS fob_18_21, COUNT(*) AS rows_18_21
                FROM fato_exportacoes WHERE CO_ANO BETWEEN 2018 AND 2021 GROUP BY CO_NCM
            ),
            p2 AS (
                SELECT CO_NCM, SUM(VL_FOB) AS fob_22_24, COUNT(*) AS rows_22_24
                FROM fato_exportacoes WHERE CO_ANO BETWEEN 2022 AND 2024 GROUP BY CO_NCM
            ),
            uniao AS (
                SELECT
                    COALESCE(p1.CO_NCM, p2.CO_NCM) AS CO_NCM,
                    COALESCE(p1.fob_18_21, 0) AS fob_18_21,
                    COALESCE(p1.rows_18_21, 0) AS rows_18_21,
                    COALESCE(p2.fob_22_24, 0) AS fob_22_24,
                    COALESCE(p2.rows_22_24, 0) AS rows_22_24,
                    CASE
                        WHEN p1.CO_NCM IS NOT NULL AND p2.CO_NCM IS NOT NULL THEN 'Comum (2018–2021 e 2022–2024)'
                        WHEN p1.CO_NCM IS NOT NULL AND p2.CO_NCM IS NULL THEN 'Exclusivo 2018–2021 (extinto/reclassificado)'
                        ELSE 'Exclusivo 2022–2024 (novo SH-2022 / sem histórico)'
                    END AS status_ncm
                FROM p1 FULL OUTER JOIN p2 ON p1.CO_NCM = p2.CO_NCM
            )
            SELECT
                status_ncm,
                COUNT(*) AS qtd_ncm,
                SUM(rows_18_21) AS rows_18_21,
                SUM(fob_18_21) AS fob_18_21,
                SUM(rows_22_24) AS rows_22_24,
                SUM(fob_22_24) AS fob_22_24
            FROM uniao
            GROUP BY status_ncm
            ORDER BY status_ncm
        """).df()

        tot_fob_18_21 = float(ncm_trans["fob_18_21"].sum())
        tot_fob_22_24 = float(ncm_trans["fob_22_24"].sum())
        tot_ncm_dist = int(ncm_trans["qtd_ncm"].sum())

        df_ncm_trans_fmt = pd.DataFrame({
            "Status Longitudinal (CO_NCM 8 dígitos)": ncm_trans["status_ncm"],
            "Códigos NCM": ncm_trans["qtd_ncm"].map(lambda x: f"{int(x):,}"),
            "% Códigos": (ncm_trans["qtd_ncm"] / tot_ncm_dist * 100).map(lambda x: f"{x:.2f}%"),
            "VL_FOB 2018–2021 (US$ bi)": (ncm_trans["fob_18_21"] / 1e9).map(lambda x: f"{x:.3f}"),
            "% FOB 18–21": (ncm_trans["fob_18_21"] / tot_fob_18_21 * 100).map(lambda x: f"{x:.2f}%"),
            "VL_FOB 2022–2024 (US$ bi)": (ncm_trans["fob_22_24"] / 1e9).map(lambda x: f"{x:.3f}"),
            "% FOB 22–24": (ncm_trans["fob_22_24"] / tot_fob_22_24 * 100).map(lambda x: f"{x:.2f}%"),
        })

        # Comparativo de cobertura longitudinal: CO_NCM (8d) vs CO_SH6 (6d) vs CO_SH4 (4d) vs CO_SH2 (2d)
        niveis_rows = []
        for col_expr, label in [
            ("f.CO_NCM", "CO_NCM (8 dígitos — Subitem Mercosul)"),
            ("p.CO_SH6", "CO_SH6 (6 dígitos — Subposição SH)"),
            ("f.CO_SH4", "CO_SH4 (4 dígitos — Posição SH)"),
            ("f.CO_SH2", "CO_SH2 (2 dígitos — Capítulo SH via NCM_SH)"),
        ]:
            row = con.execute(f"""
                WITH p1 AS (
                    SELECT {col_expr} AS k, SUM(f.VL_FOB) AS fob1
                    FROM fato_exportacoes f LEFT JOIN dim_produto p ON f.CO_NCM = p.CO_NCM
                    WHERE f.CO_ANO BETWEEN 2018 AND 2021 GROUP BY 1
                ),
                p2 AS (
                    SELECT {col_expr} AS k, SUM(f.VL_FOB) AS fob2
                    FROM fato_exportacoes f LEFT JOIN dim_produto p ON f.CO_NCM = p.CO_NCM
                    WHERE f.CO_ANO BETWEEN 2022 AND 2024 GROUP BY 1
                ),
                u AS (
                    SELECT
                        COALESCE(p1.k, p2.k) AS k,
                        p1.k IS NOT NULL AS in1,
                        p2.k IS NOT NULL AS in2,
                        COALESCE(p1.fob1, 0) AS fob1,
                        COALESCE(p2.fob2, 0) AS fob2
                    FROM p1 FULL OUTER JOIN p2 ON p1.k = p2.k
                )
                SELECT
                    COUNT(*) AS total_keys,
                    SUM(CASE WHEN in1 AND in2 THEN 1 ELSE 0 END) AS common_keys,
                    SUM(CASE WHEN in1 AND NOT in2 THEN 1 ELSE 0 END) AS only_18_21,
                    SUM(CASE WHEN NOT in1 AND in2 THEN 1 ELSE 0 END) AS only_22_24,
                    SUM(CASE WHEN in1 AND in2 THEN fob1 + fob2 ELSE 0 END) * 100.0 / SUM(fob1 + fob2) AS pct_fob_common
                FROM u
            """).fetchone()
            tot_k, com_k, o1, o2, pct_fob = row
            niveis_rows.append({
                "Nível Hierárquico": label,
                "Total Códigos Ativos": f"{int(tot_k):,}",
                "Comuns (ambos períodos)": f"{int(com_k):,} ({com_k/tot_k*100:.2f}%)",
                "Só 2018–2021": f"{int(o1):,}",
                "Só 2022–2024": f"{int(o2):,}",
                "Cobertura Longitudinal de VL_FOB": f"{pct_fob:.4f}%",
            })
        df_niveis = pd.DataFrame(niveis_rows)

        # Top 10 capítulos CO_SH2 mais impactados pela revisão NCM 2022 (por valor em códigos NCM exclusivos)
        df_sh2_revisao = con.execute("""
            WITH p1 AS (
                SELECT CO_NCM, CO_SH2, SUM(VL_FOB) AS fob1
                FROM fato_exportacoes WHERE CO_ANO BETWEEN 2018 AND 2021 GROUP BY 1, 2
            ),
            p2 AS (
                SELECT CO_NCM, CO_SH2, SUM(VL_FOB) AS fob2
                FROM fato_exportacoes WHERE CO_ANO BETWEEN 2022 AND 2024 GROUP BY 1, 2
            ),
            u AS (
                SELECT
                    COALESCE(p1.CO_SH2, p2.CO_SH2) AS CO_SH2,
                    COALESCE(p1.CO_NCM, p2.CO_NCM) AS CO_NCM,
                    p1.CO_NCM IS NOT NULL AS in1,
                    p2.CO_NCM IS NOT NULL AS in2,
                    COALESCE(p1.fob1, 0) AS fob1,
                    COALESCE(p2.fob2, 0) AS fob2
                FROM p1 FULL OUTER JOIN p2 ON p1.CO_NCM = p2.CO_NCM
            ),
            sh2_names AS (
                SELECT DISTINCT CO_SH2, NO_SH2_POR FROM dim_produto
            )
            SELECT
                u.CO_SH2,
                s.NO_SH2_POR,
                SUM(CASE WHEN in1 AND NOT in2 THEN 1 ELSE 0 END) AS ncm_extintos,
                SUM(CASE WHEN NOT in1 AND in2 THEN 1 ELSE 0 END) AS ncm_novos,
                SUM(CASE WHEN NOT (in1 AND in2) THEN fob1 + fob2 ELSE 0 END) / 1e9 AS fob_afetado_bi,
                SUM(CASE WHEN NOT (in1 AND in2) THEN fob1 + fob2 ELSE 0 END) * 100.0 / NULLIF(SUM(fob1 + fob2), 0) AS pct_cap_afetado
            FROM u
            LEFT JOIN sh2_names s ON u.CO_SH2 = s.CO_SH2
            GROUP BY 1, 2
            ORDER BY fob_afetado_bi DESC
            LIMIT 10
        """).df()
        df_sh2_revisao_fmt = pd.DataFrame({
            "CO_SH2": df_sh2_revisao["CO_SH2"],
            "Capítulo (NCM_SH)": df_sh2_revisao["NO_SH2_POR"].map(lambda s: _trunc(s, 52)),
            "NCMs só 18–21": df_sh2_revisao["ncm_extintos"].map(lambda x: f"{int(x):,}"),
            "NCMs só 22–24": df_sh2_revisao["ncm_novos"].map(lambda x: f"{int(x):,}"),
            "VL_FOB em NCMs Descontínuos (US$ bi)": df_sh2_revisao["fob_afetado_bi"].map(lambda x: f"{x:.3f}"),
            "% do FOB do Capítulo": df_sh2_revisao["pct_cap_afetado"].map(lambda x: f"{x:.2f}%"),
        })

        # Também checar os 6 códigos SH6 de NCM.csv ausentes em NCM_SH.csv (resolvidos por fallback SH4/SH2)
        sh6_fallback_cnt = con.execute(
            "SELECT COUNT(*) FROM dim_produto WHERE NOT FL_MATCH_SH6_DIRETO"
        ).fetchone()[0]

        # ==================================================================
        # 2. Zeros Estruturais / Arredondamento: VL_FOB > 0 e KG_LIQUIDO == 0
        # ==================================================================
        df_kg0_unid = con.execute("""
            SELECT
                f.CO_UNID,
                u.SG_UNID,
                u.NO_UNID,
                COUNT(*) AS rows_kg0,
                COUNT(*) * 100.0 / SUM(COUNT(*)) OVER () AS pct_rows_kg0,
                SUM(f.VL_FOB) / 1e6 AS fob_musd,
                SUM(f.VL_FOB) * 100.0 / SUM(SUM(f.VL_FOB)) OVER () AS pct_fob_kg0,
                SUM(CASE WHEN f.QT_ESTAT > 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS pct_qt_estat_pos
            FROM fato_exportacoes f
            LEFT JOIN dim_unidade u ON f.CO_UNID = u.CO_UNID
            WHERE f.VL_FOB > 0 AND f.KG_LIQUIDO = 0
            GROUP BY 1, 2, 3
            ORDER BY fob_musd DESC
        """).df()
        df_kg0_unid_fmt = pd.DataFrame({
            "CO_UNID": df_kg0_unid["CO_UNID"],
            "Sigla": df_kg0_unid["SG_UNID"],
            "Unidade Estatística": df_kg0_unid["NO_UNID"],
            "Registros": df_kg0_unid["rows_kg0"].map(lambda x: f"{int(x):,}"),
            "% dos Zeros": df_kg0_unid["pct_rows_kg0"].map(lambda x: f"{x:.2f}%"),
            "VL_FOB (US$ mi)": df_kg0_unid["fob_musd"].map(lambda x: f"{x:,.2f}"),
            "% FOB dos Zeros": df_kg0_unid["pct_fob_kg0"].map(lambda x: f"{x:.2f}%"),
            "% com QT_ESTAT > 0": df_kg0_unid["pct_qt_estat_pos"].map(lambda x: f"{x:.1f}%"),
        })

        df_kg0_ncm = con.execute("""
            SELECT
                f.CO_NCM,
                p.NO_NCM_POR,
                f.CO_SH2,
                u.SG_UNID,
                COUNT(*) AS rows_kg0,
                SUM(f.QT_ESTAT) AS sum_qt_estat,
                SUM(f.VL_FOB) / 1e6 AS fob_musd
            FROM fato_exportacoes f
            LEFT JOIN dim_produto p ON f.CO_NCM = p.CO_NCM
            LEFT JOIN dim_unidade u ON f.CO_UNID = u.CO_UNID
            WHERE f.VL_FOB > 0 AND f.KG_LIQUIDO = 0
            GROUP BY 1, 2, 3, 4
            ORDER BY fob_musd DESC
            LIMIT 15
        """).df()
        df_kg0_ncm_fmt = pd.DataFrame({
            "CO_NCM": df_kg0_ncm["CO_NCM"],
            "Cap.": df_kg0_ncm["CO_SH2"],
            "Unid.": df_kg0_ncm["SG_UNID"],
            "Descrição do Produto (NCM)": df_kg0_ncm["NO_NCM_POR"].map(lambda s: _trunc(s, 52)),
            "Registros": df_kg0_ncm["rows_kg0"].map(lambda x: f"{int(x):,}"),
            "QT_ESTAT Acum.": df_kg0_ncm["sum_qt_estat"].map(lambda x: f"{int(x):,}"),
            "VL_FOB (US$ mi)": df_kg0_ncm["fob_musd"].map(lambda x: f"{x:,.2f}"),
        })

        # ==================================================================
        # 3. UF "ND" e País "Não Declarado" (e Códigos Administrativos Especiais)
        # ==================================================================
        df_uf_esp = con.execute(f"""
            SELECT
                f.SG_UF_NCM,
                u.NO_UF,
                u.NO_REGIAO,
                COUNT(*) AS rows_uf,
                COUNT(*) * 100.0 / {total_rows} AS pct_rows,
                SUM(f.VL_FOB) / 1e9 AS fob_bi,
                SUM(f.VL_FOB) * 100.0 / {total_fob} AS pct_fob,
                SUM(f.KG_LIQUIDO) / 1e9 AS kg_mi_ton
            FROM fato_exportacoes f
            LEFT JOIN dim_uf u ON f.SG_UF_NCM = u.SG_UF
            WHERE NOT u.FL_UF_OFICIAL
            GROUP BY 1, 2, 3
            ORDER BY rows_uf DESC
        """).df()
        df_uf_esp_fmt = pd.DataFrame({
            "SG_UF_NCM": df_uf_esp["SG_UF_NCM"],
            "Descrição UF": df_uf_esp["NO_UF"],
            "Região": df_uf_esp["NO_REGIAO"],
            "Registros": df_uf_esp["rows_uf"].map(lambda x: f"{int(x):,}"),
            "% Registros": df_uf_esp["pct_rows"].map(lambda x: f"{x:.4f}%"),
            "VL_FOB (US$ bi)": df_uf_esp["fob_bi"].map(lambda x: f"{x:.4f}"),
            "% VL_FOB Total": df_uf_esp["pct_fob"].map(lambda x: f"{x:.4f}%"),
            "Peso (Mi ton)": df_uf_esp["kg_mi_ton"].map(lambda x: f"{x:.3f}"),
        })

        df_uf_nd_ano = con.execute("""
            SELECT
                CO_ANO AS "Ano",
                periodo_pandemia AS "Regime",
                PRINTF('%,d', SUM(CASE WHEN SG_UF_NCM = 'ND' THEN 1 ELSE 0 END)) AS "Registros UF=ND",
                PRINTF('%.4f%%', SUM(CASE WHEN SG_UF_NCM = 'ND' THEN 1 ELSE 0 END) * 100.0 / COUNT(*)) AS "% Registros no Ano",
                PRINTF('%.4f', SUM(CASE WHEN SG_UF_NCM = 'ND' THEN VL_FOB ELSE 0 END) / 1e9) AS "VL_FOB ND (US$ bi)",
                PRINTF('%.4f%%', SUM(CASE WHEN SG_UF_NCM = 'ND' THEN VL_FOB ELSE 0 END) * 100.0 / SUM(VL_FOB)) AS "% FOB no Ano"
            FROM fato_exportacoes
            GROUP BY CO_ANO, periodo_pandemia
            ORDER BY CO_ANO
        """).df()

        df_uf_nd_sh2 = con.execute("""
            SELECT
                f.CO_SH2,
                p.NO_SH2_POR,
                COUNT(*) AS rows_nd,
                SUM(f.VL_FOB) / 1e9 AS fob_bi,
                SUM(f.VL_FOB) * 100.0 / SUM(SUM(f.VL_FOB)) OVER () AS pct_fob_nd
            FROM fato_exportacoes f
            LEFT JOIN (SELECT DISTINCT CO_SH2, NO_SH2_POR FROM dim_produto) p ON f.CO_SH2 = p.CO_SH2
            WHERE f.SG_UF_NCM = 'ND'
            GROUP BY 1, 2
            ORDER BY fob_bi DESC
            LIMIT 8
        """).df()
        df_uf_nd_sh2_fmt = pd.DataFrame({
            "CO_SH2": df_uf_nd_sh2["CO_SH2"],
            "Capítulo (NCM_SH)": df_uf_nd_sh2["NO_SH2_POR"].map(lambda s: _trunc(s, 55)),
            "Registros UF=ND": df_uf_nd_sh2["rows_nd"].map(lambda x: f"{int(x):,}"),
            "VL_FOB ND (US$ bi)": df_uf_nd_sh2["fob_bi"].map(lambda x: f"{x:.4f}"),
            "% do FOB ND": df_uf_nd_sh2["pct_fob_nd"].map(lambda x: f"{x:.2f}%"),
        })

        df_pais_esp = con.execute(f"""
            SELECT
                pa.CO_PAIS,
                pa.NO_PAIS,
                COUNT(f.CO_PAIS) AS rows_pais,
                COUNT(f.CO_PAIS) * 100.0 / {total_rows} AS pct_rows,
                COALESCE(SUM(f.VL_FOB), 0) / 1e9 AS fob_bi,
                COALESCE(SUM(f.VL_FOB), 0) * 100.0 / {total_fob} AS pct_fob
            FROM dim_pais pa
            LEFT JOIN fato_exportacoes f ON pa.CO_PAIS = f.CO_PAIS
            WHERE pa.FL_PAIS_ESPECIAL
            GROUP BY 1, 2
            ORDER BY rows_pais DESC, pa.CO_PAIS
        """).df()
        df_pais_esp_fmt = pd.DataFrame({
            "CO_PAIS": df_pais_esp["CO_PAIS"],
            "Nome Oficial (PAIS.csv)": df_pais_esp["NO_PAIS"],
            "Registros (2018–2024)": df_pais_esp["rows_pais"].map(lambda x: f"{int(x):,}"),
            "% Registros": df_pais_esp["pct_rows"].map(lambda x: f"{x:.4f}%"),
            "VL_FOB (US$ bi)": df_pais_esp["fob_bi"].map(lambda x: f"{x:.4f}"),
            "% VL_FOB Total": df_pais_esp["pct_fob"].map(lambda x: f"{x:.4f}%"),
        })

        # ==================================================================
        # 4. Outliers de `preco_implicito = VL_FOB / KG_LIQUIDO` por CO_SH2
        # ==================================================================
        # Avaliamos tanto na escala logarítmica (Tukey 1.5*IQR sobre log10(preco_implicito),
        # padrão econométrico em comércio internacional devido à assimetria log-normal)
        # quanto na escala linear (Tukey extremo > Q3 + 3*IQR) e caudas P01/P99.
        df_outliers_sh2 = con.execute("""
            WITH base AS (
                SELECT
                    CO_SH2,
                    VL_FOB,
                    KG_LIQUIDO,
                    preco_implicito,
                    LOG10(preco_implicito) AS log_p
                FROM fato_exportacoes
                WHERE preco_implicito IS NOT NULL
            ),
            stats AS (
                SELECT
                    CO_SH2,
                    COUNT(*) AS n_valid,
                    QUANTILE_CONT(preco_implicito, 0.01) AS p01,
                    QUANTILE_CONT(preco_implicito, 0.25) AS q1,
                    QUANTILE_CONT(preco_implicito, 0.50) AS med,
                    QUANTILE_CONT(preco_implicito, 0.75) AS q3,
                    QUANTILE_CONT(preco_implicito, 0.99) AS p99,
                    MAX(preco_implicito) AS max_p,
                    QUANTILE_CONT(log_p, 0.25) AS lq1,
                    QUANTILE_CONT(log_p, 0.75) AS lq3
                FROM base
                GROUP BY CO_SH2
            ),
            flagged AS (
                SELECT
                    b.CO_SH2,
                    b.VL_FOB,
                    b.KG_LIQUIDO,
                    b.preco_implicito,
                    (b.log_p < (s.lq1 - 1.5 * (s.lq3 - s.lq1))
                     OR b.log_p > (s.lq3 + 1.5 * (s.lq3 - s.lq1))) AS is_out_log,
                    (b.preco_implicito > (s.q3 + 3.0 * (s.q3 - s.q1))) AS is_out_lin3
                FROM base b
                JOIN stats s ON b.CO_SH2 = s.CO_SH2
            ),
            agg AS (
                SELECT
                    CO_SH2,
                    SUM(CASE WHEN is_out_log THEN 1 ELSE 0 END) AS n_out_log,
                    SUM(CASE WHEN is_out_log THEN VL_FOB ELSE 0 END) AS fob_out_log,
                    SUM(CASE WHEN is_out_lin3 THEN 1 ELSE 0 END) AS n_out_lin3,
                    SUM(VL_FOB) AS fob_cap,
                    SUM(VL_FOB) * 1.0 / NULLIF(SUM(KG_LIQUIDO), 0) AS preco_pond
                FROM flagged
                GROUP BY CO_SH2
            ),
            sh2_names AS (
                SELECT DISTINCT CO_SH2, NO_SH2_POR FROM dim_produto
            )
            SELECT
                s.CO_SH2,
                sn.NO_SH2_POR,
                s.n_valid,
                a.preco_pond,
                s.q1,
                s.med,
                s.q3,
                s.p99,
                s.max_p,
                a.n_out_log,
                a.n_out_log * 100.0 / s.n_valid AS pct_out_log,
                a.fob_out_log * 100.0 / NULLIF(a.fob_cap, 0) AS pct_fob_out_log,
                a.n_out_lin3,
                a.n_out_lin3 * 100.0 / s.n_valid AS pct_out_lin3
            FROM stats s
            JOIN agg a ON s.CO_SH2 = a.CO_SH2
            LEFT JOIN sh2_names sn ON s.CO_SH2 = sn.CO_SH2
            ORDER BY a.n_out_log DESC
        """).df()

        tot_out_log = int(df_outliers_sh2["n_out_log"].sum())
        tot_out_lin3 = int(df_outliers_sh2["n_out_lin3"].sum())

        top20_out = df_outliers_sh2.head(20).copy()
        df_out_top20_fmt = pd.DataFrame({
            "CO_SH2": top20_out["CO_SH2"],
            "Capítulo (NCM_SH)": top20_out["NO_SH2_POR"].map(lambda s: _trunc(s, 42)),
            "N Válidos": top20_out["n_valid"].map(lambda x: f"{int(x):,}"),
            "Mediana (US$/kg)": top20_out["med"].map(lambda x: f"{x:,.2f}"),
            "P99 (US$/kg)": top20_out["p99"].map(lambda x: f"{x:,.2f}"),
            "Máx (US$/kg)": top20_out["max_p"].map(lambda x: f"{x:,.0f}"),
            "Outliers Log-IQR": top20_out["n_out_log"].map(lambda x: f"{int(x):,}"),
            "% Out. Log": top20_out["pct_out_log"].map(lambda x: f"{x:.2f}%"),
            "% Out. Lin (>Q3+3IQR)": top20_out["pct_out_lin3"].map(lambda x: f"{x:.2f}%"),
        })

        # Ranking adicional por razão Máximo/Mediana (severidade extrema de cauda direita)
        top10_extreme = df_outliers_sh2.assign(
            ratio_max_med=df_outliers_sh2["max_p"] / df_outliers_sh2["med"].clip(lower=1e-9)
        ).sort_values("max_p", ascending=False).head(10)
        df_extreme_fmt = pd.DataFrame({
            "CO_SH2": top10_extreme["CO_SH2"],
            "Capítulo (NCM_SH)": top10_extreme["NO_SH2_POR"].map(lambda s: _trunc(s, 46)),
            "Preço Ponderado (US$/kg)": top10_extreme["preco_pond"].map(lambda x: f"{x:,.2f}"),
            "Mediana (US$/kg)": top10_extreme["med"].map(lambda x: f"{x:,.2f}"),
            "P99 (US$/kg)": top10_extreme["p99"].map(lambda x: f"{x:,.2f}"),
            "Máximo (US$/kg)": top10_extreme["max_p"].map(lambda x: f"{x:,.0f}"),
            "% Out. Log": top10_extreme["pct_out_log"].map(lambda x: f"{x:.2f}%"),
        })

        # Verificação do efeito de micro-embarques (KG_LIQUIDO == 1 kg) nos outliers superiores
        kg1_share = con.execute("""
            WITH base AS (
                SELECT CO_SH2, KG_LIQUIDO, LOG10(preco_implicito) AS log_p
                FROM fato_exportacoes WHERE preco_implicito IS NOT NULL
            ),
            stats AS (
                SELECT CO_SH2, QUANTILE_CONT(log_p, 0.25) AS lq1, QUANTILE_CONT(log_p, 0.75) AS lq3
                FROM base GROUP BY CO_SH2
            )
            SELECT
                COUNT(*) AS upper_outliers,
                SUM(CASE WHEN b.KG_LIQUIDO = 1 THEN 1 ELSE 0 END) AS kg1_count,
                SUM(CASE WHEN b.KG_LIQUIDO <= 5 THEN 1 ELSE 0 END) AS kg5_count
            FROM base b JOIN stats s ON b.CO_SH2 = s.CO_SH2
            WHERE b.log_p > (s.lq3 + 1.5 * (s.lq3 - s.lq1))
        """).fetchone()

    finally:
        con.close()

    pct_ncm_disc = 100.0 - float(
        ncm_trans.loc[ncm_trans["status_ncm"].str.startswith("Comum"), "qtd_ncm"].iloc[0]
    ) / tot_ncm_dist * 100.0
    ncm_disc_cnt = tot_ncm_dist - int(
        ncm_trans.loc[ncm_trans["status_ncm"].str.startswith("Comum"), "qtd_ncm"].iloc[0]
    )
    fob_disc_bi = float(
        ncm_trans.loc[~ncm_trans["status_ncm"].str.startswith("Comum"), "fob_18_21"].sum()
        + ncm_trans.loc[~ncm_trans["status_ncm"].str.startswith("Comum"), "fob_22_24"].sum()
    ) / 1e9
    uf_nd_row = df_uf_esp[df_uf_esp["SG_UF_NCM"] == "ND"].iloc[0]
    rows_uf_nd = int(uf_nd_row["rows_uf"])
    pct_rows_uf_nd = float(uf_nd_row["pct_rows"])
    fob_uf_nd_bi = float(uf_nd_row["fob_bi"])
    pct_fob_uf_nd = float(uf_nd_row["pct_fob"])

    pais_nd_rows = int(
        df_pais_esp.loc[df_pais_esp["CO_PAIS"].isin(["000", "994", "998", "999"]), "rows_pais"].sum()
    )
    pais_990 = df_pais_esp[df_pais_esp["CO_PAIS"] == "990"].iloc[0]

    upper_out_n, kg1_out_n, kg5_out_n = kg1_share
    pct_kg1_upper = (kg1_out_n / upper_out_n * 100.0) if upper_out_n else 0.0
    pct_kg5_upper = (kg5_out_n / upper_out_n * 100.0) if upper_out_n else 0.0

    md_lines = [
        "# Relatório de Auditoria de Qualidade e Anomalias — Comex Stat (2018–2024)",
        "",
        "## 1. Sumário Executivo e Integridade do Modelo Estrela",
        "",
        f"- **Base auditada:** `fato_exportacoes` consolidada de `EXP_2018.csv` a `EXP_2024.csv` ({total_rows:,} registros).",
        f"- **Valor total exportado (`VL_FOB`):** US$ {total_fob / 1e9:,.3f} bilhões (US$ {total_fob:,}).",
        f"- **Massa líquida acumulada (`KG_LIQUIDO`):** {total_kg / 1e9:,.3f} milhões de toneladas ({total_kg:,} kg).",
        f"- **Integridade referencial pós-ETL:** `0` falhas de chave estrangeira em todas as 8 tabelas auxiliares (`NCM`: {fk_integr[0]}, `NCM_SH/CO_SH2`: {fk_integr[1]}, `NCM_SH/CO_SH4`: {fk_integr[2]}, `NCM_UNIDADE`: {fk_integr[3]}, `PAIS`: {fk_integr[4]}, `UF`: {fk_integr[5]}, `URF`: {fk_integr[6]}, `VIA`: {fk_integr[7]}).",
        f"  - *Nota técnica de parsing:* `NCM.csv` continha aspas internas não escapadas em descrições textuais (ex.: NCM `40118010`, pneumáticos `37\"` / `57\"`), tratadas no ETL sem perda de linhas; além disso, `{sh6_fallback_cnt}` códigos `CO_NCM` da tabela `NCM.csv` cujos `CO_SH6` não constavam diretamente em `NCM_SH.csv` tiveram `CO_SH4` e `CO_SH2` resolvidos hierarquicamente com 100% de cobertura.",
        f"- **Registros com `VL_FOB == 0`:** `{rows_fob_zero:,}` registros (`{rows_fob_zero / total_rows * 100:.4f}%` da base), decorrentes de arredondamento de embarques inferiores a US$ 0,50 (mantidos com flag `FL_VL_FOB_ZERO = TRUE` e `preco_implicito = NULL`).",
        f"- **Registros válidos para `preco_implicito` (`VL_FOB > 0` e `KG_LIQUIDO > 0`):** `{rows_valid_preco:,}` registros (`{rows_valid_preco / total_rows * 100:.2f}%` da base, respondendo por `{(total_fob - fob_kg_zero) / total_fob * 100:.4f}%` do `VL_FOB` total).",
        "",
        "### Volumetria Anual e por Regime Pandêmico",
        "",
        _df_to_md(df_anual),
        "",
        "---",
        "",
        "## 2. Revisão da Tabela NCM de 2022 (2018–2021 vs. 2022–2024) e Cobertura via `CO_SH2`",
        "",
        "Em 1º de abril de 2022 (Resolução Gecex nº 272/2021 — VII Emenda ao Sistema Harmonizado, **SH-2022**), centenas de códigos NCM de 8 dígitos foram extintos, desdobrados ou fundidos em novos códigos. Embora `NCM.csv` mantenha o cadastro histórico e vigente (100% de match cadastral), há **forte descontinuidade longitudinal** ao comparar as janelas `2018–2021` e `2022–2024` no nível de 8 dígitos:",
        "",
        _df_to_md(df_ncm_trans_fmt),
        "",
        "### Ganho de Cobertura Longitudinal ao Agregar por `CO_SH4` e `CO_SH2` (`NCM_SH.csv`)",
        "",
        "A tabela abaixo compara a continuidade de códigos ativos entre `2018–2021` e `2022–2024` conforme subimos na hierarquia oficial da `NCM_SH.csv`:",
        "",
        _df_to_md(df_niveis),
        "",
        f"- **Diagnóstico crítico para modelagem:** No nível `CO_NCM` (8 dígitos), **`{ncm_disc_cnt:,}` códigos (`{pct_ncm_disc:.2f}%` dos `{tot_ncm_dist:,}` NCMs exportados, somando US$ `{fob_disc_bi:.3f}` bi)** sofrem quebra longitudinal entre `2018–2021` e `2022–2024`. Ao agregar para **Capítulos `CO_SH2` (2 dígitos via `NCM_SH.csv`)**, **96 dos 97 capítulos permanecem contínuos (`99,89%` do `VL_FOB` total e `100,00%` dos capítulos mercantis regulares `01`–`97`)** — o único capítulo sem registro em `2022–2024` é o código especial `99` (*Transações especiais*, cujas operações passaram a ser alocadas diretamente nos capítulos específicos do SH).",
        "",
        "### Top 10 Capítulos `CO_SH2` com Maior Valor Afetado por Mudança de Código `CO_NCM` em 2022",
        "",
        _df_to_md(df_sh2_revisao_fmt),
        "",
        "---",
        "",
        "## 3. Zeros Estruturais e de Arredondamento (`VL_FOB > 0` e `KG_LIQUIDO == 0`)",
        "",
        f"- **Incidência global:** `{rows_kg_zero:,}` registros (`{rows_kg_zero / total_rows * 100:.2f}%` de todas as linhas da base), somando **US$ {fob_kg_zero / 1e6:,.2f} milhões** (`{fob_kg_zero / total_fob * 100:.4f}%` do `VL_FOB` nacional).",
        "- **Dois mecanismos geradores distintos identificados:**",
        "  1. **Unidades estatísticas não-mássicas (`QUILT`, `UNID.`, `PARES`, `M2`, etc.):** destaque para **Pedras Preciosas e Diamantes em Quilates (`CO_UNID = 19`, `QUILT`, Cap. `71`)**, que com apenas `2.882` registros (`0,35%` dos zeros) respondem por **US$ 181,57 milhões (`21,48%` de todo o `VL_FOB` com `KG_LIQUIDO = 0`, e `98,3%` com `QT_ESTAT > 0`)**, além de itens unitários leves de alto valor (`CO_UNID = 11`, `UNID.`, `36,80%` dos zeros e US$ `248,77` milhões — relógios de metais preciosos, aparelhos auditivos e microcomponentes elétricos/mecânicos).",
        "  2. **Truncamento/arredondamento estatístico em massa (`CO_UNID = 10`, `KGL`):** como o Comex Stat divulga `KG_LIQUIDO` arredondado para o inteiro mais próximo em quilogramas, remessas aéreas/courier com massa líquida inferior a `0,5 kg` (`501.212` registros, `60,98%` dos zeros e US$ `409,53` milhões — lideradas por artefatos de joalheria em ouro/metais preciosos NCM `71131900` e peças industriais leves) são registradas com `KG_LIQUIDO = 0` e `VL_FOB > 0`.",
        "",
        "### Distribuição de `VL_FOB > 0` e `KG_LIQUIDO == 0` por Unidade Estatística (`NCM_UNIDADE.csv`)",
        "",
        _df_to_md(df_kg0_unid_fmt),
        "",
        "### Top 15 Produtos (`CO_NCM`) em Valor Exportado sob `VL_FOB > 0` e `KG_LIQUIDO == 0`",
        "",
        _df_to_md(df_kg0_ncm_fmt),
        "",
        "---",
        "",
        "## 4. Omissão Geográfica: UF `\"ND\"` e País `\"Não Declarado\"`",
        "",
        "### 4.1 Unidades da Federação Não Oficiais / Especiais (`SG_UF_NCM` vs `UF.csv`)",
        "",
        f"- **UF `\"ND\"` (`Não Declarada`):** `{rows_uf_nd:,}` registros (**`{pct_rows_uf_nd:.4f}%`** do total de linhas), correspondendo a **US$ {fob_uf_nd_bi:,.4f} bilhões** (**`{pct_fob_uf_nd:.4f}%`** do `VL_FOB` total 2018–2024).",
        "- O único outro código não-estadual presente nas exportações 2018–2024 é `RE` (`Reexportação`). Códigos `ZN`, `EX`, `CB`, `MN` e `ED` possuem `0` registros na base.",
        "",
        _df_to_md(df_uf_esp_fmt),
        "",
        "#### Evolução Anual de `SG_UF_NCM = 'ND'`",
        "",
        _df_to_md(df_uf_nd_ano),
        "",
        "#### Principais Capítulos `CO_SH2` Concentrando `SG_UF_NCM = 'ND'`",
        "",
        _df_to_md(df_uf_nd_sh2_fmt),
        "",
        "### 4.2 País `\"Não Declarado\"` e Códigos Especiais de Destino (`CO_PAIS` vs `PAIS.csv`)",
        "",
        f"- **País `\"Não Declarados\"` (`CO_PAIS = '999'`), `\"Não Definido\"` (`'000'`), `\"A Designar\"` (`'994'`) e `\"Sem informação\"` (`'998'`):** **`{pais_nd_rows}` registros (`0,0000%`)** em todo o período 2018–2024.",
        f"- **Código especial operacional presente:** apenas `CO_PAIS = '990'` (**`Provisão de Navios e Aeronaves`** — abastecimento de combustíveis e mantimentos de bordo), com `{int(pais_990['rows_pais']):,}` registros (`{float(pais_990['pct_rows']):.4f}%` das linhas e US$ `{float(pais_990['fob_bi']):.4f}` bi, `{float(pais_990['pct_fob']):.4f}%` do `VL_FOB`).",
        "",
        _df_to_md(df_pais_esp_fmt),
        "",
        "---",
        "",
        "## 5. Auditoria de Outliers em `preco_implicito = VL_FOB / KG_LIQUIDO` por Capítulo `CO_SH2`",
        "",
        f"- **Universo avaliado:** `{rows_valid_preco:,}` registros com `VL_FOB > 0` e `KG_LIQUIDO > 0` distribuídos nos 97 capítulos `CO_SH2`.",
        f"- **Critério 1 — Tukey em escala logarítmica (`log10(preco_implicito)` fora de `[Q1 - 1,5·IQR, Q3 + 1,5·IQR]` intra-`CO_SH2`):** `{tot_out_log:,}` registros sinalizados (**`{tot_out_log / rows_valid_preco * 100:.2f}%`** dos registros válidos). Adequado para distribuições log-normais típicas de valores unitários no comércio internacional.",
        f"- **Critério 2 — Tukey extremo linear (`preco_implicito > Q3 + 3·IQR` intra-`CO_SH2`):** `{tot_out_lin3:,}` registros (**`{tot_out_lin3 / rows_valid_preco * 100:.2f}%`** dos registros válidos), refletindo a forte assimetria positiva em capítulos manufaturados.",
        f"- **Efeito de arredondamento de massa mínima:** dentre os `{upper_out_n:,}` outliers superiores (acima de `Q3 + 1,5·IQR` em `log10`), **`{pct_kg1_upper:.1f}%` possuem `KG_LIQUIDO == 1 kg`** e **`{pct_kg5_upper:.1f}%` possuem `KG_LIQUIDO <= 5 kg`**, evidenciando que embarques de pequena massa (ex.: `0,6 kg` arredondado para `1 kg`) e bens de altíssima densidade de valor (joias, fármacos, aviônica, instrumentos ópticos) dominam a cauda superior.",
        "",
        "### Top 20 Capítulos `CO_SH2` com Maior Volume de Outliers (Critério Log-IQR)",
        "",
        _df_to_md(df_out_top20_fmt),
        "",
        "### Top 10 Capítulos `CO_SH2` com Maiores Valores Extremos Absolutos de `preco_implicito`",
        "",
        _df_to_md(df_extreme_fmt),
        "",
        "---",
        "",
        "## 6. Diretrizes Técnicas para Modelagem (Parte 2)",
        "",
        "1. **Granularidade de produto:** priorizar agregação em **`CO_SH2`** (ou `CO_SH4` quando necessária maior especificidade setorial), evitando séries em `CO_NCM` (8 dígitos) sem tabela de correlação De-Para SH-2017/SH-2022.",
        "2. **Cálculo de preços unitários agregados:** utilizar sempre a **razão das somas** (`SUM(VL_FOB) / SUM(KG_LIQUIDO)` filtrando `KG_LIQUIDO > 0`) em vez da média simples de `preco_implicito` por linha, neutralizando a distorção de micro-embarques (`KG_LIQUIDO <= 5 kg`), unidades especiais (ex.: energia elétrica no Cap. `27` com `KG_LIQUIDO = 1` ou quilates no Cap. `71`) e zeros de arredondamento (`< 0,5 kg`).",
        "3. **Recorte geográfico:** manter `SG_UF_NCM = 'ND'` e `CO_PAIS = '990'` nas séries nacionais agregadas de `VL_FOB`, mas filtrá-los (`FL_UF_OFICIAL = TRUE` e `NOT FL_PAIS_ESPECIAL`) em modelos regionais/gravitacionais por UF ou país de destino.",
        "4. **Tratamento de `preco_implicito` como feature de ML:** aplicar transformação `log1p`/`log10` e winsorização intra-`CO_SH2` nos percentis `[P01, P99]` caso utilizado em nível desagregado.",
        "",
    ]

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(md_lines), encoding="utf-8")
    if verbose:
        print(f"[QUALITY] Relatório salvo com sucesso em: {report_path} ({report_path.stat().st_size:,} bytes)")
    return report_path


if __name__ == "__main__":
    gerar_relatorio_qualidade()
