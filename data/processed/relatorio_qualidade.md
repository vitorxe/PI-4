# Relatório de Auditoria de Qualidade e Anomalias — Comex Stat (2018–2024)

## 1. Sumário Executivo e Integridade do Modelo Estrela

- **Base auditada:** `fato_exportacoes` consolidada de `EXP_2018.csv` a `EXP_2024.csv` (10,010,329 registros).
- **Valor total exportado (`VL_FOB`):** US$ 1,953.889 bilhões (US$ 1,953,889,116,099).
- **Massa líquida acumulada (`KG_LIQUIDO`):** 5,133.951 milhões de toneladas (5,133,950,627,375 kg).
- **Integridade referencial pós-ETL:** `0` falhas de chave estrangeira em todas as 8 tabelas auxiliares (`NCM`: 0, `NCM_SH/CO_SH2`: 0, `NCM_SH/CO_SH4`: 0, `NCM_UNIDADE`: 0, `PAIS`: 0, `UF`: 0, `URF`: 0, `VIA`: 0).
  - *Nota técnica de parsing:* `NCM.csv` continha aspas internas não escapadas em descrições textuais (ex.: NCM `40118010`, pneumáticos `37"` / `57"`), tratadas no ETL sem perda de linhas; além disso, `6` códigos `CO_NCM` da tabela `NCM.csv` cujos `CO_SH6` não constavam diretamente em `NCM_SH.csv` tiveram `CO_SH4` e `CO_SH2` resolvidos hierarquicamente com 100% de cobertura.
- **Registros com `VL_FOB == 0`:** `25,349` registros (`0.2532%` da base), decorrentes de arredondamento de embarques inferiores a US$ 0,50 (mantidos com flag `FL_VL_FOB_ZERO = TRUE` e `preco_implicito = NULL`).
- **Registros válidos para `preco_implicito` (`VL_FOB > 0` e `KG_LIQUIDO > 0`):** `9,163,089` registros (`91.54%` da base, respondendo por `99.9567%` do `VL_FOB` total).

### Volumetria Anual e por Regime Pandêmico

| Ano | Regime | Registros | VL_FOB (US$ bi) | Peso Líq. (Mi ton) | Zeros Estrut. KG | VL_FOB = 0 |
| --- | --- | --- | --- | --- | --- | --- |
| 2018 | Pre_Pandemia | 1,128,981 | 231.890 | 705.550 | 97,127 | 2,510 |
| 2019 | Pre_Pandemia | 1,393,174 | 221.127 | 678.108 | 115,854 | 3,746 |
| 2020 | Pandemia | 1,344,556 | 209.180 | 697.447 | 109,732 | 3,715 |
| 2021 | Pandemia | 1,480,295 | 280.815 | 700.387 | 128,069 | 3,923 |
| 2022 | Pos_Pandemia | 1,495,868 | 334.136 | 740.648 | 133,325 | 4,036 |
| 2023 | Pos_Pandemia | 1,563,659 | 339.696 | 801.976 | 118,100 | 3,608 |
| 2024 | Pos_Pandemia | 1,603,796 | 337.046 | 809.835 | 119,684 | 3,811 |

---

## 2. Revisão da Tabela NCM de 2022 (2018–2021 vs. 2022–2024) e Cobertura via `CO_SH2`

Em 1º de abril de 2022 (Resolução Gecex nº 272/2021 — VII Emenda ao Sistema Harmonizado, **SH-2022**), centenas de códigos NCM de 8 dígitos foram extintos, desdobrados ou fundidos em novos códigos. Embora `NCM.csv` mantenha o cadastro histórico e vigente (100% de match cadastral), há **forte descontinuidade longitudinal** ao comparar as janelas `2018–2021` e `2022–2024` no nível de 8 dígitos:

