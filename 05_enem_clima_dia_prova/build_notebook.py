"""Gera notebook.ipynb (projeto 05). Uso: python build_notebook.py && jupyter nbconvert --execute ..."""
import nbformat as nbf

cells = []


def md(s):
    cells.append(nbf.v4.new_markdown_cell(s.strip("\n")))


def code(s):
    cells.append(nbf.v4.new_code_cell(s.strip("\n")))


md(r'''
# 05. ENEM: chuva e calor no dia da prova

**Pergunta.** O clima nos dois dias do ENEM altera o comparecimento e a nota, e isso penaliza mais os alunos de escola pública?

**Identificação.** As datas do exame variam entre edições (outubro a dezembro) e o tempo de cada dia é, condicional ao município e à edição, aproximadamente aleatório:
$$Y_{mtd} = \beta_1\,\text{Chuva}_{mtd} + \beta_2\,\text{Calor}_{mtd} + \mu_m + \delta_{td} + X_{mt}'\gamma + \varepsilon_{mtd}$$
com $m$ = município da prova, $t$ = edição, $d$ = dia (1 ou 2). Estimação ponderada pelo número de inscritos, erros agrupados por município.

Este notebook: (1) codifica e documenta as datas das provas; (2) baixa o clima do INMET nas janelas das provas; (3) associa município → estação mais próxima (< 50 km); (4) estima presença e nota; (5) heterogeneidade; (6) testes de validade, placebos, limites de Lee e MDE.
''')

code(r'''
import sys
import time
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import pyfixest as pf
from scipy import stats
from sklearn.neighbors import BallTree

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)
pd.set_option("display.float_format", "{:.4f}".format)

PROJECT_DIR = Path.cwd()
IMAGES = PROJECT_DIR / "images"
IMAGES.mkdir(exist_ok=True)
sys.path.insert(0, str(PROJECT_DIR.parents[0]))
import common.bq as _bq

# Para br_inmet_bdmep.microdados o dry-run do BigQuery devolve None (bytes não estimados). Neste caso
# o helper seguiria com erro; usamos estimativa 0 e deixamos o TETO REAL (maximum_bytes_billed = max_gb)
# do helper impedir qualquer cobrança acima do limite.
_dry_orig = _bq.dry_run_gb


def _dry_seguro(sql):
    try:
        return _dry_orig(sql)
    except TypeError:
        return 0.0


_bq.dry_run_gb = _dry_seguro
from common.bq import query_df

SEED = 20260412
rng = np.random.default_rng(SEED)
plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})


def enc(df, cols):
    """pyfixest exige colunas de EF/cluster numéricas ou categóricas, não object."""
    d = df.copy()
    for c in cols:
        if d[c].dtype == object:
            d[c] = pd.factorize(d[c])[0]
    return d


def save(fig, name):
    fig.savefig(IMAGES / name, dpi=150)
    plt.show()
''')

md(r'''
## 1. Datas das provas (codificadas à mão, com fonte)

A base do ENEM não traz a data da prova. As datas abaixo foram lidas em fontes primárias do INEP (editais publicados em `download.inep.gov.br`, página "Histórico do Enem" em gov.br/inep, e página de legislação do Enem 2022). Coluna `status`:

* `confirmado (edital)`: data lida no próprio edital do INEP (PDF baixado e inspecionado);
* `confirmado (INEP-histórico)`: data na página institucional "Histórico" do INEP (para 2009, 2011, 2012, 2013 há também edital que confirma pelo menos o 1º ou 2º dia);
* `parcial`: um dos dias confirmado em fonte primária e o outro inferido pelo formato de "dois domingos consecutivos" (2022).

**Excluídas da análise principal:** 2020 e 2021 (pandemia; a aplicação foi espalhada em janeiro–fevereiro de 2021, janeiro de 2022 e reaplicações, e a base não distingue impresso/digital/reaplicação) e 1998–2008 (um único dia de prova e sem o campo de presença por dia).
Nota: a página "Histórico" do INEP informa 2010 como "6 e 7 de dezembro", mas o **edital do Enem 2010** diz "nos dias 6 e 7 de novembro de 2010", e prevalece o edital.
''')

code(r'''
datas = pd.DataFrame([
    # ano, dia1, dia2, status, fonte
    (2009, "2009-12-05", "2009-12-06", "confirmado (INEP-histórico)", "gov.br/inep Histórico do Enem: aplicado em 5 e 6 de dezembro (vazamento da prova de outubro)"),
    (2010, "2010-11-06", "2010-11-07", "confirmado (edital)", "Edital Enem 2010 (atualizado 08/10/2010), item 6.1-6.2: 6 e 7/11/2010; 13h-17h30 (sáb.) e 13h-18h30 (dom.)"),
    (2011, "2011-10-22", "2011-10-23", "confirmado (edital)", "Edital nº 7/2011, item 1.1.2: 22 e 23 de outubro de 2011, início 13h"),
    (2012, "2012-11-03", "2012-11-04", "confirmado (edital)", "Edital Enem 2012, item 1.2.2: 3 e 4 de novembro de 2012, início 13h"),
    (2013, "2013-10-26", "2013-10-27", "confirmado (edital)", "Edital Enem 2013 (item 2.5 cita 26/10/2013 como 1º dia); Histórico INEP: 26 e 27 de outubro"),
    (2014, "2014-11-08", "2014-11-09", "confirmado (edital)", "Edital Enem 2014, item 1.2: 8 e 9 de novembro, início 13h"),
    (2015, "2015-10-24", "2015-10-25", "confirmado (edital)", "Edital Enem 2015: aplicação 24 e 25 de outubro"),
    (2016, "2016-11-05", "2016-11-06", "confirmado (edital)", "Edital Enem 2016: aplicação 5 e 6 de novembro (reaplicação de dezembro não verificada)"),
    (2017, "2017-11-05", "2017-11-12", "confirmado (edital)", "Edital Enem 2017: 05 e 12/11/2017; portões 12h-13h, início 13h30"),
    (2018, "2018-11-04", "2018-11-11", "confirmado (edital)", "Edital Enem 2018: 4/11 e 11/11/2018; início 13h30, término 19h (1º dia) e 18h30 (2º)"),
    (2019, "2019-11-03", "2019-11-10", "confirmado (edital)", "Edital Enem 2019: 3 e 10/11/2019; portões 12h-13h"),
    (2022, "2022-11-13", "2022-11-20", "parcial", "gov.br/inep legislação Enem 2022 (Edital nº 98/2022) cita 20/11/2022 como 2º dia; 13/11 inferido (domingos consecutivos)"),
    (2023, "2023-11-05", "2023-11-12", "confirmado (edital)", "Edital nº 30/2023: aplicação 5 e 12/11/2023"),
], columns=["ano", "dia1", "dia2", "status", "fonte"])
datas["dia1"] = pd.to_datetime(datas["dia1"])
datas["dia2"] = pd.to_datetime(datas["dia2"])
datas["dow1"] = datas["dia1"].dt.day_name()
datas["dow2"] = datas["dia2"].dt.day_name()

tz = ZoneInfo("America/Sao_Paulo")


def offset_brasilia(d):
    """Horas a subtrair do UTC para obter o 'horário oficial de Brasília' (inclui horário de verão) ao meio-dia local."""
    return -datetime(d.year, d.month, d.day, 15, tzinfo=ZoneInfo("UTC")).astimezone(tz).utcoffset().total_seconds() / 3600


datas["off_d1"] = datas["dia1"].map(offset_brasilia)  # 3 = UTC-3, 2 = UTC-2 (horário de verão)
datas["off_d2"] = datas["dia2"].map(offset_brasilia)
datas[["ano", "dia1", "dow1", "dia2", "dow2", "off_d1", "off_d2", "status"]]
''')

