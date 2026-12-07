# Roteiro de Apresentação Oral — Projeto Integrador IV (P2)
**Tempo total estimado:** 10 a 12 minutos (7–8 min de apresentação + 3–4 min de demonstração ao vivo do Notebook e Dashboard)  
**Regra de ouro:** Fale com calma, aponte para os números nos gráficos e **nunca tente decorar jargão complexo** — toda a nossa modelagem é 100% baseada em **Regressão Linear e Multilinear**, fácil de explicar com clareza!

---

## Parte 1 — Roteiro Slide a Slide (7 a 8 minutos)

### Slide 1 — Capa e Pergunta de Pesquisa *(30 seg)*
- **O que mostrar:** Título do trabalho, nomes da equipe, IESB / Profa. Simone Assis e a pergunta central em destaque.
- **O que falar:**
  > *"Boa noite a todos. Nosso projeto analisa o impacto da pandemia da COVID-19 (`2020–2021`) e da retomada pós-pandemia (`2022–2024`) sobre as exportações brasileiras, comparando com o período pré-pandemia (`2018–2019`). Mais do que saber se o Brasil exportou mais dólares, nossa pergunta central foi: **quanto desse movimento veio de preço versus volume físico, e quais setores e blocos econômicos ganharam ou perderam?**"*

---

### Slide 2 — Base de Dados, Arquitetura ETL e Auditoria de Qualidade *(1 min)*
- **O que mostrar:** Diagrama/resumo dos números da base (`10.010.329` registros, US\$ `1,95` tri, `5,13` bi ton, Modelo Estrela em DuckDB + Parquet) + os 3 principais tratamentos de qualidade.
- **O que falar:**
  > *"Trabalhamos com todos os microdados oficiais do MDIC/Comex Stat de 2018 a 2024 — são mais de 10 milhões de registros, consolidados em um Modelo Estrela no DuckDB com zero falhas de chave estrangeira e relação N:M de países e blocos isolada para não duplicar valores.*  
  > *Nossa auditoria identificou três cuidados essenciais antes de modelar: primeiro, a revisão da NCM de 2022 quebrou `14,13%` dos códigos de 8 dígitos; agregando por **Capítulos de 2 dígitos (`CO_SH2`)**, mantivemos **96 capítulos contínuos** cobrindo **99,89% do valor FOB**. Segundo, tratamos os `8,21%` de zeros estruturais em peso (como pedras em quilates e pacotes abaixo de 0,5 kg) calculando o preço unitário sempre pela **razão das somas**. Terceiro, filtramos UF não declarada (`ND`) e provisão de bordo (`990`) nas análises por bloco econômico."*

---

### Slide 3 — Principais Achados da Análise Exploratória *(45 seg)*
- **O que mostrar:** `fig01_serie_mensal_fob_kg.png` + os 3 números médios anuais (`US$ 226,5 bi` $\to$ `245,0 bi` $\to$ `337,0 bi`).
- **O que falar:**
  > *"Na análise exploratória, identificamos uma mudança estrutural em dois estágios, confirmada pelo teste de Kruskal–Wallis ($p < 10^{-10}$): na pandemia, o valor médio subiu `8,2%` praticamente só por preço, com volume parado em `+1%`; já no pós-pandemia, o valor saltou quase `49%`, combinando preço (`+31%`) e volume (`+13%`). Também ficou nítida a forte sazonalidade agrícola todo ano entre março e agosto."*

---

### Slide 4 — Metodologia: Por que Modelos Lineares Multivariados? *(1 min)*
- **O que mostrar:** Fluxo visual simples com os 3 blocos lineares:
  1. **Modelo 1 (OLS Log-Linear + Sazonalidade + HAC):** impacto líquido, decomposição Preço × Volume e contrafactual.
  2. **Modelo 2A (WLS em Painel com Interações):** impacto por Setor × Bloco Econômico (`80.646` linhas).
  3. **Modelo 2B (Previsão Supervisionada — OLS vs. Ridge $L_2$):** validação temporal (`2019–22 / 2023 / 2024`).
