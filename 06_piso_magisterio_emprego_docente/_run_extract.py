import sys; from pathlib import Path
sys.path.insert(0,str(Path.cwd().parents[0])); sys.path.insert(0,str(Path.cwd()))
from common.bq import query_df
from extract import *
for a in range(2007, 2026):
    query_df(rais_sql(a), f"rais_{a}", Path.cwd(), max_gb=15)
query_df(turma_sql(), "turma_mun_rede", Path.cwd(), max_gb=15)
query_df(pop_sql(), "populacao", Path.cwd(), max_gb=1)
