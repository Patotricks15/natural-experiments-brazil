"""Dicionários de nomes (religioso, controles) e utilitários de normalização para o projeto 04.

O dicionário foi construído a priori a partir da lista do plano (DEUS, JESUS, CRISTO, SENHOR, FIEL,
ABENÇOAD*...) e refinado olhando tokens frequentes de uma amostra exploratória de 1% do cadastro
(`data/explore_1pct.parquet`), ANTES de qualquer análise de sobrevivência.
"""
import re
import unicodedata

import pandas as pd

NAT_EI = "2135"  # empresário individual (inclui MEI): razão social = nome da pessoa + CPF


def norm(s):
    if s is None or (isinstance(s, float) and np_isnan(s)):
        return ""
    s = "".join(c for c in unicodedata.normalize("NFD", str(s).upper()) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9]+", " ", s)).strip()


def np_isnan(x):
    return x != x


# --- Religioso (núcleo, alta precisão) -------------------------------------------------------------
# Palavras de contexto religioso que, antes de "DE/DO/DA DEUS|JESUS", indicam uso religioso (e não sobrenome).
CONTEXTO_REL = (
    "CASA REINO PALAVRA FILHO FILHOS FILHA GRACA PAZ AMOR OBRA OBRAS CAMINHO PRESENCA PROMESSA PROMESSAS BENCAO "
    "BENCAOS LOUVOR VITORIA FORCA PROVIDENCIA MAO MAOS ESPIRITO SERVO SERVOS TEMPLO IGREJA GLORIA LUZ PODER ORACAO "
    "MILAGRE MILAGRES UNCAO VONTADE GUERREIRO GUERREIROS ARMADURA CORDEIRO REI LEAO SANGUE NOME AMIGO AMIGOS "
    "PROTECAO CUIDADO DOM DOM DADIVA PRESENTE ABENCOADO SOLDADO SOLDADOS FE CONFIANCA LOUVAI TUDO TUDO TUA "
    "MINISTERIO MISSAO BASE FUNDAMENTO ROCHA ALIANCA TERRA PAO SABEDORIA JUSTICA SEGURANCA MARAVILHA VIDA PLANO "
    "TRABALHO PROVISAO PROVEDOR PROVER CUIDADOS ESCOLHIDOS ESCOLHIDO CHAMADO JARDIM FRUTO FRUTOS"
).split()
_CTX = "|".join(sorted(set(CONTEXTO_REL)))

# termos sem ambiguidade de sobrenome
REL_TERMOS_SIMPLES = [
    r"CRISTO", r"CRISTAO", r"CRISTAOS", r"CRISTA", r"CRISTAS", r"SENHOR", r"JEOVA", r"ELOHIM", r"ADONAI", r"YAHWEH",
    r"JAVE", r"ABENCOAD[OA]S?", r"BENCAO", r"BENCAOS", r"ALELUIA", r"ALELUIAS", r"ALTISSIMO", r"EVANGELICO",
    r"EVANGELICA", r"EVANGELICOS", r"EVANGELICAS", r"EVANGELHO", r"GOSPEL", r"SHALOM", r"BETEL", r"CANAA", r"SIAO",
    r"PENTECOSTAL", r"PENTECOSTES", r"REDENTOR", r"TODO PODEROSO", r"LEAO DE JUDA", r"SHEKINAH",
]
# Termos adicionais (definição ampla): ambíguos, medidos como sensibilidade
REL_TERMOS_AMPLOS = [
    r"FIEL", r"FE", r"GRACA", r"GRACAS", r"GLORIA", r"LOUVOR", r"ADORACAO", r"SANTIDADE", r"UNCAO", r"BIBLIA",
    r"BIBLICO", r"BIBLICA", r"ANJO", r"ANJOS", r"PASTOR", r"PROVIDENCIA", r"DIVINO", r"DIVINA", r"SALMOS",
    r"ESPIRITO SANTO", r"MILAGRE", r"MILAGRES", r"VERBO", r"MESSIAS",
]

RE_REL_SIMPLES = re.compile(r"\b(?:" + "|".join(REL_TERMOS_SIMPLES) + r")\b")
RE_BOM_JESUS = re.compile(r"\b(?:BOM|MENINO|SENHOR BOM|SANTO) JESUS\b")
RE_AMPLO = re.compile(r"\b(?:" + "|".join(REL_TERMOS_AMPLOS) + r")\b")

