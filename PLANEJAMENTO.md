# Planejamento: experimentos naturais com dados públicos brasileiros

> Plano de análise (*pre-analysis plan*) dos nove projetos do repositório. Define perguntas, dados,
> desenho de identificação, estimadores, testes de validade e critérios de parada **antes** de olhar
> qualquer resultado. Resultados nulos serão publicados com o mesmo destaque que os positivos.
>
> Itens marcados com **(verificar)** são fatos que ainda preciso confirmar na fonte primária
> (data de vigência de norma, campo de uma base etc.).

---

## 0. Princípios

1. **Pergunta antes do dado.** Cada projeto parte de uma pergunta com resposta não óbvia, e não de uma base.
2. **Identificação explícita.** Cada artigo declara o evento exógeno, a hipótese de identificação e o que a violaria.
3. **Primeiro estágio antes do efeito.** Se a política/choque não mudou o comportamento que deveria mudar
   (por exemplo, o limite do Pix não mexeu no horário de crimes), paramos e reportamos.
4. **Resultados nulos valem.** Poder estatístico e efeito mínimo detectável (MDE) são reportados em todos os projetos.
5. **Desfechos primários fixados aqui.** Desfechos extras entram como secundários, com correção para múltiplos testes.
6. **Reprodutível.** O notebook roda de ponta a ponta a partir de extratos agregados versionados ou de consultas documentadas.

---

## 1. Estrutura do repositório

```text
natural-experiments-brazil/
├── README.md                 # índice e status dos projetos
├── PLANEJAMENTO.md           # este documento
├── common/                   # código compartilhado (BigQuery com dry-run e cache, gráficos, estimadores)
├── 01_horario_verao_violencia/
│   ├── notebook.ipynb
│   ├── fim_do_horario_de_verao_e_mortes_violentas.md   # artigo em formato de paper
│   ├── images/
│   └── data/                 # só extratos agregados pequenos (<50 MB)
├── 02_...  (um diretório por projeto)
└── data/raw/                 # downloads brutos (ignorado pelo git)
```

Cada artigo `.md` segue o mesmo esqueleto: Resumo; Introdução e contexto institucional; Dados; Estratégia de
identificação (com equações); Resultados (tabelas e figuras); Testes de validade e robustez; Discussão e limitações;
Conclusão; Reprodutibilidade; Referências.

---

## 2. Infraestrutura comum

### 2.1 Dados
| Fonte | Como acessar | Uso |
|---|---|---|
| Base dos Dados (BigQuery) | `basedosdados.*`, projeto de faturamento já configurado | SIM, SINASC, SIH, CNES, CNPJ, RAIS, CAGED, ENEM, INMET, ESTBAN, TSE, SICONFI, IPCA |
| BCB (SGS, Olinda) | API REST pública | séries macro, estatísticas do Pix |
| IBGE (SIDRA) | API REST pública | Censo 2010 (religião), população, PMC |
| SSP-SP, ANP, INEP, MEC | download de arquivos | boletins de ocorrência, preços de combustíveis, datas e portarias |

Cobertura verificada no BigQuery (consulta de metadados):

| Base | Período | Observação |
|---|---|---|
| SINASC | 1994–2026 | tem `hora_nascimento`, `tipo_parto`, `semana_gestacao`, `tipo_robson`, `codigo_estabelecimento` |
| SIM | 1996–2026 | tem `hora_obito`, `data_obito`, `causa_basica`, município de ocorrência |
| SIH (AIH reduzida) | 2009–2026 | 215 mi de linhas (131 GB); tem `data_internacao`, `indicador_obito`, `carater_internacao`, CID |
| CNES | séries mensais | `indicador_vinculo_sus`, natureza jurídica, tipo de unidade |
| CNPJ (empresas, estabelecimentos) | **snapshots de 2021 a 2026** | `razao_social`, `nome_fantasia`, `situacao_cadastral`, `data_inicio_atividade`, CNAE |
| RAIS (vínculos) | 1985–2025 | `cbo_2002`, `valor_remuneracao_media`, `natureza_juridica`, `tipo_vinculo`, horas contratadas |
| CAGED | **2020–2026** (novo CAGED; antigo em tabela à parte) | movimentações com salário e CBO |
| ENEM | 1998–2023 | notas, presença por dia, `id_municipio_prova`; **sem a data da prova** (será codificada à mão) |
| INMET (BDMEP) | 2000–2026 | horário, precipitação e temperatura; tabela de estações com coordenadas |
| ESTBAN | 1988–2026 | saldos de depósitos e crédito por município e instituição |
| TSE | até as eleições recentes | participação por seção |