| Status Longitudinal (CO_NCM 8 dígitos) | Códigos NCM | % Códigos | VL_FOB 2018–2021 (US$ bi) | % FOB 18–21 | VL_FOB 2022–2024 (US$ bi) | % FOB 22–24 |
| --- | --- | --- | --- | --- | --- | --- |
| Comum (2018–2021 e 2022–2024) | 8,134 | 85.87% | 939.975 | 99.68% | 993.686 | 98.30% |
| Exclusivo 2018–2021 (extinto/reclassificado) | 517 | 5.46% | 3.036 | 0.32% | 0.000 | 0.00% |
| Exclusivo 2022–2024 (novo SH-2022 / sem histórico) | 822 | 8.68% | 0.000 | 0.00% | 17.192 | 1.70% |

### Ganho de Cobertura Longitudinal ao Agregar por `CO_SH4` e `CO_SH2` (`NCM_SH.csv`)

A tabela abaixo compara a continuidade de códigos ativos entre `2018–2021` e `2022–2024` conforme subimos na hierarquia oficial da `NCM_SH.csv`:

| Nível Hierárquico | Total Códigos Ativos | Comuns (ambos períodos) | Só 2018–2021 | Só 2022–2024 | Cobertura Longitudinal de VL_FOB |
| --- | --- | --- | --- | --- | --- |
| CO_NCM (8 dígitos — Subitem Mercosul) | 9,473 | 8,134 (85.87%) | 517 | 822 | 98.9647% |
| CO_SH6 (6 dígitos — Subposição SH) | 5,354 | 4,826 (90.14%) | 128 | 400 | 99.4153% |
| CO_SH4 (4 dígitos — Posição SH) | 1,224 | 1,199 (97.96%) | 7 | 18 | 99.8006% |
| CO_SH2 (2 dígitos — Capítulo SH via NCM_SH) | 97 | 96 (98.97%) | 1 | 0 | 99.8858% |

- **Diagnóstico crítico para modelagem:** No nível `CO_NCM` (8 dígitos), **`1,339` códigos (`14.13%` dos `9,473` NCMs exportados, somando US$ `20.228` bi)** sofrem quebra longitudinal entre `2018–2021` e `2022–2024`. Ao agregar para **Capítulos `CO_SH2` (2 dígitos via `NCM_SH.csv`)**, **96 dos 97 capítulos permanecem contínuos (`99,89%` do `VL_FOB` total e `100,00%` dos capítulos mercantis regulares `01`–`97`)** — o único capítulo sem registro em `2022–2024` é o código especial `99` (*Transações especiais*, cujas operações passaram a ser alocadas diretamente nos capítulos específicos do SH).

### Top 10 Capítulos `CO_SH2` com Maior Valor Afetado por Mudança de Código `CO_NCM` em 2022

| CO_SH2 | Capítulo (NCM_SH) | NCMs só 18–21 | NCMs só 22–24 | VL_FOB em NCMs Descontínuos (US$ bi) | % do FOB do Capítulo |
| --- | --- | --- | --- | --- | --- |
| 02 | Carnes e miudezas, comestíveis | 4 | 19 | 5.959 | 4.48% |
| 87 | Veículos automóveis, tratores, ciclos e outros veíc… | 7 | 16 | 3.125 | 4.20% |
| 99 | Transações especiais | 8 | 0 | 2.231 | 100.00% |
| 88 | Aeronaves e aparelhos espaciais, e suas partes | 1 | 12 | 1.491 | 6.30% |
| 39 | Plásticos e suas obras | 11 | 36 | 1.400 | 6.18% |
| 44 | Madeira, carvão vegetal e obras de madeira | 10 | 33 | 1.239 | 4.86% |
| 97 | Objetos de arte, de coleção e antiguidades | 0 | 14 | 0.697 | 41.02% |
| 84 | Reatores nucleares, caldeiras, máquinas, aparelhos… | 61 | 54 | 0.668 | 0.78% |
| 85 | Máquinas, aparelhos e materiais elétricos, e suas p… | 43 | 91 | 0.643 | 2.36% |
| 94 | Móveis; mobiliário médico-cirúrgico, colchões, almo… | 0 | 25 | 0.476 | 7.56% |