code(r'''
# Dados sobre os dias: formato longo (edição × dia) e datas placebo (mesmo dia da semana, 1 a 4 semanas antes)
longo = []
for _, r in datas.iterrows():
    for d, col in [(1, "dia1"), (2, "dia2")]:
        longo.append(dict(ano=r["ano"], dia=d, data=r[col], off=offset_brasilia(r[col])))
longo = pd.DataFrame(longo)
PLACEBO_OFFS = [7, 14, 21, 28]
linhas = []
for _, r in longo.iterrows():
    linhas.append(dict(ano=r["ano"], dia=r["dia"], lag=0, data=r["data"], off=r["off"]))
    for k in PLACEBO_OFFS:
        dd = r["data"] - timedelta(days=k)
        linhas.append(dict(ano=r["ano"], dia=r["dia"], lag=k, data=dd, off=offset_brasilia(dd)))
calend = pd.DataFrame(linhas)
print(len(calend), "pares (edição, dia, defasagem);", calend["data"].nunique(), "datas distintas")
print(calend.groupby("lag").off.value_counts().unstack())
''')

md(r'''
## 2. Clima: INMET horário (Base dos Dados)

Janela de exposição: **12h00–19h00 no horário oficial de Brasília** (cobre abertura dos portões às 12h e o fim da prova; os editais fixam abertura 12h, fechamento 13h, início 13h–13h30 e término 17h30–19h conforme o dia/edição). O exame sempre usa o horário de Brasília, inclusive no horário de verão (UTC−2), e o INMET grava em **UTC** (verificado: temperatura máxima às 17–18 UTC, mínima às 8–9 UTC). Convertemos cada data com `America/Sao_Paulo`.
A precipitação do INMET na hora $H$ é o acumulado da hora anterior; usamos as observações das 13h às 19h de Brasília (7 observações), que cobrem 12h–19h de chuva. Exigimos ≥ 6 de 7 observações válidas e reescalamos para 7.

Só baixamos horas 14–22 UTC das datas de interesse (provas + placebos): o extrato é pequeno.
''')

code(r'''
datas_sql = ", ".join(f"DATE '{d:%Y-%m-%d}'" for d in sorted(calend["data"].unique()))
anos_sql = ", ".join(str(a) for a in sorted(calend["ano"].unique()))
q_inmet = f"""
SELECT data, EXTRACT(HOUR FROM hora) AS hr, id_estacao, precipitacao_total AS precip, temperatura_bulbo_hora AS temp
FROM `basedosdados.br_inmet_bdmep.microdados`
WHERE ano IN ({anos_sql})
  AND data IN ({datas_sql})
  AND EXTRACT(HOUR FROM hora) BETWEEN 14 AND 22
"""
inmet = query_df(q_inmet, "inmet_janelas", PROJECT_DIR, max_gb=8)
inmet["data"] = pd.to_datetime(inmet["data"])
print(inmet.shape, inmet["id_estacao"].nunique(), "estações")
print("duplicatas (estação,data,hora):", inmet.duplicated(["id_estacao", "data", "hr"]).sum())
inmet.describe()
''')

code(r'''
inmet = inmet.drop_duplicates(["id_estacao", "data", "hr"]).merge(calend[["data", "off"]].drop_duplicates(), on="data")
inmet["hbsb"] = inmet["hr"] - inmet["off"]  # hora de Brasília
w = inmet[inmet["hbsb"].between(13, 19)].copy()
w["valid_p"] = w["precip"].notna() & (w["precip"] >= 0)
w["valid_t"] = w["temp"].notna() & w["temp"].between(-5, 50)
w["gh30"] = np.where(w["valid_t"], np.maximum(w["temp"] - 30, 0), np.nan)
w["precip"] = np.where(w["valid_p"], w["precip"], np.nan)
w["temp"] = np.where(w["valid_t"], w["temp"], np.nan)
g = w.groupby(["id_estacao", "data"]).agg(n_p=("precip", "count"), n_t=("temp", "count"), rain=("precip", "sum"),
                                          gh=("gh30", "sum"), tmean=("temp", "mean"), tmax=("temp", "max"),
                                          rain_max_h=("precip", "max")).reset_index()
g["rain"] = np.where(g["n_p"] >= 6, g["rain"] * 7 / g["n_p"], np.nan)
g["gh"] = np.where(g["n_t"] >= 6, g["gh"] * 7 / g["n_t"], np.nan)
g.loc[g["n_t"] < 6, ["tmean", "tmax"]] = np.nan
est_dia = g.dropna(subset=["rain", "gh"]).copy()
print("estação-dia com dados válidos:", len(est_dia), "de", len(g))
print(est_dia[["rain", "gh", "tmean", "tmax"]].describe().T)
''')

md(r'''
## 3. Município da prova → estação mais próxima (< 50 km)

Coordenadas: centroides de `br_bd_diretorios_brasil.municipio`; estações: `br_inmet_bdmep.estacao`. Para cada município e cada data usamos a estação **mais próxima com dados válidos naquele dia**, a menos de 50 km (haversine). Como sensibilidade: (i) raio de 25 km; (ii) estação fixa (a mais próxima do cadastro, sem exigir dados no dia).
''')

code(r'''
cel = pd.read_parquet(PROJECT_DIR / "data" / "enem_celulas.parquet")
for c in ["n_insc", "p1", "p2", "pb", "n_fem", "n_ate18", "n_nota", "n_red"]:
    cel[c] = cel[c].astype("int64")
cel["mun"] = cel["mun"].astype(str)
mun = pd.read_parquet(PROJECT_DIR / "data" / "municipios.parquet")
mun["id_municipio"] = mun["id_municipio"].astype(str)
est = pd.read_parquet(PROJECT_DIR / "data" / "estacoes.parquet").dropna(subset=["lat", "lon"])
print("células mun×edição×grupo:", len(cel), "| municípios com prova:", cel["mun"].nunique(), "| estações cadastradas:", len(est))

muns = mun[mun["id_municipio"].isin(cel["mun"].unique())].reset_index(drop=True)
R = 6371.0088


def nearest(muns_df, est_df, max_km):
    tree = BallTree(np.radians(est_df[["lat", "lon"]].values), metric="haversine")
    d, i = tree.query(np.radians(muns_df[["lat", "lon"]].values), k=1)
    return d[:, 0] * R, est_df["id_estacao"].values[i[:, 0]]


# (a) cobertura estática: estação mais próxima do cadastro
muns["dist_fixa"], muns["est_fixa"] = nearest(muns, est, 50)
# (b) por data: estação mais próxima com dados válidos
pares = []
for dt, sub in est_dia.groupby("data"):
    e = est[est["id_estacao"].isin(sub["id_estacao"])].reset_index(drop=True)
    dist, ide = nearest(muns, e, 50)
    pares.append(pd.DataFrame({"mun": muns["id_municipio"], "data": dt, "dist": dist, "id_estacao": ide}))
pares = pd.concat(pares, ignore_index=True)
print(pares.shape)
pares.groupby("data").size().describe()
''')

code(r'''
clima = pares.merge(est_dia, on=["id_estacao", "data"])
clima["ok50"] = clima["dist"] < 50
clima["ok25"] = clima["dist"] < 25
# clima da estação FIXA (mais próxima do cadastro), se tiver dados na data
fix = muns[["id_municipio", "est_fixa", "dist_fixa"]].rename(columns={"id_municipio": "mun", "est_fixa": "id_estacao"})
clima_fixa = fix.merge(est_dia, on="id_estacao")
clima_fixa["ok50"] = clima_fixa["dist_fixa"] < 50
clima_fixa = clima_fixa.rename(columns={"dist_fixa": "dist"})
print("pares mun-data com estação < 50 km (dados válidos):", clima["ok50"].sum(), "| < 25 km:", clima["ok25"].sum())
print("pares com estação fixa < 50 km e dados:", clima_fixa["ok50"].sum())
''')

