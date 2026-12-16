"""Agrega o arquivo mensal de 'Benefícios Emitidos' do INSS (nível benefício, ~40 mi de linhas) para município.

Uso: python agrega_inss.py <zip de entrada> <parquet de saída>
Saída: uma linha por (UF, município de pagamento, município de residência, clientela, espécie) com contagem e valor líquido.
"""
import sys
import zipfile
from pathlib import Path

import pandas as pd

COLS = ["Espécie", "Clientela", "UF", "Mun Pagto", "Mun Resid", "Vl Líquido"]


def agrega(zip_path, out_path, chunksize=3_000_000):
    z = zipfile.ZipFile(zip_path)
    name = z.infolist()[0].filename
    parts = []
    with z.open(name) as f:
        for i, ch in enumerate(
            pd.read_csv(f, sep=";", encoding="latin-1", usecols=COLS, dtype=str, chunksize=chunksize)
        ):
            for c in ch.columns:
                ch[c] = ch[c].str.strip()
            ch["valor"] = ch["Vl Líquido"].str.replace(".", "", regex=False).str.replace(",", ".", regex=False).astype(float)
            g = ch.groupby(["UF", "Mun Pagto", "Mun Resid", "Clientela", "Espécie"], observed=True)["valor"].agg(["size", "sum"])
            parts.append(g.reset_index())
            print(f"chunk {i}: {len(ch):,} linhas", flush=True)
    df = pd.concat(parts).groupby(["UF", "Mun Pagto", "Mun Resid", "Clientela", "Espécie"], as_index=False).sum()
    df = df.rename(columns={"size": "n_beneficios", "sum": "valor_liquido"})
    df.to_parquet(out_path, index=False)
    return df


if __name__ == "__main__":
    out = agrega(sys.argv[1], sys.argv[2])
    print(out.shape, out["n_beneficios"].sum(), out["valor_liquido"].sum())