---

## 3. Zeros Estruturais e de Arredondamento (`VL_FOB > 0` e `KG_LIQUIDO == 0`)

- **Incidência global:** `821,891` registros (`8.21%` de todas as linhas da base), somando **US$ 845.24 milhões** (`0.0433%` do `VL_FOB` nacional).
- **Dois mecanismos geradores distintos identificados:**
  1. **Unidades estatísticas não-mássicas (`QUILT`, `UNID.`, `PARES`, `M2`, etc.):** destaque para **Pedras Preciosas e Diamantes em Quilates (`CO_UNID = 19`, `QUILT`, Cap. `71`)**, que com apenas `2.882` registros (`0,35%` dos zeros) respondem por **US$ 181,57 milhões (`21,48%` de todo o `VL_FOB` com `KG_LIQUIDO = 0`, e `98,3%` com `QT_ESTAT > 0`)**, além de itens unitários leves de alto valor (`CO_UNID = 11`, `UNID.`, `36,80%` dos zeros e US$ `248,77` milhões — relógios de metais preciosos, aparelhos auditivos e microcomponentes elétricos/mecânicos).
  2. **Truncamento/arredondamento estatístico em massa (`CO_UNID = 10`, `KGL`):** como o Comex Stat divulga `KG_LIQUIDO` arredondado para o inteiro mais próximo em quilogramas, remessas aéreas/courier com massa líquida inferior a `0,5 kg` (`501.212` registros, `60,98%` dos zeros e US$ `409,53` milhões — lideradas por artefatos de joalheria em ouro/metais preciosos NCM `71131900` e peças industriais leves) são registradas com `KG_LIQUIDO = 0` e `VL_FOB > 0`.

### Distribuição de `VL_FOB > 0` e `KG_LIQUIDO == 0` por Unidade Estatística (`NCM_UNIDADE.csv`)

| CO_UNID | Sigla | Unidade Estatística | Registros | % dos Zeros | VL_FOB (US$ mi) | % FOB dos Zeros | % com QT_ESTAT > 0 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | KGL | QUILOGRAMA LIQUIDO | 501,212 | 60.98% | 409.53 | 48.45% | 5.8% |
| 11 | UNID. | NUMERO (UNIDADE) | 302,454 | 36.80% | 248.77 | 29.43% | 98.7% |
| 19 | QUILT | QUILATE | 2,882 | 0.35% | 181.57 | 21.48% | 98.3% |
| 22 | GRAMA | GRAMA LIQUIDO | 192 | 0.02% | 2.58 | 0.31% | 82.8% |
| 13 | PARES | PARES | 5,562 | 0.68% | 1.17 | 0.14% | 95.0% |
| 21 | TML | TONELADA METRICA LIQUIDA | 7,742 | 0.94% | 0.89 | 0.11% | 5.0% |
| 15 | M2 | METRO QUADRADO | 743 | 0.09% | 0.45 | 0.05% | 63.1% |
| 16 | M3 | METRO CUBICO | 370 | 0.05% | 0.13 | 0.02% | 24.9% |
| 12 | MIL | MILHEIRO | 253 | 0.03% | 0.11 | 0.01% | 15.8% |
| 20 | DUZIA | DUZIA | 123 | 0.01% | 0.03 | 0.00% | 63.4% |
| 17 | LITRO | LITRO | 357 | 0.04% | 0.01 | 0.00% | 77.9% |
| 14 | M | METRO | 1 | 0.00% | 0.01 | 0.00% | 0.0% |

### Top 15 Produtos (`CO_NCM`) em Valor Exportado sob `VL_FOB > 0` e `KG_LIQUIDO == 0`