md(r'''
## 4. Painel município × edição × dia

Para cada município e edição: inscritos (excl. treineiros), presentes no dia 1 (Ciências Humanas, presente nas duas configurações do exame) e no dia 2 (Matemática), e presença nos dois dias. *Treineiros:* excluídos pelo indicador oficial (2015–2022); para 2009–2014 e 2023, em que o indicador é nulo, excluímos quem declara "concluirei o ensino médio após o ano da prova" (proxy; ver artigo). Eliminados (presença = 2) saem do denominador.
Grupo de escola: privada/pública a partir da dependência administrativa (quando preenchida) ou do `tipo_escola`; `nd` = sem informação (maioria dos inscritos, em especial 2012–2014).
''')

code(r'''
# níveis: município×edição (todos os grupos) e município×grupo×edição
def painel_longo(df, chaves):
    base = df.groupby(chaves, as_index=False)[["n_insc", "p1", "p2", "pb", "n_fem", "n_ate18"]].sum()
    out = []
    for d, p in [(1, "p1"), (2, "p2")]:
        t = base.copy()
        t["dia"] = d
        t["pres"] = 100 * t[p] / t["n_insc"]
        out.append(t)
    return pd.concat(out, ignore_index=True)


pm = painel_longo(cel, ["ano", "mun"])
pm["pfem"] = 100 * pm["n_fem"] / pm["n_insc"]
pm["pjov"] = 100 * pm["n_ate18"] / pm["n_insc"]
pg = painel_longo(cel, ["ano", "mun", "grupo"])
pg["pfem"] = 100 * pg["n_fem"] / pg["n_insc"]
pg["pjov"] = 100 * pg["n_ate18"] / pg["n_insc"]
dd = longo[["ano", "dia", "data"]]
pm = pm.merge(dd, on=["ano", "dia"])
pg = pg.merge(dd, on=["ano", "dia"])


def junta_clima(p, cl, raio="ok50"):
    c = cl[cl[raio]][["mun", "data", "rain", "gh", "tmean", "tmax", "rain_max_h", "dist", "id_estacao"]]
    return p.merge(c, on=["mun", "data"], how="inner")


pmc = junta_clima(pm, clima)
pgc = junta_clima(pg, clima)
for p in (pmc, pgc):
    p["rain10"] = p["rain"] / 10
    p["gh10"] = p["gh"] / 10
    p["forte"] = (p["rain"] >= 10).astype(float)
    p["algum"] = (p["rain"] >= 1).astype(float)
    p["ed_dia"] = p["ano"].astype(str) + "_" + p["dia"].astype(str)
    p["uf"] = p["mun"].str[:2]
    p["uf_ed_dia"] = p["uf"] + "_" + p["ed_dia"]
regiao = {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"}
for p in (pmc, pgc):
    p["regiao"] = p["mun"].str[0].map(regiao)
pgc["mun_grupo"] = pgc["mun"] + "_" + pgc["grupo"]
pgc["grupo_ed_dia"] = pgc["grupo"] + "_" + pgc["ed_dia"]
print("painel município×edição×dia com clima:", pmc.shape, "| municípios:", pmc["mun"].nunique())
print("painel município×grupo×edição×dia com clima:", pgc.shape)
pmc.head()
''')

code(r'''
# Cobertura: participantes (inscritos) em municípios com estação < 50 km e dados no dia
tot = pm[pm["dia"] == 1].groupby("ano")["n_insc"].sum().rename("inscritos")
cob_est = muns[muns["dist_fixa"] < 50]["id_municipio"]
cob_fixa = pm[(pm["dia"] == 1) & pm["mun"].isin(cob_est)].groupby("ano")["n_insc"].sum().rename("insc_est50_cadastro")
cob = pmc[pmc["dia"] == 1].groupby("ano")["n_insc"].sum().rename("insc_com_dados")
nm = pmc[pmc["dia"] == 1].groupby("ano")["mun"].nunique().rename("n_mun_cobertos")
nm_t = pm[pm["dia"] == 1].groupby("ano")["mun"].nunique().rename("n_mun_total")
cobertura = pd.concat([tot, cob_fixa, cob, nm_t, nm], axis=1)
cobertura["cob_participantes_%"] = 100 * cobertura["insc_com_dados"] / cobertura["inscritos"]
cobertura["cob_municipios_%"] = 100 * cobertura["n_mun_cobertos"] / cobertura["n_mun_total"]
cobertura.loc["Total"] = [tot.sum(), cob_fixa.sum(), cob.sum(), np.nan, np.nan, 100 * cob.sum() / tot.sum(), np.nan]
cobertura
''')

code(r'''
# Mapa de cobertura (contextily com retry)
import geopandas as gpd
import contextily as cx

m_map = muns.merge(pm[pm["dia"] == 1].groupby("mun")["n_insc"].sum().rename("insc").reset_index(), left_on="id_municipio", right_on="mun")
m_map["coberto"] = m_map["dist_fixa"] < 50
gm = gpd.GeoDataFrame(m_map, geometry=gpd.points_from_xy(m_map["lon"], m_map["lat"]), crs=4326).to_crs(3857)
ge = gpd.GeoDataFrame(est, geometry=gpd.points_from_xy(est["lon"], est["lat"]), crs=4326).to_crs(3857)
fig, ax = plt.subplots(figsize=(8, 8.5))
gm[~gm["coberto"]].plot(ax=ax, color="#b2182b", markersize=6, alpha=0.5, label="Município da prova sem estação a < 50 km")
gm[gm["coberto"]].plot(ax=ax, color="#2166ac", markersize=6, alpha=0.5, label="Município da prova com estação a < 50 km")
ge.plot(ax=ax, color="black", marker="^", markersize=10, label="Estação INMET")
ok = False
for tentativa in range(3):
    try:
        cx.add_basemap(ax, source=cx.providers.Esri.WorldGrayCanvas, zoom=5)
        ok = True
        break
    except Exception as e:
        print("retry basemap", tentativa, type(e).__name__)
        time.sleep(2)
ax.set_axis_off()
ax.legend(loc="lower left", fontsize=8, frameon=True)
ax.set_title("Cobertura do clima: municípios de prova do ENEM e estações INMET")
save(fig, "fig_01_mapa_cobertura.png")
print("basemap ok:", ok)
print(f"municípios com estação a < 50 km: {gm['coberto'].mean()*100:.1f}% dos {len(gm)}; inscritos: {100*gm.loc[gm['coberto'],'insc'].sum()/gm['insc'].sum():.1f}%")
''')

md(r'''
## 5. Estatísticas descritivas e variação do clima

Antes de olhar qualquer efeito: quanta variação em chuva e calor existe **dentro de município** (após remover efeitos fixos de município e de edição-dia)? Essa é a variação que identifica $\beta$.
''')

code(r'''
d = pmc.copy()
desc = d[["rain", "gh", "tmean", "tmax", "forte", "algum", "pres", "dist"]].describe(percentiles=[.5, .9, .99]).T
print(desc)
print("\nShare de pares município-dia com chuva >= 1 mm / >= 10 mm / >= 25 mm:",
      (d["rain"] >= 1).mean().round(4), (d["rain"] >= 10).mean().round(4), (d["rain"] >= 25).mean().round(4))
print("Share de pares município-dia com graus-hora > 30 positivos:", (d["gh"] > 0).mean().round(4))
# variação dentro: resíduo após FE município e edição-dia
for v in ["rain", "gh"]:
    f = pf.feols(f"{v} ~ 1 | mun + ed_dia", data=enc(d, ["mun", "ed_dia"]), weights="n_insc")
    res = f.resid()
    print(f"{v}: DP total = {d[v].std():.2f}; DP residual (dentro de mun, após ed-dia) = {np.std(res):.2f}")
print(d[["rain", "gh"]].corr().round(3))
''')

