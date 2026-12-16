# %% [markdown]
# # A greve dos caminhoneiros (21–31/05/2018) e a saúde
# Projeto 08 do repositório de experimentos naturais. Pergunta: o desabastecimento de ~10 dias aumentou mortes e adiou cirurgias/tratamentos?
#
# Ordem: (1) extração agregada (BigQuery, com teto de custo e cache em Parquet); (2) **primeiro estágio** (o choque existiu?); (3) estimação PPML + event study; (4) heterogeneidade, *harvesting*, placebos, inferência por randomização e MDE.

# %%
import sys, re, json, time, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
import pyfixest as pf
from scipy import stats

warnings.filterwarnings("ignore")
PROJECT_DIR = Path.cwd()
DATA = PROJECT_DIR / "data"
IMG = PROJECT_DIR / "images"
DATA.mkdir(exist_ok=True); IMG.mkdir(exist_ok=True)
sys.path.insert(0, str(PROJECT_DIR.parent))

mpl.rcParams.update({"figure.dpi": 100, "savefig.dpi": 150, "axes.grid": True, "grid.alpha": .3,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
def savefig(name):
    plt.tight_layout(); plt.savefig(IMG / name, dpi=150, bbox_inches="tight"); plt.show()

UF = {11:"RO",12:"AC",13:"AM",14:"RR",15:"PA",16:"AP",17:"TO",21:"MA",22:"PI",23:"CE",24:"RN",25:"PB",26:"PE",27:"AL",
      28:"SE",29:"BA",31:"MG",32:"ES",33:"RJ",35:"SP",41:"PR",42:"SC",43:"RS",50:"MS",51:"MT",52:"GO",53:"DF"}
EVENT_BIN = 20          # bin de 7 dias (contados a partir de 1/jan) que começa em 21/05 (início da greve)
print("Bin do evento: 21/05 a 27/05 (bin 20); 28/05 a 03/06 (bin 21).")

# %% [markdown]
# ## 1. Extração (BigQuery, Base dos Dados)
# O *dry-run* da Base dos Dados não devolve estimativa de bytes (as tabelas têm segurança em nível de linha), então o controle de custo é feito com `maximum_bytes_billed` (a consulta é abortada, sem cobrança, se passar do teto) e o custo realizado é auditado depois em `INFORMATION_SCHEMA.JOBS`.
#
# **Calendário em bins de 7 dias alinhados à data**: bin = ⌊(dia do ano ajustado para bissexto − 1)/7⌋, de modo que o bin 20 é 21–27/05 e o bin 21 é 28/05–03/06 em todos os anos (o último bin do ano, 51, tem 8–9 dias e é descartado nas análises).

# %%
from google.cloud import bigquery
BILLING = "climate-stream-analytics"
_client = bigquery.Client(project=BILLING)
COST_LOG = DATA / "_custo_bq.csv"

def bq(sql, name, max_gb=25.0):
    path = DATA / f"{name}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=int(max_gb * 1e9))
    job = _client.query(sql, job_config=cfg)
    df = job.to_dataframe()
    for c in df.columns:
        if str(df[c].dtype).startswith("db"):
            df[c] = pd.to_datetime(df[c])
    df.to_parquet(path, index=False)
    with open(COST_LOG, "a") as f:
        f.write(f"{name},{job.job_id},{max_gb},{len(df)}\n")
    print(f"[bq] {name}: {len(df):,} linhas, job {job.job_id}")
    return df

def BIN(col):
    # bin de 7 dias a partir de 1/jan, com ajuste de 29/02 em anos bissexto; 51 absorve o fim do ano
    return (f"LEAST(DIV(EXTRACT(DAYOFYEAR FROM {col}) - IF(MOD(EXTRACT(YEAR FROM {col}),4)=0 AND {col} >= DATE(EXTRACT(YEAR FROM {col}),3,1),1,0) - 1, 7), 51)")

def CID_GRP(col):
    return f"""CASE WHEN {col} IN ('N18','Z49') THEN 'dialise'
      WHEN STARTS_WITH({col},'C') OR REGEXP_CONTAINS({col}, r'^D[0-4]') THEN 'neoplasia'
      WHEN STARTS_WITH({col},'I') THEN 'circulatorio'
      WHEN STARTS_WITH({col},'J') THEN 'respiratorio'
      WHEN STARTS_WITH({col},'A') OR STARTS_WITH({col},'B') THEN 'infecciosas'
      WHEN REGEXP_CONTAINS({col}, r'^[STVWXY]') THEN 'externas'
      WHEN STARTS_WITH({col},'O') THEN 'gravidez_parto'
      ELSE 'outros' END"""

# %%
# --- ANP: cotações diárias por UF (todas as categorias de produto e por produto)
q_anp = f"""
SELECT sigla_uf, data_coleta, IFNULL(produto,'TODOS') AS produto,
       COUNT(DISTINCT cnpj_revenda) AS n_postos, COUNT(*) AS n_cotacoes, AVG(preco_venda) AS preco_medio
FROM `basedosdados.br_anp_precos_combustiveis.microdados`
WHERE ano BETWEEN 2015 AND 2019
GROUP BY GROUPING SETS ((sigla_uf, data_coleta), (sigla_uf, data_coleta, produto))
"""
anp = bq(q_anp, "anp_diario_uf", max_gb=15)
anp["data_coleta"] = pd.to_datetime(anp["data_coleta"])
print(anp.shape, anp.produto.value_counts().to_dict())

# %%
# --- SIH: internações por UF do estabelecimento × bin × estrato. Filtra a partição (ano de competência 2015–2019) e a data de internação.
q_sih = f"""
SELECT
  EXTRACT(YEAR FROM data_internacao) AS ano_int,
  {BIN('data_internacao')} AS bin,
  CAST(SUBSTR(id_municipio_estabelecimento,1,2) AS INT64) AS uf_cod,
  CASE carater_internacao WHEN '1' THEN 'eletivo' WHEN '2' THEN 'urgencia' ELSE 'outro' END AS carater,
  {CID_GRP('cid_principal_categoria')} AS cid_grp,
  CASE WHEN unidade_medida_idade_paciente IN ('2','3') THEN '0-14'
       WHEN unidade_medida_idade_paciente = '5' THEN '60+'
       WHEN idade_paciente < 15 THEN '0-14' WHEN idade_paciente < 40 THEN '15-39'
       WHEN idade_paciente < 60 THEN '40-59' ELSE '60+' END AS faixa_etaria,
  CASE SUBSTR(natureza_juridica_estabelecimento,1,1) WHEN '1' THEN 'publico' WHEN '2' THEN 'privado'
       WHEN '3' THEN 'sem_fins_lucrativos' ELSE 'outro' END AS tipo_estab,
  SUBSTR(LPAD(procedimento_realizado,10,'0'),1,2) AS grupo_proc,
  COUNT(*) AS internacoes, SUM(indicador_obito) AS obitos
FROM `basedosdados.br_ms_sih.aihs_reduzidas`
WHERE ano BETWEEN 2015 AND 2019
  AND data_internacao BETWEEN DATE '2015-01-01' AND DATE '2019-12-31'
GROUP BY 1,2,3,4,5,6,7,8
"""
sih = bq(q_sih, "sih_uf_bin_v2", max_gb=25)
sih = sih.astype({"ano_int": "int64", "bin": "int64", "uf_cod": "int64", "internacoes": "int64", "obitos": "int64"})
print(sih.grupo_proc.value_counts().head(10).to_dict())
print(sih.shape, sih.internacoes.sum())

# %%
# --- SIH: defasagem de registro (competência − mês de internação) por UF × bin
q_lag = f"""
SELECT EXTRACT(YEAR FROM data_internacao) AS ano_int, {BIN('data_internacao')} AS bin,
  CAST(SUBSTR(id_municipio_estabelecimento,1,2) AS INT64) AS uf_cod,
  LEAST((ano*12+mes) - (EXTRACT(YEAR FROM data_internacao)*12 + EXTRACT(MONTH FROM data_internacao)), 3) AS lag_mes,
  COUNT(*) AS internacoes
FROM `basedosdados.br_ms_sih.aihs_reduzidas`
WHERE ano BETWEEN 2015 AND 2019 AND data_internacao BETWEEN DATE '2015-01-01' AND DATE '2019-12-31'
GROUP BY 1,2,3,4
"""
sih_lag = bq(q_lag, "sih_lag_registro", max_gb=15)
print(sih_lag.shape)

# %%
# --- SIM: óbitos por UF de ocorrência × bin × local × grupo de causa × faixa etária
q_sim = f"""
SELECT EXTRACT(YEAR FROM data_obito) AS ano_obito, {BIN('data_obito')} AS bin,
  CAST(SUBSTR(id_municipio_ocorrencia,1,2) AS INT64) AS uf_cod,
  tipo_obito, local_ocorrencia,
  CASE WHEN STARTS_WITH(causa_basica,'I') THEN 'circulatorio'
       WHEN STARTS_WITH(causa_basica,'C') OR REGEXP_CONTAINS(causa_basica, r'^D[0-4]') THEN 'neoplasia'
       WHEN STARTS_WITH(causa_basica,'J') THEN 'respiratorio'
       WHEN REGEXP_CONTAINS(causa_basica, r'^E1[0-4]') THEN 'diabetes'
       WHEN REGEXP_CONTAINS(causa_basica, r'^N1[7-9]') THEN 'renal'
       WHEN STARTS_WITH(causa_basica,'A') OR STARTS_WITH(causa_basica,'B') THEN 'infecciosas'
       WHEN REGEXP_CONTAINS(causa_basica, r'^[VWXY]') THEN 'externas'
       WHEN STARTS_WITH(causa_basica,'R') THEN 'mal_definidas'
       ELSE 'outras' END AS causa_grp,
  CASE WHEN idade IS NULL THEN 'nd' WHEN idade < 15 THEN '0-14' WHEN idade < 40 THEN '15-39'
       WHEN idade < 60 THEN '40-59' ELSE '60+' END AS faixa_etaria,
  COUNT(*) AS obitos
FROM `basedosdados.br_ms_sim.microdados`
WHERE ano BETWEEN 2015 AND 2019 AND data_obito BETWEEN DATE '2015-01-01' AND DATE '2019-12-31'
GROUP BY 1,2,3,4,5,6,7
"""
sim = bq(q_sim, "sim_uf_bin", max_gb=15)
sim = sim.astype({"ano_obito": "int64", "bin": "int64", "uf_cod": "float64", "obitos": "int64"})
print("óbitos sem UF de ocorrência:", int(sim.uf_cod.isna().sum()), int(sim.loc[sim.uf_cod.isna(), "obitos"].sum()))
sim = sim.dropna(subset=["uf_cod"]).astype({"uf_cod": "int64"})
print(sim.shape, sim.obitos.sum())
print(sim.local_ocorrencia.value_counts().to_dict(), sim.tipo_obito.value_counts().to_dict())

# %% [markdown]
# ## 2. Primeiro estágio: o choque existiu?
# **Antes de olhar saúde**, medimos o choque na ANP. A ANP coleta preços de revenda semanalmente (segunda a quinta). Duas medidas por UF:
#
# * **Intensidade de preço (primária, definida após ver a *dispersão* das duas medidas — ver "Desvios")**: $\Delta p_u = 100\,[\ln \bar p_{u}^{\text{bins }20\text{–}21} - \ln \bar p_{u}^{\text{bins }16\text{–}19}]$ da gasolina (preço médio ponderado por nº de cotações). Usamos o escore padronizado $I_u=(\Delta p_u-\overline{\Delta p})/\mathrm{dp}(\Delta p)$.
# * **Intensidade de cobertura (secundária, definida a priori no plano)**: $C_u = 1-\text{postos-dia com cotação no bin 21}/\text{mediana dos bins 16–19}$.

# %%
anp["produto"] = anp["produto"].fillna("TODOS")
def add_bin(df, col):
    d = df[col]; y = d.dt.year
    leap_adj = ((y % 4 == 0) & (d >= pd.to_datetime(y.astype(str) + "-03-01"))).astype(int)
    df["ano"] = y; df["bin"] = np.minimum((d.dt.dayofyear - leap_adj - 1) // 7, 51)
    return df
anp = add_bin(anp, "data_coleta")

postos = (anp[anp.produto == "TODOS"].groupby(["sigla_uf", "ano", "bin"]).n_postos.sum().unstack(["ano", "bin"]))
g = anp[anp.produto == "Gasolina"].copy(); g["w"] = g.preco_medio * g.n_cotacoes
gx = g.groupby(["sigla_uf", "ano", "bin"])[["w", "n_cotacoes"]].sum(); gx["p"] = gx.w / gx.n_cotacoes
preco = gx.p.unstack(["ano", "bin"])

pre = preco[2018][[16, 17, 18, 19]].mean(axis=1); post = preco[2018][[20, 21]].mean(axis=1)
dp = 100 * np.log(post / pre)
cob = 1 - postos[2018][21] / postos[2018][[16, 17, 18, 19]].median(axis=1)
inten = pd.DataFrame({"dp_gasolina": dp.astype(float), "cobertura_queda": cob.astype(float)})
inten["I"] = (inten.dp_gasolina - inten.dp_gasolina.mean()) / inten.dp_gasolina.std()
inten["I_cob"] = (inten.cobertura_queda - inten.cobertura_queda.mean()) / inten.cobertura_queda.std()
print(inten.describe().round(3))
print("corr(dp, cobertura) =", inten.dp_gasolina.corr(inten.cobertura_queda).round(3))
print("DP de dp_gasolina (pp):", inten.dp_gasolina.std().round(3))

# primeiro estágio nacional
nat_postos = postos.sum().unstack(0); nat_postos.index.name = "bin"
nat_price = (gx.w.groupby(["ano", "bin"]).sum() / gx.n_cotacoes.groupby(["ano", "bin"]).sum()).unstack(0)
fs = pd.DataFrame({"postos_2018": nat_postos[2018], "postos_ref_medio": nat_postos[[2016, 2017, 2019]].mean(axis=1),
                   "preco_2018": nat_price[2018], "preco_2017": nat_price[2017], "preco_2019": nat_price[2019]}).loc[12:30]
fs["razao_postos"] = fs.postos_2018 / fs.postos_ref_medio
print(fs.round(3))

# queda diária de cotações e do preço em 2018
dd = anp[(anp.produto == "TODOS") & (anp.data_coleta.between("2018-05-14", "2018-06-08"))].groupby("data_coleta").n_postos.sum()
print(dd)

# %%
fig, ax = plt.subplots(1, 3, figsize=(16, 5.5))
bins = np.arange(12, 31); xlab = [f"{(pd.Timestamp('2018-01-01') + pd.Timedelta(days=7*b)).strftime('%d/%m')}" for b in bins]
ax[0].plot(bins, nat_postos.loc[bins, 2018], "o-", color="firebrick", label="2018")
for yv, c in [(2016, "grey"), (2017, "steelblue"), (2019, "seagreen")]:
    ax[0].plot(bins, nat_postos.loc[bins, yv], "-", color=c, alpha=.7, label=str(yv))
ax[0].set(title="Postos-dia com cotação (Brasil, ANP)", ylabel="postos-dia por semana", xlabel="início do bin de 7 dias (dia/mês)")
ax[1].plot(bins, nat_price.loc[bins, 2018], "o-", color="firebrick", label="2018")
for yv, c in [(2017, "steelblue"), (2019, "seagreen")]:
    ax[1].plot(bins, nat_price.loc[bins, yv], "-", color=c, alpha=.7, label=str(yv))
ax[1].set(title="Preço médio da gasolina (R$/L)", xlabel="início do bin de 7 dias")
o = inten.sort_values("dp_gasolina")
ax[2].barh(o.index, o.dp_gasolina, color="firebrick"); ax[2].tick_params(axis="y", labelsize=8); ax[2].set(title="Intensidade: alta do preço da gasolina (%)", xlabel="Δ ln preço (bins 20–21 vs 16–19), ×100")
for a_ in ax[:2]:
    a_.set_xticks(bins[::2]); a_.set_xticklabels(xlab[::2], rotation=45); a_.axvspan(20, 22, color="orange", alpha=.2); a_.legend(fontsize=8)
savefig("fig_primeiro_estagio.png")

# %% [markdown]
# ## 3. Painel UF × ano × bin e funções de estimação
# Modelo (PPML, `pyfixest.fepois`): $Y_{uyb}$ = contagem na UF $u$, ano $y$, bin $b$ (bins 8–35, ≈ 26/02 a 09/09). Efeitos fixos $\alpha_{u,b}$ (sazonalidade por UF×bin) e $\gamma_{y,b}$ (choques nacionais por ano×bin). A intensidade $I_u$ só interage com dummies de bin **em 2018**; a categoria de referência é $k=-1$ (bin 19) mais todos os bins dos demais anos. Erros agrupados por UF (27 *clusters*) e inferência por randomização (permutação de $I_u$ entre UFs).

# %%
UFS = sorted(UF); BMIN, BMAX = 8, 35
sih["ano"] = sih["ano_int"]; sim["ano"] = sim["ano_obito"]
iz = {u: inten.loc[UF[u], "I"] for u in UFS}; iz_cob = {u: inten.loc[UF[u], "I_cob"] for u in UFS}

def panel(df, ycol, mask=None, offset_col=None):
    d = df if mask is None else df[mask]
    g = d.groupby(["uf_cod", "ano", "bin"])[ycol].sum()
    idx = pd.MultiIndex.from_product([UFS, range(2015, 2020), range(BMIN, BMAX + 1)], names=["uf_cod", "ano", "bin"])
    p = g.reindex(idx, fill_value=0).rename("y").reset_index()
    p["y"] = p["y"].astype(float); p["uf_cod"] = p["uf_cod"].astype(int)
    return p

from dateutil.easter import easter
def _bin_of(d):
    d = pd.Timestamp(d); adj = 1 if (d.year % 4 == 0 and d >= pd.Timestamp(d.year, 3, 1)) else 0
    return min((d.dayofyear - adj - 1) // 7, 51)
# feriados nacionais (fixos e móveis) que caem em dias úteis, por ano × bin: 2018 tem Corpus Christi em 31/05, dentro da greve
def holidays(y):
    e = pd.Timestamp(easter(y))
    fixed = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (12, 25)]
    days = [pd.Timestamp(y, m, d) for m, d in fixed] + [e - pd.Timedelta(days=2), e - pd.Timedelta(days=48), e - pd.Timedelta(days=47), e + pd.Timedelta(days=60)]
    return [d for d in days if d.weekday() < 5]
HOLN = {}
for y in range(2015, 2020):
    for d in holidays(y):
        HOLN[(y, _bin_of(d))] = HOLN.get((y, _bin_of(d)), 0) + 1
print("bins com feriado útil em 2018:", {b: n for (y, b), n in HOLN.items() if y == 2018 and 8 <= b <= 35})
print("Corpus Christi (bin) por ano:", {y: _bin_of(pd.Timestamp(easter(y)) + pd.Timedelta(days=60)) for y in range(2015, 2020)})
HC = " + hol1 + hol2"

def prep(p, year=2018, ev=EVENT_BIN, intens=None):
    p = p.copy()
    hn = np.array([HOLN.get((a, b), 0) for a, b in zip(p.ano, p.bin)])
    p["hol1"] = (hn == 1).astype(float); p["hol2"] = (hn >= 2).astype(float)
    p["I"] = p.uf_cod.map(intens or iz)
    p["kk"] = np.where(p.ano == year, p.bin - ev, -1)
    return p

def add_windows(p):
    p = p.copy(); k = p.kk
    for name, rng in {"wp": range(-5, -1), "wg": range(0, 2), "wr": range(2, 10), "wc": range(0, 10)}.items():
        ind = k.isin(list(rng)).astype(float)
        p[name] = p["I"] * ind; p[name + "_n"] = ind   # _n: efeito médio nacional (sem intensidade)
    return p

FE_DOSE = "uf_cod^bin + ano^bin"; FE_NAT = "uf_cod^bin + uf_cod^ano"
def fit(p, fml, **kw):
    return pf.fepois(fml, p, vcov={"CRV1": "uf_cod"}, **kw)

def es_dose(p, intens_col="I", **kw):
    m = fit(p, f"y ~ i(kk, {intens_col}, ref=-1) | {FE_DOSE}", **kw)
    return tidy_es(m)

def es_nat(p, **kw):
    m = fit(p, f"y ~ i(kk, ref=-1){HC} | {FE_NAT}", **kw)
    return tidy_es(m)

def tidy_es(m):
    t = m.tidy().reset_index()
    t = t[t["Coefficient"].str.contains("kk::")].copy()
    t["k"] = t["Coefficient"].str.extract(r"kk::(-?\d+)")[0].astype(int)
    t = t.sort_values("k").set_index("k")
    t = t.rename(columns={"Estimate": "b", "Std. Error": "se", "Pr(>|t|)": "p"})
    names = list(m._coefnames)
    idx = [i for i, c in enumerate(names) if "kk::" in c and int(re.search(r"kk::(-?\d+)", c).group(1)) <= -2]
    b = m.coef().values[idx]; V = m._vcov[np.ix_(idx, idx)]
    W = float(b @ np.linalg.pinv(V) @ b); q = len(idx); G = len(set(m._data["uf_cod"]))
    t.attrs["pretrend_F"] = W / q; t.attrs["pretrend_p"] = float(1 - stats.f.cdf(W / q, q, G - 1)); t.attrs["pretrend_q"] = q
    return t

def win_dose(p, wins=("wp", "wg", "wr", "wc"), offset=None):
    out = {}
    for w in wins:
        extra = ["wp"] if w in ("wg", "wr", "wc") else []
        terms = {"wp": ["wp", "wg", "wr"], "wc": ["wp", "wc"]}.get(w)
        if w in ("wp", "wg", "wr"):
            if "main" in out: continue
            m = fit(p, f"y ~ wp + wg + wr | {FE_DOSE}", offset=offset); out["main"] = m
        elif w == "wc":
            out["cum"] = fit(p, f"y ~ wp + wc | {FE_DOSE}", offset=offset)
    rows = []
    for key, m in out.items():
        for term in m.coef().index:
            rows.append(dict(term=term, b=m.coef()[term], se=m.se()[term], p=m.pvalue()[term], n=m._N))
    return pd.DataFrame(rows)

def win_nat(p, **kw):
    m1 = fit(p, f"y ~ wp_n + wg_n + wr_n{HC} | {FE_NAT}", **kw); m2 = fit(p, f"y ~ wp_n + wc_n{HC} | {FE_NAT}", **kw)
    rows = []
    for m in (m1, m2):
        for term in m.coef().index:
            rows.append(dict(term=term, b=m.coef()[term], se=m.se()[term], p=m.pvalue()[term], n=m._N))
    r = pd.DataFrame(rows).drop_duplicates("term")
    return r[r.term.isin(["wp_n", "wg_n", "wr_n", "wc_n"])]

def plot_es(ax, t, title, color="firebrick", ylabel="coef. (log pontos)"):
    k = t.index.values; b = t.b.values; se = t.se.values
    k = np.append(k, -1); b = np.append(b, 0.0); se = np.append(se, 0.0); o = np.argsort(k); k, b, se = k[o], b[o], se[o]
    ax.axhline(0, color="k", lw=.8); ax.axvspan(0, 1.99, color="orange", alpha=.2); ax.axvline(23 - 20 - .5 + .5, color="grey", ls=":", lw=1)
    ax.errorbar(k, b, yerr=1.96 * se, fmt="o-", color=color, capsize=2, ms=4, lw=1)
    ax.set(title=title, xlabel="bins relativos ao início da greve (k=0: 21–27/05)", ylabel=ylabel)

# %%
# painéis dos desfechos
P = {}
P["sih_eletivo"] = panel(sih, "internacoes", sih.carater == "eletivo")
P["sih_urgencia"] = panel(sih, "internacoes", sih.carater == "urgencia")
P["sih_total"] = panel(sih, "internacoes")
P["sih_obitos"] = panel(sih, "obitos")
P["sih_obitos_urg"] = panel(sih, "obitos", sih.carater == "urgencia")
P["sih_cirurgia_eletiva"] = panel(sih, "internacoes", (sih.carater == "eletivo") & (sih.grupo_proc == "04"))
P["sih_neoplasia"] = panel(sih, "internacoes", sih.cid_grp == "neoplasia")
P["sih_dialise"] = panel(sih, "internacoes", sih.cid_grp == "dialise")
P["sih_parto_eletivo"] = panel(sih, "internacoes", (sih.cid_grp == "gravidez_parto") & (sih.carater == "eletivo"))
P["sih_circulatorio"] = panel(sih, "internacoes", sih.cid_grp == "circulatorio")
P["sih_respiratorio"] = panel(sih, "internacoes", sih.cid_grp == "respiratorio")
P["sih_externas"] = panel(sih, "internacoes", sih.cid_grp == "externas")
nf = sim.tipo_obito == "nao-fetal"
P["sim_total"] = panel(sim, "obitos", nf)
P["sim_domicilio"] = panel(sim, "obitos", nf & (sim.local_ocorrencia == "domicilio"))
P["sim_hospital"] = panel(sim, "obitos", nf & (sim.local_ocorrencia == "hospital"))
P["sim_via_publica"] = panel(sim, "obitos", nf & (sim.local_ocorrencia == "via publica"))
for c in ["circulatorio", "neoplasia", "respiratorio", "diabetes", "renal", "externas"]:
    P[f"sim_{c}"] = panel(sim, "obitos", nf & (sim.causa_grp == c))
# letalidade hospitalar: óbitos com offset = ln(internações)
adm = P["sih_total"].rename(columns={"y": "adm"})
P["sih_letalidade"] = P["sih_obitos"].merge(adm, on=["uf_cod", "ano", "bin"]); P["sih_letalidade"]["off"] = np.log(P["sih_letalidade"]["adm"].clip(lower=1))
for k_, v_ in P.items():
    print(f"{k_:24s} soma={v_.y.sum():>12,.0f}  zeros={(v_.y==0).mean():.3f}")

# %% [markdown]
# ### 3.1 Série bruta: 2018 contra a média dos demais anos
# Antes dos modelos, a razão entre 2018 e a média de 2015–2017/2019, bin a bin (nacional).

# %%
def raw_ratio(p):
    n = p.groupby(["ano", "bin"]).y.sum().unstack(0)
    return n[2018] / n[[2015, 2016, 2017, 2019]].mean(axis=1)
raw = pd.DataFrame({k: raw_ratio(P[k]) for k in ["sih_eletivo", "sih_urgencia", "sih_obitos", "sim_total", "sim_domicilio"]})
print(raw.loc[16:26].round(3))
fig, ax = plt.subplots(1, 2, figsize=(13, 4))
for c, lab in [("sih_eletivo", "Internações eletivas (SIH)"), ("sih_urgencia", "Internações de urgência (SIH)"), ("sih_obitos", "Óbitos hospitalares (SIH)")]:
    ax[0].plot(raw.index, raw[c], "o-", ms=3, label=lab)
for c, lab in [("sim_total", "Óbitos totais (SIM)"), ("sim_domicilio", "Óbitos em domicílio (SIM)")]:
    ax[1].plot(raw.index, raw[c], "o-", ms=3, label=lab)
for a_ in ax:
    a_.axhline(1, color="k", lw=.8); a_.axvspan(20, 21.99, color="orange", alpha=.25); a_.axvline(23, color="grey", ls=":"); a_.legend(fontsize=8)
    a_.set(xlabel="bin de 7 dias (20 = 21–27/05; 23 = 11–17/06, início da Copa em 14/06)", ylabel="2018 / média dos outros anos")
savefig("fig_serie_bruta.png")

# %% [markdown]
# ## 4. Resultados principais
# Desfechos primários (fixados no plano): internações eletivas e mortalidade hospitalar. Mostramos também urgências e a mortalidade total do SIM. Coeficientes em **log pontos por 1 desvio-padrão (DP) de intensidade** (1 DP ≈ 1,8 p.p. de alta adicional no preço da gasolina), ×100 ≈ variação percentual. A especificação **nacional** (sem intensidade) usa $\alpha_{u,b}+\alpha_{u,y}$ + dummies de feriados móveis; ela mede o efeito médio da greve contra os mesmos bins de outros anos, mas **confunde** greve com tudo o que é específico de 2018.

# %%
PRIM = {"sih_eletivo": "Internações eletivas (SIH)", "sih_urgencia": "Internações de urgência (SIH)",
        "sih_obitos": "Óbitos hospitalares (SIH)", "sih_letalidade": "Letalidade hospitalar (SIH, offset ln internações)",
        "sim_total": "Óbitos totais (SIM)", "sim_domicilio": "Óbitos em domicílio (SIM)"}
OFF = {"sih_letalidade": dict(offset="off")}
ES_D, ES_N, WD, WN = {}, {}, {}, {}
for k in PRIM:
    p = add_windows(prep(P[k])); kw = OFF.get(k, {})
    ES_D[k] = es_dose(p, **kw); ES_N[k] = es_nat(p, **kw)
    WD[k] = win_dose(p, **kw); WN[k] = win_nat(p, **kw)

TERMS = {"wp": "pré (k=−5..−2)", "wg": "greve (k=0,1)", "wr": "recuperação (k=2..9)", "wc": "acumulado (k=0..9)"}
def fmt_tab(W, nat=False):
    rows = []
    for k, d in W.items():
        for _, r in d.iterrows():
            t = r.term.replace("_n", "")
            if t == "wp" and not (rows and rows[-1][0] == PRIM[k] and rows[-1][1] == TERMS["wp"] and False): pass
            rows.append([PRIM[k], TERMS[t], 100 * r.b, 100 * r.se, r.p])
    df = pd.DataFrame(rows, columns=["desfecho", "janela", "coef×100", "ep×100", "p"])
    return df[df.janela != TERMS["wp"]].assign(**{}).reset_index(drop=True), df[df.janela == TERMS["wp"]].drop_duplicates(["desfecho"]).reset_index(drop=True)
tabD, preD = fmt_tab(WD); tabN, preN = fmt_tab(WN)
print("=== Dose-resposta (por 1 DP de intensidade) ==="); print(tabD.round(3).to_string())
print("\nPré (k=-5..-2), dose-resposta:"); print(preD.round(3).to_string())
print("\n=== Efeito nacional médio (2018 vs. outros anos, com feriados móveis) ==="); print(tabN.round(3).to_string())
print("\nPré (k=-5..-2), nacional:"); print(preN.round(3).to_string())
print("\nTeste conjunto de pré-tendências (k=-12..-2):")
for k in PRIM:
    print(f"  {PRIM[k]:55s} dose: F={ES_D[k].attrs['pretrend_F']:.2f} p={ES_D[k].attrs['pretrend_p']:.3f} | nacional: F={ES_N[k].attrs['pretrend_F']:.2f} p={ES_N[k].attrs['pretrend_p']:.3f}")

# %%
fig, axs = plt.subplots(2, 3, figsize=(16, 8), sharex=True)
for ax, k in zip(axs.ravel(), PRIM):
    plot_es(ax, ES_D[k], PRIM[k] + "\n(dose-resposta, por 1 DP)")
plt.suptitle("Event study semanal — efeito por unidade de intensidade do choque (PPML, EP agrupados por UF; IC 95%)", y=1.02)
savefig("fig_event_study_dose.png")
fig, axs = plt.subplots(2, 3, figsize=(16, 8), sharex=True)
for ax, k in zip(axs.ravel(), PRIM):
    plot_es(ax, ES_N[k], PRIM[k] + "\n(efeito nacional médio)", color="navy")
plt.suptitle("Event study semanal — 2018 contra os mesmos bins de 2015–2017 e 2019 (PPML, IC 95%)", y=1.02)
savefig("fig_event_study_nacional.png")

# %% [markdown]
# ## 5. Poder estatístico e efeito mínimo detectável (MDE)
# MDE (80% de poder, bicaudal 5%) $\approx 2{,}8\times$ EP do coeficiente. Para a dose-resposta, é o efeito **por 1 DP** de intensidade (1 DP ≈ 1,8 p.p. de preço); para a especificação nacional, é o efeito médio da greve. Convertemos também em óbitos equivalentes nas duas semanas da greve (média de 2015–2017 e 2019).

# %%
def base_count(k, bins=(20, 21)):
    d = P[k]; d = d[(d.ano != 2018) & d.bin.isin(bins)]
    return d.groupby("ano").y.sum().mean()
rows = []
for k in PRIM:
    wd = WD[k].set_index("term"); wn = WN[k].set_index("term")
    r = dict(desfecho=PRIM[k], mde_dose_pct=100 * (np.exp(2.8 * wd.loc["wg", "se"]) - 1), mde_nac_pct=100 * (np.exp(2.8 * wn.loc["wg_n", "se"]) - 1))
    if k not in ("sih_letalidade",):
        b = base_count(k); r["base_2sem"] = b; r["mde_nac_contagem"] = b * (np.exp(2.8 * wn.loc["wg_n", "se"]) - 1); r["mde_dose_contagem"] = b * (np.exp(2.8 * wd.loc["wg", "se"]) - 1)
    rows.append(r)
MDE = pd.DataFrame(rows); print(MDE.round(2).to_string())

# %% [markdown]
# ## 6. Inferência por randomização (poucos *clusters*)
# Com 27 UFs, os EP agrupados podem ser enviesados para baixo. Permutamos a intensidade entre UFs (sob a hipótese nula forte de que a intensidade medida não prediz o efeito) e comparamos o coeficiente observado com a distribuição das permutações. Também aplicamos a permutação ao teste de pré-tendências (média dos quadrados dos coeficientes $k\le-2$).

# %%
from joblib import Parallel, delayed
IZ_VALS = np.array([iz[u] for u in UFS])

def _ri_win(p0, perm, offset):
    q = p0.copy(); q["I"] = q.uf_cod.map(dict(zip(UFS, perm))); q = add_windows(q)
    m = pf.fepois("y ~ wp + wg + wr | " + FE_DOSE, q, vcov="iid", offset=offset)
    c = m.coef(); return c["wg"], c["wr"]

def _ri_pre(p0, perm, offset):
    q = p0.copy(); q["I"] = q.uf_cod.map(dict(zip(UFS, perm)))
    m = pf.fepois("y ~ i(kk, I, ref=-1) | " + FE_DOSE, q, vcov="iid", offset=offset)
    c = m.coef(); ks = np.array([int(re.search(r"kk::(-?\d+)", n).group(1)) for n in c.index])
    return float(np.mean(c.values[ks <= -2] ** 2))

def ri(k, B=199, seed=7, pre=False):
    rng = np.random.default_rng(seed); off = OFF.get(k, {}).get("offset")
    p0 = prep(P[k]); perms = [rng.permutation(IZ_VALS) for _ in range(B)]
    pw = add_windows(p0)
    if not pre:
        m = pf.fepois("y ~ wp + wg + wr | " + FE_DOSE, pw, vcov="iid", offset=off); c = m.coef()
        res = np.array(Parallel(n_jobs=4)(delayed(_ri_win)(p0, pm, off) for pm in perms))
        return dict(obs_wg=c["wg"], obs_wr=c["wr"], p_wg=(1 + (np.abs(res[:, 0]) >= abs(c["wg"])).sum()) / (B + 1),
                    p_wr=(1 + (np.abs(res[:, 1]) >= abs(c["wr"])).sum()) / (B + 1), draws=res)
    m = pf.fepois("y ~ i(kk, I, ref=-1) | " + FE_DOSE, p0, vcov="iid", offset=off); c = m.coef()
    ks = np.array([int(re.search(r"kk::(-?\d+)", n).group(1)) for n in c.index]); obs = float(np.mean(c.values[ks <= -2] ** 2))
    res = np.array(Parallel(n_jobs=4)(delayed(_ri_pre)(p0, pm, off) for pm in perms))
    return dict(obs=obs, p=(1 + (res >= obs).sum()) / (B + 1))

t0 = time.time(); RI = {}
for k in ["sih_eletivo", "sih_urgencia", "sih_obitos", "sih_letalidade", "sim_total", "sim_domicilio"]:
    RI[k] = ri(k)
    print(f"{PRIM[k]:55s} wg={100*RI[k]['obs_wg']:.2f}  p_RI(wg)={RI[k]['p_wg']:.3f} | wr={100*RI[k]['obs_wr']:.2f} p_RI(wr)={RI[k]['p_wr']:.3f}   [{time.time()-t0:.0f}s]")

# %%
t0 = time.time(); RIPRE = {}
for k in ["sih_eletivo", "sih_urgencia", "sih_obitos", "sim_total"]:
    RIPRE[k] = ri(k, B=149, pre=True)
    print(f"Pré-tendência (RI) {PRIM[k]:40s} estat={RIPRE[k]['obs']*1e4:.2f}e-4  p_RI={RIPRE[k]['p']:.3f}  [{time.time()-t0:.0f}s]")

fig, axs = plt.subplots(1, 3, figsize=(15, 3.8))
for ax, k in zip(axs, ["sih_eletivo", "sih_obitos", "sim_total"]):
    ax.hist(100 * RI[k]["draws"][:, 0], bins=30, color="lightgrey", edgecolor="grey")
    ax.axvline(100 * RI[k]["obs_wg"], color="firebrick", lw=2, label=f"observado (p_RI = {RI[k]['p_wg']:.2f})")
    ax.set(title=PRIM[k], xlabel="coef. da janela da greve ×100 (permutações de $I_u$)"); ax.legend(fontsize=8)
savefig("fig_randomizacao.png")

# %% [markdown]
# ## 7. Placebos
# **(a) Anos placebo**: repetimos a estimação tratando 2015, 2016, 2017 ou 2019 como "ano da greve" (2018 excluído da amostra), com a mesma intensidade por UF. **(b) Datas placebo em 2018**: deslocamos a janela de dois bins ao longo de 2018 (especificação nacional, sem os bins 20–21). **(c) UFs de baixa × alta intensidade**.

# %%
PLK = ["sih_eletivo", "sih_urgencia", "sih_obitos", "sim_total", "sim_domicilio"]
PLY = []
for k in PLK:
    for y in [2015, 2016, 2017, 2019]:
        d = P[k][P[k].ano != 2018]; p = add_windows(prep(d, year=y))
        wd = win_dose(p).set_index("term"); wn = win_nat(p).set_index("term")
        PLY.append(dict(k=k, ano=y, dose_wg=wd.loc["wg", "b"], dose_se=wd.loc["wg", "se"], nat_wg=wn.loc["wg_n", "b"], nat_se=wn.loc["wg_n", "se"]))
    wd = WD[k].set_index("term"); wn = WN[k].set_index("term")
    PLY.append(dict(k=k, ano=2018, dose_wg=wd.loc["wg", "b"], dose_se=wd.loc["wg", "se"], nat_wg=wn.loc["wg_n", "b"], nat_se=wn.loc["wg_n", "se"]))
PLY = pd.DataFrame(PLY)
print((PLY.assign(**{c: 100 * PLY[c] for c in ["dose_wg", "dose_se", "nat_wg", "nat_se"]}).round(2)).to_string())

# %%
def cal_placebo(k, evs=range(10, 33)):
    d = prep(P[k]); rows = []
    d = d[~((d.ano == 2018) & d.bin.isin([20, 21]))]
    for ev in evs:
        if ev in (18, 19, 20, 21): continue
        d = d.copy(); d["w"] = ((d.ano == 2018) & d.bin.isin([ev, ev + 1])).astype(float)
        m = fit(d, f"y ~ w{HC} | {FE_NAT}"); rows.append(dict(ev=ev, b=m.coef()["w"], se=m.se()["w"]))
    return pd.DataFrame(rows)
CAL = {k: cal_placebo(k) for k in ["sih_eletivo", "sih_urgencia", "sih_obitos", "sim_total"]}
fig, axs = plt.subplots(1, 4, figsize=(17, 3.8), sharex=True)
for ax, k in zip(axs, CAL):
    c = CAL[k]; ax.errorbar(c.ev, c.b, yerr=1.96 * c.se, fmt="o", color="grey", ms=4, capsize=2)
    wn = WN[k].set_index("term").loc["wg_n"]; ax.errorbar([20], [wn.b], yerr=[1.96 * wn.se], fmt="D", color="firebrick", ms=7, capsize=3, label="greve (bins 20–21)")
    ax.axhline(0, color="k", lw=.8); ax.set(title=PRIM[k], xlabel="bin inicial da janela de 2 bins"); ax.legend(fontsize=8)
axs[0].set_ylabel("coef. (log pontos)")
savefig("fig_placebo_datas.png")
for k, c in CAL.items():
    wn = WN[k].set_index("term").loc["wg_n"]
    print(f"{PRIM[k]:35s} greve={100*wn.b:7.2f}  placebos: média={100*c.b.mean():6.2f} dp={100*c.b.std():5.2f}  rank |b|: {(c.b.abs() >= abs(wn.b)).sum()+1}/{len(c)+1}")

# %%
fig, axs = plt.subplots(1, 4, figsize=(17, 3.8), sharey=False)
for ax, k in zip(axs, PLK[:4]):
    d = PLY[PLY.k == k].sort_values("ano"); x = np.arange(len(d))
    ax.errorbar(x - .1, 100 * d.nat_wg, yerr=196 * d.nat_se, fmt="o", color="navy", capsize=2, label="nacional (média)")
    ax.errorbar(x + .1, 100 * d.dose_wg, yerr=196 * d.dose_se, fmt="s", color="firebrick", capsize=2, label="dose-resposta (por 1 DP)")
    ax.axhline(0, color="k", lw=.8); ax.set_xticks(x); ax.set_xticklabels(d.ano.astype(str)); ax.set(title=PRIM[k], xlabel="ano tratado como 'greve' (2018 = real)", ylabel="coef. ×100"); ax.legend(fontsize=7)
savefig("fig_placebo_anos.png")

# (c) baixa × alta intensidade: efeito nacional (média) dentro de cada metade
med = np.median(IZ_VALS); LOW = [u for u in UFS if iz[u] <= med]; HIGH = [u for u in UFS if iz[u] > med]
rows = []
for k in ["sih_eletivo", "sih_urgencia", "sih_obitos", "sim_total", "sim_domicilio"]:
    for lab, grp in [("baixa intensidade", LOW), ("alta intensidade", HIGH)]:
        p = add_windows(prep(P[k][P[k].uf_cod.isin(grp)])); w = win_nat(p).set_index("term").loc["wg_n"]
        rows.append(dict(desfecho=PRIM[k], grupo=lab, n_ufs=len(grp), coef=100 * w.b, ep=100 * w.se, p=w.p))
HL = pd.DataFrame(rows); print(HL.round(3).to_string())

# %% [markdown]
# ## 8. Heterogeneidade (caráter × faixa etária × tipo de estabelecimento) e desfechos secundários

# %%
STR = [("faixa_etaria", v) for v in ["0-14", "15-39", "40-59", "60+"]] + [("tipo_estab", v) for v in ["publico", "privado", "sem_fins_lucrativos"]]
rows = []
for yname, ycol, extra in [("Eletivas", "internacoes", sih.carater == "eletivo"), ("Urgência", "internacoes", sih.carater == "urgencia"), ("Óbitos hospitalares", "obitos", sih.carater.notna())]:
    for col, v in STR:
        p = add_windows(prep(panel(sih, ycol, extra & (sih[col] == v))))
        if p.y.sum() < 500: continue
        wd = win_dose(p).set_index("term"); wn = win_nat(p).set_index("term")
        rows.append(dict(desfecho=yname, estrato=f"{col}={v}", total=p.y.sum(), dose_greve=100 * wd.loc["wg", "b"], dose_ep=100 * wd.loc["wg", "se"], dose_p=wd.loc["wg", "p"],
                         dose_recup=100 * wd.loc["wr", "b"], nac_greve=100 * wn.loc["wg_n", "b"], nac_ep=100 * wn.loc["wg_n", "se"], nac_p=wn.loc["wg_n", "p"]))
HET = pd.DataFrame(rows); print(HET.round(3).to_string())

fig, axs = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
for ax, (yname, g) in zip(axs, HET.groupby("desfecho", sort=False)):
    y = np.arange(len(g))
    ax.errorbar(g.nac_greve, y + .15, xerr=1.96 * g.nac_ep, fmt="o", color="navy", capsize=2, label="nacional (média)")
    ax.errorbar(g.dose_greve, y - .15, xerr=1.96 * g.dose_ep, fmt="s", color="firebrick", capsize=2, label="dose-resposta (por 1 DP)")
    ax.axvline(0, color="k", lw=.8); ax.set_yticks(y); ax.set_yticklabels(g.estrato); ax.set(title=yname, xlabel="coef. da janela da greve ×100"); ax.legend(fontsize=7)
savefig("fig_heterogeneidade.png")

# %%
SEC = {"sih_cirurgia_eletiva": "Cirurgias eletivas (SIH)", "sih_neoplasia": "Internações por neoplasias (SIH)", "sih_dialise": "Internações N18/Z49 (SIH)",
       "sih_parto_eletivo": "Partos eletivos (SIH, O*)", "sih_circulatorio": "Internações circulatórias (SIH)", "sih_respiratorio": "Internações respiratórias (SIH)",
       "sih_externas": "Internações por causas externas (SIH)", "sim_hospital": "Óbitos em hospital (SIM)", "sim_via_publica": "Óbitos em via pública (SIM)",
       "sim_circulatorio": "Óbitos circulatórios (SIM)", "sim_neoplasia": "Óbitos por neoplasias (SIM)", "sim_respiratorio": "Óbitos respiratórios (SIM)",
       "sim_diabetes": "Óbitos por diabetes (SIM)", "sim_renal": "Óbitos renais N17–N19 (SIM)", "sim_externas": "Óbitos por causas externas (SIM)"}
def bh(p):
    p = np.asarray(p); n = len(p); o = np.argsort(p); q = np.empty(n); prev = 1.0
    for i, j in enumerate(o[::-1]):
        rank = n - i; prev = min(prev, p[j] * n / rank); q[j] = prev
    return q
rows = []
for k, lab in SEC.items():
    p = add_windows(prep(P[k])); wd = win_dose(p).set_index("term"); wn = win_nat(p).set_index("term")
    rows.append(dict(desfecho=lab, total=P[k].y.sum(), dose_greve=100 * wd.loc["wg", "b"], dose_ep=100 * wd.loc["wg", "se"], dose_p=wd.loc["wg", "p"],
                     dose_recup=100 * wd.loc["wr", "b"], dose_recup_p=wd.loc["wr", "p"], nac_greve=100 * wn.loc["wg_n", "b"], nac_ep=100 * wn.loc["wg_n", "se"], nac_p=wn.loc["wg_n", "p"]))
SECT = pd.DataFrame(rows); SECT["dose_q_BH"] = bh(SECT.dose_p); SECT["nac_q_BH"] = bh(SECT.nac_p)
print(SECT.round(3).to_string())

# %% [markdown]
# ## 9. Atrasos de registro no SIH e outras robustezas

# %%
lag = sih_lag.astype({"ano_int": "int64", "bin": "int64", "uf_cod": "int64", "lag_mes": "int64", "internacoes": "int64"})
sh = lag.assign(l0=lag.internacoes * (lag.lag_mes == 0)).groupby(["ano_int", "bin"])[["l0", "internacoes"]].sum()
sh = (sh.l0 / sh.internacoes).unstack(0).loc[8:35]
print(sh.loc[16:26].round(3))
fig, ax = plt.subplots(figsize=(8, 4))
ax.plot(sh.index, sh[2018], "o-", color="firebrick", label="2018")
ax.plot(sh.index, sh[[2015, 2016, 2017, 2019]].mean(axis=1), "-", color="grey", label="média 2015–17 e 2019")
ax.axvspan(20, 21.99, color="orange", alpha=.25); ax.set(xlabel="bin de 7 dias", ylabel="% das AIH registradas na competência da internação", title="Atraso de registro no SIH"); ax.legend()
savefig("fig_atraso_registro.png")

# %%
rows = []
for k in ["sih_eletivo", "sih_urgencia", "sih_obitos", "sim_total", "sim_domicilio"]:
    base = WD[k].set_index("term").loc["wg"]
    pc = add_windows(prep(P[k], intens=iz_cob)); wc_ = win_dose(pc).set_index("term").loc["wg"]
    loo = []
    for u in UFS:
        p = add_windows(prep(P[k][P[k].uf_cod != u])); loo.append(win_dose(p).set_index("term").loc["wg", "b"])
    rows.append(dict(desfecho=PRIM[k], base=100 * base.b, base_ep=100 * base.se, cobertura=100 * wc_.b, cobertura_ep=100 * wc_.se, cobertura_p=wc_.p,
                     loo_min=100 * min(loo), loo_max=100 * max(loo)))
ROB = pd.DataFrame(rows); print(ROB.round(3).to_string())

# %% [markdown]
# ## 10. Síntese numérica salva e custo do BigQuery

# %%
out = {"intensidade_por_UF": inten.round(4).to_dict(), "mde": MDE.round(3).to_dict("records"),
       "dose": tabD.round(4).to_dict("records"), "nacional": tabN.round(4).to_dict("records")}
(DATA / "resumo_resultados.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print(pd.read_csv(COST_LOG, header=None, names=["extrato", "job_id", "teto_gb", "linhas"]))
print("Tamanho dos extratos (MB):", {p.name: round(p.stat().st_size / 1e6, 2) for p in DATA.glob("*.parquet")})