O dataset `br_bcb_pix` **não existe** na Base dos Dados; as estatísticas do Pix virão da API Olinda do BCB
(acesso testado).

### 2.2 Controle de custo (BigQuery)
* Toda consulta passa por `common/bq.py`, que faz *dry-run*, imprime os GB estimados e aplica
  `maximum_bytes_billed` por consulta (padrão 50 GB; teto sugerido de ~US\$ 5 por projeto).
* Sempre selecionar colunas e filtrar por `ano` (partição). Tabelas grandes: SIH (131 GB), CNPJ
  estabelecimentos (728 GB), RAIS (479 GB).
* Cada consulta grava um Parquet agregado em `data/` e o notebook lê dele (cache).

### 2.3 Estimadores e ferramentas
* **Diferenças em diferenças (DiD)** e event study: Callaway–Sant'Anna (adoção escalonada), Sun–Abraham,
  `pyfixest` (a confirmar a instalação).
* **Dados de contagem:** Poisson pseudo-máxima verossimilhança (PPML), com efeitos fixos de alta dimensão.
* **Tripla diferença (DDD)** quando o controle natural é a mesma unidade em outra hora, mês ou desfecho.
* **Controle sintético** (e *synthetic DiD*) para eventos únicos com poucas unidades tratadas.
* **Dose-resposta (gap design, Card 1992)** quando todos são tratados com intensidades diferentes.
* **Sobrevivência:** Cox estratificado e probabilidade linear discreta (`lifelines`).
* **Inferência:** erros-padrão agrupados no nível do tratamento; *wild cluster bootstrap* e inferência por
  randomização quando há poucos agrupamentos; correção Romano–Wolf/Benjamini–Hochberg nos desfechos secundários.
* **Validade:** tendências pré-tratamento (event study), placebos temporais e de desfecho, sensibilidade a
  violações de tendências paralelas (Rambachan–Roth), *leave-one-out* de unidades.

---

## 3. Projetos

Ordem de execução sugerida: 03 → 01 → 08 → 06 → 04 → 05 → 07 → 09 → 02 (do mais limpo ao mais dependente de
dados externos). Quadro-resumo:

| # | Projeto | Evento / variação | Bases | Risco principal |
|---|---|---|---|---|
| 01 | Fim do horário de verão e violência | fim do horário de verão (2019) | SIM, INMET, IBGE | confusão regional (mitigada pelo desenho de divisa) |
| 02 | Limite noturno do Pix e crimes de extorsão | regra de 2021 do BCB | SSP-SP, BCB (Pix) | falta de primeiro estágio observável |
| 03 | Transparência de cesáreas (ANS) | RN 368/2015 | SINASC, CNES | choques simultâneos (Parto Adequado) |
| 04 | "Deus é Fiel Ltda" | variação em nome e instituições | CNPJ, SIDRA, CNJ | não é experimento natural; seleção |
| 05 | ENEM: clima no dia da prova | variação meteorológica entre edições | ENEM, INMET | só o município da prova é observável |
| 06 | Piso do magistério (2022) | reajuste de +33,24% | RAIS, SICONFI, Censo Escolar | exposição endógena |
| 07 | Mariana e Brumadinho | rompimentos de barragens | RAIS, CAGED, SICONFI, SIH | lista de municípios atingidos à mão |
| 08 | Greve dos caminhoneiros (2018) | 21–31 de maio de 2018 | SIH, SIM, ANP | medir a intensidade do desabastecimento |
| 09 | Antecipação do 13º do INSS | calendário de pagamento | ESTBAN, INSS, SGS | pandemia e eleição de 2022 |