code(r'''
fig, axs = plt.subplots(1, 3, figsize=(14, 3.8))
axs[0].hist(d["rain"].clip(upper=60), bins=60, color="#2166ac")
axs[0].set_yscale("log")
axs[0].set_xlabel("Chuva acumulada 12h–19h (mm; truncado em 60)")
axs[0].set_ylabel("Pares município × dia (log)")
axs[0].set_title("Chuva na janela da prova")
axs[1].hist(d["gh"].clip(upper=60), bins=60, color="#b2182b")
axs[1].set_yscale("log")
axs[1].set_xlabel("Graus-hora acima de 30 °C (12h–19h)")
axs[1].set_title("Calor na janela da prova")
ed = d.groupby("ano").apply(lambda x: pd.Series({"chuva forte (≥10 mm)": np.average(x["forte"], weights=x["n_insc"]) * 100,
                                                  "graus-hora médio": np.average(x["gh"], weights=x["n_insc"])}))
axs[2].bar(ed.index.astype(str), ed["chuva forte (≥10 mm)"], color="#2166ac")
axs[2].set_ylabel("% dos inscritos com chuva ≥ 10 mm (qualquer dia)")
axs[2].set_title("Chuva forte por edição")
axs[2].tick_params(axis="x", rotation=60)
fig.tight_layout()
save(fig, "fig_02_distribuicao_clima.png")
''')

md(r'''
## 6. Resultado principal: presença

Especificação (nível município × edição × dia, ponderada por inscritos, EF de município e de edição×dia, cluster por município). Presença em **pontos percentuais**; chuva em **10 mm**; calor em **10 graus-hora** acima de 30 °C.
Definição das exposições fixada antes de olhar os resultados: *Chuva* = chuva acumulada na janela (primária), com variantes: indicador de chuva forte (≥ 10 mm), indicador de qualquer chuva (≥ 1 mm); *Calor* = graus-hora acima de 30 °C (primária), com variantes: temperatura média e máxima.
''')

code(r'''
def fit(df, y, xs, fe, w="n_insc", cl="mun"):
    d = enc(df, [c.strip() for c in fe.split("+")] + [cl])
    f = pf.feols(f"{y} ~ {' + '.join(xs)} | {fe}", data=d, weights=w, vcov={"CRV1": cl})
    return f


def linha(f, nome):
    t = f.tidy()
    out = {"modelo": nome, "N": int(f._N)}
    for x in t.index:
        out[f"b_{x}"] = t.loc[x, "Estimate"]
        out[f"se_{x}"] = t.loc[x, "Std. Error"]
        out[f"p_{x}"] = t.loc[x, "Pr(>|t|)"]
    return out


def fmt(f, x):
    t = f.tidy()
    b, se, p = t.loc[x, "Estimate"], t.loc[x, "Std. Error"], t.loc[x, "Pr(>|t|)"]
    return f"{b:.3f} ({se:.3f}) [p={p:.3f}]"


m0 = fit(pmc, "pres", ["rain10", "gh10"], "mun + ed_dia")
m0b = fit(pmc, "pres", ["rain10"], "mun + ed_dia")
m0c = fit(pmc, "pres", ["gh10"], "mun + ed_dia")
m1 = fit(pmc, "pres", ["rain10", "gh10", "pfem", "pjov"], "mun + ed_dia")
m2 = fit(pmc, "pres", ["rain10", "gh10"], "mun + uf_ed_dia")
m3 = fit(pmc, "pres", ["rain10", "gh10"], "mun + ed_dia", w=None)
tab = pd.DataFrame([linha(m, n) for m, n in [(m0b, "Só chuva"), (m0c, "Só calor"), (m0, "(1) Principal: chuva + calor"),
                                               (m1, "(2) + composição (% mulheres, % ≤18 anos)"),
                                               (m2, "(3) EF município + UF×edição×dia"), (m3, "(4) sem pesos")]])
print(tab.set_index("modelo")[["N", "b_rain10", "se_rain10", "p_rain10", "b_gh10", "se_gh10", "p_gh10"]])
print("\nPresença média ponderada (pp):", np.average(pmc["pres"], weights=pmc["n_insc"]).round(2),
      "| DP entre células (ponderado):", np.sqrt(np.cov(pmc["pres"], aweights=pmc["n_insc"])).round(2))
principal = m0
''')

code(r'''
# Variantes de exposição
vars_ = [(["forte", "gh10"], "Chuva forte (≥10 mm) + calor (gh30)"), (["algum", "gh10"], "Qualquer chuva (≥1 mm) + calor (gh30)"),
         (["rain10", "tmean"], "Chuva (10 mm) + temperatura média"), (["rain10", "tmax"], "Chuva (10 mm) + temperatura máxima"),
         (["rain10", "gh10"], "Principal")]
rows = []
for xs, nome in vars_:
    f = fit(pmc, "pres", xs, "mun + ed_dia")
    r = linha(f, nome)
    rows.append(r)
var_tab = pd.DataFrame(rows).set_index("modelo")
cols = [c for c in var_tab.columns if c.startswith(("b_", "se_", "p_"))]
print(var_tab[["N"] + cols].T.to_string())
''')

code(r'''
# Resposta não linear: faixas de chuva (referência: < 0,1 mm)
d = pmc.copy()
bins = [-0.001, 0.1, 1, 5, 10, 20, 1e9]
labs = ["< 0,1 (ref.)", "0,1–1", "1–5", "5–10", "10–20", "≥ 20"]
d["faixa"] = pd.cut(d["rain"], bins=bins, labels=labs)
print(d.groupby("faixa").agg(pares=("pres", "size"), inscritos=("n_insc", "sum")))
for i, l in enumerate(labs[1:], 1):
    d[f"f{i}"] = (d["faixa"] == l).astype(float)
fxs = [f"f{i}" for i in range(1, len(labs))]
mf = fit(d, "pres", fxs + ["gh10"], "mun + ed_dia")
tf = mf.tidy()
print(tf.loc[fxs + ["gh10"], ["Estimate", "Std. Error", "Pr(>|t|)"]])
fig, ax = plt.subplots(figsize=(6.5, 4))
est_ = tf.loc[fxs, "Estimate"].values
se_ = tf.loc[fxs, "Std. Error"].values
x = np.arange(len(fxs))
ax.errorbar(x, est_, yerr=1.96 * se_, fmt="o", color="#2166ac", capsize=3)
ax.axhline(0, color="gray", lw=0.8)
ax.set_xticks(x)
ax.set_xticklabels(labs[1:])
ax.set_xlabel("Chuva acumulada 12h–19h (mm) vs. < 0,1 mm")
ax.set_ylabel("Efeito na presença (p.p.)")
ax.set_title("Presença e faixas de chuva (EF município e edição×dia)")
save(fig, "fig_03_dose_resposta_chuva.png")
''')

