# Guia Didático Completo de Estudo — Projeto Integrador IV (P2)
**Tema:** Impacto da Pandemia da COVID-19 e Dinâmica de Retomada nas Exportações Brasileiras (2018–2024)  
**Público deste guia:** Feito especialmente para você estudar o trabalho inteiro em linguagem clara, usando apenas a base de **modelos lineares e multilineares**.

---

## 1. A História do Projeto em 1 Minuto

Antes de qualquer fórmula, guarde a narrativa central do trabalho:

> **Pergunta central:** Como a pandemia da COVID-19 (`2020–2021`) e a retomada pós-pandemia (`2022–2024`) afetaram o **valor em dólares**, o **volume físico (toneladas)**, os **preços** e os **setores/destinos** das exportações brasileiras em comparação ao período pré-pandemia (`2018–2019`)?

**Resposta resumida que amarra o projeto inteiro:**
1. As exportações brasileiras viveram uma **mudança estrutural em dois estágios** — não foi apenas "caiu e voltou ao normal".
2. **Estágio 1 — Pandemia (`2020–2021`):** o volume físico total embarcado ficou **estagnado (`+0,85%`, sem significância estatística)**, e o valor total subiu pouco (`+6,32%`, não significativo no agregado) porque houve um **racha violento entre setores**: **Produtos Básicos** (*commodities*) cresceram **`+16,92%`** enquanto **Manufaturados** despencaram **`-11,69%`** (chegando a **`-26,00%`** nas vendas de manufaturados ao Mercosul).
3. **Estágio 2 — Pós-Pandemia (`2022–2024`):** o valor exportado saltou **`+48,33%`** em relação ao pré-pandemia, acumulando **US\$ 361,30 bilhões acima** do que seria esperado sem a pandemia (contrafactual). Porém, nossa decomposição matemática provou que **69,4% desse salto veio de preços mais altos (`+31,48%`)** e apenas **30,6% veio de mais toneladas embarcadas (`+12,82%`)**.
4. **Previsão com Machine Learning Linear:** ao prever exportações mensais no detalhe de `Capítulo × Bloco Econômico` no teste de `2024`, a **Regressão Ridge (penalização $L_2$ com $\alpha = 2$)** venceu tanto o modelo ingênuo sazonal quanto a regressão linear comum (OLS) em todas as métricas (**$R^2_{\log} = 0{,}8951$**, **$R^2_{\text{US\$}} = 0{,}8853$** e **WAPE = `29,04%`**).

---

## 2. ETL e Arquitetura dos Dados (Por que fizemos assim?)

### 2.1 De onde vêm os dados?
- Fonte oficial: **MDIC / Comex Stat** (`EXP_2018.csv` até `EXP_2024.csv`), mais **8 tabelas auxiliares** (`NCM`, `NCM_SH`, `NCM_UNIDADE`, `PAIS`, `PAIS_BLOCO`, `UF`, `URF`, `VIA`).
- Tamanho total: **`10.010.329` registros**, somando **US\$ 1.953,89 bilhões** (`VL_FOB`) e **5.133,95 milhões de toneladas** (`KG_LIQUIDO`) em 84 meses (`2018-01` a `2024-12`).

### 2.2 Por que Modelo Estrela em DuckDB + Parquet?
Trabalhar abrindo 7 arquivos CSV de ~640 MB no Excel ou Pandas puro é lento, consome muita RAM e repete nomes de produtos e países milhões de vezes.
- **Modelo Estrela (Data Warehouse):**
  - **1 Tabela Fato (`fato_exportacoes`):** guarda apenas números (`VL_FOB`, `KG_LIQUIDO`, `QT_ESTAT`) e códigos curtos (chaves) + flags de qualidade.
  - **7 Tabelas Dimensão (`dim_tempo`, `dim_produto`, `dim_pais`, `dim_uf`, `dim_via`, `dim_urf`, `dim_unidade`):** guardam os nomes e hierarquias (ex.: de `CO_NCM` para Capítulo `CO_SH2` e Fator Agregado).
  - **1 Tabela Ponte (`bridge_pais_bloco`):** detalhe muito elogiado em bancas! Um mesmo país pode pertencer a mais de um bloco (ex.: Brasil está na *América do Sul* **e** no *Mercosul*). Se fizéssemos um `JOIN` direto N:M na tabela fato, o valor em dólares seria **duplicado**! Isolar a relação N:M na tabela ponte e mapear 1:1 a região e o bloco econômico principal na `dim_pais` garantiu **zero duplicação** e **0 erros de chave estrangeira**.
