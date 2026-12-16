"""Consultas (BigQuery / Base dos Dados) do projeto 06. Cada função devolve o SQL; o cache fica em data/."""

MUN_NJ = "('1031','1244','1120','1155','1279','1333','1309','1066','1180')"  # administração pública municipal
EST_NJ = "('1023','1236','1112','1147','1260')"  # administração pública estadual / DF
PROF_CBO = ("(substr(cbo_2002,1,3) in ('231','232') or substr(cbo_2002,1,4) in ('3311','3312'))")


def rais_sql(ano: int) -> str:
    return f"""
with base as (
  select
    id_municipio, sigla_uf,
    case
      when natureza_juridica in {MUN_NJ} and {PROF_CBO} then 'mun_prof'
      when natureza_juridica in {EST_NJ} and {PROF_CBO} then 'est_prof'
      when substr(natureza_juridica,1,1) in ('2','3') and {PROF_CBO} then 'priv_prof'
      when natureza_juridica in {MUN_NJ} then 'mun_outros'
    end as grp,
    vinculo_ativo_3112 as ativo,
    tipo_vinculo as tv,
    quantidade_horas_contratadas as h,
    valor_remuneracao_media as rm,
    valor_remuneracao_dezembro as rd,
    valor_salario_contratual as sc,
    tipo_salario as ts,
    grau_instrucao_apos_2005 as gi,
    mes_admissao as ma
  from `basedosdados.br_me_rais.microdados_vinculos`
  where ano = {ano}
),
b as (
  select *,
    if(ativo = '1' and h between 10 and 60 and rm > 0, rm * 40 / h, null) as w_media,
    if(ativo = '1' and h between 10 and 60 and rd > 0, rd * 40 / h, null) as w_dez,
    if(ativo = '1' and h between 10 and 60 and ts = '1' and sc > 0, sc * 40 / h, null) as w_contr
  from base where grp is not null
)
select
  {ano} as ano, id_municipio, any_value(sigla_uf) as sigla_uf, grp,
  count(*) as n_vinculos_total,
  countif(ma between 1 and 12) as n_admissoes,
  countif(ativo = '1') as n_ativos,
  countif(ativo = '1' and ma between 1 and 12) as n_adm_ativos,
  countif(ativo = '1' and tv in ('30','31')) as n_estat,
  countif(ativo = '1' and tv in ('10','15','20','25','60','65','70','75')) as n_clt,
  countif(ativo = '1' and tv in ('50','90','95','96','97')) as n_temp,
  countif(ativo = '1' and h between 1 and 24) as n_h_le24,
  countif(ativo = '1' and h >= 40) as n_h_ge40,
  countif(ativo = '1' and gi in ('9','10','11')) as n_sup,
  avg(if(ativo = '1' and h between 1 and 60, h, null)) as h_media,
  count(w_media) as n_w,
  avg(w_media) as w_media, avg(ln(w_media)) as lnw_media,
  approx_quantiles(w_media, 100)[offset(10)] as w_p10,
  approx_quantiles(w_media, 100)[offset(25)] as w_p25,
  approx_quantiles(w_media, 100)[offset(50)] as w_p50,
  approx_quantiles(w_media, 100)[offset(75)] as w_p75,
  count(w_dez) as n_wd, avg(w_dez) as w_dez, approx_quantiles(w_dez, 100)[offset(25)] as w_dez_p25,
  count(w_contr) as n_wc, avg(w_contr) as w_contr, approx_quantiles(w_contr, 100)[offset(25)] as w_contr_p25
from b
group by id_municipio, grp
"""


def turma_sql() -> str:
    return """
select ano, id_municipio, rede, etapa_ensino, count(*) as n_turmas, sum(quantidade_matriculas) as n_matriculas
from `basedosdados.br_inep_censo_escolar.turma`
where ano between 2015 and 2024
group by ano, id_municipio, rede, etapa_ensino
"""


def pop_sql() -> str:
    return """
select ano, id_municipio, populacao
from `basedosdados.br_ibge_populacao.municipio`
where ano between 2007 and 2025
"""


def siconfi_sql() -> str:
    return """
select ano, id_municipio, 'educacao' as item, sum(valor) as valor
from `basedosdados.br_me_siconfi.municipio_despesas_funcao`
where ano between 2013 and 2024 and estagio = 'Despesas Liquidadas' and conta = 'Educação' and portaria = '12'
group by ano, id_municipio
union all
select ano, id_municipio, 'pessoal_total' as item, sum(valor) as valor
from `basedosdados.br_me_siconfi.municipio_despesas_orcamentarias`
where ano between 2013 and 2024 and estagio = 'Despesas Liquidadas' and conta = 'Pessoal e Encargos Sociais' and portaria in ('3.1.00.00.00', '3.1.00.00.00.00')
group by ano, id_municipio
"""


def fundeb_sql() -> str:
    return """
select ano, id_municipio,
  sum(if(conta like 'Transferências de Recursos de Complementação da União ao Fundo de Manutenção%', valor, 0)) as fundeb_complementacao,
  sum(if(conta like 'Transferências de Recursos do Fundo de Manutenção e Desenvolvimento da Educação Básica%', valor, 0)) as fundeb_transferencias,
  sum(if(conta = 'TOTAL DAS RECEITAS (III) = (I + II)', valor, 0)) as receita_total
from `basedosdados.br_me_siconfi.municipio_receitas_orcamentarias`
where ano between 2018 and 2024 and estagio = 'Receitas Brutas Realizadas'
  and (conta like 'Transferências de Recursos de Complementação da União ao Fundo de Manutenção%'
       or conta like 'Transferências de Recursos do Fundo de Manutenção e Desenvolvimento da Educação Básica%'
       or conta = 'TOTAL DAS RECEITAS (III) = (I + II)')
group by ano, id_municipio
"""