code(r'''
# Presença nos dois dias (município×edição); exposição = média das duas datas e máximo da chuva
pb_ = pmc.groupby(["ano", "mun"]).agg(n_insc=("n_insc", "first"), rain=("rain", "mean"), gh=("gh", "mean"), rmax=("rain", "max"),
                                      n=("dia", "size"), uf=("uf", "first"), regiao=("regiao", "first")).reset_index()
pbb = cel.groupby(["ano", "mun"], as_index=False)[["pb"]].sum()
pb_ = pb_.merge(pbb, on=["ano", "mun"])
pb_ = pb_[pb_["n"] == 2].copy()
pb_["pres_b"] = 100 * pb_["pb"] / pb_["n_insc"]
pb_["rain10"] = pb_["rain"] / 10
pb_["gh10"] = pb_["gh"] / 10
pb_["rmax10"] = pb_["rmax"] / 10
pb_["uf_ano"] = pb_["uf"] + "_" + pb_["ano"].astype(str)
mb = fit(pb_, "pres_b", ["rain10", "gh10"], "mun + ano")
mb2 = fit(pb_, "pres_b", ["rmax10", "gh10"], "mun + ano")
print("Presença nos dois dias (média das duas datas):", fmt(mb, "rain10"), "| calor:", fmt(mb, "gh10"), "| N =", mb._N)
print("Presença nos dois dias (chuva máxima entre os dias):", fmt(mb2, "rmax10"), "| calor:", fmt(mb2, "gh10"))
print("Média da presença nos dois dias (pp):", np.average(pb_["pres_b"], weights=pb_["n_insc"]).round(2))
''')

md(r'''
## 7. Nota condicional à presença

Nota média das quatro áreas objetivas entre os que compareceram nos dois dias, por município × edição (EF município e edição; ponderado pelo nº de presentes com nota; cluster por município). **Atenção:** a presença é afetada pelo clima, e a nota só é observada para quem compareceu; os limites de Lee (seção 10) tratam disso. Exposição: média da chuva e do calor nos dois dias.
''')

code(r'''
cn = cel.groupby(["ano", "mun"], as_index=False)[["n_nota", "s_nota", "ss_nota", "n_red", "s_red"]].sum()
nt = pb_.merge(cn, on=["ano", "mun"])
nt = nt[nt["n_nota"] >= 5].copy()
nt["nota"] = nt["s_nota"] / nt["n_nota"]
nt["red"] = nt["s_red"] / nt["n_red"].replace(0, np.nan)
nt["var_i"] = nt["ss_nota"] / nt["n_nota"] - nt["nota"] ** 2
sd_ind = np.sqrt(np.average(nt["var_i"], weights=nt["n_nota"]))
sd_mun = np.sqrt(np.cov(nt["nota"], aweights=nt["n_nota"]))
print("Nota média (ponderada):", np.average(nt["nota"], weights=nt["n_nota"]).round(1), "| DP individual (dentro das células):", sd_ind.round(1), "| DP entre células:", sd_mun.round(1))
mn = fit(nt, "nota", ["rain10", "gh10"], "mun + ano", w="n_nota")
mn2 = fit(nt, "red", ["rain10", "gh10"], "mun + ano", w="n_red")
print("Nota objetiva (pts):  chuva/10mm", fmt(mn, "rain10"), "| calor/10gh", fmt(mn, "gh10"), "| N =", mn._N)
print("Redação (pts):        chuva/10mm", fmt(mn2, "rain10"), "| calor/10gh", fmt(mn2, "gh10"), "| N =", mn2._N)
nt["forte_any"] = (nt["rmax"] >= 10).astype(float)
mn3 = fit(nt, "nota", ["forte_any", "gh10"], "mun + ano", w="n_nota")
print("Nota objetiva c/ dummy chuva forte em algum dia:", fmt(mn3, "forte_any"))
''')

md(r'''
## 8. Heterogeneidade: escola pública × privada e região

Nível município × grupo × edição × dia, EF de município×grupo e de grupo×edição×dia (cada grupo tem seu choque nacional). Teste de diferença entre grupos via covariância dos coeficientes (erros agrupados por município, comum aos grupos).
''')

code(r'''
sub = pgc[pgc["grupo"].isin(["publica", "privada"])].copy()
for g_ in ["publica", "privada"]:
    sub[f"rain10_{g_}"] = sub["rain10"] * (sub["grupo"] == g_)
    sub[f"gh10_{g_}"] = sub["gh10"] * (sub["grupo"] == g_)
mh = fit(sub, "pres", ["rain10_publica", "rain10_privada", "gh10_publica", "gh10_privada"], "mun_grupo + grupo_ed_dia")


def diff_test(f, a, b):
    names = list(f._coefnames)
    ia, ib = names.index(a), names.index(b)
    V = np.asarray(f._vcov)
    bh = np.asarray(f._beta_hat)
    dif = bh[ia] - bh[ib]
    se = np.sqrt(V[ia, ia] + V[ib, ib] - 2 * V[ia, ib])
    return dif, se, 2 * (1 - stats.norm.cdf(abs(dif / se)))


tt = mh.tidy()
print(tt[["Estimate", "Std. Error", "Pr(>|t|)"]])
print("Chuva: pública − privada = %.3f (EP %.3f, p=%.3f)" % diff_test(mh, "rain10_publica", "rain10_privada"))
print("Calor: pública − privada = %.3f (EP %.3f, p=%.3f)" % diff_test(mh, "gh10_publica", "gh10_privada"))
print("N =", mh._N, "| presença média (pp) por grupo:",
      sub.groupby("grupo").apply(lambda x: np.average(x["pres"], weights=x["n_insc"])).round(1).to_dict())
# Municípios onde há os dois grupos: restringe a amostra a pares com ambos (controle de composição de município)
ambos = sub.groupby(["mun", "ano", "dia"])["grupo"].nunique()
ambos = ambos[ambos == 2].reset_index()[["mun", "ano", "dia"]]
sub2 = sub.merge(ambos, on=["mun", "ano", "dia"])
mh2 = fit(sub2, "pres", ["rain10_publica", "rain10_privada", "gh10_publica", "gh10_privada"], "mun_grupo + grupo_ed_dia")
print("\nRestrito a município-dia com os dois grupos (N=%d):" % mh2._N)
print(mh2.tidy()[["Estimate", "Std. Error", "Pr(>|t|)"]])
print("Chuva: pública − privada = %.3f (EP %.3f, p=%.3f)" % diff_test(mh2, "rain10_publica", "rain10_privada"))
''')

code(r'''
# Nota por tipo de escola (nível município × grupo × edição) e região (presença)
cg = cel[cel["grupo"].isin(["publica", "privada"])].copy()
cg = cg.groupby(["ano", "mun", "grupo"], as_index=False)[["n_insc", "pb", "n_nota", "s_nota"]].sum()
ex2 = pb_[["ano", "mun", "rain10", "gh10", "rmax10", "n"]]
cg = cg.merge(ex2, on=["ano", "mun"])
cg = cg[cg["n_nota"] >= 5].copy()
cg["nota"] = cg["s_nota"] / cg["n_nota"]
cg["mun_grupo"] = cg["mun"] + "_" + cg["grupo"]
cg["grupo_ano"] = cg["grupo"] + "_" + cg["ano"].astype(str)
for g_ in ["publica", "privada"]:
    cg[f"rain10_{g_}"] = cg["rain10"] * (cg["grupo"] == g_)
    cg[f"gh10_{g_}"] = cg["gh10"] * (cg["grupo"] == g_)
mng = fit(cg, "nota", ["rain10_publica", "rain10_privada", "gh10_publica", "gh10_privada"], "mun_grupo + grupo_ano", w="n_nota")
print(mng.tidy()[["Estimate", "Std. Error", "Pr(>|t|)"]], "\nN =", mng._N)
print("Nota, chuva: pública − privada = %.3f (EP %.3f, p=%.3f)" % diff_test(mng, "rain10_publica", "rain10_privada"))

# Presença por região (todos os grupos)
rows = []
for r_, x in pmc.groupby("regiao"):
    f = fit(x, "pres", ["rain10", "gh10"], "mun + ed_dia")
    t = f.tidy()
    rows.append(dict(regiao=r_, N=int(f._N), n_mun=x["mun"].nunique(), b_chuva=t.loc["rain10", "Estimate"], se_chuva=t.loc["rain10", "Std. Error"],
                     p_chuva=t.loc["rain10", "Pr(>|t|)"], b_calor=t.loc["gh10", "Estimate"], se_calor=t.loc["gh10", "Std. Error"], p_calor=t.loc["gh10", "Pr(>|t|)"]))
reg = pd.DataFrame(rows).set_index("regiao")
reg
''')

