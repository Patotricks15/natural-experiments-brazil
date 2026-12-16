"""Converte os xlsx da SSP-SP (data/raw/ssp) em Parquet enxuto (data/raw/ssp_parquet), apenas com colunas úteis.

Uso: python prep_ssp.py [prefixo ...]   (ex.: Cel_ Vei_ SPDadosCriminais_)
Streaming via openpyxl (read_only) para não estourar a memória.
"""
import sys
from pathlib import Path

import openpyxl
import pandas as pd

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
SRC, DST = RAW / "ssp", RAW / "ssp_parquet"
DST.mkdir(exist_ok=True)

KEEP = {
    "ID_DELEGACIA", "NOME_DELEGACIA", "NOME_MUNICIPIO", "CIDADE", "NUM_BO", "ANO_BO",
    "DATA_OCORRENCIA_BO", "HORA_OCORRENCIA", "HORA_OCORRENCIA_BO", "DATA_COMUNICACAO_BO", "DATAHORA_REGISTRO_BO",
    "DESCR_PERIODO", "RUBRICA", "DESCR_CONDUTA", "NATUREZA_APURADA", "DESDOBRAMENTO", "CIRCUNSTANCIA",
    "DESCR_TIPOLOCAL", "DESCR_SUBTIPOLOCAL", "DESCR_TIPO_OBJETO", "DESCR_SUBTIPO_OBJETO", "DESCR_MODO_OBJETO",
    "QUANTIDADE_OBJETO", "FLAG_STATUS", "CD_IBGE", "NOME_MUNICIPIO_CIRC", "NOME_MUNICIPIO_CIRCUNCRIÇÃO",
}


def convert(path: Path):
    out = DST / (path.stem + ".parquet")
    if out.exists():
        return
    wb = openpyxl.load_workbook(path, read_only=True)
    frames = []
    for name in wb.sheetnames:
        ws = wb[name]
        it = ws.iter_rows(values_only=True)
        try:
            header = list(next(it))
        except StopIteration:
            continue
        if "DATA_OCORRENCIA_BO" not in header:
            continue
        idx = [i for i, h in enumerate(header) if h in KEEP]
        cols = [header[i] for i in idx]
        rows = [tuple(r[i] for i in idx) for r in it]
        df = pd.DataFrame(rows, columns=cols)
        df["aba"] = name
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: None if v is None else str(v).strip())
    df.to_parquet(out)
    print(path.name, df.shape, flush=True)


if __name__ == "__main__":
    prefixes = sys.argv[1:] or [""]
    for p in sorted(SRC.glob("*.xlsx")):
        if any(p.name.startswith(x) for x in prefixes):
            convert(p)