- **Parquet + DuckDB:** formato colunar comprimido (`ZSTD`) que permite consultar 10 milhões de linhas em **menos de 1 segundo** no notebook e reconstruir o banco completo (`python src/etl.py --from-parquet`) em ~9 segundos em qualquer computador.

---

## 3. Auditoria de Qualidade (As 4 "Armadilhas" dos Dados e Como Resolvemos)

Se a banca perguntar *"que problemas vocês encontraram nos dados reais?"*, estas são as 4 descobertas auditadas em `relatorio_qualidade.md`:

### Armadilha 1: Quebra dos códigos NCM em 2022 (`CO_NCM` vs. `CO_SH2`)
- **O problema:** em abril de 2022 entrou em vigor a revisão internacional **SH-2022**. Com isso, **`1.339` códigos de produto de 8 dígitos (`CO_NCM`, 14,13% do total)** foram extintos, fundidos ou criados. Se modelássemos por `CO_NCM`, pareceria que vários produtos "desapareceram" ou "nasceram do nada" em 2022!
- **A solução:** subimos na hierarquia oficial para os **Capítulos de 2 dígitos (`CO_SH2`)**. Nesse nível, **96 dos 97 capítulos** (100% dos capítulos mercantis `01`–`97`, pois `77` é vazio na norma mundial) são contínuos de 2018 a 2024 e cobrem **99,89% de todo o `VL_FOB`**. Apenas o capítulo especial `99` (*Transações especiais*) acabou em 2021 e foi excluído das séries longitudinais.

### Armadilha 2: Zeros estruturais em `KG_LIQUIDO` (`821.891` registros — 8,21%)
- **O problema:** há `821.891` linhas com venda em dólares (`VL_FOB > 0`), mas peso igual a zero (`KG_LIQUIDO = 0`), somando apenas `0,0433%` do valor total. Por quê? Dois motivos reais:
  1. Produtos vendidos em **quilates** (pedras preciosas, Cap. `71`) ou **unidades** (relógios, microcomponentes);
  2. Arredondamento do Comex Stat: remessas aéreas com menos de `0,5 kg` viram `0 kg`.
- **A solução:** criamos a flag `FL_KG_ZERO_ESTRUTURAL` (e `FL_VL_FOB_ZERO` para `25.349` embarques `< US$ 0,50`). Nas análises de preço e volume, filtramos `NOT FL_KG_ZERO_ESTRUTURAL AND NOT FL_VL_FOB_ZERO`, mantendo **99,96% do valor total** sem gerar divisões por zero.

### Armadilha 3: Omissão geográfica (`UF = ND` e `País = 990`)
- **O problema:** `0,80%` do valor exportado tem estado `ND` (*Não Declarada*, comum em petróleo offshore e grãos) e `0,09%` tem país `990` (*Provisão de Navios e Aeronaves*).
- **A solução:** mantemos esses registros no **Brasil Total** (para não subestimar a balança comercial do país), mas filtramos `FL_UF_OFICIAL = TRUE` e `NOT FL_PAIS_ESPECIAL` nos modelos por **Bloco Econômico e UF** (Modelos 2A e 2B).

### Armadilha 4: Preço unitário distorcido por microembarques
- **O problema:** se você tirar a média simples de `VL_FOB / KG_LIQUIDO` linha a linha, um pacote de `1 kg` de peça de avião de US\$ 500.000 distorce o preço médio de um setor inteiro (`60,9%` dos outliers superiores têm `KG_LIQUIDO <= 5 kg`).
- **A solução:**
  - Para séries agregadas: usar sempre a **razão das somas**: $P = \frac{\sum \text{VL\_FOB}}{\sum \text{KG\_LIQUIDO}}$.
  - Quando o preço entra como variável explicativa no modelo preditivo (Modelo 2B): aplicar $\log_{10}(P)$ e **winsorização em `[P01, P99]` por capítulo `CO_SH2`** (corta os 1% extremos mais altos e mais baixos sem apagar a linha).