| CO_NCM | Cap. | Unid. | Descrição do Produto (NCM) | Registros | QT_ESTAT Acum. | VL_FOB (US$ mi) |
| --- | --- | --- | --- | --- | --- | --- |
| 71131900 | 71 | KGL | Artefatos de joalharia, de outros metais preciosos,… | 2,373 | 11,541 | 69.18 |
| 71039100 | 71 | QUILT | Rubis, safiras e esmeraldas, trabalhadas de outro m… | 974 | 383,746 | 62.38 |
| 71039900 | 71 | QUILT | Outras pedras preciosas (exceto diamantes) ou semip… | 1,487 | 1,245,538 | 54.01 |
| 71023100 | 71 | QUILT | Diamantes não industriais, em bruto ou simplesmente… | 140 | 8,905 | 36.83 |
| 71023900 | 71 | QUILT | Outros diamantes não industriais, não montados, não… | 149 | 19,716 | 21.77 |
| 99997103 | 99 | KGL | Joalheria de ouro do capitulo 71 da NCM | 1,009 | 0 | 20.65 |
| 91011100 | 91 | UNID. | Relógios de pulso, com caixa de metais preciosos, f… | 130 | 1,984 | 12.68 |
| 05100090 | 05 | KGL | Outras substâncias de animais, para preparação de p… | 433 | 0 | 12.35 |
| 85332900 | 85 | UNID. | Outras resistências elétricas fixas | 2,024 | 1,641,653 | 11.12 |
| 84833029 | 84 | UNID. | Outros bronzes | 2,112 | 153,002 | 11.07 |
| 73182200 | 73 | KGL | Outras arruelas de ferro fundido, ferro ou aço | 6,752 | 71,723 | 8.96 |
| 90214000 | 90 | UNID. | Aparelhos para facilitar a audição dos surdos, exce… | 181 | 14,067 | 8.46 |
| 71031000 | 71 | KGL | Pedras preciosas (exceto diamantes) ou semipreciosa… | 290 | 664 | 8.34 |
| 73182900 | 73 | KGL | Outros artefatos não roscados, de ferro fundido, fe… | 6,086 | 4,072 | 8.03 |
| 75089090 | 75 | KGL | Outras obras de níquel | 880 | 2,349 | 7.52 |

---

## 4. Omissão Geográfica: UF `"ND"` e País `"Não Declarado"`

### 4.1 Unidades da Federação Não Oficiais / Especiais (`SG_UF_NCM` vs `UF.csv`)

- **UF `"ND"` (`Não Declarada`):** `72,901` registros (**`0.7283%`** do total de linhas), correspondendo a **US$ 15.6569 bilhões** (**`0.8013%`** do `VL_FOB` total 2018–2024).
- O único outro código não-estadual presente nas exportações 2018–2024 é `RE` (`Reexportação`). Códigos `ZN`, `EX`, `CB`, `MN` e `ED` possuem `0` registros na base.

| SG_UF_NCM | Descrição UF | Região | Registros | % Registros | VL_FOB (US$ bi) | % VL_FOB Total | Peso (Mi ton) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ND | Não Declarada | REGIAO NAO DECLARADA | 72,901 | 0.7283% | 15.6569 | 0.8013% | 40.932 |
| RE | Reexportação | REEXPORTACAO | 8,912 | 0.0890% | 1.2479 | 0.0639% | 0.009 |

#### Evolução Anual de `SG_UF_NCM = 'ND'`

| Ano | Regime | Registros UF=ND | % Registros no Ano | VL_FOB ND (US$ bi) | % FOB no Ano |
| --- | --- | --- | --- | --- | --- |
| 2018 | Pre_Pandemia | 52,746 | 4.6720% | 4.0198 | 1.7335% |
| 2019 | Pre_Pandemia | 306 | 0.0220% | 1.9372 | 0.8761% |
| 2020 | Pandemia | 249 | 0.0185% | 1.1066 | 0.5290% |
| 2021 | Pandemia | 3,522 | 0.2379% | 0.9056 | 0.3225% |
| 2022 | Pos_Pandemia | 5,314 | 0.3552% | 1.4952 | 0.4475% |
| 2023 | Pos_Pandemia | 4,981 | 0.3185% | 1.1449 | 0.3371% |
| 2024 | Pos_Pandemia | 5,783 | 0.3606% | 5.0475 | 1.4976% |