---

### 01. O fim do horário de verão foi uma política de segurança pública?

**Pergunta.** Quando o relógio deixou de adiantar uma hora, o fim de tarde ficou mais escuro. Isso aumentou
homicídios e mortes no trânsito no início da noite?

**Evento.** Decreto que revogou o horário de verão (abril de 2019, **verificar** número e data). A última temporada
de horário de verão foi 2018/19; a primeira sem ele, 2019/20 (termina antes da pandemia, o que é conveniente).

**Tratamento e controle.** Estados que adotavam horário de verão (RS, SC, PR, SP, RJ, ES, MG, GO, MT, MS, DF)
contra os que nunca adotaram (por exemplo TO, BA, RO). **Desenho de divisa:** só pares de municípios vizinhos no
mesmo fuso padrão (GO/TO, MG/BA, ES/BA, MT/RO), numa faixa de ~100 km da divisa, que compartilham clima, economia
e sol, e diferem só na regra do relógio.

**Dados.**
* `br_ms_sim.microdados`: `data_obito`, `hora_obito`, `causa_basica`, `id_municipio_ocorrencia`.
* Pôr do sol por município e dia, calculado a partir da latitude, longitude e data (biblioteca astronômica).
* INMET (chuva, temperatura) e população (IBGE) como controles.

**Desfechos.**
* *Primários:* homicídios (CID-10 X85–Y09) e mortes de trânsito (V01–V89) entre 18h e 21h59.
* *Secundários:* mortes entre 5h e 7h (onde o relógio ganha luz de manhã), suicídio (X60–X84).
* *Placebos:* mortes naturais (A00–R99) nos mesmos horários.

**Estimação.** Poisson com tripla diferença sobre blocos município × dia × faixa horária:

$$
\mathbb E[Y_{mdh}] = \exp\!\Big(\beta\,\text{Tr}_m\times\text{Janela}_d\times\text{Pós}_t\times\text{Noite}_h
+ \alpha_{m,h} + \gamma_{d,h} + \eta_{m,d}\Big)
$$

onde $\text{Janela}_d$ marca as datas em que o horário de verão vigorava (de meados de outubro a meados de fevereiro),
$\text{Pós}_t$ marca 2019/20 e $\text{Noite}_h$ marca o horário do relógio afetado. A versão contínua substitui
$\text{Noite}_h$ pela **luz perdida** (fração do bloco horário sem sol, calculada astronomicamente). Event study por
semana em torno do início e do fim da janela.

**Validade e riscos.** Tendências pré-tratamento semanais; placebos; as mortes por causa externa podem ser
registradas na hora de óbito e não na da lesão (tolerável para homicídio e trânsito, que são rápidos); a
temporada 2018/19 teve início adiado por causa das eleições (**verificar**). **Plano B:** só municípios de divisa.

---

### 02. O limite noturno do Pix mudou *quando* o crime acontece?

**Pergunta.** Se o dinheiro que se consegue tirar de uma vítima à noite ficou limitado, os crimes que dependem de
transferência forçada mudaram de horário, de tipo ou de volume?

**Evento.** Limite de R$ 1.000 por transação noturna (20h–6h) no Pix, em vigor a partir de outubro de 2021
(**verificar** norma e data exata). Lançamento do Pix em novembro de 2020 como contexto.

**Dados.**
* SSP-SP: boletins de ocorrência com data e hora, rubrica penal e conduta (**verificar** os campos de hora e o
  formato dos arquivos anuais).
* BCB (Olinda): estatísticas mensais de transações Pix por município, como medida de adoção.

**Desfechos.**
* *Primários:* extorsão mediante sequestro e extorsão (CP, arts. 158 e 159), por hora do dia.
* *Secundários:* roubo a transeunte, roubo de celular, furto de celular.
* *Placebo:* crimes sem relação com meios de pagamento (por exemplo lesão corporal).