---

## 4. O que a Análise Exploratória (EDA) Mostrou

A EDA da Parte 1 separou os 7 anos nos 3 regimes e aplicou o teste não paramétrico de **Kruskal–Wallis** ($p < 10^{-10}$, confirmando diferença estatística real entre os períodos):

| Regime | Anos | Média Anual (`VL_FOB`) | Volume Anual | Preço Médio | Leitura Simples |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Pré-Pandemia** | 2018–2019 | US\$ 226,51 bi | 691,83 mi ton | US\$ 327,40/t | Linha de base (antes do choque) |
| **Pandemia** | 2020–2021 | US\$ 245,00 bi (`+8,2%`) | 698,92 mi ton (`+1,0%`) | US\$ 350,55/t (`+7,1%`) | Volume parado; valor só subiu por preço |
| **Pós-Pandemia** | 2022–2024 | US\$ 336,96 bi (`+48,8%`) | 784,15 mi ton (`+13,3%`) | US\$ 429,72/t (`+31,3%`) | Novo patamar puxado por preço + volume |

Além disso, vimos forte **sazonalidade agrícola** (exportações sobem entre março e agosto por causa da safra de soja e milho e caem em janeiro/fevereiro) e enorme **assimetria setorial** (Petróleo, Soja, Carnes e Açúcar dispararam; Máquinas e Veículos caíram forte na pandemia).

---

## 5. Os 3 Modelos Lineares Explicados de Forma Simples

Você escolheu o **Plano A**, onde **tudo é Regressão Linear / Multilinear**. Veja como entender e explicar cada peça sem dificuldade:

### 5.1 Por que aplicamos o logaritmo `ln(Y)` na variável resposta?
Três motivos práticos super fáceis de explicar:
1. **Transforma multiplicação em soma (mágica do preço × volume!):**
   $$\text{Valor} = \text{Volume} \times \text{Preço} \quad \Longrightarrow \quad \ln(\text{Valor}) = \ln(\text{Volume}) + \ln(\text{Preço})$$
   Por causa disso, os coeficientes da regressão somam **exatamente**: $\hat{\beta}_{\text{Valor}} = \hat{\beta}_{\text{Volume}} + \hat{\beta}_{\text{Preço}}$!
2. **Interpretação direta em porcentagem:** um coeficiente $\beta$ na regressão log-linear vira variação percentual exata pela fórmula $\Delta\% = (e^{\beta} - 1) \times 100$. (Ex.: $\beta = +0{,}3943 \implies e^{0{,}3943} - 1 = +48{,}33\%$).
3. **Estabiliza a escala:** exportações de diferentes capítulos variam de milhares a bilhões de dólares; o logaritmo aproxima os erros de uma distribuição normal.

---

### 5.2 Modelo 1 — Regressão Multilinear Temporal (Contrafactual e Preço vs. Volume)

**A equação:**
$$\ln(Y_t) = \beta_0 + \sum_{m=2}^{12} \gamma_m M_{m,t} + \beta_{\text{Pand}} D_t^{\text{Pand}} + \beta_{\text{Pos}} D_t^{\text{Pos}} + \varepsilon_t$$

**Traduzindo termo por termo para português:**
- $\ln(Y_t)$: logaritmo do valor (`VL_FOB`), do volume (`KG_LIQUIDO`) ou do preço unitário no mês $t$ ($84$ meses).
- $\beta_0$: nível médio de **Janeiro no Pré-Pandemia** (referência).
- $\gamma_2 M_2 + \dots + \gamma_{12} M_{12}$: **11 variáveis *dummy* (0 ou 1) para os meses** de fevereiro a dezembro. Servem para descontar a sazonalidade da safra (assim não confundimos um mês de safra alta com "efeito pandemia").
- $D_t^{\text{Pand}}$: vale `1` em `2020–2021` e `0` no resto. Seu coeficiente $\beta_{\text{Pand}}$ mede o impacto líquido da Pandemia frente ao Pré-Pandemia.
- $D_t^{\text{Pos}}$: vale `1` em `2022–2024` e `0` no resto. Seu coeficiente $\beta_{\text{Pos}}$ mede o impacto líquido do Pós-Pandemia frente ao Pré-Pandemia.