code(r'''
fig, axs = plt.subplots(1, 2, figsize=(11, 3.8))
t = mh.tidy()
ys = [("Pública", "rain10_publica"), ("Privada", "rain10_privada")]
for i, (nome, k) in enumerate(ys):
    axs[0].errorbar(t.loc[k, "Estimate"], i, xerr=1.96 * t.loc[k, "Std. Error"], fmt="o", color=["#b2182b", "#2166ac"][i], capsize=3)
axs[0].axvline(0, color="gray", lw=0.8)
axs[0].set_yticks([0, 1])
axs[0].set_yticklabels([y[0] for y in ys])
axs[0].set_ylim(-0.6, 1.6)
axs[0].set_xlabel("Efeito de +10 mm de chuva na presença (p.p.)")
axs[0].set_title("Por tipo de escola")
for i, r_ in enumerate(reg.index):
    axs[1].errorbar(reg.loc[r_, "b_chuva"], i, xerr=1.96 * reg.loc[r_, "se_chuva"], fmt="o", color="#2166ac", capsize=3)
axs[1].axvline(0, color="gray", lw=0.8)
axs[1].set_yticks(range(len(reg)))
axs[1].set_yticklabels(reg.index)
axs[1].set_xlabel("Efeito de +10 mm de chuva na presença (p.p.)")
axs[1].set_title("Por região")
fig.tight_layout()
save(fig, "fig_04_heterogeneidade.png")
''')

md(r'''
## 9. Testes de validade e robustez

1. **Balanço de covariáveis:** o clima prevê a composição dos inscritos (% mulheres, % ≤ 18 anos)? (Não deveria.)
2. **Placebo temporal:** clima do mesmo dia da semana 1, 2, 3 e 4 semanas **antes** da prova (deveria ter efeito nulo na presença do dia da prova).
3. **Placebo de permutação:** embaralhamos o clima entre edições dentro de cada município e re-estimamos 300 vezes.
4. **Cross-day:** chuva do dia 2 sobre presença do dia 1 (e vice-versa). Nos anos 2009–2016 os dias são consecutivos (sáb./dom.) e em 2017+ domingos separados por uma semana.
5. **Amostra e medida:** raio de 25 km; estação fixa; exclusão das edições com data ou aplicação duvidosa (2009 vazamento, 2016 ocupações/reaplicação, 2022 data parcial); só 2015+ (indicador de treineiro oficial); erros agrupados por estação.
''')

code(r'''
# 1. Balanço
b1 = fit(pmc, "pfem", ["rain10", "gh10"], "mun + ed_dia")
b2 = fit(pmc, "pjov", ["rain10", "gh10"], "mun + ed_dia")
print("Balanço, % mulheres :", "chuva", fmt(b1, "rain10"), "| calor", fmt(b1, "gh10"))
print("Balanço, % ≤18 anos :", "chuva", fmt(b2, "rain10"), "| calor", fmt(b2, "gh10"))

# 2. Placebo temporal
plc = []
for k in PLACEBO_OFFS:
    cal_k = calend[calend["lag"] == k][["ano", "dia", "data"]].rename(columns={"data": "data_pl"})
    cl_k = clima[clima["ok50"]][["mun", "data", "rain", "gh"]].rename(columns={"data": "data_pl", "rain": "rain_pl", "gh": "gh_pl"})
    x = pmc[["ano", "dia", "mun", "pres", "n_insc", "ed_dia", "rain10", "gh10"]].merge(cal_k, on=["ano", "dia"]).merge(cl_k, on=["mun", "data_pl"])
    x["rain10_pl"] = x["rain_pl"] / 10
    x["gh10_pl"] = x["gh_pl"] / 10
    f = fit(x, "pres", ["rain10_pl", "gh10_pl"], "mun + ed_dia")
    fj = fit(x, "pres", ["rain10", "rain10_pl", "gh10", "gh10_pl"], "mun + ed_dia")
    t = f.tidy()
    tj = fj.tidy()
    plc.append(dict(semanas_antes=k // 7, N=int(f._N), b_chuva_pl=t.loc["rain10_pl", "Estimate"], se_chuva_pl=t.loc["rain10_pl", "Std. Error"],
                    p_chuva_pl=t.loc["rain10_pl", "Pr(>|t|)"], b_calor_pl=t.loc["gh10_pl", "Estimate"], se_calor_pl=t.loc["gh10_pl", "Std. Error"],
                    p_calor_pl=t.loc["gh10_pl", "Pr(>|t|)"], b_chuva_real_conjunto=tj.loc["rain10", "Estimate"], se_chuva_real_conjunto=tj.loc["rain10", "Std. Error"]))
placebo = pd.DataFrame(plc).set_index("semanas_antes")
print(placebo)
''')

code(r'''
# 3. Permutação: embaralha o par (chuva, calor) entre edições-dia dentro de cada município
def perm_beta(df, rng, n_perm=300):
    base = enc(df[["mun", "ed_dia", "pres", "n_insc", "rain10", "gh10"]].reset_index(drop=True), ["mun", "ed_dia"])
    idx_por_mun = base.groupby("mun").indices
    out = []
    for _ in range(n_perm):
        p = base.copy()
        r_ = p["rain10"].values.copy()
        g_ = p["gh10"].values.copy()
        for m_, ix in idx_por_mun.items():
            if len(ix) > 1:
                s = rng.permutation(ix)
                r_[ix] = base["rain10"].values[s]
                g_[ix] = base["gh10"].values[s]
        p["rain10"], p["gh10"] = r_, g_
        f = pf.feols("pres ~ rain10 + gh10 | mun + ed_dia", data=p, weights="n_insc", vcov="iid")
        out.append((f.coef()["rain10"], f.coef()["gh10"]))
    return np.array(out)


t0 = time.time()
perm = perm_beta(pmc, np.random.default_rng(SEED), n_perm=300)
b_obs = principal.coef()
print("tempo permutação: %.0fs" % (time.time() - t0))
for j, nm_ in enumerate(["chuva (10 mm)", "calor (10 gh)"]):
    obs = b_obs[["rain10", "gh10"][j]]
    pv = (np.abs(perm[:, j]) >= abs(obs)).mean()
    print(f"{nm_}: observado {obs:.3f}; permutação média {perm[:, j].mean():.3f}, DP {perm[:, j].std():.3f}; p-valor de permutação (bilateral) = {pv:.3f}")
''')

