# Experimentos naturais no Brasil

Repositório de projetos empíricos sobre políticas públicas e eventos no Brasil, usando dados de fontes como Base dos Dados, DATASUS, Banco Central, IBGE, INEP e INMET. Os projetos estão organizados em pastas numeradas; cada pasta reúne os notebooks, scripts, dados e figuras disponíveis para aquele estudo.

## Projetos

### 01. Fim do horário de verão e mortes violentas

- **Objetivo:** avaliar se o fim do horário de verão em 2019, ao deixar o entardecer mais escuro, alterou homicídios e mortes no trânsito no início da noite.
- **Metodologia:** tripla diferença com contagens por município, semana e faixa horária; compara regiões afetadas e não afetadas, com foco em municípios próximos a divisas estaduais.
- **Resultado:** o perfil horário salvo é descritivo e não permite atribuir mudanças ao fim do horário de verão; não há estimativa causal final exportada.
- **Material:** [notebook](01_horario_verao_violencia/notebook.ipynb), dados e figuras na pasta do projeto.

### 02. Limite noturno do Pix e crimes de extorsão

- **Objetivo:** investigar se o limite noturno de transferências via Pix alterou o horário ou a frequência de crimes de extorsão e roubos relacionados.
- **Metodologia:** tripla diferença por tipo de crime, faixa horária e período, usando registros da SSP-SP e adoção municipal do Pix.
- **Resultado:** a pasta contém preparação de dados, mas ainda não traz análise dos crimes após a regra nem estimativa de efeito.
- **Material:** [script de preparação dos dados](02_limite_noturno_pix_crimes/prep_ssp.py) e arquivos na pasta do projeto.

### 03. Transparência de cesáreas

- **Objetivo:** avaliar se a RN 368/2015 da ANS reduziu cesáreas, especialmente em partos de baixo risco, ou alterou quando elas ocorrem.
- **Metodologia:** estudo de evento e diferenças em diferenças entre estabelecimentos privados e do SUS, com análises por grupos de Robson.
- **Resultado:** a taxa de cesáreas já vinha mudando antes da RN 368; o teste conjunto de pré-tendências rejeita tendências paralelas (p < 0,001). A queda posterior do hiato privado–SUS, portanto, não pode ser atribuída causalmente à norma com este desenho.
- **Material:** [notebook](03_ans_transparencia_cesarea/notebook.ipynb), dados e figuras na pasta do projeto.

### 04. Nomes religiosos e sobrevivência de empresas

- **Objetivo:** examinar se empresas com nomes religiosos apresentam maior sobrevivência, sobretudo em setores em que confiança e reputação são importantes.
- **Metodologia:** estudo observacional com classificação lexical auditada manualmente e análise de sobrevivência, controlando por setor, município e coorte de abertura.
- **Resultado:** na amostra exploratória de 1%, o Cox estratificado por município, CNAE-4 e ano de abertura estima HR `0,86` para o léxico religioso estrito (IC 95% `0,58–1,27`; `p=0,446`; 125 empresas expostas em estratos comparáveis). A definição ampla estima HR `1,09` (IC 95% `0,86–1,38`; `p=0,484`). Nenhuma estimativa é estatisticamente significativa; os dados não mostram associação detectável com baixa empresarial.
- **Material:** scripts de [extração](04_nomes_religiosos_empresas/extracao.py), [classificação lexical](04_nomes_religiosos_empresas/lexico.py) e [estimação de sobrevivência](04_nomes_religiosos_empresas/estimate_survival.py), além de dados na pasta do projeto.
- **Limitação:** resultado exploratório na amostra local de 1%, não na coorte completa planejada. O modelo acompanha empresas ativas em novembro de 2021 até janeiro de 2026; exclui 982 registros de baixa com data anterior ao início do acompanhamento.

### 05. Chuva, calor e desempenho no ENEM

- **Objetivo:** medir se chuva e calor nos dias de prova afetam o comparecimento e as notas, e se os efeitos variam entre grupos de estudantes.
- **Metodologia:** relaciona resultados do ENEM ao clima observado por estações do INMET próximas ao município da prova, com efeitos fixos de município e edição.
- **Resultado:** as estimativas de presença associadas à chuva são pequenas e imprecisas; os intervalos incluem zero e os coeficientes observados não se destacam claramente nos placebos por permutação. As diferenças regionais são heterogêneas e também imprecisas.
- **Material:** [notebook](05_enem_clima_dia_prova/notebook.ipynb), [script de geração](05_enem_clima_dia_prova/build_notebook.py), dados e figuras.

### 06. Piso do magistério e emprego docente