**Três detalhes técnicos que dão nota máxima (e você explica em 1 frase cada):**
1. **Por que NÃO colocamos uma variável de tendência linear `t` (1, 2, ..., 84)?**
   Testamos com `t` e o **VIF** (medida de multicolinearidade) da dummy `D_Pos_Pandemia` explodiu para **`13,00`** (acima de `10` indica colinearidade severa, porque `t` cresce na mesma direção que os regimes!). Sem `t`, o VIF caiu para **`1,43`** (excelente, zero colinearidade).
2. **O que são "erros-padrão robustos HAC (Newey–West)"?**
   Em séries mensais, o erro de um mês tende a parecer com o do mês anterior (autocorrelação — vista pelo Durbin–Watson `< 2`). Os erros-padrão HAC **não mudam os coeficientes $\hat{\beta}$**, mas corrigem o cálculo dos $p$-valores e intervalos de confiança para que continuem estatisticamente válidos.
3. **Como construímos o Contrafactual sem pandemia?**
   Depois de estimar a equação, simplesmente **zeramos** $D^{\text{Pand}} = 0$ e $D^{\text{Pos}} = 0$ para 2020–2024. Isso responde: *"quanto o Brasil teria exportado mantendo apenas o padrão sazonal pré-pandemia?"*. Para voltar de $\ln(Y)$ para dólares sem viés matemático (*viés de Jensen*), multiplicamos pelo fator de correção de Duan ($\frac{1}{T}\sum e^{\hat{\varepsilon}_t}$).

---

### 5.3 Modelo 2A — Regressão Ponderada em Painel (`CO_SH2 × Bloco × Mês`) com Interações

**Para que serve?** O Modelo 1 olha o Brasil ou um setor isolado no tempo. O Modelo 2A cruza **96 setores × 9 blocos econômicos × 84 meses (`80.646` linhas)** de uma vez só para responder: *o choque foi igual para todos os blocos e tipos de produto?*

**Três conceitos simples aqui:**
- **Efeitos Fixos (*dummies* de capítulo, bloco e mês):** permitem que cada capítulo (ex.: Soja vs. Calçados) e cada bloco (ex.: Ásia vs. Oceania) tenha seu próprio patamar inicial, sem misturar tamanho do setor com impacto da pandemia.
- **Termos de Interação (`Regime × Fator Agregado` e `Regime × Bloco`):** é simplesmente multiplicar duas dummies! Se `Manufaturados × Mercosul` é nossa referência (`-26,0%` na pandemia), o coeficiente de `Pos_Pandemia × Básicos` (`+51,95%`, $p < 10^{-6}$) mede exatamente **quanto a mais** os Básicos cresceram em cima dos Manufaturados.
- **Por que WLS (Mínimos Quadrados Ponderados)?** Se usarmos OLS sem peso, um embarque esporádico de US\$ 1.000 de guarda-chuvas para a África tem o mesmo peso que US\$ 4 bilhões de soja para a China! No **WLS**, continuamos usando regressão linear ($\min \sum w_i (y_i - \hat{y}_i)^2$), mas damos a cada par setor–bloco um peso $w_i$ proporcional ao seu valor médio **antes da pandemia (2018–2019)** — ou seja, um peso exógeno que reflete a importância real da pauta brasileira.

---

### 5.4 Modelo 2B — Previsão Supervisionada: Baseline vs. OLS vs. Ridge ($L_2$)

**Para que serve?** Testar se um modelo linear consegue **prever exportações futuras** no nível detalhado `CO_SH2 × Bloco × Mês`.

**Como evitamos "cola" (vazamento de dados futuros)?**
Em séries temporais **nunca** se faz divisão aleatória (`train_test_split` aleatório misturaria meses de 2024 no treino!). Fizemos divisão cronológica estrita:
- **Treino:** `2019–2022` (`42.418` linhas — usamos 2018 para montar o `lag 12`);
- **Validação (escolha do $\alpha$ do Ridge):** `2023` (`10.875` linhas);
- **Teste Final (prova final intocada):** `2024` (`10.874` linhas).

