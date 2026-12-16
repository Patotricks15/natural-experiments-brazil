import pandas as pd, numpy as np
pd.set_option("display.width",250)
a=pd.read_parquet("data/anp_diario_uf.parquet"); a["data_coleta"]=pd.to_datetime(a.data_coleta)
a["produto"]=a.produto.fillna("TODOS")
d=a.data_coleta; y=d.dt.year; doy=d.dt.dayofyear-((y%4==0)&(d>=pd.to_datetime(y.astype(str)+"-03-01"))).astype(int)
a["ano"]=y; a["bin"]=np.minimum((doy-1)//7,51)
t=a[a.produto=="TODOS"].groupby(["sigla_uf","ano","bin"]).n_postos.sum().reset_index()
nat=t.groupby(["ano","bin"]).n_postos.sum().unstack(0); print(nat.loc[14:27])
p=t.pivot_table(index="sigla_uf",columns=["ano","bin"],values="n_postos")
for yr in [2017,2018,2019]:
    base=p[yr][[16,17,18,19]].median(axis=1)
    print(yr, (1-p[yr][[20,21,22]].div(base,axis=0)).round(2).describe().loc[["mean","min","max"]])
base=p[2018][[16,17,18,19]].median(axis=1)
I=1-p[2018][21]/base; print(I.sort_values().round(2).to_dict())
g=a[(a.produto=="Gasolina")].groupby(["sigla_uf","ano","bin"]).apply(lambda x: np.average(x.preco_medio,weights=x.n_cotacoes)).unstack(["ano"]) 
print(g.groupby("bin").mean().loc[14:27].round(3))
print("-----")
G=a[a.produto=="Gasolina"].copy(); G["w"]=G.preco_medio*G.n_cotacoes
x=G.groupby(["sigla_uf","ano","bin"])[["w","n_cotacoes"]].sum(); x["p"]=x.w/x.n_cotacoes
pp=x.p.unstack(["ano","bin"]); 
pre=pp[2018][[16,17,18,19]].mean(axis=1); post=pp[2018][[20,21]].mean(axis=1)
dp=np.log(post/pre)*100
print(dp.sort_values().round(1).to_dict()); print(dp.describe())
dp21=np.log(pp[2018][21]/pre)*100; print(dp21.describe())
Ip=1-p[2018][21]/p[2018][[16,17,18,19]].median(axis=1)
print(np.corrcoef(dp,Ip)[0,1], np.corrcoef(dp21,Ip)[0,1])
# reference years same stat
for yr in [2016,2017,2019]:
    r=np.log(pp[yr][[20,21]].mean(axis=1)/pp[yr][[16,17,18,19]].mean(axis=1))*100; print(yr, r.describe()[["mean","std","min","max"]].round(2).to_dict())