**Estimação.** Tripla diferença Poisson:

$$
\mathbb E[Y_{ctd}] = \exp\!\big(\beta\,\text{Alvo}_c\times\text{Noite}_h\times\text{Pós}_d + \alpha_{c,h} + \gamma_{c,d} + \delta_{h,d}\big)
$$

com $c$ = tipo de crime, $h$ = faixa horária, $d$ = dia. Complemento: teste de mudança na **distribuição
horária** dos crimes-alvo (KS e regressão da fração diurna).

**Primeiro estágio.** O limite não é observável por hora. Usaremos (i) a distribuição horária de crimes antes e depois e
(ii) a adoção do Pix por município como dose.

**Riscos.** Sem primeiro estágio claro (não há dado por hora de Pix); mudanças na forma de registrar crimes; só
São Paulo. **Critério de parada:** se a distribuição horária dos crimes-alvo for estável, reportamos o resultado
nulo e o poder do teste.

---

### 03. Transparência de cesáreas: a RN 368/2015 reduziu cesáreas ou só mudou os horários?

**Pergunta.** Obrigar planos de saúde a divulgar taxas de cesárea reduziu cesáreas desnecessárias, ou só
reorganizou *quando* elas acontecem?

**Evento.** Resolução Normativa ANS nº 368 (janeiro de 2015), com exigência de divulgação de taxas, partograma e
cartão da gestante, em vigor plena no segundo semestre de 2015 (**verificar** a data). Contexto: projeto Parto Adequado.

**Tratamento e controle.** Partos em estabelecimentos **fora do SUS** (CNES: `indicador_vinculo_sus` = 0, natureza
jurídica privada) contra partos em estabelecimentos SUS. Alternativa: mães com 12+ anos de escolaridade como proxy
de plano privado.

**Dados.** `br_ms_sinasc.microdados` (tipo de parto, semanas de gestação, hora e data do nascimento, Apgar,
classificação de Robson) ligado a `br_ms_cnes.estabelecimento` por `codigo_estabelecimento`. Período: 2010–2019.

**Desfechos.**
* *Primários:* fração de cesáreas; fração de cesáreas nos grupos de Robson 1 a 4 (baixo risco).
* *Secundários:* semana gestacional no parto (concentração em 37–38 semanas), distribuição por dia da semana e hora
  (partos "de horário comercial"), Apgar de 5 min, prematuridade.

**Estimação.** Event study trimestral:

$$
Y_{ist} = \alpha_s + \lambda_t + \sum_{k\ne -1}\beta_k\,\text{Priv}_s\,\mathbb 1[t=k] + X_i'\gamma + \varepsilon_{ist}
$$

com $s$ = estabelecimento (efeito fixo), $t$ = trimestre. DiD com efeito fixo de estabelecimento e, como robustez,
*synthetic DiD*. Teste de bunching: probabilidade de parto cesáreo em dia útil, 7h–17h, antes e depois.

**Validade e riscos.** Tendências pré-tratamento por trimestre; hospitais públicos também mudam (Rede Cegonha),
o que atenua o efeito; Parto Adequado (iniciado em 2015) é um choque simultâneo, mitigado por efeitos fixos de
hospital e pela análise por grupo de Robson. Classificação privado/SUS pode ser imprecisa.

---

### 04. "Deus é Fiel Ltda": nome religioso substitui instituição fraca?

> **Esta não é um experimento natural.** É um estudo observacional com desenho de comparação rigoroso. O plano
> deixa isso explícito.

**Pergunta.** Empresas com nome religioso sobrevivem mais, e isso é mais forte onde a Justiça é mais lenta e em
setores em que a confiança importa?

**Hipótese.** O nome religioso é um sinal de confiança que substitui contratos e tribunais (Greif; Rotemberg).

**Dados.**
* `br_me_cnpj.empresas` (`razao_social`, porte, capital social) e `estabelecimentos` (`nome_fantasia`,
  `situacao_cadastral`, `data_situacao_cadastral`, `data_inicio_atividade`, CNAE, município).
