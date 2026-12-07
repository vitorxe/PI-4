# Análise das Exportações Brasileiras (2018–2024) — Projeto Integrador IV

Pipeline completo de Engenharia de Dados (Modelo Estrela em Parquet + DuckDB), Auditoria de Qualidade, Análise Exploratória (Parte 1), **Modelagem Linear Multivariada (OLS HAC, WLS em Painel e Regressão Ridge $L_2$)**, **Dashboard Interativo em Streamlit** e **Artigo Científico ABNT (`abntex2`)** (Parte 2 — Trabalho Final) sobre os microdados oficiais de exportação do **MDIC / Comex Stat** (`2018`–`2024`, `10.010.329` registros).

> **Dashboard Interativo Online (Streamlit Cloud):** https://3jzouxjd5dmjedcsxmi3k9.streamlit.app/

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

# 3. Executar o pipeline de modelagem linear da Parte 2 (gera artefatos em data/processed/modeling/)
python src/modeling.py

# 4. Abrir o Dashboard Interativo (Streamlit)
streamlit run app/dashboard.py
```

Pronto! O arquivo `data/processed/comex.duckdb`, os artefatos de modelagem em `data/processed/modeling/`, o notebook `notebook/03_modelagem_validacao.ipynb` e o dashboard interativo estarão 100% sincronizados com o artigo científico (`escrito/artigo_p2.tex`).

> **Opcional (reprocessar do zero a partir dos CSVs brutos do MDIC):** caso deseje rodar o ETL bruto completo, coloque `EXP_2018.csv` a `EXP_2024.csv` na pasta `data/` e execute `python src/etl.py` seguido de `python src/quality_check.py`.

---

## Estrutura do Projeto

- `src/etl.py` — Pipeline ETL completo (`CSV -> Modelo Estrela Parquet ZSTD + DuckDB`) e modo rápido `--from-parquet`.
- `src/quality_check.py` — Auditoria automatizada de anomalias (revisão SH-2022 da NCM, zeros estruturais em `KG_LIQUIDO`, UF `ND`/País especial e outliers de `preco_implicito` por `CO_SH2`).
- `src/modeling.py` — Pipeline de modelagem linear da Parte 2: Modelo 1 (OLS log-linear HAC com sazonalidade, decomposição preço vs. volume e contrafactual), Modelo 2A (WLS em painel `CO_SH2 × Bloco × Mês` com efeitos fixos e interações) e Modelo 2B (comparativo preditivo Baseline Sazonal vs. OLS vs. Ridge $L_2$ com validação temporal).
- `app/dashboard.py` e `.streamlit/config.toml` — Dashboard interativo em Streamlit + Plotly com paleta executiva Comex (WCAG AAA, acessível a daltônicos) e 4 abas: Panorama, Contrafactual/Decomposição (96 capítulos `CO_SH2`), Painel WLS + OLS vs. Ridge e Simulador *What-If*.
- `data/` — Tabelas auxiliares oficiais do MDIC (`NCM.csv`, `NCM_SH.csv`, `NCM_UNIDADE.csv`, `PAIS.csv`, `PAIS_BLOCO.csv`, `UF.csv`, `URF.csv`, `VIA.csv`).
- `data/processed/` — Dimensões `.parquet`, partições anuais `fato_por_ano/fato_YYYY.parquet`, `relatorio_qualidade.md` e artefatos da modelagem em `modeling/`.
- `notebook/01_etl_exploracao.ipynb` — Documentação do fluxo ETL, Modelo Estrela e dicionário completo de variáveis.
- `notebook/02_eda_comex.ipynb` — Análise Exploratória comparando `Pre_Pandemia` (2018–2019), `Pandemia` (2020–2021) e `Pos_Pandemia` (2022–2024).
- `notebook/03_modelagem_validacao.ipynb` — Modelagem linear, testes de pressupostos, validação temporal e exportação das figuras da P2.
- `escrito/artigo_p2.tex` e `escrito/referencias.bib` — Artigo científico completo no template oficial ABNT do IESB (`abntex2` + `abntex2cite`, pronto para Overleaf).
- `escrito/guia_estudo_completo.md` e `escrito/roteiro_apresentacao.md` — Guia didático de estudo e roteiro de apresentação oral/defesa.
- `escrito/figures/` — Gráficos exportados em `300 dpi` (`fig01` a `fig11`) prontos para uso no Overleaf.
