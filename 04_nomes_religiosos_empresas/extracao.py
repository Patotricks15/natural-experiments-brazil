"""Extração do cadastro CNPJ (Base dos Dados): coorte de matrizes ativas no snapshot de 2021-11-23, seguidas até 2026-01-11."""
import sys
from pathlib import Path

import lexico as L

SNAP_INI = "2021-11-23"
SNAP_FIM = "2026-01-11"  # último snapshot acessível (os de 2026-02 em diante retornam vazio por RLS)
SAMPLE_MOD = 10  # amostra determinística de 1/40 das empresas fora do pré-filtro de nomes

NORM_SQL = (
    "TRIM(REGEXP_REPLACE(REGEXP_REPLACE(REGEXP_REPLACE(NORMALIZE(UPPER(CONCAT(IFNULL(nome_fantasia,''),' ',"
    "IFNULL(razao_social,''))),NFD), r'\\pM',''), r'[^A-Z0-9]+',' '), r'\\s+',' '))"
)


def sql_coorte():
    pre = L.SQL_PREFILTER
    return f"""
WITH a AS (
  SELECT cnpj_basico, nome_fantasia, data_inicio_atividade, cnae_fiscal_principal, id_municipio, sigla_uf
  FROM `basedosdados.br_me_cnpj.estabelecimentos`
  WHERE data = DATE '{SNAP_INI}' AND identificador_matriz_filial = '1' AND situacao_cadastral = '2'
    AND data_inicio_atividade BETWEEN DATE '2012-01-01' AND DATE '2021-06-30'
    AND SUBSTR(cnae_fiscal_principal, 1, 4) != '9491'
), n AS (
  SELECT cnpj_basico, COUNT(*) AS n_estab
  FROM `basedosdados.br_me_cnpj.estabelecimentos`
  WHERE data = DATE '{SNAP_INI}' AND situacao_cadastral = '2'
  GROUP BY cnpj_basico
), e AS (
  SELECT cnpj_basico, razao_social, porte, capital_social, natureza_juridica
  FROM `basedosdados.br_me_cnpj.empresas`
  WHERE data = DATE '{SNAP_INI}' AND natureza_juridica IN ('2062', '2135', '2305')
), b AS (
  SELECT cnpj_basico, situacao_cadastral AS sit_fim, data_situacao_cadastral AS dt_fim
  FROM `basedosdados.br_me_cnpj.estabelecimentos`
  WHERE data = DATE '{SNAP_FIM}' AND identificador_matriz_filial = '1'
), j AS (
  SELECT a.*, e.razao_social, e.porte, e.capital_social, e.natureza_juridica, b.sit_fim, b.dt_fim, n.n_estab,
         {NORM_SQL} AS nome_sql
  FROM a JOIN e USING (cnpj_basico) LEFT JOIN b USING (cnpj_basico) LEFT JOIN n USING (cnpj_basico)
  WHERE e.natureza_juridica != '2135' OR a.nome_fantasia IS NOT NULL
)
SELECT * EXCEPT (nome_sql, nome_fantasia, razao_social),
  IF(REGEXP_CONTAINS(nome_sql, r'{pre}'), nome_fantasia, NULL) AS nome_fantasia,
  IF(REGEXP_CONTAINS(nome_sql, r'{pre}'), razao_social, NULL) AS razao_social,
  REGEXP_CONTAINS(nome_sql, r'{pre}') AS pool_hit
FROM j
WHERE REGEXP_CONTAINS(nome_sql, r'{pre}') OR MOD(ABS(FARM_FINGERPRINT(cnpj_basico)), {SAMPLE_MOD}) = 0
"""


def patch_bq(bq, fallback_gb=40.0):
    """O dry-run devolve None nas tabelas do CNPJ (row-level security). Usa estimativa conservadora
    (limite superior pelo tamanho das partições) e o teto efetivo vira maximum_bytes_billed."""
    real = bq.dry_run_gb

    def seguro(sql):
        try:
            return real(sql)
        except TypeError:
            return fallback_gb

    bq.dry_run_gb = seguro


def query_logged(bq, sql, name, project_dir, max_gb):
    """Como bq.query_df, mas registra os bytes faturados reais (data/bq_log.csv)."""
    import pandas as pd
    from google.cloud import bigquery

    data_dir = Path(project_dir) / "data"
    path = data_dir / f"{name}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=int(max_gb * 1e9))
    job = bq._get_client().query(sql, job_config=cfg)
    df = job.to_dataframe()
    gb = (job.total_bytes_billed or 0) / 1e9
    print(f"[bq] {name}: {len(df):,} linhas; {gb:,.1f} GB faturados (~US$ {gb / 1000 * 6.25:.2f})")
    with open(data_dir / "bq_log.csv", "a") as f:
        f.write(f"{name},{gb:.3f}\n")
    df.to_parquet(path, index=False)
    return df


def sql_municipios():
    return "SELECT id_municipio, nome, sigla_uf FROM `basedosdados.br_bd_diretorios_brasil.municipio`"


def sql_censo():
    """Religião (V6121) do Censo 2010, amostra, agregada por município com o peso amostral."""
    return """
SELECT id_municipio,
  SUM(peso_amostral) AS pop,
  SUM(IF(v6121 BETWEEN 110 AND 199, peso_amostral, 0)) AS catolicos,
  SUM(IF(v6121 BETWEEN 210 AND 499, peso_amostral, 0)) AS evangelicos,
  SUM(IF(v6121 BETWEEN 0 AND 2, peso_amostral, 0)) AS sem_religiao,
  SUM(IF(v6121 IN (310, 311, 312, 319), peso_amostral, 0)) AS assembleia,
  COUNT(*) AS n_amostra
FROM `basedosdados.br_ibge_censo_demografico.microdados_pessoa_2010`
GROUP BY id_municipio
"""


if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd().parent))
    import common.bq as bq
    patch_bq(bq)
    s = sql_coorte()
    print(s[:300])
    df = query_logged(bq, s, "coorte_cnpj", Path.cwd(), 45)
    print(df.shape, df.pool_hit.mean())
    print(bq.query_df(sql_municipios(), "municipios", Path.cwd(), max_gb=1).shape)
    print(bq.query_df(sql_censo(), "censo2010_religiao_municipio", Path.cwd(), max_gb=20).shape)