code(r'''
fig, axs = plt.subplots(1, 2, figsize=(11, 3.6))
for j, (nm_, k) in enumerate([("chuva (por 10 mm)", "rain10"), ("calor (por 10 graus-hora)", "gh10")]):
    axs[j].hist(perm[:, j], bins=30, color="#bbbbbb", edgecolor="white")
    axs[j].axvline(b_obs[k], color="#b2182b", lw=2, label=f"observado = {b_obs[k]:.3f}")
    axs[j].set_xlabel(f"Coeficiente na presença (p.p.), {nm_}")
    axs[j].set_ylabel("Permutações")
    axs[j].legend(frameon=False)
axs[0].set_title("Placebo de permutação: chuva")
axs[1].set_title("Placebo de permutação: calor")
fig.tight_layout()
save(fig, "fig_05_placebo_permutacao.png")

# 4. Cross-day
cd_ = pmc.pivot_table(index=["ano", "mun"], columns="dia", values=["rain10", "gh10", "pres", "n_insc"]).dropna()
cd_.columns = [f"{a}_{b}" for a, b in cd_.columns]
cd_ = cd_.reset_index()
cd_["ano_s"] = cd_["ano"].astype(str)
cd_["n_insc"] = cd_["n_insc_1"]
for y in [1, 2]:
    o = 3 - y
    f = fit(cd_, f"pres_{y}", [f"rain10_{y}", f"rain10_{o}", f"gh10_{y}", f"gh10_{o}"], "mun + ano_s")
    t = f.tidy()
    print(f"Presença dia {y}: chuva do próprio dia {t.loc[f'rain10_{y}', 'Estimate']:.3f} ({t.loc[f'rain10_{y}', 'Std. Error']:.3f}); "
          f"chuva do outro dia {t.loc[f'rain10_{o}', 'Estimate']:.3f} ({t.loc[f'rain10_{o}', 'Std. Error']:.3f}) [p={t.loc[f'rain10_{o}', 'Pr(>|t|)']:.3f}]; "
          f"calor próprio {t.loc[f'gh10_{y}', 'Estimate']:.3f} ({t.loc[f'gh10_{y}', 'Std. Error']:.3f}); calor outro dia {t.loc[f'gh10_{o}', 'Estimate']:.3f} ({t.loc[f'gh10_{o}', 'Std. Error']:.3f})")
''')

code(r'''
# 5. Robustez de amostra / medida
def com_cl(raio, base):
    return junta_clima(pm, base, raio)


def prep(p):
    p = p.copy()
    p["rain10"] = p["rain"] / 10
    p["gh10"] = p["gh"] / 10
    p["ed_dia"] = p["ano"].astype(str) + "_" + p["dia"].astype(str)
    return p


rob = []
def add(nome, df, cl="mun"):
    f = fit(df, "pres", ["rain10", "gh10"], "mun + ed_dia", cl=cl)
    t = f.tidy()
    rob.append(dict(especificacao=nome, N=int(f._N), n_mun=df["mun"].nunique(),
                    b_chuva=t.loc["rain10", "Estimate"], se_chuva=t.loc["rain10", "Std. Error"], p_chuva=t.loc["rain10", "Pr(>|t|)"],
                    b_calor=t.loc["gh10", "Estimate"], se_calor=t.loc["gh10", "Std. Error"], p_calor=t.loc["gh10", "Pr(>|t|)"]))


add("Principal (estação mais próxima com dados, < 50 km)", pmc)
add("Raio < 25 km", prep(com_cl("ok25", clima)))
add("Estação fixa (mais próxima do cadastro, < 50 km)", prep(com_cl("ok50", clima_fixa)))
add("Sem 2009, 2016 e 2022 (aplicação/data duvidosa)", pmc[~pmc["ano"].isin([2009, 2016, 2022])])
add("Só 2015–2023 (indicador oficial de treineiro)", pmc[pmc["ano"] >= 2015])
add("Só 2009–2014 (pré-período)", pmc[pmc["ano"] <= 2014])
add("Municípios com ≥ 500 inscritos (média)", pmc[pmc.groupby("mun")["n_insc"].transform("mean") >= 500])
add("Cluster por estação INMET", pmc.assign(mun_orig=pmc["mun"]), cl="id_estacao")
rob = pd.DataFrame(rob).set_index("especificacao")
rob
''')

md(r'''
## 10. Seleção na nota: limites de Lee

Se a chuva reduz a presença, a nota dos presentes compara populações diferentes. Os **limites de Lee (2009)** truncam a distribuição do grupo com maior presença na proporção do excesso de comparecimento e dão limites para o efeito sobre os que compareceriam de qualquer forma (*always-takers*).
Implementação (aproximada, a partir de histogramas de notas em faixas de 50 pontos, pois só temos extratos agregados): tratamento = chuva ≥ 10 mm em algum dos dois dias; controle = chuva < 1 mm nos dois dias (as demais observações ficam fora); estratos = edição × UF × tipo de escola; pondera-se pelo nº de presentes tratados; intervalo de confiança por *bootstrap* de municípios (200 réplicas). Sem controle de efeitos fixos de município (limite do método com dados agregados): o contraste é dentro de edição × UF.
''')

code(r'''
bins_df = pd.read_parquet(PROJECT_DIR / "data" / "enem_bins_nota.parquet")
bins_df["mun"] = bins_df["mun"].astype(str)
bins_df["n"] = bins_df["n"].astype("int64")
NB = int(bins_df["bin50"].max()) + 1
mid = (np.arange(NB) + 0.5) * 50

# exposição por município×edição
expo = pb_[["ano", "mun", "rmax", "n_insc"]].copy()
expo["tr"] = np.where(expo["rmax"] >= 10, 1, np.where(expo["rmax"] < 1, 0, -1))
expo = expo[expo["tr"] >= 0][["ano", "mun", "tr"]]

# linhas município×grupo×edição com histograma e contagens
hist = bins_df.pivot_table(index=["ano", "mun", "grupo"], columns="bin50", values="n", fill_value=0, aggfunc="sum")
hist = hist.reindex(columns=range(NB), fill_value=0)
base_g = cel.groupby(["ano", "mun", "grupo"], as_index=False)[["n_insc", "pb"]].sum().set_index(["ano", "mun", "grupo"])
L = base_g.join(hist, how="left").fillna(0).reset_index()
L = L[L["grupo"].isin(["publica", "privada"])].merge(expo, on=["ano", "mun"])
L["uf"] = L["mun"].str[:2]
L["estrato"] = L["ano"].astype(str) + "_" + L["uf"] + "_" + L["grupo"]
H = L[list(range(NB))].values.astype(float)
print("linhas:", len(L), "| tratadas:", int(L["tr"].sum()), "| estratos:", L["estrato"].nunique())


def trim_mean(h, p, top):
    """Média de histograma h (contagens por faixa) após remover fração p dos presentes (do topo ou da base)."""
    tot = h.sum()
    rem = p * tot
    hh = h.copy()
    order = np.arange(len(h))[::-1] if top else np.arange(len(h))
    for k in order:
        c = min(hh[k], rem)
        hh[k] -= c
        rem -= c
        if rem <= 1e-12:
            break
    return (hh * mid).sum() / hh.sum()


def lee_bounds(L, H, wt):
    """wt: pesos (multiplicidade bootstrap) por linha. Retorna (efeito sem trimming, LB, UB)."""
    res_n, res_lb, res_ub, res_pt, res_w, res_p = [], [], [], [], [], []
    keys = L["estrato"].values
    tr = L["tr"].values
    for s in np.unique(keys):
        ix = np.where(keys == s)[0]
        ix = ix[wt[ix] > 0]
        t_ix, c_ix = ix[tr[ix] == 1], ix[tr[ix] == 0]
        if len(t_ix) == 0 or len(c_ix) == 0:
            continue
        w_t, w_c = wt[t_ix], wt[c_ix]
        ht = (H[t_ix] * w_t[:, None]).sum(0)
        hc = (H[c_ix] * w_c[:, None]).sum(0)
        qt = (L["pb"].values[t_ix] * w_t).sum() / (L["n_insc"].values[t_ix] * w_t).sum()
        qc = (L["pb"].values[c_ix] * w_c).sum() / (L["n_insc"].values[c_ix] * w_c).sum()
        if ht.sum() < 30 or hc.sum() < 30:
            continue
        mt, mc = (ht * mid).sum() / ht.sum(), (hc * mid).sum() / hc.sum()
        if qt < qc:   # tratamento reduz presença: apara controle
            p = (qc - qt) / qc
            lb = mt - trim_mean(hc, p, top=False)
            ub = mt - trim_mean(hc, p, top=True)
        else:         # tratamento aumenta presença: apara tratados
            p = (qt - qc) / qt
            lb = trim_mean(ht, p, top=True) - mc
            ub = trim_mean(ht, p, top=False) - mc
        res_pt.append(mt - mc); res_lb.append(lb); res_ub.append(ub); res_w.append(ht.sum()); res_p.append(qt - qc)
    w_ = np.array(res_w)
    return (np.average(res_pt, weights=w_), np.average(res_lb, weights=w_), np.average(res_ub, weights=w_), np.average(res_p, weights=w_), len(w_))


def lee_all(sub_mask, n_boot=200, seed=SEED):
    Ls, Hs = L[sub_mask].reset_index(drop=True), H[sub_mask.values]
    pt = lee_bounds(Ls, Hs, np.ones(len(Ls)))
    muns_ = Ls["mun"].unique()
    pos = Ls.groupby("mun").indices
    r = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        draw = r.choice(len(muns_), size=len(muns_), replace=True)
        cnt = np.bincount(draw, minlength=len(muns_))
        wt = np.zeros(len(Ls))
        for j, m_ in enumerate(muns_):
            if cnt[j]:
                wt[pos[m_]] = cnt[j]
        boots.append(lee_bounds(Ls, Hs, wt)[:3])
    boots = np.array(boots)
    ci = np.percentile(boots, [2.5, 97.5], axis=0)
    return pt, ci


lee_rows = []
t0 = time.time()
for nome, mask in [("Todos (pública + privada)", pd.Series(True, index=L.index)), ("Escola pública", L["grupo"] == "publica"), ("Escola privada", L["grupo"] == "privada")]:
    pt, ci = lee_all(mask)
    lee_rows.append(dict(amostra=nome, diff_presenca_pp=100 * pt[3], efeito_sem_trimming=pt[0], limite_inf=pt[1], limite_sup=pt[2],
                         ic95_inf_do_limite_inf=ci[0, 1], ic95_sup_do_limite_sup=ci[1, 2], estratos=pt[4]))
print("tempo Lee: %.0fs" % (time.time() - t0))
lee = pd.DataFrame(lee_rows).set_index("amostra")
lee
''')

