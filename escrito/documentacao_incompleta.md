# Documentação Técnica da Arquitetura de Dados

## 📂 Arquitetura de Diretórios Recomendada
O projeto adota uma estrutura modular rígida para garantir reprodutibilidade e conformidade com as boas práticas de desenvolvimento de software em Data Science:

```text
comex_pandemia/
├── data/
│   ├── raw/                 # Dados brutos em CSV vindos do governo
│   │   ├── exp_2018.csv
│   │   ├── exp_2020.csv
│   │   ├── exp_2022.csv
│   │   ├── exp_2024.csv
│   │   ├── PAIS.csv
│   │   └── NCM_SH.csv
│   └── processed/           # Dado final unificado em formato analítico
│       └── df_exportacoes_limpo.parquet
├── notebooks/
│   ├── 01_etl_comex.ipynb   # Extração, Limpeza e Carga (Finalizado)
│   └── 02_eda_comex.ipynb   # Engenharia de Variáveis, Gráficos e Modelos (Iniciando)
├── src/                     # Funções auxiliares (Opcional para refatoração)
│   ├── __init__.py
│   └── utils.py
├── docs/
│   └── DOCUMENTATION.md     # Esta documentação técnica
├── environment.yml          # Configurações do ambiente Anaconda
└── README.md                # Descrição geral e metas do projeto