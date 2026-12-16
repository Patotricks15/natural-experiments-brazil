"""Stacked local-RD estimates and robustness checks for FPM thresholds."""

from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy.stats import norm


LEGAL_LOWER_BOUNDS = [
    10_188,
    13_584,
    16_980,
    23_772,
    30_564,
    37_356,
    44_148,
    50_940,
    61_128,
    71_316,
    81_504,
    91_692,
    101_880,
    115_464,
    129_048,
    142_632,
]
LEGAL_CUTOFFS = [bound + 0.5 for bound in LEGAL_LOWER_BOUNDS]
PLACEBO_CUTOFFS = [
    (left + right) / 2 for left, right in zip(LEGAL_CUTOFFS, LEGAL_CUTOFFS[1:])
]
OUTCOMES = [
    "log_fpm_pc",
    "log_spend_total_pc",
    "log_spend_health_pc",
    "log_spend_education_pc",
]
MAIN_OUTCOME = "log_spend_total_pc"
DEFAULT_BANDWIDTH = 1_000
PROJECT_DIR = Path(__file__).resolve().parent


def build_panel(population, fpm_revenue, functional_spending):
    population = population.copy()
    population["id_municipio"] = population.id_municipio.astype(str)
    fpm_revenue = fpm_revenue.copy()
    fpm_revenue["id_municipio"] = fpm_revenue.id_municipio.astype(str)
    functional_spending = functional_spending.copy()
    functional_spending["id_municipio"] = functional_spending.id_municipio.astype(str)

    expenses = functional_spending.pivot_table(
        index=["ano", "id_municipio"],
        columns="funcao",
        values="despesa_liquidada",
        aggfunc="sum",
    )
    function_codes = [column for column in expenses.columns if column in range(1, 29)]
    expenses["spend_total"] = expenses[function_codes].sum(axis=1, min_count=1)
    expenses = expenses.rename(
        columns={10: "spend_health", 12: "spend_education"}
    )
    for column in ["spend_health", "spend_education"]:
        if column not in expenses:
            expenses[column] = np.nan
    expenses = expenses[
        ["spend_total", "spend_health", "spend_education"]
    ].reset_index()

    lagged_population = population[
        ["ano", "id_municipio", "sigla_uf", "populacao", "capital_uf"]
    ].rename(
        columns={
            "ano": "pop_year",
            "sigla_uf": "sigla_uf_pop",
            "populacao": "population_running",
            "capital_uf": "capital_lag",
        }
    )
    lagged_population["ano"] = lagged_population.pop_year + 1

    current_population = population[
        ["ano", "id_municipio", "populacao", "capital_uf"]
    ].rename(
        columns={"ano": "ano", "populacao": "population_current", "capital_uf": "capital_current"}
    )
    pre_population = population[["ano", "id_municipio", "populacao"]].rename(
        columns={"ano": "pre_pop_year", "populacao": "population_pre"}
    )
    pre_population["ano"] = pre_population.pre_pop_year + 2

    panel = fpm_revenue.merge(
        lagged_population.drop(columns="pop_year"),
        on=["ano", "id_municipio"],
        how="inner",
    )
    panel = panel.merge(
        current_population, on=["ano", "id_municipio"], how="inner"
    )
    panel = panel.merge(
        pre_population.drop(columns="pre_pop_year"),
        on=["ano", "id_municipio"],
        how="left",
    )
    panel = panel.merge(expenses, on=["ano", "id_municipio"], how="left")
    panel = panel[
        (panel.capital_lag == 0)
        & (panel.capital_current == 0)
        & (panel.population_running > 0)
        & (panel.population_current > 0)
    ].copy()

    panel["fpm_pc"] = panel.fpm_mensal_bruto / panel.population_running
    panel["fpm_pc_current"] = panel.fpm_mensal_bruto / panel.population_current
    panel["log_fpm_pc"] = np.log(panel.fpm_pc.where(panel.fpm_pc > 0))
    panel["log_fpm_pc_current"] = np.log(
        panel.fpm_pc_current.where(panel.fpm_pc_current > 0)
    )
    panel["log_population_pre"] = np.log(panel.population_pre.where(panel.population_pre > 0))
    panel["population_growth"] = np.log(
        panel.population_current / panel.population_running
    )
    for outcome in ["spend_total", "spend_health", "spend_education"]:
        panel[f"{outcome}_pc"] = panel[outcome] / panel.population_running
        panel[f"{outcome}_pc_current"] = panel[outcome] / panel.population_current
        panel[f"log_{outcome}_pc"] = np.log(
            panel[f"{outcome}_pc"].where(panel[f"{outcome}_pc"] > 0)
        )
        panel[f"log_{outcome}_pc_current"] = np.log(
            panel[f"{outcome}_pc_current"].where(panel[f"{outcome}_pc_current"] > 0)
        )
    panel["year"] = panel.ano.astype(str)
    return panel


