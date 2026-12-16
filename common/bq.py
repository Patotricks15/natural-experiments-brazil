"""Helper compartilhado de acesso ao BigQuery (Base dos Dados) com dry-run, teto de custo e cache em Parquet.

Uso:
    from common.bq import query_df
    df = query_df("SELECT ... FROM `basedosdados....` WHERE ano = 2019", "nome_do_extrato", project_dir=PROJECT_DIR)

Todo extrato fica em <projeto>/data/<nome>.parquet. Se o arquivo existir, a consulta NÃO é refeita.
"""
import hashlib
from pathlib import Path

import pandas as pd

BILLING_PROJECT = "climate-stream-analytics"
DEFAULT_MAX_GB = 50.0  # teto por consulta; aumente explicitamente (com justificativa) se necessário
_client = None


def _get_client():
    global _client
    if _client is None:
        from google.cloud import bigquery

        _client = bigquery.Client(project=BILLING_PROJECT)
    return _client


def dry_run_gb(sql: str) -> float:
    """Estimativa de GB processados pela consulta, sem executá-la."""
    from google.cloud import bigquery

    job = _get_client().query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
    return job.total_bytes_processed / 1e9


def query_df(sql: str, name: str, project_dir, max_gb: float = DEFAULT_MAX_GB, force: bool = False) -> pd.DataFrame:
    """Executa a consulta (com dry-run e teto de custo) e guarda o resultado em data/<name>.parquet."""
    from google.cloud import bigquery

    data_dir = Path(project_dir) / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / f"{name}.parquet"
    sql_hash = hashlib.md5(sql.encode()).hexdigest()[:8]
    stamp = data_dir / f"{name}.sql_{sql_hash}"
    if path.exists() and stamp.exists() and not force:
        return pd.read_parquet(path)

    gb = dry_run_gb(sql)
    print(f"[bq] {name}: {gb:,.1f} GB estimados (~US$ {gb / 1000 * 6.25:.2f})")
    if gb > max_gb:
        raise RuntimeError(f"Consulta '{name}' excede o teto de {max_gb} GB ({gb:,.1f} GB). Reduza colunas/partições.")
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=int(max_gb * 1e9 * 1.05))
    df = _get_client().query(sql, job_config=cfg).to_dataframe()
    for col in df.columns:  # tipos db-dtypes (dbdate) não gravam bem em parquet
        if str(df[col].dtype).startswith("db"):
            df[col] = pd.to_datetime(df[col])
    df.to_parquet(path, index=False)
    for old in data_dir.glob(f"{name}.sql_*"):
        old.unlink()
    stamp.write_text(sql)
    print(f"[bq] {name}: {len(df):,} linhas -> {path.name}")
    return df