#### Principais Capítulos `CO_SH2` Concentrando `SG_UF_NCM = 'ND'`

| CO_SH2 | Capítulo (NCM_SH) | Registros UF=ND | VL_FOB ND (US$ bi) | % do FOB ND |
| --- | --- | --- | --- | --- |
| 27 | Combustíveis minerais, óleos minerais e produtos da su… | 289 | 4.9219 | 31.44% |
| 12 | Sementes e frutos oleaginosos; grãos, sementes e fruto… | 306 | 3.3729 | 21.54% |
| 84 | Reatores nucleares, caldeiras, máquinas, aparelhos e i… | 14,740 | 1.3648 | 8.72% |
| 88 | Aeronaves e aparelhos espaciais, e suas partes | 1,021 | 1.1817 | 7.55% |
| 10 | Cereais | 195 | 0.6966 | 4.45% |
| 17 | Açúcares e produtos de confeitaria | 200 | 0.5163 | 3.30% |
| 72 | Ferro fundido, ferro e aço | 505 | 0.4998 | 3.19% |
| 73 | Obras de ferro fundido, ferro ou aço | 5,091 | 0.4941 | 3.16% |

### 4.2 País `"Não Declarado"` e Códigos Especiais de Destino (`CO_PAIS` vs `PAIS.csv`)

- **País `"Não Declarados"` (`CO_PAIS = '999'`), `"Não Definido"` (`'000'`), `"A Designar"` (`'994'`) e `"Sem informação"` (`'998'`):** **`0` registros (`0,0000%`)** em todo o período 2018–2024.
- **Código especial operacional presente:** apenas `CO_PAIS = '990'` (**`Provisão de Navios e Aeronaves`** — abastecimento de combustíveis e mantimentos de bordo), com `1,739` registros (`0.0174%` das linhas e US$ `1.8459` bi, `0.0945%` do `VL_FOB`).

| CO_PAIS | Nome Oficial (PAIS.csv) | Registros (2018–2024) | % Registros | VL_FOB (US$ bi) | % VL_FOB Total |
| --- | --- | --- | --- | --- | --- |
| 990 | Provisão de Navios e Aeronaves | 1,739 | 0.0174% | 1.8459 | 0.0945% |
| 000 | Não Definido | 0 | 0.0000% | 0.0000 | 0.0000% |
| 994 | A Designar | 0 | 0.0000% | 0.0000 | 0.0000% |
| 995 | Bancos Centrais | 0 | 0.0000% | 0.0000 | 0.0000% |
| 997 | Organizações Internacionais | 0 | 0.0000% | 0.0000 | 0.0000% |
| 998 | Sem informação | 0 | 0.0000% | 0.0000 | 0.0000% |
| 999 | Não Declarados | 0 | 0.0000% | 0.0000 | 0.0000% |

---

## 5. Auditoria de Outliers em `preco_implicito = VL_FOB / KG_LIQUIDO` por Capítulo `CO_SH2`