def stack_near_cutoffs(panel, bandwidth, cutoffs=LEGAL_CUTOFFS, donut=0):
    samples = []
    for cutoff in cutoffs:
        running = panel.population_running - cutoff
        sample = panel.loc[running.abs() <= bandwidth].copy()
        if donut:
            sample = sample.loc[(sample.population_running - cutoff).abs() > donut].copy()
        if sample.empty:
            continue
        sample["cutoff"] = cutoff
        sample["running"] = sample.population_running - cutoff
        sample["above"] = (sample.population_running > cutoff).astype(int)
        sample["running_sq"] = sample.running**2
        sample["weight"] = 1 - sample.running.abs() / (bandwidth + 0.5)
        samples.append(sample)
    if not samples:
        raise ValueError("No municipalities fall inside the requested RD windows.")
    stacked = pd.concat(samples, ignore_index=True)
    if stacked.duplicated(["id_municipio", "ano"]).any():
        raise ValueError("RD windows overlap; reduce the bandwidth or inspect cutoffs.")
    return stacked


def fit_rd(
    panel,
    outcome,
    bandwidth=DEFAULT_BANDWIDTH,
    cutoffs=LEGAL_CUTOFFS,
    donut=0,
    degree=1,
):
    sample = stack_near_cutoffs(panel, bandwidth, cutoffs=cutoffs, donut=donut)
    sample = sample.dropna(subset=[outcome, "sigla_uf", "id_municipio"])
    supported_cells = (
        sample.groupby(["cutoff", "year"]).above.nunique().loc[lambda values: values == 2].index
    )
    sample = sample.set_index(["cutoff", "year"]).loc[supported_cells].reset_index()
    sample["cutoff_year"] = sample.cutoff.astype(str) + "_" + sample.year.astype(str)
    regressors = pd.DataFrame({"above": sample.above}, index=sample.index)
    for index, cutoff in enumerate(sorted(sample.cutoff.unique())):
        at_cutoff = sample.cutoff.eq(cutoff).astype(int)
        regressors[f"left_{index}"] = sample.running * at_cutoff
        regressors[f"right_{index}"] = sample.running * sample.above * at_cutoff
        if degree == 2:
            regressors[f"left_sq_{index}"] = sample.running_sq * at_cutoff
            regressors[f"right_sq_{index}"] = (
                sample.running_sq * sample.above * at_cutoff
            )

    design = pd.concat([sample[[outcome]], regressors], axis=1)
    weights = sample.weight
    weighted_design = design.mul(weights, axis=0)
    cell_weight = weights.groupby(sample.cutoff_year).transform("sum")
    cell_mean = weighted_design.groupby(sample.cutoff_year).transform("sum").div(
        cell_weight, axis=0
    )
    within = design - cell_mean
    model = sm.WLS(
        within[outcome],
        within[regressors.columns],
        weights=weights,
    ).fit(
        cov_type="cluster",
        cov_kwds={"groups": sample.id_municipio, "use_correction": False},
    )
    estimate = model.params["above"]
    n_clusters = sample.id_municipio.nunique()
    full_model_rank = sample.cutoff_year.nunique() + len(regressors.columns)
    correction = (n_clusters / (n_clusters - 1)) * (
        (len(sample) - 1) / (len(sample) - full_model_rank)
    )
    std_error = float(np.sqrt(model.cov_params().loc["above", "above"] * correction))
    lower = estimate - norm.ppf(0.975) * std_error
    upper = estimate + norm.ppf(0.975) * std_error
    return {
        "outcome": outcome,
        "bandwidth": bandwidth,
        "donut": donut,
        "degree": degree,
        "n": int(model.nobs),
        "municipalities": int(sample.id_municipio.nunique()),
        "cutoff_year_cells": int(sample.cutoff_year.nunique()),
        "estimate": float(estimate),
        "std_error": std_error,
        "ci_lower": float(lower),
        "ci_upper": float(upper),
        "p_value": float(2 * norm.sf(abs(estimate / std_error))),
        "pct_effect": float(100 * np.expm1(estimate)) if outcome.startswith("log_") else np.nan,
    }