md(r'''
## 11. Poder estatístico e efeito mínimo detectável (MDE)

Com erros-padrão agrupados por município, o MDE para poder de 80% e nível de 5% (bilateral) é $\text{MDE} = (z_{0.975} + z_{0.80})\,\widehat{SE} \approx 2{,}80\,\widehat{SE}$.
Para ter ideia de magnitude, expressamos o MDE também em termos de variação *dentro* do município (DP residual do clima) e em relação à presença média.
''')

code(r'''
Z = stats.norm.ppf(0.975) + stats.norm.ppf(0.80)
tp = principal.tidy()
sd_rain_w = np.std(pf.feols("rain10 ~ 1 | mun + ed_dia", data=enc(pmc, ["mun", "ed_dia"]), weights="n_insc").resid())
sd_gh_w = np.std(pf.feols("gh10 ~ 1 | mun + ed_dia", data=enc(pmc, ["mun", "ed_dia"]), weights="n_insc").resid())
pres_med = np.average(pmc["pres"], weights=pmc["n_insc"])
mde_rows = []
mde_rows.append(dict(desfecho="Presença/dia (pp)", exposicao="chuva (10 mm)", beta=tp.loc["rain10", "Estimate"], se=tp.loc["rain10", "Std. Error"],
                     mde80=Z * tp.loc["rain10", "Std. Error"], dp_dentro=sd_rain_w, media_y=pres_med))
mde_rows.append(dict(desfecho="Presença/dia (pp)", exposicao="calor (10 gh30)", beta=tp.loc["gh10", "Estimate"], se=tp.loc["gh10", "Std. Error"],
                     mde80=Z * tp.loc["gh10", "Std. Error"], dp_dentro=sd_gh_w, media_y=pres_med))
tb = mb.tidy()
mde_rows.append(dict(desfecho="Presença nos 2 dias (pp)", exposicao="chuva (10 mm)", beta=tb.loc["rain10", "Estimate"], se=tb.loc["rain10", "Std. Error"],
                     mde80=Z * tb.loc["rain10", "Std. Error"], dp_dentro=np.nan, media_y=np.average(pb_["pres_b"], weights=pb_["n_insc"])))
tn = mn.tidy()
mde_rows.append(dict(desfecho="Nota objetiva (pts)", exposicao="chuva (10 mm)", beta=tn.loc["rain10", "Estimate"], se=tn.loc["rain10", "Std. Error"],
                     mde80=Z * tn.loc["rain10", "Std. Error"], dp_dentro=np.nan, media_y=np.average(nt["nota"], weights=nt["n_nota"])))
mde_rows.append(dict(desfecho="Nota objetiva (pts)", exposicao="calor (10 gh30)", beta=tn.loc["gh10", "Estimate"], se=tn.loc["gh10", "Std. Error"],
                     mde80=Z * tn.loc["gh10", "Std. Error"], dp_dentro=np.nan, media_y=np.average(nt["nota"], weights=nt["n_nota"])))
mde = pd.DataFrame(mde_rows)
mde["mde_em_dp_individual_nota"] = np.where(mde["desfecho"].str.startswith("Nota"), mde["mde80"] / sd_ind, np.nan)
mde["mde_relativo_%_da_media"] = 100 * mde["mde80"] / mde["media_y"]
mde
''')

code(r'''
# MDE para chuva forte (indicador): efeito de um dia com ≥ 10 mm
mF = fit(pmc, "pres", ["forte", "gh10"], "mun + ed_dia")
tF = mF.tidy()
print("Chuva forte (≥10 mm, dummy): beta = %.3f, EP = %.3f, MDE80 = %.3f pp | pares tratados: %d (%.2f%% dos pares; %.2f%% dos inscritos)" % (
    tF.loc["forte", "Estimate"], tF.loc["forte", "Std. Error"], Z * tF.loc["forte", "Std. Error"], int(pmc["forte"].sum()),
    100 * pmc["forte"].mean(), 100 * np.average(pmc["forte"], weights=pmc["n_insc"])))
# Dinâmica do poder: MDE por número de edições usadas (amostras crescentes, ordem cronológica)
rows = []
anos = sorted(pmc["ano"].unique())
for k in range(4, len(anos) + 1):
    x = pmc[pmc["ano"].isin(anos[:k])]
    f = fit(x, "pres", ["rain10", "gh10"], "mun + ed_dia")
    t = f.tidy()
    rows.append(dict(edicoes=k, ate=anos[k - 1], N=int(f._N), se_chuva=t.loc["rain10", "Std. Error"], mde_chuva=Z * t.loc["rain10", "Std. Error"]))
pd.DataFrame(rows).set_index("edicoes")
''')

md(r'''
## 12. Síntese numérica (insumo do artigo)
''')

code(r'''
print("== PRINCIPAL ==")
print("Presença/dia, chuva (10 mm):", fmt(principal, "rain10"), "| calor (10 gh):", fmt(principal, "gh10"), "| N =", principal._N, "| municípios:", pmc["mun"].nunique())
print("Presença nos 2 dias:", fmt(mb, "rain10"), "|", fmt(mb, "gh10"))
print("Nota:", fmt(mn, "rain10"), "|", fmt(mn, "gh10"))
print("Redação:", fmt(mn2, "rain10"), "|", fmt(mn2, "gh10"))
print("Heterog. pública/privada (chuva):", fmt(mh, "rain10_publica"), "|", fmt(mh, "rain10_privada"))
print("Inscritos (excl. treineiros) no painel com clima:", int(pmc[pmc["dia"] == 1]["n_insc"].sum()), "de", int(pm[pm["dia"] == 1]["n_insc"].sum()))
''')

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, "notebook.ipynb")
print("ok", len(cells))
