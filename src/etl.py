"""
Pipeline de ETL e Modelagem Dimensional (Modelo Estrela) para dados de
Exportações Brasileiras do MDIC / Comex Stat (2018–2024).

Arquitetura de saída em `data/processed/`:
- Tabelas Dimensão e Ponte (.parquet e tabelas no DuckDB):
    * dim_tempo          (PK: ID_TEMPO)
    * dim_produto        (PK: CO_NCM — enriquecida com NCM, NCM_SH e NCM_UNIDADE)
    * dim_unidade        (PK: CO_UNID)
    * dim_pais           (PK: CO_PAIS — enriquecida 1:1 com região e bloco econômico)
    * bridge_pais_bloco  (PK: CO_PAIS, CO_BLOCO — relação N:M oficial de PAIS_BLOCO.csv)
    * dim_uf             (PK: SG_UF)
    * dim_urf            (PK: CO_URF)
    * dim_via            (PK: CO_VIA)
- Tabela Fato (.parquet e tabela no DuckDB):
    * fato_exportacoes   (2018–2024 consolidado com chaves dimensionais, periodo_pandemia,
                          preco_implicito e flags de auditoria)
- View Analítica no DuckDB (`comex.duckdb`):
    * vw_exportacoes_estrela (junção 1:1 da tabela fato com todas as dimensões)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict

import duckdb
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
DUCKDB_PATH = PROCESSED_DIR / "comex.duckdb"

ANOS_EXPORTACAO = list(range(2018, 2025))
BLOCOS_ECONOMICOS_CODIGOS = ("22", "53", "111")  # UE (22), ASEAN (53), Mercosul (111)


def carregar_comex_ano(
    ano: int,
    data_dir: Path = DATA_DIR,
    sep: str = ";",
    encoding: str = "latin1",
) -> pd.DataFrame:
    """Carrega um arquivo anual bruto `EXP_{ano}.csv` preservando códigos com zeros à esquerda."""
    file_path = data_dir / f"EXP_{ano}.csv"
    if not file_path.exists():
        raise FileNotFoundError(f"Arquivo bruto não encontrado: {file_path}")

    dtypes = {
        "CO_ANO": "int16",
        "CO_MES": "int8",
        "CO_NCM": "string",
        "CO_UNID": "string",
        "CO_PAIS": "string",
        "SG_UF_NCM": "string",
        "CO_VIA": "string",
        "CO_URF": "string",
        "QT_ESTAT": "int64",
        "KG_LIQUIDO": "int64",
        "VL_FOB": "int64",
    }
    return pd.read_csv(file_path, sep=sep, encoding=encoding, dtype=dtypes)


def classificar_periodo_pandemia(ano_series: pd.Series) -> pd.Categorical:
    """Classifica o ano calendário nos três regimes analíticos do estudo."""
    categorias = ["Pre_Pandemia", "Pandemia", "Pos_Pandemia"]
    valores = pd.Series(index=ano_series.index, dtype="object")
    valores.loc[ano_series.between(2018, 2019)] = "Pre_Pandemia"
    valores.loc[ano_series.between(2020, 2021)] = "Pandemia"
    valores.loc[ano_series.between(2022, 2024)] = "Pos_Pandemia"
    return pd.Categorical(valores, categories=categorias, ordered=True)


def executar_etl(
    data_dir: Path = DATA_DIR,
    processed_dir: Path = PROCESSED_DIR,
    db_path: Path = DUCKDB_PATH,
    anos: list[int] | None = None,
    verbose: bool = True,
) -> Dict[str, int]:
    """
    Executa o pipeline completo de ETL a partir dos CSVs brutos do Comex Stat,
    materializando o Modelo Estrela em arquivos Parquet (compressão ZSTD) e em
    um banco analítico DuckDB (`comex.duckdb`).
    """
    t0 = time.perf_counter()
    if anos is None:
        anos = ANOS_EXPORTACAO

    processed_dir.mkdir(parents=True, exist_ok=True)

    # Validar existência de todos os arquivos de entrada antes do processamento
    arquivos_obrigatorios = [f"EXP_{ano}.csv" for ano in anos] + [
        "NCM.csv",
        "NCM_SH.csv",
        "NCM_UNIDADE.csv",
        "PAIS.csv",
        "PAIS_BLOCO.csv",
        "UF.csv",
        "URF.csv",
        "VIA.csv",
    ]
    faltantes = [f for f in arquivos_obrigatorios if not (data_dir / f).exists()]
    if faltantes:
        raise FileNotFoundError(f"Arquivos obrigatórios ausentes em {data_dir}: {faltantes}")

    # Recriar banco analítico limpo para garantir reprodutibilidade idempotente
    if db_path.exists():
        db_path.unlink()
    wal_path = db_path.with_suffix(".duckdb.wal")
    if wal_path.exists():
        wal_path.unlink()

    data_posix = data_dir.as_posix()
    proc_posix = processed_dir.as_posix()
    exp_files_sql = ", ".join(f"'{data_posix}/EXP_{ano}.csv'" for ano in anos)

    con = duckdb.connect(str(db_path))
    try:
        if verbose:
            print(f"[ETL] Conectado ao DuckDB em: {db_path}")

        # ------------------------------------------------------------------
        # 1. Views temporárias sobre as tabelas auxiliares brutas (ISO-8859-1)
        # ------------------------------------------------------------------
        aux_tables = [
            "NCM",
            "NCM_SH",
            "NCM_UNIDADE",
            "PAIS",
            "PAIS_BLOCO",
            "UF",
            "URF",
            "VIA",
        ]
        for name in aux_tables:
            con.execute(f"""
                CREATE TEMP VIEW raw_{name.lower()} AS
                SELECT * FROM read_csv(
                    '{data_posix}/{name}.csv',
                    delim=';',
                    header=true,
                    quote='"',
                    encoding='latin-1',
                    all_varchar=true,
                    strict_mode=false
                );
            """)

        # ------------------------------------------------------------------
        # 2. Construção das Tabelas Dimensão do Modelo Estrela
        # ------------------------------------------------------------------
        if verbose:
            print("[ETL] Construindo tabelas dimensão (dim_unidade, dim_via, dim_urf, dim_uf, dim_pais, bridge_pais_bloco, dim_produto, dim_tempo)...")

        # 2.1 dim_unidade (NCM_UNIDADE.csv)
        con.execute("""
            CREATE OR REPLACE TABLE dim_unidade AS
            SELECT
                TRIM(CO_UNID) AS CO_UNID,
                TRIM(NO_UNID) AS NO_UNID,
                TRIM(SG_UNID) AS SG_UNID
            FROM raw_ncm_unidade
            ORDER BY CO_UNID;
        """)

        # 2.2 dim_via (VIA.csv)
        con.execute("""
            CREATE OR REPLACE TABLE dim_via AS
            SELECT
                TRIM(CO_VIA) AS CO_VIA,
                TRIM(NO_VIA) AS NO_VIA
            FROM raw_via
            ORDER BY CO_VIA;
        """)

        # 2.3 dim_urf (URF.csv)
        con.execute("""
            CREATE OR REPLACE TABLE dim_urf AS
            SELECT
                TRIM(CO_URF) AS CO_URF,
                TRIM(NO_URF) AS NO_URF
            FROM raw_urf
            ORDER BY CO_URF;
        """)

        # 2.4 dim_uf (UF.csv — chave SG_UF para cruzamento com SG_UF_NCM)
        con.execute("""
            CREATE OR REPLACE TABLE dim_uf AS
            SELECT
                TRIM(SG_UF) AS SG_UF,
                TRIM(CO_UF) AS CO_UF,
                TRIM(NO_UF) AS NO_UF,
                TRIM(NO_REGIAO) AS NO_REGIAO,
                CASE
                    WHEN TRIM(SG_UF) IN ('ND', 'ZN', 'EX', 'CB', 'MN', 'RE', 'ED') THEN FALSE
                    ELSE TRUE
                END AS FL_UF_OFICIAL
            FROM raw_uf
            ORDER BY SG_UF;
        """)

        # 2.5 bridge_pais_bloco (PAIS_BLOCO.csv — relação N:M preservada sem duplicar fato)
        con.execute("""
            CREATE OR REPLACE TABLE bridge_pais_bloco AS
            SELECT
                TRIM(CO_PAIS) AS CO_PAIS,
                TRIM(CO_BLOCO) AS CO_BLOCO,
                TRIM(NO_BLOCO) AS NO_BLOCO,
                TRIM(NO_BLOCO_ING) AS NO_BLOCO_ING,
                TRIM(NO_BLOCO_ESP) AS NO_BLOCO_ESP,
                CASE
                    WHEN TRIM(CO_BLOCO) IN ('22', '53', '111') THEN 'Economico'
                    ELSE 'Geografico'
                END AS TIPO_BLOCO
            FROM raw_pais_bloco
            ORDER BY CO_PAIS, CO_BLOCO;
        """)

        # 2.6 dim_pais (PAIS.csv + atributos 1:1 de macrorregião geográfica e bloco econômico)
        con.execute("""
            CREATE OR REPLACE TABLE dim_pais AS
            WITH regiao_geo AS (
                SELECT CO_PAIS, CO_BLOCO AS CO_BLOCO_REGIAO, NO_BLOCO AS NO_BLOCO_REGIAO
                FROM bridge_pais_bloco
                WHERE TIPO_BLOCO = 'Geografico'
            ),
            bloco_eco AS (
                SELECT CO_PAIS, CO_BLOCO AS CO_BLOCO_ECONOMICO, NO_BLOCO AS NO_BLOCO_ECONOMICO
                FROM bridge_pais_bloco
                WHERE TIPO_BLOCO = 'Economico'
            )
            SELECT
                TRIM(p.CO_PAIS) AS CO_PAIS,
                TRIM(p.CO_PAIS_ISON3) AS CO_PAIS_ISON3,
                TRIM(p.CO_PAIS_ISOA3) AS CO_PAIS_ISOA3,
                TRIM(p.NO_PAIS) AS NO_PAIS,
                TRIM(p.NO_PAIS_ING) AS NO_PAIS_ING,
                TRIM(p.NO_PAIS_ESP) AS NO_PAIS_ESP,
                COALESCE(rg.CO_BLOCO_REGIAO, '999') AS CO_BLOCO_REGIAO,
                COALESCE(rg.NO_BLOCO_REGIAO, 'Não Classificado / Provisão Especial') AS NO_BLOCO_REGIAO,
                COALESCE(be.CO_BLOCO_ECONOMICO, rg.CO_BLOCO_REGIAO, '999') AS CO_BLOCO_ECONOMICO,
                COALESCE(be.NO_BLOCO_ECONOMICO, rg.NO_BLOCO_REGIAO, 'Não Classificado / Provisão Especial') AS NO_BLOCO_ECONOMICO,
                CASE
                    WHEN TRIM(p.CO_PAIS) IN ('000', '994', '998', '999') THEN TRUE
                    ELSE FALSE
                END AS FL_PAIS_NAO_DECLARADO,
                CASE
                    WHEN TRIM(p.CO_PAIS) IN ('000', '990', '994', '995', '997', '998', '999') THEN TRUE
                    ELSE FALSE
                END AS FL_PAIS_ESPECIAL
            FROM raw_pais p
            LEFT JOIN regiao_geo rg ON TRIM(p.CO_PAIS) = rg.CO_PAIS
            LEFT JOIN bloco_eco be ON TRIM(p.CO_PAIS) = be.CO_PAIS
            ORDER BY TRIM(p.CO_PAIS);
        """)

        # 2.7 dim_produto (NCM.csv + NCM_SH.csv hierárquico SH6/SH4/SH2 + NCM_UNIDADE.csv)
        con.execute("""
            CREATE OR REPLACE TABLE dim_produto AS
            WITH sh6_dim AS (
                SELECT DISTINCT
                    TRIM(CO_SH6) AS CO_SH6,
                    TRIM(NO_SH6_POR) AS NO_SH6_POR,
                    TRIM(NO_SH6_ING) AS NO_SH6_ING,
                    TRIM(CO_SH4) AS CO_SH4,
                    TRIM(CO_SH2) AS CO_SH2
                FROM raw_ncm_sh
            ),
            sh4_dim AS (
                SELECT DISTINCT
                    TRIM(CO_SH4) AS CO_SH4,
                    TRIM(NO_SH4_POR) AS NO_SH4_POR,
                    TRIM(NO_SH4_ING) AS NO_SH4_ING,
                    TRIM(CO_SH2) AS CO_SH2
                FROM raw_ncm_sh
            ),
            sh2_dim AS (
                SELECT DISTINCT
                    TRIM(CO_SH2) AS CO_SH2,
                    TRIM(NO_SH2_POR) AS NO_SH2_POR,
                    TRIM(NO_SH2_ING) AS NO_SH2_ING,
                    TRIM(CO_NCM_SECROM) AS CO_NCM_SECROM,
                    TRIM(NO_SEC_POR) AS NO_SEC_POR,
                    TRIM(NO_SEC_ING) AS NO_SEC_ING
                FROM raw_ncm_sh
            )
            SELECT
                TRIM(n.CO_NCM) AS CO_NCM,
                TRIM(n.NO_NCM_POR) AS NO_NCM_POR,
                TRIM(n.NO_NCM_ING) AS NO_NCM_ING,
                TRIM(n.CO_SH6) AS CO_SH6,
                COALESCE(s6.NO_SH6_POR, TRIM(n.NO_NCM_POR)) AS NO_SH6_POR,
                COALESCE(s6.CO_SH4, LEFT(TRIM(n.CO_NCM), 4)) AS CO_SH4,
                s4.NO_SH4_POR AS NO_SH4_POR,
                COALESCE(s6.CO_SH2, s4.CO_SH2, LEFT(TRIM(n.CO_NCM), 2)) AS CO_SH2,
                s2.NO_SH2_POR AS NO_SH2_POR,
                s2.CO_NCM_SECROM AS CO_NCM_SECROM,
                s2.NO_SEC_POR AS NO_SEC_POR,
                TRIM(n.CO_UNID) AS CO_UNID_NCM,
                u.NO_UNID AS NO_UNID_NCM,
                u.SG_UNID AS SG_UNID_NCM,
                TRIM(n.CO_FAT_AGREG) AS CO_FAT_AGREG,
                TRIM(n.CO_CUCI_ITEM) AS CO_CUCI_ITEM,
                TRIM(n.CO_CGCE_N3) AS CO_CGCE_N3,
                TRIM(n.CO_ISIC_CLASSE) AS CO_ISIC_CLASSE,
                TRIM(n.CO_PPE) AS CO_PPE,
                TRIM(n.CO_PPI) AS CO_PPI,
                CASE WHEN s6.CO_SH6 IS NOT NULL THEN TRUE ELSE FALSE END AS FL_MATCH_SH6_DIRETO
            FROM raw_ncm n
            LEFT JOIN sh6_dim s6 ON TRIM(n.CO_SH6) = s6.CO_SH6
            LEFT JOIN sh4_dim s4 ON COALESCE(s6.CO_SH4, LEFT(TRIM(n.CO_NCM), 4)) = s4.CO_SH4
            LEFT JOIN sh2_dim s2 ON COALESCE(s6.CO_SH2, s4.CO_SH2, LEFT(TRIM(n.CO_NCM), 2)) = s2.CO_SH2
            LEFT JOIN dim_unidade u ON TRIM(n.CO_UNID) = u.CO_UNID
            ORDER BY TRIM(n.CO_NCM);
        """)

        # 2.8 dim_tempo (todos os meses de 2018 a 2024)
        min_ano, max_ano = min(anos), max(anos)
        con.execute(f"""
            CREATE OR REPLACE TABLE dim_tempo AS
            WITH datas AS (
                SELECT UNNEST(
                    GENERATE_SERIES(
                        MAKE_DATE({min_ano}, 1, 1),
                        MAKE_DATE({max_ano}, 12, 1),
                        INTERVAL 1 MONTH
                    )
                )::DATE AS DATA_REF
            )
            SELECT
                (YEAR(DATA_REF) * 100 + MONTH(DATA_REF))::INTEGER AS ID_TEMPO,
                DATA_REF,
                YEAR(DATA_REF)::SMALLINT AS CO_ANO,
                MONTH(DATA_REF)::TINYINT AS CO_MES,
                QUARTER(DATA_REF)::TINYINT AS TRIMESTRE,
                CASE WHEN MONTH(DATA_REF) <= 6 THEN 1 ELSE 2 END::TINYINT AS SEMESTRE,
                STRFTIME(DATA_REF, '%Y-%m') AS ANO_MES,
                CASE
                    WHEN YEAR(DATA_REF) BETWEEN 2018 AND 2019 THEN 'Pre_Pandemia'
                    WHEN YEAR(DATA_REF) BETWEEN 2020 AND 2021 THEN 'Pandemia'
                    WHEN YEAR(DATA_REF) BETWEEN 2022 AND 2024 THEN 'Pos_Pandemia'
                    ELSE 'Outro'
                END AS periodo_pandemia
            FROM datas
            ORDER BY ID_TEMPO;
        """)

        # ------------------------------------------------------------------
        # 3. Construção da Tabela Fato (`fato_exportacoes`) validada contra dimensões
        # ------------------------------------------------------------------
        if verbose:
            print(f"[ETL] Carregando e transformando fatos de exportação ({min_ano}–{max_ano})...")

        con.execute(f"""
            CREATE OR REPLACE TABLE fato_exportacoes AS
            WITH raw_exp AS (
                SELECT * FROM read_csv(
                    [{exp_files_sql}],
                    delim=';',
                    header=true,
                    quote='"',
                    encoding='latin-1',
                    types={{
                        'CO_ANO': 'SMALLINT',
                        'CO_MES': 'TINYINT',
                        'CO_NCM': 'VARCHAR',
                        'CO_UNID': 'VARCHAR',
                        'CO_PAIS': 'VARCHAR',
                        'SG_UF_NCM': 'VARCHAR',
                        'CO_VIA': 'VARCHAR',
                        'CO_URF': 'VARCHAR',
                        'QT_ESTAT': 'BIGINT',
                        'KG_LIQUIDO': 'BIGINT',
                        'VL_FOB': 'BIGINT'
                    }}
                )
            )
            SELECT
                (e.CO_ANO::INTEGER * 100 + e.CO_MES::INTEGER) AS ID_TEMPO,
                MAKE_DATE(e.CO_ANO::BIGINT, e.CO_MES::BIGINT, 1) AS DATA_REF,
                e.CO_ANO,
                e.CO_MES,
                CASE
                    WHEN e.CO_ANO BETWEEN 2018 AND 2019 THEN 'Pre_Pandemia'
                    WHEN e.CO_ANO BETWEEN 2020 AND 2021 THEN 'Pandemia'
                    WHEN e.CO_ANO BETWEEN 2022 AND 2024 THEN 'Pos_Pandemia'
                    ELSE 'Outro'
                END AS periodo_pandemia,
                TRIM(e.CO_NCM) AS CO_NCM,
                COALESCE(dp.CO_SH4, LEFT(TRIM(e.CO_NCM), 4)) AS CO_SH4,
                COALESCE(dp.CO_SH2, LEFT(TRIM(e.CO_NCM), 2)) AS CO_SH2,
                TRIM(e.CO_UNID) AS CO_UNID,
                TRIM(e.CO_PAIS) AS CO_PAIS,
                TRIM(e.SG_UF_NCM) AS SG_UF_NCM,
                TRIM(e.CO_VIA) AS CO_VIA,
                TRIM(e.CO_URF) AS CO_URF,
                e.QT_ESTAT,
                e.KG_LIQUIDO,
                e.VL_FOB,
                CASE
                    WHEN e.VL_FOB > 0 AND e.KG_LIQUIDO > 0
                        THEN CAST(e.VL_FOB AS DOUBLE) / CAST(e.KG_LIQUIDO AS DOUBLE)
                    ELSE NULL
                END AS preco_implicito,
                (e.VL_FOB > 0 AND e.KG_LIQUIDO = 0) AS FL_KG_ZERO_ESTRUTURAL,
                (e.VL_FOB = 0) AS FL_VL_FOB_ZERO,
                (TRIM(e.SG_UF_NCM) = 'ND') AS FL_UF_ND
            FROM raw_exp e
            LEFT JOIN dim_produto dp ON TRIM(e.CO_NCM) = dp.CO_NCM
            ORDER BY e.CO_ANO, e.CO_MES, CO_SH2, TRIM(e.CO_PAIS), TRIM(e.SG_UF_NCM);
        """)

        # ------------------------------------------------------------------
        # 4. View Analítica Estrela (1:1 sem multiplicação de linhas)
        # ------------------------------------------------------------------
        con.execute("""
            CREATE OR REPLACE VIEW vw_exportacoes_estrela AS
            SELECT
                f.ID_TEMPO,
                f.DATA_REF,
                f.CO_ANO,
                f.CO_MES,
                t.TRIMESTRE,
                t.SEMESTRE,
                t.ANO_MES,
                f.periodo_pandemia,
                f.CO_NCM,
                p.NO_NCM_POR,
                p.CO_SH6,
                p.NO_SH6_POR,
                f.CO_SH4,
                p.NO_SH4_POR,
                f.CO_SH2,
                p.NO_SH2_POR,
                p.CO_NCM_SECROM,
                p.NO_SEC_POR,
                f.CO_UNID,
                u.NO_UNID,
                u.SG_UNID,
                f.CO_PAIS,
                pa.CO_PAIS_ISOA3,
                pa.NO_PAIS,
                pa.CO_BLOCO_REGIAO,
                pa.NO_BLOCO_REGIAO,
                pa.CO_BLOCO_ECONOMICO,
                pa.NO_BLOCO_ECONOMICO,
                pa.FL_PAIS_NAO_DECLARADO,
                pa.FL_PAIS_ESPECIAL,
                f.SG_UF_NCM,
                uf.NO_UF,
                uf.NO_REGIAO,
                uf.FL_UF_OFICIAL,
                f.CO_VIA,
                v.NO_VIA,
                f.CO_URF,
                ur.NO_URF,
                f.QT_ESTAT,
                f.KG_LIQUIDO,
                f.VL_FOB,
                f.preco_implicito,
                f.FL_KG_ZERO_ESTRUTURAL,
                f.FL_VL_FOB_ZERO,
                f.FL_UF_ND
            FROM fato_exportacoes f
            LEFT JOIN dim_tempo t    ON f.ID_TEMPO = t.ID_TEMPO
            LEFT JOIN dim_produto p  ON f.CO_NCM = p.CO_NCM
            LEFT JOIN dim_unidade u  ON f.CO_UNID = u.CO_UNID
            LEFT JOIN dim_pais pa    ON f.CO_PAIS = pa.CO_PAIS
            LEFT JOIN dim_uf uf      ON f.SG_UF_NCM = uf.SG_UF
            LEFT JOIN dim_via v      ON f.CO_VIA = v.CO_VIA
            LEFT JOIN dim_urf ur     ON f.CO_URF = ur.CO_URF;
        """)

        # ------------------------------------------------------------------
        # 5. Exportação para Parquet otimizado (ZSTD) em `data/processed/`
        # ------------------------------------------------------------------
        tabelas_modelo = [
            "dim_tempo",
            "dim_produto",
            "dim_unidade",
            "dim_pais",
            "bridge_pais_bloco",
            "dim_uf",
            "dim_urf",
            "dim_via",
            "fato_exportacoes",
        ]
        contagens: Dict[str, int] = {}
        for tabela in tabelas_modelo:
            parquet_out = f"{proc_posix}/{tabela}.parquet"
            if verbose:
                print(f"[ETL] Exportando {tabela}.parquet ...")
            con.execute(f"""
                COPY {tabela} TO '{parquet_out}'
                (FORMAT PARQUET, COMPRESSION 'ZSTD', ROW_GROUP_SIZE 250000);
            """)
            qtd = con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            contagens[tabela] = int(qtd)

        # Exportar partições anuais (< 25 MB cada) compatíveis com versionamento no GitHub
        part_dir = processed_dir / "fato_por_ano"
        part_dir.mkdir(parents=True, exist_ok=True)
        part_posix = part_dir.as_posix()
        for ano in anos:
            part_out = f"{part_posix}/fato_{ano}.parquet"
            if verbose:
                print(f"[ETL] Exportando partição anual fato_por_ano/fato_{ano}.parquet ...")
            con.execute(f"""
                COPY (SELECT * FROM fato_exportacoes WHERE CO_ANO = {ano})
                TO '{part_out}'
                (FORMAT PARQUET, COMPRESSION 'ZSTD', ROW_GROUP_SIZE 250000);
            """)

        # Remover views temporárias antes do checkpoint final
        for name in aux_tables:
            con.execute(f"DROP VIEW IF EXISTS raw_{name.lower()};")
        con.execute("CHECKPOINT;")

    finally:
        con.close()

    elapsed = time.perf_counter() - t0
    if verbose:
        print(f"[ETL] Concluído em {elapsed:.1f}s! Resumo de linhas materializadas:")
        for k, v in contagens.items():
            size_mb = (processed_dir / f"{k}.parquet").stat().st_size / (1024 * 1024)
            print(f"  - {k:20s}: {v:11,d} registros ({size_mb:6.2f} MB parquet)")
        db_mb = db_path.stat().st_size / (1024 * 1024)
        print(f"  - {'comex.duckdb':20s}: banco analítico ({db_mb:6.2f} MB)")

    return contagens


def reconstruir_duckdb_de_parquet(
    processed_dir: Path = PROCESSED_DIR,
    db_path: Path = DUCKDB_PATH,
    verbose: bool = True,
) -> Dict[str, int]:
    """
    Reconstrói localmente `comex.duckdb` e `fato_exportacoes.parquet` em poucos segundos
    a partir das dimensões `.parquet` e das partições anuais em `data/processed/fato_por_ano/`,
    sem exigir os arquivos CSV brutos (`EXP_2018.csv`..`EXP_2024.csv`).
    """
    t0 = time.perf_counter()
    part_dir = processed_dir / "fato_por_ano"
    particoes = sorted(part_dir.glob("fato_*.parquet"))
    if not particoes:
        raise FileNotFoundError(
            f"Partições anuais não encontradas em {part_dir}. Execute o ETL completo com os CSVs brutos."
        )

    if db_path.exists():
        db_path.unlink()
    wal_path = db_path.with_suffix(".duckdb.wal")
    if wal_path.exists():
        wal_path.unlink()

    proc_posix = processed_dir.as_posix()
    part_glob = (part_dir / "fato_*.parquet").as_posix()

    con = duckdb.connect(str(db_path))
    contagens: Dict[str, int] = {}
    try:
        dimensoes = [
            "dim_tempo",
            "dim_produto",
            "dim_unidade",
            "dim_pais",
            "bridge_pais_bloco",
            "dim_uf",
            "dim_urf",
            "dim_via",
        ]
        for dim in dimensoes:
            p_file = f"{proc_posix}/{dim}.parquet"
            con.execute(f"CREATE OR REPLACE TABLE {dim} AS SELECT * FROM read_parquet('{p_file}');")
            contagens[dim] = int(con.execute(f"SELECT COUNT(*) FROM {dim}").fetchone()[0])

        con.execute(f"""
            CREATE OR REPLACE TABLE fato_exportacoes AS
            SELECT * FROM read_parquet('{part_glob}')
            ORDER BY CO_ANO, CO_MES, CO_SH2, CO_PAIS, SG_UF_NCM;
        """)
        contagens["fato_exportacoes"] = int(
            con.execute("SELECT COUNT(*) FROM fato_exportacoes").fetchone()[0]
        )

        fato_unico = f"{proc_posix}/fato_exportacoes.parquet"
        con.execute(f"""
            COPY fato_exportacoes TO '{fato_unico}'
            (FORMAT PARQUET, COMPRESSION 'ZSTD', ROW_GROUP_SIZE 250000);
        """)

        con.execute("""
            CREATE OR REPLACE VIEW vw_exportacoes_estrela AS
            SELECT
                f.ID_TEMPO, f.DATA_REF, f.CO_ANO, f.CO_MES,
                t.TRIMESTRE, t.SEMESTRE, t.ANO_MES, f.periodo_pandemia,
                f.CO_NCM, p.NO_NCM_POR, p.CO_SH6, p.NO_SH6_POR,
                f.CO_SH4, p.NO_SH4_POR, f.CO_SH2, p.NO_SH2_POR,
                p.CO_NCM_SECROM, p.NO_SEC_POR,
                f.CO_UNID, u.NO_UNID, u.SG_UNID,
                f.CO_PAIS, pa.CO_PAIS_ISOA3, pa.NO_PAIS,
                pa.CO_BLOCO_REGIAO, pa.NO_BLOCO_REGIAO,
                pa.CO_BLOCO_ECONOMICO, pa.NO_BLOCO_ECONOMICO,
                pa.FL_PAIS_NAO_DECLARADO, pa.FL_PAIS_ESPECIAL,
                f.SG_UF_NCM, uf.NO_UF, uf.NO_REGIAO, uf.FL_UF_OFICIAL,
                f.CO_VIA, v.NO_VIA, f.CO_URF, ur.NO_URF,
                f.QT_ESTAT, f.KG_LIQUIDO, f.VL_FOB, f.preco_implicito,
                f.FL_KG_ZERO_ESTRUTURAL, f.FL_VL_FOB_ZERO, f.FL_UF_ND
            FROM fato_exportacoes f
            LEFT JOIN dim_tempo t    ON f.ID_TEMPO = t.ID_TEMPO
            LEFT JOIN dim_produto p  ON f.CO_NCM = p.CO_NCM
            LEFT JOIN dim_unidade u  ON f.CO_UNID = u.CO_UNID
            LEFT JOIN dim_pais pa    ON f.CO_PAIS = pa.CO_PAIS
            LEFT JOIN dim_uf uf      ON f.SG_UF_NCM = uf.SG_UF
            LEFT JOIN dim_via v      ON f.CO_VIA = v.CO_VIA
            LEFT JOIN dim_urf ur     ON f.CO_URF = ur.CO_URF;
        """)
        con.execute("CHECKPOINT;")
    finally:
        con.close()

    if verbose:
        dt = time.perf_counter() - t0
        print(f"[ETL --from-parquet] Banco {db_path.name} e fato_exportacoes.parquet reconstruídos em {dt:.1f}s ({contagens['fato_exportacoes']:,} linhas).")
    return contagens


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Pipeline ETL Comex Stat (2018–2024)")
    parser.add_argument(
        "--from-parquet",
        action="store_true",
        help="Reconstrói comex.duckdb e fato_exportacoes.parquet a partir das partições anuais versionadas no Git, sem exigir EXP_*.csv.",
    )
    args = parser.parse_args()
    if args.from_parquet:
        reconstruir_duckdb_de_parquet()
    else:
        executar_etl()
