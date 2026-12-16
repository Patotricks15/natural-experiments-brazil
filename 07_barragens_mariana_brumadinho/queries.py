"""Consultas BigQuery (Base dos Dados) do projeto 07. Todas agregam no SQL e gravam cache em data/*.parquet."""
import sys
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR.parent))
from common.bq import _get_client, query_df  # noqa: E402

BD = "basedosdados"
YEARS = list(range(2008, 2023))
UFS_RAIS = "('MG','ES')"

SQL_MUN = f"""
SELECT id_municipio, nome, sigla_uf, id_regiao_imediata, nome_microrregiao, nome_mesorregiao,
       ST_Y(centroide) AS lat, ST_X(centroide) AS lon
FROM `{BD}.br_bd_diretorios_brasil.municipio`
"""

SQL_POP = f"""
SELECT ano, id_municipio, SUM(populacao) AS populacao
FROM `{BD}.br_ms_populacao.municipio`
WHERE ano BETWEEN 2008 AND 2022 AND SUBSTR(id_municipio,1,2) IN ('31','32')
GROUP BY 1,2
"""

SQL_SICONFI = f"""
SELECT ano, id_municipio,
  CASE
    WHEN REGEXP_CONTAINS(conta_bd, r'(?i)^Impostos? sobre Transmiss.*Inter Vivos') THEN 'itbi'
    WHEN REGEXP_CONTAINS(conta_bd, r'(?i)^Imposto sobre a Propriedade Predial e Territorial Urbana') THEN 'iptu'
    WHEN REGEXP_CONTAINS(conta_bd, r'(?i)^Cota-Parte.*Compensa.*Recursos Minerais|^Cota-Parte.*Compensa.*CFEM') THEN 'cfem'
  END AS conta,
  SUM(valor) AS valor
FROM `{BD}.br_me_siconfi.municipio_receitas_orcamentarias`
WHERE ano BETWEEN 2008 AND 2022 AND SUBSTR(id_municipio,1,2) IN ('31','32')
  AND estagio_bd = 'Receitas Brutas Realizadas'
  AND (REGEXP_CONTAINS(conta_bd, r'(?i)^Impostos? sobre Transmiss.*Inter Vivos')
    OR REGEXP_CONTAINS(conta_bd, r'(?i)^Imposto sobre a Propriedade Predial e Territorial Urbana')
    OR REGEXP_CONTAINS(conta_bd, r'(?i)^Cota-Parte.*Compensa.*Recursos Minerais|^Cota-Parte.*Compensa.*CFEM'))
GROUP BY 1,2,3
"""

SQL_SIM = f"""
SELECT ano, id_municipio,
  SUM(numero_obitos) AS obitos_total,
  SUM(IF(SUBSTR(causa_basica,1,3) BETWEEN 'A00' AND 'A09', numero_obitos, 0)) AS obitos_diarreia,
  SUM(IF(SUBSTR(causa_basica,1,1) = 'L', numero_obitos, 0)) AS obitos_pele,
  SUM(IF(SUBSTR(causa_basica,1,1) IN ('V','W','X','Y'), numero_obitos, 0)) AS obitos_externas
FROM `{BD}.br_ms_sim.municipio_causa`
WHERE ano BETWEEN 2008 AND 2022 AND SUBSTR(id_municipio,1,2) IN ('31','32')
GROUP BY 1,2
"""

SQL_SIH = f"""
SELECT ano, id_municipio_paciente AS id_municipio,
  COUNT(*) AS aih_total,
  COUNTIF(cid_principal_categoria BETWEEN 'A00' AND 'A09') AS aih_diarreia,
  COUNTIF(SUBSTR(cid_principal_categoria,1,1) = 'L') AS aih_pele
FROM `{BD}.br_ms_sih.aihs_reduzidas`
WHERE ano BETWEEN 2008 AND 2022 AND SUBSTR(id_municipio_paciente,1,2) IN ('31','32')
GROUP BY 1,2
"""


def sql_rais(ano):
    return f"""
SELECT ano, id_municipio, SUBSTR(cnae_2,1,2) AS divisao,
  COUNT(*) AS vinculos, SUM(valor_remuneracao_media) AS massa_remuneracao
FROM `{BD}.br_me_rais.microdados_vinculos`
WHERE ano = {ano} AND sigla_uf IN {UFS_RAIS} AND vinculo_ativo_3112 = '1'
GROUP BY 1,2,3
"""


def query_capped(sql, name, max_gb=12.0, force=False):
    """Como query_df, mas para tabelas em que o dry-run não informa bytes (SIH): aplica só maximum_bytes_billed."""
    from google.cloud import bigquery

    path = PROJECT_DIR / "data" / f"{name}.parquet"
    if path.exists() and not force:
        return pd.read_parquet(path)
    job = _get_client().query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=int(max_gb * 1e9)))
    df = job.to_dataframe()
    job.reload()
    print(f"[bq] {name}: {len(df):,} linhas; bytes processados = {job.total_bytes_processed}; faturados = {job.total_bytes_billed}")
    df.to_parquet(path, index=False)
    return df


def pull_all():
    out = {}
    out["mun"] = query_df(SQL_MUN, "diretorio_municipios", PROJECT_DIR)
    out["pop"] = query_df(SQL_POP, "populacao", PROJECT_DIR)
    out["sic"] = query_df(SQL_SICONFI, "siconfi_itbi_iptu_cfem", PROJECT_DIR)
    out["sim"] = query_df(SQL_SIM, "sim_obitos", PROJECT_DIR)
    out["sih"] = query_capped(SQL_SIH, "sih_internacoes")
    rais = [query_df(sql_rais(a), f"rais_{a}", PROJECT_DIR) for a in YEARS]
    out["rais"] = pd.concat(rais, ignore_index=True)
    return out


if __name__ == "__main__":
    d = pull_all()
    for k, v in d.items():
        print(k, v.shape)