**Variáveis usadas (todas do passado!):** valor no mês anterior (`t-1`), 3 meses atrás (`t-3`), mesmo mês do ano passado (`t-12`), média dos últimos 3 meses, peso e preço defasados (`t-1`), participação marítima (`t-1`), nº de UFs (`t-1`) e dummies para cada um dos **`1.011` pares `CO_SH2 × Bloco`** (total de **`1.035` colunas**).

**Qual a diferença entre OLS e Ridge ($L_2$)?**
- **OLS (Regressão Linear Comum):** minimiza apenas a soma dos erros ao quadrado:
  $$\min_{\beta} \sum (y_n - \hat{y}_n)^2$$
  *Problema com `1.035` colunas:* nos pares pequenos/raros (ex.: capítulo pequeno para Oceania), o OLS ajusta demais ao ruído do passado (*overfitting*).
- **Ridge (Regularização $L_2$):** é a **mesma regressão linear**, somando uma multa sobre coeficientes muito grandes:
  $$\min_{\beta} \sum (y_n - \hat{y}_n)^2 + \alpha \sum \beta_j^2$$
  O número $\alpha$ controla a força dessa multa. Testamos vários valores na validação de `2023` e **$\alpha = 2{,}0$** deu o menor erro! Ele "encolhe" suavemente os coeficientes ruidosos dos pares pequenos e melhora a previsão no mundo real (`2024`).

---

## 6. Dicionário de Métricas — Como Julgar se o Resultado é Bom

| Métrica | O que mede (em português simples) | Como julgar? | Nosso resultado |
| :--- | :--- | :--- | :--- |
| **$R^2$ ajustado** | % da variação dos dados explicada pelo modelo (penalizando excesso de variáveis). Vai até `1,00` (100%). | Quanto mais perto de `1`, melhor. Em dados reais de economia/comex, acima de `0,65` já é muito bom; acima de `0,80` é excelente. | Modelo 1 (`VL_FOB`): **`0,7785`**<br>Modelo 2B (Ridge): **`0,8951`** (log) / **`0,8853`** (US\$) |
| **$p$-valor** | Probabilidade de aquele efeito observado ter acontecido por puro acaso. | Se **$p < 0{,}05$**, o efeito é **estatisticamente significativo**. | Pós-Pandemia Brasil: **$p = 8{,}7 \times 10^{-36}$** (praticamente zero acaso!) |
| **Teste $F$** | Testa se as dummies de pandemia, em conjunto, mudam de verdade a equação. | $F$ alto e $p < 0{,}05$ confirma quebra estrutural. | $F = 297{,}66$, $p = 5{,}9 \times 10^{-35}$ |
| **VIF** | Mede se uma variável explicativa está "repetindo" outra (multicolinearidade). | Ideal $< 5$; acima de `10` é problema grave. | Caiu de **`13,00`** (com `t`) para **`1,43`** (sem `t`) |
| **RMSE** | Raiz do erro quadrático médio (penaliza mais erros grandes). | Quanto menor, melhor (mesma unidade do alvo). | Caiu de **US\$ 61,8M** (Baseline) $\to$ **58,4M** (OLS) $\to$ **53,4M** (Ridge) |
| **MAE** | Erro absoluto médio (média simples de quanto errou para mais ou menos). | Quanto menor, melhor. | Caiu de **US\$ 11,6M** (Baseline) $\to$ **8,8M** (Ridge) |
| **MAPE** | Erro percentual médio simples ($\frac{1}{N}\sum \frac{|y-\hat{y}|}{y}$). | Bom para séries agregadas nacionais (sem valores minúsculos); $< 10\%$ é ótimo. | Modelo 1 Brasil: **`7,35%`** (`VL_FOB`) e **`6,68%`** (`KG`) |
| **WAPE** | Erro percentual **ponderado pelo valor** ($\frac{\sum |y-\hat{y}|}{\sum y}$). | **Muito melhor que MAPE** em painéis com setores grandes e pequenos! Quanto menor, melhor. | Caiu de **`38,21%`** (Baseline) $\to$ **`30,66%`** (OLS) $\to$ **`29,04%`** (Ridge) |

---

## 7. Como Interpretar Nossos Principais Resultados