# --- Controles ---------------------------------------------------------------------------------------
NEUTROS = r"EXCELENCIA|EXCELENTE|QUALIDADE|LIDER|LIDERANCA|SUCESSO|CAMPEAO|CAMPEOES|PREMIUM|MELHOR|PERFEITO|PERFEITA"
CONFIANCA = r"CONFIANCA|CONFIAVEL|GARANTIA|HONESTO|HONESTA|TRANSPARENCIA"
SANTOS_M = (
    "JOSE JOAO PEDRO FRANCISCO JORGE BENTO SEBASTIAO CRISTOVAO MIGUEL LUCAS JUDAS TADEU GERALDO LAZARO EXPEDITO "
    "VICENTE MARCOS GABRIEL RAFAEL BRAZ ROQUE ANTONIO ANTONIO AMARO ONOFRE AGOSTINHO ANDRE ANGELO ESPEDITO "
    "BARTOLOMEU TOME TIAGO MARTINHO"
)
SANTAS_F = (
    "LUZIA RITA CLARA TEREZA TERESA TEREZINHA BARBARA CATARINA ISABEL IZABEL EDWIGES BERNADETE CECILIA APOLONIA INES "
    "ROSA LUCIA HELENA JOANA MONICA VERONICA GERTRUDES BRIGIDA"
)
SANTOS_PAT = (
    r"(?:SAO (?:" + "|".join(SANTOS_M.split()) + r")|SANTO (?:" + "|".join(SANTOS_M.split()) + r")"
    r"|SANTA (?:" + "|".join(SANTAS_F.split()) + r")|NOSSA SENHORA|NOSSA SRA|N SRA|N S DE|BOM JESUS|MENINO JESUS)"
)
RE_NEUTROS = re.compile(r"\b(?:" + NEUTROS + r")\b")
RE_CONFIANCA = re.compile(r"\b(?:" + CONFIANCA + r")\b")
RE_SANTOS = re.compile(r"\b" + SANTOS_PAT + r"\b")

# Padrão amplo (superconjunto) usado como pré-filtro no BigQuery: tudo que os dicionários acima podem acusar.
SQL_PREFILTER = (
    r"\b(?:DEUS|JESUS|SENHOR|SAO|SANTO|SANTA|NOSSA|N SRA|N S|"
    + "|".join(REL_TERMOS_SIMPLES + REL_TERMOS_AMPLOS + [NEUTROS, CONFIANCA])
    + r")\b"
)


def sem_municipio(nome, muni):
    """Remove da string o nome do município da própria empresa (evita 'Senhor do Bonfim', 'São José')."""
    if muni and muni in nome:
        return nome.replace(muni, " ")
    return nome


JESUS_PREV_OK = set("EM POR COM SO VIVA VIVER FOI PARA NO NA NOME".split())
JESUS_NEXT_OK = set("E SALVA VIVE REINA CURA LIBERTA MEDIADOR TE NOSSO MEU EM NO NA O A PARA SENHOR REI".split())


def _religioso_segmento(s):
    """Religioso estrito em um único campo de nome (fantasia ou razão social), já sem o município."""
    if RE_REL_SIMPLES.search(s):
        return True
    s = RE_BOM_JESUS.sub(" ", s)
    toks = s.split()
    for i, t in enumerate(toks):
        if t not in ("DEUS", "JESUS"):
            continue
        prev = toks[i - 1] if i > 0 else None
        prev2 = toks[i - 2] if i > 1 else None
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if prev in ("DE", "DO", "DA", "DOS", "DAS"):
            if prev2 in CONTEXTO_REL:  # "Casa de Deus"; sem contexto = sobrenome ("Maria de Jesus")
                return True
            continue
        if t == "DEUS":
            return True
        if prev is None or prev in JESUS_PREV_OK or prev in CONTEXTO_REL or nxt in JESUS_NEXT_OK:
            return True  # JESUS depois de prenome ("Raquel Jesus") é sobrenome: não conta
    return False


def flags(nome, muni=""):
    """Retorna dict de indicadores binários para uma string de nome (campos separados por ' | ')."""
    s = sem_municipio(nome, muni)
    segs = s.split(" | ")
    d = {}
    rel = any(_religioso_segmento(x) for x in segs)
    d["rel_estrito"] = rel
    d["rel_amplo"] = rel or bool(RE_AMPLO.search(s))
    d["santo"] = bool(RE_SANTOS.search(s))
    d["neutro"] = bool(RE_NEUTROS.search(s))
    d["confianca"] = bool(RE_CONFIANCA.search(s))
    return d


def string_nome(row, col_fant="nome_fantasia", col_rs="razao_social", col_nat="natureza_juridica"):
    """Nome escolhido pela empresa: fantasia, mais razão social exceto para empresário individual (nome da pessoa)."""
    fant = norm(row[col_fant])
    rs = "" if str(row[col_nat]) == NAT_EI else norm(row[col_rs])
    return (fant + " | " + rs).strip(" |")


def sinais_loose(nome):
    """Dica solta (para a auditoria): tokens religiosos/sagrados possíveis ainda não capturados."""
    return bool(re.search(r"\b(?:CRIST\w*|SANTO|SANTA|SAO|FE|GRACA|LUZ|ANJO\w*|PAZ|DIVIN\w*|ESPIRITO|GLORIA|LOUV\w*|"
                          r"ADORA\w*|IGREJA|PASTOR|BIBLI\w*|BENCAO|BENCAOS|SANTISSIM\w*|DEVOCAO|FIEIS|PROVIDENCIA|"
                          r"MILAGR\w*|VERBO|MESSIAS|ISRAEL|SION|ALFA E OMEGA|EL SHADDAI|MARANATA|JERICO|HOSANA)\b", nome))