- **Universo avaliado:** `9,163,089` registros com `VL_FOB > 0` e `KG_LIQUIDO > 0` distribuídos nos 97 capítulos `CO_SH2`.
- **Critério 1 — Tukey em escala logarítmica (`log10(preco_implicito)` fora de `[Q1 - 1,5·IQR, Q3 + 1,5·IQR]` intra-`CO_SH2`):** `234,369` registros sinalizados (**`2.56%`** dos registros válidos). Adequado para distribuições log-normais típicas de valores unitários no comércio internacional.
- **Critério 2 — Tukey extremo linear (`preco_implicito > Q3 + 3·IQR` intra-`CO_SH2`):** `660,997` registros (**`7.21%`** dos registros válidos), refletindo a forte assimetria positiva em capítulos manufaturados.
- **Efeito de arredondamento de massa mínima:** dentre os `175,157` outliers superiores (acima de `Q3 + 1,5·IQR` em `log10`), **`28.6%` possuem `KG_LIQUIDO == 1 kg`** e **`60.9%` possuem `KG_LIQUIDO <= 5 kg`**, evidenciando que embarques de pequena massa (ex.: `0,6 kg` arredondado para `1 kg`) e bens de altíssima densidade de valor (joias, fármacos, aviônica, instrumentos ópticos) dominam a cauda superior.

### Top 20 Capítulos `CO_SH2` com Maior Volume de Outliers (Critério Log-IQR)

| CO_SH2 | Capítulo (NCM_SH) | N Válidos | Mediana (US$/kg) | P99 (US$/kg) | Máx (US$/kg) | Outliers Log-IQR | % Out. Log | % Out. Lin (>Q3+3IQR) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 84 | Reatores nucleares, caldeiras, máquinas,… | 1,243,233 | 30.01 | 3,674.78 | 2,833,948 | 35,438 | 2.85% | 8.76% |
| 85 | Máquinas, aparelhos e materiais elétricos… | 713,126 | 43.38 | 6,536.62 | 2,400,287 | 18,542 | 2.60% | 9.71% |
| 08 | Frutas; cascas de frutos cítricos e de me… | 300,701 | 1.55 | 28.67 | 28,459 | 12,052 | 4.01% | 6.91% |
| 73 | Obras de ferro fundido, ferro ou aço | 337,767 | 13.60 | 2,953.09 | 334,379 | 9,316 | 2.76% | 8.55% |
| 82 | Ferramentas, artefatos de cutelaria e tal… | 162,930 | 18.23 | 1,694.68 | 83,065 | 9,209 | 5.65% | 10.96% |
| 87 | Veículos automóveis, tratores, ciclos e o… | 346,261 | 13.81 | 288.49 | 205,171 | 8,304 | 2.40% | 5.52% |
| 39 | Plásticos e suas obras | 399,849 | 7.00 | 695.99 | 256,078 | 7,921 | 1.98% | 9.27% |
| 90 | Instrumentos e aparelhos de óptica, de fo… | 269,986 | 163.15 | 13,123.60 | 857,324 | 7,455 | 2.76% | 7.95% |
| 64 | Calçados, polainas e artefatos semelhante… | 142,616 | 26.57 | 421.00 | 100,000 | 7,220 | 5.06% | 6.15% |
| 44 | Madeira, carvão vegetal e obras de madeira | 127,857 | 0.71 | 79.15 | 5,850 | 6,635 | 5.19% | 8.43% |
| 61 | Vestuário e seus acessórios, de malha | 152,200 | 53.83 | 916.01 | 26,454 | 5,652 | 3.71% | 4.92% |
| 25 | Sal; enxofre; terras e pedras; gesso, cal… | 52,005 | 0.44 | 60.79 | 101,210 | 4,895 | 9.41% | 12.22% |
| 38 | Produtos diversos das indústrias químicas | 124,498 | 3.70 | 937.42 | 2,808,026 | 4,661 | 3.74% | 9.67% |
| 32 | Extratos tanantes e tintoriais; taninos e… | 103,577 | 4.86 | 348.12 | 36,043 | 4,438 | 4.28% | 8.62% |
| 03 | Peixes e crustáceos, moluscos e outros in… | 121,500 | 5.73 | 211.04 | 22,075 | 4,232 | 3.48% | 5.29% |
| 48 | Papel e cartão; obras de pasta de celulos… | 143,851 | 2.00 | 276.00 | 30,060 | 4,212 | 2.93% | 10.04% |
| 72 | Ferro fundido, ferro e aço | 89,030 | 1.50 | 315.71 | 25,014 | 4,072 | 4.57% | 13.35% |
| 02 | Carnes e miudezas, comestíveis | 342,203 | 2.82 | 15.22 | 3,827 | 3,991 | 1.17% | 1.36% |
| 62 | Vestuário e seus acessórios, exceto de Ma… | 115,569 | 76.50 | 1,408.77 | 80,000 | 3,933 | 3.40% | 5.50% |
| 07 | Produtos hortícolas, plantas, raízes e tu… | 418,810 | 1.75 | 13.00 | 950 | 3,720 | 0.89% | 2.20% |