- **O que falar:**
  > *"Escolhemos uma arquitetura 100% baseada em modelos lineares multivariados pela transparência, rigor estatístico e capacidade de interpretação direta. Ao aplicar o logaritmo na variável resposta, transformamos a identidade `Valor = Volume × Preço` em uma soma exata: `ln(Valor) = ln(Volume) + ln(Preço)`. Isso permite decompor exatamente quanto do choque veio de preço e quanto veio de quantidade embarcada."*

---

### Slide 5 — Resultados do Modelo 1: Contrafactual e Preço vs. Volume *(1 min 30 seg)*
- **O que mostrar:** `fig07_modelo1_contrafactual_brasil.png` + Tabela resumida (`R² adj = 0,778`, MAPE `7,35%`, `+48,33%` no pós, **US\$ 361,30 bi** de saldo contrafactual, **69,4% preço / 30,6% volume**).
- **O que falar:**
  > *"No Modelo 1, primeiro auditamos multicolinearidade: incluir uma tendência linear global junto com as dummies de pandemia gerava VIF igual a `13`; retirando a tendência, o VIF caiu para `1,43`. Como há autocorrelação mensal, usamos erros-padrão robustos HAC (Newey–West).*  
  > *O teste F confirmou a quebra estrutural ($p < 10^{-34}$). No pós-pandemia, as exportações ficaram **`48,3%` acima** do padrão pré-pandemia, acumulando **US\$ 361,3 bilhões acima da curva contrafactual sem pandemia** (linha tracejada). E o achado mais importante: **69,4% desse salto veio de valorização de preços** (`+31,5%`) e apenas **30,6% veio de mais toneladas embarcadas** (`+12,8%`)."*

---

### Slide 6 — Assimetria Setorial e Geográfica (Modelo 1 Setorial + Modelo 2A WLS) *(1 min 30 seg)*
- **O que mostrar:** `fig08_decomposicao_preco_volume_setores.png` e `fig09_modelo2a_heatmap_bloco_fator.png`.
- **O que falar:**
  > *"Um ponto muito interessante: no Brasil Total, o efeito da Pandemia (`+6,3%`) não deu significativo. Por quê? O gráfico da direita explica: houve compensação entre setores! Na pandemia, **Produtos Básicos cresceram `+16,9%`** ($p=0{,}026$), enquanto **Manufaturados caíram `-11,7%`** — com **Máquinas (`-28,9%`)** e **Veículos (`-29,5%`)** sofrendo forte retração.*  
  > *No Modelo 2A, rodamos uma regressão ponderada (WLS) em painel com `80.646` observações cruzando os 96 capítulos com os blocos econômicos, ponderada pelo peso pré-pandemia de cada par para evitar que embarques minúsculos distorcessem o resultado. O heatmap mostra claramente: **Manufaturados no Mercosul caíram `-26,0%`** na pandemia ($p=0{,}004$), enquanto no pós-pandemia **Produtos Básicos** tiveram um prêmio de **`+51,9%`** acima de Manufaturados ($p < 10^{-6}$)."*

---

### Slide 7 — Resultados do Modelo 2B: Previsão Temporal (OLS vs. Ridge $L_2$) *(1 min)*
- **O que mostrar:** `fig10_modelo2b_ridge_tuning_comparativo.png` e `fig11_modelo2b_diagnostico_residuos.png` + tabela de teste 2024.
- **O que falar:**
  > *"Por fim, avaliamos a capacidade preditiva no grão `Capítulo × Bloco × Mês` respeitando rigorosamente a ordem do tempo: treino em `2019–2022`, validação em `2023` para escolher a regularização $\alpha$, e teste final intocado em `2024` (`10.874` previsões).*  
  > *Como o modelo tem `1.035` variáveis — incluindo `1.011` dummies de par setor–bloco —, o OLS puro sofre um leve sobreajuste nos pares menores. A **Regressão Ridge ($\alpha = 2$)** resolve isso e vence em **todas as métricas** no teste 2024: $R^2_{\log} = 0{,}895$, $R^2$ em dólares de `0,885` e **WAPE de `29,04%`** — reduzindo o erro agregado em mais de `9` pontos percentuais frente ao baseline sazonal e quase US\$ 5 milhões no RMSE frente ao OLS."*

---