* Censo 2010 (SIDRA): parcela de católicos e evangélicos por município.
* CNJ (Justiça em Números): taxa de congestionamento por tribunal (resolução de UF; **verificar** disponibilidade por comarca).

**Medida do tratamento.** Dicionário de termos religiosos (DEUS, JESUS, CRISTO, SENHOR, FIEL, ABENÇOADO, etc.)
sobre `razao_social` e `nome_fantasia`, com **auditoria manual** de 500 nomes para medir precisão e revocação.
Exclui nomes de lugares ("São Paulo") e sobrenomes ("Santos"). *Controles de nome:* nomes com termos positivos
neutros ("Excelência", "Qualidade") e nomes de santos padroeiros.

**Estimação.** Cox estratificado:

$$
h_i(t) = h_{0,s(i)}(t)\,\exp\!\big(\beta\,\text{Rel}_i + \gamma\,\text{Rel}_i\times\text{Confiança}_{c(i)} + \delta\,\text{Rel}_i\times\text{Lento}_{u(i)} + X_i'\theta\big)
$$

com estratos $s$ = município × CNAE (4 dígitos) × ano de abertura, e $\text{Confiança}_c$ = indicador de CNAE em que a
qualidade é difícil de observar (oficina, funerária, saúde, educação) contra commodities. Tripla diferença em
sobrevivência (religioso × setor de confiança × tribunal lento).

**Cuidados de dados.** Os *snapshots* do CNPJ só vão de 2021 a 2026, o que gera viés de sobrevivência para coortes
antigas (empresas baixadas há muito tempo podem ter sido removidas). Usaremos a coorte presente no snapshot de
2021 e seguiremos o risco de baixa dali em diante.

**Riscos.** Seleção (empreendedores religiosos diferem em outras dimensões); tamanho de efeito pequeno; custo de
consulta alto (tabelas de 280 GB e 728 GB, com *dry-run* obrigatório).

---

### 05. ENEM: chuva e calor no dia da prova

**Pergunta.** O clima no dia da prova muda quem comparece e quanto se tira, e isso penaliza os mais pobres?

**Variação.** O ENEM acontece em dois domingos por ano, em datas que variaram entre edições (outubro a dezembro, mais
as reaplicações de 2009 e 2016 e as datas de 2020 e 2021 afetadas pela pandemia). O clima desses dias é
exógeno condicional ao município.

**Dados.**
* `br_inep_enem.microdados` (1998–2023): notas por área, presença por dia, `id_municipio_prova`, tipo de escola.
* INMET horário: precipitação e temperatura na estação mais próxima (< 50 km), no horário da prova.
* **Datas das provas** codificadas à mão a partir dos editais do INEP (**verificar** cada edição; a base não traz a data).

**Estimação.**

$$
Y_{imt} = \beta_1\,\text{Chuva}_{mt} + \beta_2\,\text{Calor}_{mt} + \mu_m + \delta_t + X_i'\gamma + \varepsilon_{imt}
$$

com efeito fixo de município $\mu_m$, efeito fixo de edição $\delta_t$ e desfechos de **presença** (comparecimento nos
dois dias) e **nota**. Heterogeneidade: escola pública × privada, nota média da escola, região.

**Exclusões.** 2020/2021 (pandemia) como análise à parte, porque o comparecimento colapsou por outros motivos.

**Riscos.** Só se observa o município da prova (não o local), então o clima é medido com erro. Seleção na presença
afeta a nota: reportaremos os dois e um limite de Lee para a nota.

---

### 06. O piso do magistério de 2022 (+33,24%): quem teve que pagar mais e o que aconteceu com o emprego docente?

**Pergunta.** O reajuste que a Lei do Piso exigiu em 2022 foi cumprido? Onde o aumento era exigido de fato, o
município reduziu contratações, trocou efetivos por temporários ou piorou a razão aluno/professor?

**Desenho: dose-resposta (gap).** A "dose" de cada município é a distância entre o piso corrigido e o salário
médio de seus professores:

$$
\text{Gap}_m = \max\!\Big(0,\ \ln\big(\text{Piso}_{2022}\big) - \ln\big(\bar w_{m,2021}^{40h}\big)\Big)
$$

onde $\bar w^{40h}_{m,2021}$ é o salário médio de professores municipais normalizado para 40 horas semanais.

**Dados.**
* RAIS (`cbo_2002` de professores, `natureza_juridica` do órgão público municipal, `valor_remuneracao_media`,
  `quantidade_horas_contratadas`, `tipo_vinculo`) para 2015–2025.
* SICONFI (despesa com pessoal e educação) e Censo Escolar (matrículas, turmas, docentes).
* Valores do piso por ano (portarias do MEC; **verificar** cada valor).

**Estimação.** Event study de dose-resposta:

$$
Y_{mt} = \sum_{k\ne 2021}\beta_k\,\text{Gap}_m\times\mathbb 1[t=k] + \mu_m + \delta_{u(m),t} + \varepsilon_{mt}
$$

com $\delta_{u,t}$ = efeito fixo de UF × ano. Desfechos: salário real, nº de professores, fração de temporários, horas
contratadas, alunos por professor, despesa com pessoal. Replicação com o ajuste de 2009–2011 (STF, ADI 4167).

**Riscos.** A dose depende do salário de 2021, que reflete escolhas passadas do município; tendências pré-existentes
em municípios pobres (controlar por renda e FUNDEB); complementação da União pelo novo FUNDEB.

---

### 07. Mariana (2015) e Brumadinho (2019): o que aconteceu a jusante?

**Pergunta.** Quais foram os efeitos econômicos e sanitários de médio prazo nos municípios a jusante dos
rompimentos, e o que se perdeu além do que foi indenizado?

**Eventos.** Rompimento da barragem de Fundão (5 de novembro de 2015, bacia do Rio Doce, de MG ao ES) e da barragem
da Mina Córrego do Feijão (25 de janeiro de 2019, bacia do Paraopeba).

**Tratamento.** Municípios atingidos segundo as listas oficiais (acordos TTAC e TAC), **codificadas à mão** a
partir dos documentos (**verificar**). Dose contínua = distância ao longo do rio a partir do ponto de ruptura (hidrografia da ANA).

**Dados.**
* RAIS e CAGED: emprego e salário por setor (agropecuária, pesca, turismo, mineração, comércio).
* SICONFI: receitas de ITBI e IPTU como proxy de transações e valor imobiliário; CFEM, se disponível.
* SIH/SIM: internações por diarreias e doenças de pele (CID A00–A09, L00–L99) e mortalidade.
* IBGE: produção agrícola municipal.

**Estimação.** Evento único com poucas unidades tratadas: *synthetic DiD* e controle sintético aumentado:

$$
\hat\tau_t = Y_{1t} - \sum_{j} \hat w_j Y_{jt},\qquad \hat w = \arg\min_w \|X_1 - X_0 w\|^2
$$

e DiD de dose-resposta ($\text{Distância a jusante}$ × tempo) como alternativa. Inferência por permutação
(placebos em municípios não atingidos).

**Riscos.** Efeitos de indenização e do auxílio emergencial; contaminação de controles (uso de água do mesmo rio);
efeitos de empregos da própria mineradora (Samarco/Vale) que dominam a região; custos de montar a lista de atingidos.

---

### 08. A greve dos caminhoneiros (maio de 2018) e a saúde

**Pergunta.** O desabastecimento de dez dias aumentou mortes e adiou cirurgias e tratamentos em hospitais?

**Evento.** Paralisação de 21 a 31 de maio de 2018. A intensidade variou por estado e por semana.

**Dados.**
* `br_ms_sih.aihs_reduzidas`: `data_internacao`, `carater_internacao` (eletivo × urgência), `indicador_obito`,
  CID principal, estabelecimento. Somente 2015–2019, com filtro de coluna e de partição (a tabela tem 131 GB).
* SIM semanal por UF.
* **Intensidade do choque:** preços e número de postos pesquisados na ANP por semana e UF (o número de postos com
  cotação cai quando há desabastecimento), mais buscas na internet por "falta de gasolina".

**Desfechos.** *Primários:* internações eletivas (cirurgias adiadas) e mortalidade hospitalar. *Secundários:* mortes
em domicílio, tratamentos contínuos (diálise, oncologia). *Teste de colheita (harvesting):* recuperação nas semanas seguintes.

**Estimação.**

$$
\ln \mathbb E[Y_{uw}] = \sum_{k}\beta_k\,\text{Intensidade}_{u}\times\mathbb 1[w = k] + \alpha_{u,\text{sem}(w)} + \gamma_{\text{ano}(w),\text{sem}(w)}
$$

com $\alpha_{u,\text{sem}}$ sazonalidade por UF e semana do ano, estimada em 2015–2019 sem 2018. Event study semanal.

**Riscos.** A intensidade medida é indireta; a greve afetou todo o país, então o controle é o mesmo período em
outros anos (e UFs menos afetadas), não outras UFs na mesma semana.

---

### 09. A antecipação do 13º do INSS: consumo e crédito municipal

**Pergunta.** Quando o governo antecipa a liquidez dos aposentados, o dinheiro vai para consumo, poupança ou
pagamento de dívida, e onde isso mais aparece?

**Variação.** Desde 2020, o 13º do INSS é pago em abril e maio (ou maio e junho) em vez de agosto e novembro
(**verificar** o calendário de cada ano). A exposição varia entre municípios segundo a parcela da renda local
vinda de benefícios do INSS.

**Dados.**
* ESTBAN: saldos de depósitos à vista, poupança e crédito por município e mês (**verificar** os códigos de verbete).
* Benefícios do INSS emitidos por município (dados abertos da Previdência; **verificar** o formato).
* SGS/BCB, SIDRA (PMC por UF) para macro e controles; RAIS para massa salarial local.

**Estimação.** Tripla diferença:

$$
Y_{mym} = \beta\,\text{Exposição}_m\times\text{Antecipação}_y\times\text{Primavera}_m + \mu_{m,\text{mês}} + \delta_{y,\text{mês}} + \lambda_{m,y} + \varepsilon
$$

onde $\text{Exposição}_m = \text{INSS}_m/\text{massa salarial}_m$, $\text{Antecipação}_y$ indica os anos com calendário
antecipado e $\text{Primavera}_m$ indica os meses de abril a junho. Comparação principal: 2017–2019 contra 2023–2025,
para evitar a pandemia (auxílio emergencial, 2020) e a eleição (Auxílio Brasil, 2022).

**Riscos.** Calendário muda de ano para ano; outros programas (Auxílio Brasil, Bolsa Família) correlacionados com
exposição ao INSS; depósitos bancários captam só parte do consumo. *Placebo:* meses fora da janela.

---

## 4. Cronograma e critérios de entrega

Para cada projeto:
1. **Extração** (com *dry-run*): grava Parquet agregado e relatório de custo.
2. **Descrição e primeiro estágio:** gráficos de validação do choque. Se falhar, parar e reportar.
3. **Estimação principal e event study:** tabelas e figuras em `images/`.
4. **Robustez e placebos.**
5. **Artigo `.md`** com resultados, MDE e limitações.
6. **Notebook executando de ponta a ponta sem erros**, antes de qualquer *commit*.

## 5. Itens a verificar antes de executar

* Normas e datas: decreto de 2019 sobre o horário de verão, resolução do BCB sobre o Pix noturno, vigência da RN 368,
  calendário do 13º do INSS, datas das provas do ENEM, valores do piso do magistério.
* Campos: hora das ocorrências na SSP-SP; verbetes do ESTBAN; formato dos benefícios do INSS por município.
* Listas de municípios atingidos por Mariana e Brumadinho (documentos oficiais).
* Disponibilidade por comarca da taxa de congestionamento do CNJ.
* Instalação de `pyfixest`, `lifelines`, biblioteca astronômica e `statsmodels` no ambiente.
