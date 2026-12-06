# Análise das Exportações Brasileiras (2018–2024) — Projeto Integrador IV

Pipeline de Engenharia de Dados (Modelo Estrela em Parquet + DuckDB), Auditoria de Qualidade e Análise Exploratória (Pré-Pandemia, Pandemia e Pós-Pandemia) sobre os microdados oficiais de exportação do **MDIC / Comex Stat** (`2018`–`2024`, `10.010.329` registros).

---

## Como rodar em outro computador (sem precisar baixar os CSVs brutos de 640 MB)

O repositório já inclui todas as **tabelas dimensão**, **tabelas auxiliares**, **relatório de qualidade**, **figuras em 300 dpi** e a **base fato tratada particionada por ano** (`data/processed/fato_por_ano/fato_2018.parquet` a `fato_2024.parquet`, ~20 MB cada).

Após clonar o repositório:

```bash
git clone https://github.com/vitorxe/PI-4.git
cd PI-4

# 1. Criar ambiente virtual e instalar dependências
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt

# 2. Reconstruir localmente o banco DuckDB (`comex.duckdb`) e `fato_exportacoes.parquet` (~3 a 5 segundos)
python src/etl.py --from-parquet
```

Pronto! O arquivo `data/processed/comex.duckdb` (com todas as tabelas do Modelo Estrela e a view `vw_exportacoes_estrela`) e `data/processed/fato_exportacoes.parquet` estarão disponíveis localmente para os notebooks e para a modelagem de Machine Learning (Parte 2).

> **Opcional (reprocessar do zero a partir dos CSVs brutos do MDIC):** caso deseje rodar o ETL bruto completo, coloque `EXP_2018.csv` a `EXP_2024.csv` na pasta `data/` e execute `python src/etl.py` seguido de `python src/quality_check.py`.

---

## Estrutura do Projeto

- `src/etl.py` — Pipeline ETL completo (`CSV -> Modelo Estrela Parquet ZSTD + DuckDB`) e modo rápido `--from-parquet`.
- `src/quality_check.py` — Auditoria automatizada de anomalias (revisão SH-2022 da NCM, zeros estruturais em `KG_LIQUIDO`, UF `ND`/País especial e outliers de `preco_implicito` por `CO_SH2`).
- `data/` — Tabelas auxiliares oficiais do MDIC (`NCM.csv`, `NCM_SH.csv`, `NCM_UNIDADE.csv`, `PAIS.csv`, `PAIS_BLOCO.csv`, `UF.csv`, `URF.csv`, `VIA.csv`).
- `data/processed/` — Dimensões `.parquet`, partições anuais `fato_por_ano/fato_YYYY.parquet` e `relatorio_qualidade.md`.
- `notebook/01_etl_exploracao.ipynb` — Documentação do fluxo ETL, Modelo Estrela e dicionário completo de variáveis.
- `notebook/02_eda_comex.ipynb` — Análise Exploratória comparando `Pre_Pandemia` (2018–2019), `Pandemia` (2020–2021) e `Pos_Pandemia` (2022–2024).
- `escrito/figures/` — Gráficos exportados em `300 dpi` prontos para uso no Overleaf.