### Slide 8 — Limitações e Conclusão *(45 seg)*
- **O que mostrar:** 3 conclusões-chave + 2 limitações honestas + trabalhos futuros.
- **O que falar:**
  > *"Concluindo, confirmamos que o boom exportador pós-COVID foi real e estrutural, porém concentrado em preços de commodities, deixando os manufaturados com recuperação bem mais lenta. Como limitações, destacamos a janela pré-pandemia de 24 meses e a ausência de variáveis macroeconômicas externas como taxa de câmbio e frete marítimo — que ficam como próximo passo natural. Agora vamos mostrar rapidamente o Notebook reproduzível e o Dashboard interativo funcionando."*

---

## Parte 2 — Roteiro da Demonstração Ao Vivo *(3 a 4 minutos)*

### Passo A — Notebook (`notebook/03_modelagem_validacao.ipynb`) *(45 seg)*
1. Abra o notebook já executado no VS Code ou Jupyter.
2. Mostre rapidamente:
   - Seção 1–2: carregamento direto do `comex.duckdb` e verificação de integridade (`99,96%` do FOB preservado).
   - Seção 3: saída da decomposição log-aditiva exata (`0,1206 + 0,2737 = 0,3943`).
   - Seção 5: tabela comparativa final Baseline vs. OLS vs. Ridge (`2023` e `2024`).
   - Diga: *"Todos os resultados do artigo e do dashboard saem exatamente deste mesmo pipeline em `src/modeling.py`."*

### Passo B — Dashboard Streamlit (`http://localhost:8501`) *(2 min 30 seg)*
Deixe o navegador já aberto em `http://localhost:8501` antes de começar! Siga esta sequência exata de cliques:

1. **Aba 1 (`Panorama & Dinâmica`) — 30 seg:**
   - Mostre os 4 KPIs de alto contraste no topo e a série mensal.
   - Na barra lateral, desmarque `Básicos` (deixando só `Manufaturados`) para mostrar os KPIs e gráficos se recalculando em tempo real! Depois marque `Básicos` de volta.
2. **Aba 2 (`Modelo 1 — Contrafactual & Preço vs. Volume`) — 45 seg:**
   - Mostre o gráfico **Brasil Total (`VL_FOB`)** com a curva azul (Observado) descolando da tracejada (Contrafactual) em 2021–2024.
   - Troque a série no menu suspenso para **`Cap. 84 — Reatores nucleares, caldeiras, máquinas (Manufaturados)`** e mostre como a curva cai abaixo do contrafactual na pandemia (`-28,9%`)!
   - Depois troque para **`Cap. 27 — Combustíveis minerais (Básicos)`** (`+89,2%` no pós) e aponte o gráfico da **decomposição Preço vs. Volume** logo abaixo.
3. **Aba 3 (`Modelo 2 — Painel Setor × Bloco & OLS vs. Ridge`) — 35 seg:**
   - Alterne o botão do Heatmap entre **`Pandemia (2020–2021)`** (mostrando `-26,0%` em Mercosul × Manufaturados em terracota) e **`Pós-Pandemia (2022–2024)`** (mostrando a coluna Básicos toda em verde-petróleo).
   - Role até a tabela comparativa e o scatter **Previsto vs. Observado (Ridge `2024`)**.
4. **Aba 4 (`Simulador What-If`) — 40 seg:**
   - Selecione `Brasil Total` (ou `Cap. 12 — Soja`), patamar `Pós-Pandemia`.
   - Mexa os sliders ao vivo: por exemplo, simule **queda de `-15%` no preço internacional** com **aumento de `+5%` no volume** e mostre na hora a projeção mensal sazonal, o impacto combinado em US\$ bilhões e a **equação linear atualizada** na caixa azul!
   - Encerre dizendo: *"Isso demonstra na prática a vulnerabilidade a preços que encontramos no artigo: mesmo embarcando 5% mais volume, uma queda de 15% nos preços reduz a receita anual em mais de 10%."*

---

## Parte 3 — Banco de Perguntas Prováveis da Banca (e Respostas Seguras!)