### Top 10 Capítulos `CO_SH2` com Maiores Valores Extremos Absolutos de `preco_implicito`

| CO_SH2 | Capítulo (NCM_SH) | Preço Ponderado (US$/kg) | Mediana (US$/kg) | P99 (US$/kg) | Máximo (US$/kg) | % Out. Log |
| --- | --- | --- | --- | --- | --- | --- |
| 27 | Combustíveis minerais, óleos minerais e produ… | 0.48 | 1.26 | 94.00 | 85,101,443 | 3.01% |
| 97 | Objetos de arte, de coleção e antiguidades | 2,341.51 | 541.38 | 131,350.00 | 8,333,333 | 0.11% |
| 71 | Pérolas naturais ou cultivadas, pedras precio… | 141.80 | 64.25 | 85,393.81 | 6,355,500 | 1.85% |
| 88 | Aeronaves e aparelhos espaciais, e suas partes | 1,049.35 | 882.45 | 25,746.86 | 5,226,969 | 1.92% |
| 84 | Reatores nucleares, caldeiras, máquinas, apar… | 8.65 | 30.01 | 3,674.78 | 2,833,948 | 2.85% |
| 38 | Produtos diversos das indústrias químicas | 2.36 | 3.70 | 937.42 | 2,808,026 | 3.74% |
| 85 | Máquinas, aparelhos e materiais elétricos, e… | 10.00 | 43.38 | 6,536.62 | 2,400,287 | 2.60% |
| 30 | Produtos farmacêuticos | 28.84 | 83.20 | 4,758.72 | 1,606,593 | 2.07% |
| 90 | Instrumentos e aparelhos de óptica, de fotogr… | 36.12 | 163.15 | 13,123.60 | 857,324 | 2.76% |
| 75 | Níquel e suas obras | 24.47 | 225.00 | 42,375.67 | 622,580 | 0.06% |

---

## 6. Diretrizes Técnicas para Modelagem (Parte 2)

1. **Granularidade de produto:** priorizar agregação em **`CO_SH2`** (ou `CO_SH4` quando necessária maior especificidade setorial), evitando séries em `CO_NCM` (8 dígitos) sem tabela de correlação De-Para SH-2017/SH-2022.
2. **Cálculo de preços unitários agregados:** utilizar sempre a **razão das somas** (`SUM(VL_FOB) / SUM(KG_LIQUIDO)` filtrando `KG_LIQUIDO > 0`) em vez da média simples de `preco_implicito` por linha, neutralizando a distorção de micro-embarques (`KG_LIQUIDO <= 5 kg`), unidades especiais (ex.: energia elétrica no Cap. `27` com `KG_LIQUIDO = 1` ou quilates no Cap. `71`) e zeros de arredondamento (`< 0,5 kg`).
3. **Recorte geográfico:** manter `SG_UF_NCM = 'ND'` e `CO_PAIS = '990'` nas séries nacionais agregadas de `VL_FOB`, mas filtrá-los (`FL_UF_OFICIAL = TRUE` e `NOT FL_PAIS_ESPECIAL`) em modelos regionais/gravitacionais por UF ou país de destino.
4. **Tratamento de `preco_implicito` como feature de ML:** aplicar transformação `log1p`/`log10` e winsorização intra-`CO_SH2` nos percentis `[P01, P99]` caso utilizado em nível desagregado.
