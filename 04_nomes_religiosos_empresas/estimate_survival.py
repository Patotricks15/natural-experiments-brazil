"""Exploratory Cox estimate using the locally available 1% CNPJ sample."""

from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter

import lexico


PROJECT_DIR = Path(__file__).resolve().parent
BASELINE = pd.Timestamp("2021-11-23")
END_DATE = pd.Timestamp("2026-01-11")
LEGAL_FORMS = {"2062", "2135", "2305"}


def load_cohort():
    data_dir = PROJECT_DIR / "data"
    df = pd.read_parquet(data_dir / "explore_1pct.parquet")
    municipalities = pd.read_parquet(data_dir / "municipios.parquet")
    city_names = dict(zip(municipalities.id_municipio, municipalities.nome))

    df["start"] = pd.to_datetime(df.data_inicio_atividade)
    df["dt_fim"] = pd.to_datetime(df.dt_fim, errors="coerce")
    df["status"] = pd.to_numeric(df.sit_fim, errors="coerce")
    legal_form = df.natureza_juridica.astype(str)
    df = df[
        df.start.between("2012-01-01", "2021-06-30")
        & legal_form.isin(LEGAL_FORMS)
        & df.cnae_fiscal_principal.astype(str).str[:4].ne("9491")
    ].copy()
    df = df[
        ~((df.natureza_juridica.astype(str) == "2135") & df.nome_fantasia.isna())
    ]
    df = df[df.id_municipio.notna() & df.cnae_fiscal_principal.notna()].copy()

    classifications = []
    for row in df.itertuples(index=False):
        values = row._asdict()
        name = lexico.string_nome(values)
        municipality = lexico.norm(city_names.get(values["id_municipio"], ""))
        classifications.append(lexico.flags(name, municipality))

    df["religiosa"] = [item["rel_estrito"] for item in classifications]
    df["ampla"] = [item["rel_amplo"] for item in classifications]
    df["santo"] = [item["santo"] for item in classifications]
    df["year_opened"] = df.start.dt.year.astype(str)
    df["cnae4"] = df.cnae_fiscal_principal.astype(str).str[:4]
    df["stratum"] = (
        df.id_municipio.astype(str) + "|" + df.cnae4 + "|" + df.year_opened
    )

    df["event_baixa"] = df.status.eq(8) & df.dt_fim.between(BASELINE, END_DATE)
    invalid_closure_date = df.status.eq(8) & ~df.dt_fim.between(BASELINE, END_DATE)
    df = df[~invalid_closure_date].copy()

    stop_date = pd.Series(END_DATE, index=df.index, dtype="datetime64[ns]")
    stop_date.loc[df.event_baixa] = df.loc[df.event_baixa, "dt_fim"]
    censor_at_status_change = (
        df.status.isin([3, 4])
        & df.dt_fim.between(BASELINE, END_DATE)
        & ~df.event_baixa
    )
    stop_date.loc[censor_at_status_change] = df.loc[
        censor_at_status_change, "dt_fim"
    ]

    df["duration"] = (stop_date - BASELINE).dt.days / 365.25
    df["event"] = df.event_baixa.astype(int)
    df = df[df.duration > 0].copy()
    return df, int(invalid_closure_date.sum())


def fit_cox(df, exposure):
    mixed_strata = (
        df.groupby("stratum")[exposure]
        .agg(["min", "max"])
        .query("min < max")
        .index
    )
    sample = df[df.stratum.isin(mixed_strata)].copy()
    columns = ["duration", "event", exposure, "santo", "stratum", "id_municipio"]
    fit_data = sample[columns].rename(columns={"id_municipio": "cluster"})
    formula = f"{exposure} + santo"
    model = CoxPHFitter()
    model.fit(
        fit_data,
        duration_col="duration",
        event_col="event",
        strata=["stratum"],
        cluster_col="cluster",
        robust=True,
        formula=formula,
    )
    result = model.summary.loc[exposure]
    return sample, result


def main():
    df, invalid_dates = load_cohort()
    strict_sample, strict = fit_cox(df, "religiosa")
    _, broad = fit_cox(df, "ampla")

    print("Exploratory Cox model; local 1% CNPJ sample")
    print(
        f"Cohort: {len(df):,}; closures: {df.event.sum():,}; "
        f"excluded inconsistent closure dates: {invalid_dates:,}"
    )
    print(
        f"Strict-name comparison: n={len(strict_sample):,}; "
        f"strata={strict_sample.stratum.nunique():,}; "
        f"religious names={strict_sample.religiosa.sum():,}; "
        f"closures={strict_sample.event.sum():,}"
    )
    for label, result in [("Strict religious", strict), ("Broad dictionary", broad)]:
        print(
            f"{label}: HR={np.exp(result.coef):.3f}; "
            f"95% CI=[{np.exp(result['coef lower 95%']):.3f}, "
            f"{np.exp(result['coef upper 95%']):.3f}]; p={result.p:.4f}"
        )


if __name__ == "__main__":
    main()