1. **Modelo 1 — Brasil Total (Tabela 1 / Fig. 07 e 08):**
   - **Pós-Pandemia:** `VL_FOB` subiu **`+48,33%`** ($\hat{\beta} = +0{,}3943$). Decompondo: Volume contribuiu com $+0{,}1206$ (`+12,82%`, **30,6%** do salto) e Preço com $+0{,}2737$ (`+31,48%`, **69,4%** do salto).
   - **Alerta estratégico para a economia brasileira:** quase **70% do recorde de exportações** não veio de aumento de produtividade/volume, mas sim de **preços internacionais favoráveis** — o que significa vulnerabilidade caso os preços das *commodities* caiam!
   - **Saldo sobre o contrafactual:** entre 2020 e 2024, o Brasil exportou **US\$ 361,30 bilhões a mais** do que o padrão sazonal pré-pandemia projetaria.
2. **Assimetria Setorial (Tabela 2 / Fig. 08):**
   - Na Pandemia, o Brasil Total deu `+6,32%` ($p = 0{,}325$, não significativo) porque **Básicos (`+16,92%`)** compensaram a queda de **Manufaturados (`-11,69%`)**.
   - Olhe a Fig. 08A: no Pós-Pandemia, **Básicos (`+63,2%`)** cresceram quase só por **preço**; **Manufaturados (`+26,5%`)** cresceram quase só por **volume**!
   - Capítulos extremos: **Açúcares (Cap. 17, `+141,7%`)**, **Petróleo (Cap. 27, `+89,2%`)** e **Carnes (Cap. 02, `+66,2%`)** vs. **Máquinas (Cap. 84, `-28,9%` na pandemia e `-0,9%` no pós — estagnada!)** e **Veículos (Cap. 87, `-29,5%` na pandemia)**.
3. **Modelo 2A — Painel WLS (Fig. 09):**
   - O heatmap mostra visualmente a "dupla velocidade": na pandemia, a coluna de **Manufaturados** fica quase toda em **terracota (negativa)**, com destaque para **Mercosul (`-26,0%`, $p=0{,}004$)**; já no pós-pandemia, a coluna de **Básicos** fica toda em **verde-petróleo forte**, com prêmio estatístico de **`+51,95%`** ($p = 2{,}0 \times 10^{-7}$) acima de Manufaturados.
4. **Modelo 2B — Benchmark Preditivo (Tabela 3 / Fig. 10 e 11):**
   - No teste de `2024`, **Ridge ($\alpha = 2$) vence em todas as 6 métricas**: reduz o WAPE em **9,17 pontos percentuais** sobre o baseline sazonal (`38,21%` $\to$ `29,04%`) e corta o RMSE em dólares de **US\$ 58,42M (OLS)** para **US\$ 53,43M (Ridge)**, provando o valor da regularização $L_2$.

---

## 8. Design e Paleta de Cores do Dashboard (Diferencial na Banca!)

O dashboard foi redesenhado seguindo normas de acessibilidade **WCAG 2.1/2.2 (contraste AAA > 14:1)** e teoria de **cores complementares** para o domínio de **Comércio Exterior / Logística Marítima**:

- **Tema Claro Executivo Fixo (`.streamlit/config.toml`):** fundo cinza-gelo suave (`#F4F6F9`), cards brancos (`#FFFFFF`) com texto azul-carvão (`#0F172A`, contraste > 14:1) — evita o bug de texto claro em card branco e fica muito mais legível em projetores de sala de aula.
- **Par Complementar Principal (100% seguro para daltônicos):**
  - **Azul Marítimo Profundo (`#0F4C81`):** identidade náutica/comercial, séries observadas e Pós-Pandemia.
  - **Terracota Queimado (`#C84B31`):** cor complementar direta do azul no círculo cromático — destaca o choque da Pandemia e alertas sem a fadiga visual do vermelho puro.
- **Cores Semânticas de Apoio:** **Verde-Petróleo (`#0D7A5F`)** para Volume Físico e Produtos Básicos; **Âmbar Escuro (`#B45309`)** para Preço Unitário e Semimanufaturados; **Cinza-Ardósia (`#475569`)** para Pré-Pandemia e Contrafactual.
- **Escala Divergente Acessível no Heatmap:** Terracota $\leftrightarrow$ Branco Neutro $\leftrightarrow$ Verde-Petróleo (substituindo vermelho–verde tradicional para garantir leitura por pessoas com daltonismo).
