# FPM: população, transferências e gasto municipal

## Pergunta

Cruzar um corte populacional que eleva o coeficiente do Fundo de Participação dos Municípios (FPM) aumenta os recursos recebidos e o gasto local?

## Desenho

- RD local empilhado em 16 cortes legais do FPM interior: 10.188, 13.584, 16.980, 23.772, 30.564, 37.356, 44.148, 50.940, 61.128, 71.316, 81.504, 91.692, 101.880, 115.464, 129.048 e 142.632 habitantes. O repasse é reportado como primeiro estágio; o gasto, como forma reduzida. Não estimamos um 2SLS/Wald por real transferido.
- População do ano anterior como variável de ordenação e população defasada também como denominador dos outcomes per capita.
- Municípios não capitais, anos de 2013 a 2018. O corte de 156.216 habitantes, que leva ao coeficiente 4,0 e à elegibilidade para a Reserva do FPM, fica excluído por misturar dois incentivos.
- Regressão local linear, kernel triangular, efeitos fixos corte-ano, inclinações distintas por lado e erros CR1 agrupados por município.
- Dados: população anual do IBGE; receita da cota mensal do FPM e despesas liquidadas por função do SICONFI.

> A regra populacional não torna a alocação perfeitamente aleatória: congelamentos administrativos podem separar o corte teórico do coeficiente efetivo. A interpretação é fuzzy e local aos municípios perto dos cortes.

## Resultado principal

| Outcome | Efeito estimado | IC 95% | p-valor |
|---|---:|---:|---:|
| FPM per capita (primeiro estágio) | +23,2% | +21,3% a +25,3% | <0,001 |
| Despesa total liquidada per capita | +4,3% | +1,0% a +7,6% | 0,009 |
| Despesa liquidada em saúde per capita | +3,1% | -1,3% a +7,7% | 0,170 |
| Despesa liquidada em educação per capita | +1,7% | -2,5% a +6,1% | 0,424 |

O resultado para gasto total é positivo na especificação base, mas não é robusto a todas as decisões de especificação e a diagnósticos de ordenamento. É evidência sugestiva, não uma conclusão causal definitiva.

## Robustez econométrica

- Bandwidths de 500, 1.000 e 1.500 habitantes; o efeito total não é significativo com banda de 500.
- Donuts de 50, 100 e 250 habitantes; o efeito total deixa de ser significativo no donut de 250.
- Especificação quadrática; o efeito total deixa de ser significativo.
- Leave-one-cutoff-out: o sinal do efeito total permanece positivo ao remover cada corte individualmente.
- Cortes placebo entre as faixas legais: sem salto detectável no FPM ou no gasto total.
- Continuidade de covariáveis: crescimento populacional sem salto; população prévia com evidência marginal (p≈0,076).
- Efeitos por ano: o gasto total é estatisticamente significativo apenas em 2017 e 2018; o primeiro estágio do FPM aparece em todos os anos.
- Diagnóstico de densidade por contagens agrupadas: rejeita continuidade em 8 de 9 combinações de banda e largura de bin. É um sinal de cautela, não um teste formal de McCrary.

## Arquivos e reprodução

- [Notebook](notebook.ipynb): narrativa, tabelas principais e diagnósticos a partir dos resultados locais.
- [Extração SICONFI/IBGE](extract.py): consultas com dry-run, teto de bytes e cache Parquet.
- [Análise e robustez](analysis.py): painel, primeiro estágio, RD empilhado e bateria de testes.
- `results/`: estimativas principais, robustez, cortes placebo, densidade e efeitos por ano.
- `data/`: extratos agregados utilizados; não contém microdados individuais.

Com as dependências do repositório instaladas, execute `python extract.py` para atualizar os caches e `python analysis.py` para regenerar as tabelas. O notebook não dispara consultas externas.

## Fontes legais

- [Decreto-Lei 1.881/1981](https://www.planalto.gov.br/ccivil_03/Decreto-Lei/1965-1988/Del1881.htm)
- [Lei Complementar 91/1997](https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp91.htm)
- [Lei Complementar 165/2019](https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp165.htm)
- [Lei Complementar 198/2023](https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp198.htm)