- **Objetivo:** avaliar como o reajuste do piso do magistério em 2022 afetou salários, contratações e vínculos de professores municipais.
- **Metodologia:** estudo de evento com dose-resposta, usando a distância entre salários locais e o piso como medida de exposição; combina RAIS, SICONFI e dados educacionais.
- **Resultado:** o notebook contém o código de estimação e os dados de entrada, mas não tem tabelas ou saídas numéricas salvas; não há efeito estimado que possa ser reportado aqui.
- **Material:** [notebook](06_piso_magisterio_emprego_docente/notebook.ipynb), [script de extração](06_piso_magisterio_emprego_docente/extract.py) e dados.

### 07. Mariana e Brumadinho: efeitos a jusante

- **Objetivo:** estimar efeitos econômicos e de saúde dos rompimentos de barragens nos municípios atingidos ao longo das bacias hidrográficas.
- **Metodologia:** controle sintético e diferenças em diferenças com dose baseada na distância à barragem, usando dados municipais de emprego, finanças e saúde.
- **Resultado:** as figuras de Mariana sugerem quedas posteriores no emprego de agricultura e pesca/aquicultura em relação ao controle sintético; o emprego total e o comércio são menos conclusivos, e as bandas de placebo se alargam após o evento. O resultado é sugestivo, não uma conclusão robusta para todos os desfechos.
- **Material:** [notebook](07_barragens_mariana_brumadinho/notebook.ipynb), [consultas](07_barragens_mariana_brumadinho/queries.py), dados e figuras.

### 08. Greve dos caminhoneiros de 2018 e saúde

- **Objetivo:** investigar se o desabastecimento durante a greve afetou internações, cirurgias eletivas e mortalidade.
- **Metodologia:** estudo de evento semanal com intensidade variável por estado, medida por indicadores de abastecimento da ANP, combinado a dados do SIH e SIM.
- **Resultado:** o estudo de evento nacional mostra uma queda acentuada nas internações eletivas na semana seguinte ao início da greve (cerca de -0,26 log-ponto, aproximadamente 23%); há também um aumento temporário na letalidade hospitalar. As estimativas por intensidade do choque são imprecisas, então a evidência causal é limitada.
- **Material:** [notebook](08_greve_caminhoneiros_saude/notebook.ipynb), [código-fonte](08_greve_caminhoneiros_saude/nb_src.py), dados e figuras.

### 09. Antecipação do 13º do INSS

- **Objetivo:** investigar se a antecipação do 13º dos beneficiários do INSS altera depósitos, poupança e crédito nos municípios mais expostos.
- **Metodologia:** tripla diferença que compara municípios por exposição à renda previdenciária, períodos com antecipação e meses de pagamento, usando dados do ESTBAN.
- **Resultado:** há dados agregados de crédito e benefícios, mas não há análise de impacto ou estimativa causal registrada.
- **Material:** [script de agregação](09_antecipacao_13_inss/agrega_inss.py) e arquivos na pasta do projeto.

### 10. Cortes populacionais do FPM e gasto municipal

- **Objetivo:** estimar se os aumentos discretos nos coeficientes do FPM elevam transferências e despesas municipais.
- **Metodologia:** RD local empilhado em 16 cortes legais do FPM interior; repasses são o primeiro estágio e despesas, a forma reduzida. Usa população defasada, efeitos corte-ano, kernel triangular e inferência agrupada por município. Não estima 2SLS por real transferido.
- **Resultado:** o FPM per capita sobe cerca de 23%; a despesa total liquidada per capita tem estimativa de +4,3% (IC 95% +1,0% a +7,6%; p=0,009). Saúde e educação não têm efeitos detectáveis. A interpretação causal é cautelosa: o teste binned de densidade rejeita continuidade em 8 de 9 configurações e o efeito total enfraquece em alguns testes.
- **Material:** [notebook](10_fpm_population_thresholds/notebook.ipynb), [README do estudo](10_fpm_population_thresholds/README.md), [extração](10_fpm_population_thresholds/extract.py) e [análise/robustez](10_fpm_population_thresholds/analysis.py).

Os materiais variam por projeto. Consulte cada pasta para os dados em `data/`, as figuras em `images/` e os notebooks ou scripts disponíveis. As descrições de resultado refletem o estado atual dos arquivos versionados; hipóteses e desenhos de pesquisa não são apresentados como achados empíricos.

## Ambiente

Requer Python e pip. Para criar um ambiente virtual e instalar as dependências:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Abra os arquivos `.ipynb` com Jupyter ou VS Code. Alguns scripts consultam serviços externos; o acesso pode exigir conexão à internet e credenciais próprias, conforme a fonte de dados.

O módulo compartilhado `common/` contém utilitários usados por mais de um projeto.