### 1. *"Por que vocês usaram regressão linear/Ridge em vez de modelos mais complexos como Random Forest, XGBoost ou Prophet?"*
> **Resposta:** *"Por dois motivos metodológicos: primeiro, no Modelo 1 temos 84 meses com apenas 24 meses pré-pandemia; modelos complexos com muitos parâmetros sofreriam sobreajuste, enquanto a regressão log-linear com dummies sazonais é parcimoniosa, dá interpretação direta em porcentagem e permite decompor exatamente preço e volume ($\beta_{\text{FOB}} = \beta_{\text{KG}} + \beta_P$). Segundo, no Modelo 2B (painel com 1.035 variáveis), a Regressão Ridge já atingiu $R^2$ próximo de `0,90` fora da amostra mantendo total transparência nos coeficientes."*

### 2. *"Por que vocês não colocaram uma tendência linear `t` no Modelo 1?"*
> **Resposta:** *"Nós testamos! Quando incluímos uma tendência linear global `t` junto com as dummies de Pandemia e Pós-Pandemia, o VIF da dummy de Pós-Pandemia foi para `13,0` (multicolinearidade severa), contaminando a linha de base de 2018–2019 com o boom de 2022–2024. Sem `t`, o VIF caiu para `1,43` e os coeficientes refletiram fielmente o salto observado nos dados."*

### 3. *"O que é esse erro-padrão HAC (Newey–West) que vocês mencionaram?"*
> **Resposta:** *"Em séries temporais mensais, os resíduos têm autocorrelação — confirmada pelo teste de Durbin–Watson abaixo de 2. Os erros-padrão HAC não alteram os coeficientes $\hat{\beta}$ do OLS, mas corrigem o cálculo dos erros-padrão e $p$-valores para que os testes de hipótese continuem válidos mesmo com autocorrelação e heterocedasticidade."*

### 4. *"Por que usar WLS (ponderado) no Modelo 2A em vez de OLS comum?"*
> **Resposta:** *"Porque no painel `Capítulo × Bloco` existem pares de bilhões de dólares (como soja para a Ásia) ao lado de pares esporádicos de mil dólares. No OLS sem peso, todos valem igual e o ruído dos embarques minúsculos distorce o resultado. Ponderando pelo valor médio pré-pandemia (2018–2019) — que é anterior ao choque, portanto exógeno —, o modelo reflete a importância econômica real da pauta."*

### 5. *"O que muda do OLS para o Ridge no Modelo 2B e como escolheram $\alpha = 2$?"*
> **Resposta:** *"Como incluímos `1.011` dummies individuais de par `Capítulo × Bloco`, o OLS puro superajusta nos pares menos frequentes. O Ridge adiciona uma penalização quadrática ($\alpha \sum \beta_j^2$) que encolhe coeficientes ruidosos. Testamos uma grade de valores de $\alpha$ exclusivamente no conjunto de validação (`2023`), onde $\alpha = 2$ minimizou o RMSE, e confirmamos que ele venceu o OLS e o baseline no teste intocado de `2024`."*

### 6. *"Por que vocês usaram WAPE em dólares além de RMSE e $R^2$?"*
> **Resposta:** *"Porque em comércio exterior o MAPE simples explode quando um capítulo pequeno varia de US\$ 1.000 para US\$ 5.000 (`400%` de erro), mesmo isso não representando nada no total do país. O WAPE pondera o erro pelo valor exportado (`soma dos erros / soma total`), refletindo o erro financeiro real da previsão."*

### 7. *"Por que trabalhar no nível `CO_SH2` (96 capítulos) e não no código `CO_NCM` de 8 dígitos?"*
> **Resposta:** *"Porque nossa auditoria mostrou que a revisão SH-2022 da NCM quebrou `14,13%` dos códigos de 8 dígitos (`1.339` NCMs). Subindo para 2 dígitos (`CO_SH2`), preservamos continuidade histórica em 100% dos 96 capítulos mercantis, cobrindo `99,89%` do valor exportado."*

### 8. *"Qual a principal limitação do estudo?"*
> **Resposta:** *"Temos duas limitações principais bem mapeadas: a base Comex Stat não contém variáveis macroeconômicas externas como câmbio real (PTAX), frete marítimo e PIB dos países compradores; e o período pré-pandemia tem 24 meses (`2018–2019`). Incorporar essas covariáveis macroeconômicas é o principal passo para trabalhos futuros."*
