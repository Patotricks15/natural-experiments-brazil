"""Extract the pre-freeze FPM RD sample from IBGE and SICONFI."""

from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR.parent))

import common.bq as bq


FIRST_YEAR = 2013
LAST_YEAR = 2018
FIRST_BASELINE_YEAR = FIRST_YEAR - 1
FPM_ACCOUNT = "1.1.7.1.1.51.01.00"


def sql_population():
    return f"""
SELECT p.ano, p.sigla_uf, p.id_municipio, p.populacao, m.capital_uf
FROM `basedosdados.br_ibge_populacao.municipio` AS p
LEFT JOIN `basedosdados.br_bd_diretorios_brasil.municipio` AS m USING (id_municipio)
WHERE p.ano BETWEEN {FIRST_YEAR - 2} AND {LAST_YEAR}
"""


def sql_fpm_revenue():
    return f"""
SELECT
  ano,
  sigla_uf,
  id_municipio,
  SUM(valor) AS fpm_mensal_bruto
FROM `basedosdados.br_me_siconfi.municipio_receitas_orcamentarias`
WHERE ano BETWEEN {FIRST_BASELINE_YEAR} AND {LAST_YEAR}
  AND id_conta_bd = '{FPM_ACCOUNT}'
  AND estagio_bd = 'Receitas Brutas Realizadas'
GROUP BY ano, sigla_uf, id_municipio
"""


def sql_functional_spending():
    return f"""
SELECT
  ano,
  sigla_uf,
  id_municipio,
  SAFE_CAST(portaria AS INT64) AS funcao,
  conta_bd AS nome_funcao,
  SUM(valor) AS despesa_liquidada
FROM `basedosdados.br_me_siconfi.municipio_despesas_funcao`
WHERE ano BETWEEN {FIRST_BASELINE_YEAR} AND {LAST_YEAR}
  AND estagio_bd = 'Despesas Liquidadas'
  AND SAFE_CAST(portaria AS INT64) BETWEEN 1 AND 28
GROUP BY ano, sigla_uf, id_municipio, funcao, nome_funcao
"""


def extract_all(force=False):
    population = bq.query_df(
        sql_population(), "populacao_ibge", PROJECT_DIR, max_gb=1, force=force
    )
    fpm = bq.query_df(
        sql_fpm_revenue(), "receita_fpm_mensal", PROJECT_DIR, max_gb=2, force=force
    )
    spending = bq.query_df(
        sql_functional_spending(),
        "despesa_por_funcao",
        PROJECT_DIR,
        max_gb=2,
        force=force,
    )
    return population, fpm, spending


if __name__ == "__main__":
    frames = extract_all()
    for frame in frames:
        print(frame.shape)