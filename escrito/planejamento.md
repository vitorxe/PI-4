# Análise Econômica: O Impacto da COVID-19 nas Exportações Brasileiras (2018-2024)

## 📑 Descrição Geral do Projeto
Este projeto realiza uma análise aprofundada sobre as transformações estruturais, geopolíticas e comerciais nas **exportações brasileiras** decorrentes da pandemia de COVID-19. A análise adota uma perspectiva temporal estratégica, segmentada em quatro marcos fundamentais:

* **2018:** O cenário de estabilidade econômica (Pré-Pandemia).
* **2020:** O ano do impacto e das rupturas globais (Choque).
* **2022:** A fase de reabertura e recuperação das cadeias de suprimentos (Recuperação).
* **2024:** A consolidação de novos fluxos e dinâmicas comerciais (Novo Normal).

O principal objetivo é cruzar inteligência de dados com conceitos de comércio exterior e economia para responder como a pauta exportadora nacional reagiu a essa crise sanitária e econômica global.

---

## 🛠️ Status Atual: O que foi feito até agora?

O projeto encontra-se atualmente na transição entre a **Engenharia de Dados (ETL)** e a **Análise Avançada (Data Science/EDA)**.

1.  **Infraestrutura e Ambiente:** Configuração do ambiente virtual Python gerenciado via `Conda` (`envs/comex`) integrado com o VS Code.
2.  **Mecanismo de Extração (E):** Desenvolvimento de funções robustas e parametrizadas para ler e processar os grandes volumes de dados brutos nominais extraídos do **Comex Stat (MDIC/SECEX)**.
3.  **Tratamento e Transformação (T):** * Padronização dos nomes de colunas em formato `snake_case`.
    * Correção de tipos de dados (tipagem estrita de chaves e métricas financeiras).
    * Padronização de códigos `SH4` (tratamento de zeros à esquerda).
    * Enriquecimento da base mestre através do merge com as tabelas de dimensões (`PAIS.csv` e `NCM_SH.csv`).
4.  **Armazenamento Eficiente (L):** Implementação da etapa de *Load*, exportando o DataFrame mestre consolidado (`df_all`) para a pasta de dados processados em formato binário `.parquet` de alta performance.
5.  **Design System Visual:** Criação de uma identidade visual semântica dedicada ao projeto no Seaborn/Matplotlib, onde o ano crítico de 2020 é destacado sob uma paleta voltada a *Data Storytelling*.

---

## 🗺️ Planejamento Completo do Projeto (Fases Completas)

### Fase 1: Fundações & Negócio
* [x] Definição das perguntas de negócio norteadoras.
* [x] Planejamento de granularidade, recortes temporais e fontes de dados.
* [ ] Construção do Dicionário de Dados do projeto.

### Fase 2: Engenharia de Dados (ETL)
* [x] Download e armazenamento dos dados estruturados em camadas (`/raw` e `/processed`).
* [x] Scripts de limpeza, consistência e tratamento de nulos/duplicatas lógicas.
* [x] Enriquecimento cadastral das tabelas de comércio exterior.
* [x] Consolidação em arquivo unificado `.parquet`.

### Fase 3: Feature Engineering (Inteligência Corrente)
* [ ] Geração de colunas indicadoras temporais (*dummies* de pandemia).
* [ ] Cálculo de Market Share por país de destino.
* [ ] Implementação do algoritmo do **Índice de Herfindahl-Hirschman (HHI)** anual para medir a concentração de mercado.
* [ ] Cálculo de preços médios unitários por quilograma (`vl_fob / kg_liquido`).

### Fase 4: Análise Exploratória (EDA) & Insights Mentores
* [ ] Análise temporal descritiva do valor total FOB exportado.
* [ ] Análise geopolítica: Mapeamento de alteração estrutural no Top 10 países compradores.
* [ ] Análise setorial: Avaliação do comportamento de commodities e manufaturados sob a sugestão de padrões previsíveis/sazonais.
* [ ] Detecção estatística e tratamento de dados atípicos (*outliers*).

### Fase 5: Ciência de Dados Avançada & Modelagem
* [ ] **Clustering de Países por UF:** Agrupamento de parceiros comerciais em grupos semelhantes (Volume vs. Preço Premium) utilizando K-Means.
* [ ] Matrizes de correlação entre quantidades e preços praticados por estado.
* [ ] **Estatística Inferencial:** Testes de hipóteses formais (Ex: teste t-student de médias de exportação pré e pós pandemia).

### Fase 6: Comunicação & Entrega Acadêmica
* [ ] Modularização e limpeza do repositório em scripts separados.
* [ ] Construção do relatório técnico final em Markdown/PDF.