# Experimentos naturais no Brasil

Repositório de projetos empíricos sobre políticas públicas e eventos no Brasil, usando dados de fontes como Base dos Dados, DATASUS, Banco Central, IBGE, INEP e INMET. Os projetos estão organizados em pastas numeradas; cada pasta reúne os notebooks, scripts, dados e figuras disponíveis para aquele estudo.

## Projetos

| # | Projeto | Arquivos principais |
|---|---|---|
| 01 | Fim do horário de verão e mortes violentas | [Notebook](01_horario_verao_violencia/notebook.ipynb) |
| 02 | Limite noturno do Pix e crimes de extorsão | [Preparação dos dados](02_limite_noturno_pix_crimes/prep_ssp.py) |
| 03 | Transparência de cesáreas (ANS, RN 368/2015) | [Notebook](03_ans_transparencia_cesarea/notebook.ipynb) |
| 04 | Nomes religiosos e sobrevivência de empresas | [Extração](04_nomes_religiosos_empresas/extracao.py), [léxico](04_nomes_religiosos_empresas/lexico.py) |
| 05 | ENEM: chuva e calor no dia da prova | [Notebook](05_enem_clima_dia_prova/notebook.ipynb), [geração do notebook](05_enem_clima_dia_prova/build_notebook.py) |
| 06 | Piso do magistério e emprego docente | [Notebook](06_piso_magisterio_emprego_docente/notebook.ipynb), [extração](06_piso_magisterio_emprego_docente/extract.py) |
| 07 | Mariana e Brumadinho: efeitos a jusante | [Notebook](07_barragens_mariana_brumadinho/notebook.ipynb), [consultas](07_barragens_mariana_brumadinho/queries.py) |
| 08 | Greve dos caminhoneiros (2018) e saúde | [Notebook](08_greve_caminhoneiros_saude/notebook.ipynb), [código-fonte](08_greve_caminhoneiros_saude/nb_src.py) |
| 09 | Antecipação do 13º do INSS | [Agregação dos dados](09_antecipacao_13_inss/agrega_inss.py) |

Os materiais variam por projeto. Consulte a pasta correspondente para ver os dados em `data/`, as figuras em `images/` e os notebooks ou scripts disponíveis. Nem todos os projetos têm notebook ou análise finalizada.

## Ambiente

Requer Python e pip. Para criar um ambiente virtual e instalar as dependências:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Abra os arquivos `.ipynb` com Jupyter ou VS Code. Alguns scripts consultam serviços externos; o acesso pode exigir conexão à internet e credenciais próprias, conforme a fonte de dados.

O módulo compartilhado `common/` contém utilitários usados por mais de um projeto.