def density_check(panel, bandwidth=DEFAULT_BANDWIDTH, bin_width=100):
    stacked = stack_near_cutoffs(panel, bandwidth)
    stacked["bin"] = np.floor(stacked.running / bin_width).astype(int)
    counts = (
        stacked.groupby(["cutoff", "year", "bin"], as_index=False)
        .size()
        .rename(columns={"size": "municipalities"})
    )
    bins = range(-int(np.ceil(bandwidth / bin_width)), int(np.ceil(bandwidth / bin_width)) + 1)
    grid = pd.MultiIndex.from_product(
        [sorted(stacked.cutoff.unique()), sorted(stacked.year.unique()), bins],
        names=["cutoff", "year", "bin"],
    ).to_frame(index=False)
    counts = grid.merge(counts, on=["cutoff", "year", "bin"], how="left")
    counts["municipalities"] = counts.municipalities.fillna(0)
    counts["running"] = (counts.bin + 0.5) * bin_width
    counts["above"] = (counts.running > 0).astype(int)
    counts["cutoff_year"] = counts.cutoff.astype(str) + "_" + counts.year
    formula = (
        "municipalities ~ above + C(cutoff):running + "
        "C(cutoff):above:running + C(cutoff_year)"
    )
    result = smf.glm(
        formula,
        data=counts,
        family=sm.families.Poisson(),
    ).fit(
        cov_type="cluster",
        cov_kwds={"groups": counts.cutoff_year},
    )
    estimate = result.params["above"]
    lower, upper = result.conf_int().loc["above"]
    return {
        "log_count_jump": float(estimate),
        "pct_count_jump": float(100 * np.expm1(estimate)),
        "ci_lower": float(lower),
        "ci_upper": float(upper),
        "p_value": float(result.pvalues["above"]),
        "bin_width": bin_width,
        "bandwidth": bandwidth,
        "bins": len(counts),
    }


def run_robustness(panel):
    rows = []
    for outcome in OUTCOMES:
        for bandwidth in [500, 1_000, 1_500]:
            rows.append(
                {"check": "bandwidth", **fit_rd(panel, outcome, bandwidth=bandwidth)}
            )

    for outcome in ["log_fpm_pc", MAIN_OUTCOME]:
        for donut in [50, 100, 250]:
            rows.append(
                {
                    "check": "donut",
                    **fit_rd(panel, outcome, bandwidth=DEFAULT_BANDWIDTH, donut=donut),
                }
            )
        rows.append(
            {
                "check": "quadratic",
                **fit_rd(panel, outcome, bandwidth=DEFAULT_BANDWIDTH, degree=2),
            }
        )

    for outcome in ["log_fpm_pc", MAIN_OUTCOME]:
        for omitted in LEGAL_CUTOFFS:
            cutoffs = [cutoff for cutoff in LEGAL_CUTOFFS if cutoff != omitted]
            rows.append(
                {
                    "check": "leave_one_cutoff_out",
                    "omitted_cutoff": omitted,
                    **fit_rd(panel, outcome, cutoffs=cutoffs),
                }
            )

    for outcome in ["log_fpm_pc", MAIN_OUTCOME]:
        rows.append(
            {
                "check": "placebo_cutoffs",
                **fit_rd(panel, outcome, cutoffs=PLACEBO_CUTOFFS),
            }
        )

    for outcome in ["log_fpm_pc_current", "log_spend_total_pc_current"]:
        rows.append(
            {
                "check": "current_population_denominator",
                **fit_rd(panel, outcome),
            }
        )

    for outcome in ["log_population_pre", "population_growth"]:
        rows.append(
            {
                "check": "covariate_continuity",
                **fit_rd(panel, outcome),
            }
        )

    for year in sorted(panel.year.unique()):
        year_panel = panel[panel.year.eq(year)].copy()
        for outcome in ["log_fpm_pc", MAIN_OUTCOME]:
            rows.append(
                {
                    "check": "year_by_year",
                    "year": year,
                    **fit_rd(year_panel, outcome),
                }
            )
    return pd.DataFrame(rows)


def run_analysis(panel, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    main_rows = [fit_rd(panel, outcome) for outcome in OUTCOMES]
    main = pd.DataFrame(main_rows)
    robustness = run_robustness(panel)
    density = pd.DataFrame(
        [
            density_check(panel, bandwidth, bin_width)
            for bandwidth in [500, 1_000, 1_500]
            for bin_width in [50, 100, 200]
        ]
    )
    by_year = robustness[robustness.check.eq("year_by_year")].copy()
    main.to_csv(output_dir / "main_estimates.csv", index=False)
    robustness.to_csv(output_dir / "robustness.csv", index=False)
    density.to_csv(output_dir / "density_check.csv", index=False)
    by_year.to_csv(output_dir / "year_by_year.csv", index=False)
    return main, robustness, density, by_year


if __name__ == "__main__":
    from extract import extract_all

    population, fpm_revenue, functional_spending = extract_all()
    panel = build_panel(population, fpm_revenue, functional_spending)
    main, robustness, density, by_year = run_analysis(panel, PROJECT_DIR / "results")
    print("Main local-linear estimates (municipality-clustered SEs)")
    print(main.to_string(index=False))
    print("\nDensity diagnostic (binned population counts; not a formal McCrary test)")
    print(density.to_string(index=False))
    print("\nYear-by-year estimates")
    print(by_year.to_string(index=False))