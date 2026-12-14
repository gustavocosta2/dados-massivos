"""Regras de harmonizacao entre edicoes do ENEM (2020-2023) baseadas nos dicionarios INEP."""

from __future__ import annotations

import unicodedata

# Caracteres acentuados em maiusculo e seus equivalentes ASCII para F.translate no Spark
ACCENTED_UPPER = "ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑÝ"
PLAIN_UPPER = "AAAAAEEEEIIIIOOOOOUUUUCNY"


def normalize_text(value: str | None) -> str | None:
    """Normaliza texto para MAIUSCULO sem acentos e sem espacos extras."""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    decomposed = unicodedata.normalize("NFKD", stripped)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_accents.upper()


# Salario minimo vigente de referencia usado pelo INEP na escala Q006 de cada edicao
SALARIO_MINIMO_POR_ANO: dict[int, float] = {
    2020: 1045.0,
    2021: 1100.0,
    2022: 1212.0,
    2023: 1320.0,
}

# Mapeamento ordinal (0..16) e ponto medio em multiplos de salario minimo (SM) para Q006.
Q006_ORDINAL: dict[str, int] = {
    "A": 0,
    "B": 1,
    "C": 2,
    "D": 3,
    "E": 4,
    "F": 5,
    "G": 6,
    "H": 7,
    "I": 8,
    "J": 9,
    "K": 10,
    "L": 11,
    "M": 12,
    "N": 13,
    "O": 14,
    "P": 15,
    "Q": 16,
}

Q006_PONTO_MEDIO_SM: dict[str, float] = {
    "A": 0.0,
    "B": 0.5,
    "C": 1.25,
    "D": 1.75,
    "E": 2.25,
    "F": 2.75,
    "G": 3.5,
    "H": 4.5,
    "I": 5.5,
    "J": 6.5,
    "K": 7.5,
    "L": 8.5,
    "M": 9.5,
    "N": 11.0,
    "O": 13.5,
    "P": 17.5,
    "Q": 22.5,
}

Q006_FAIXA_SM: dict[str, str] = {
    "A": "SEM RENDA",
    "B": "ATE 1 SM",
    "C": "1 A 2 SM",
    "D": "1 A 2 SM",
    "E": "2 A 5 SM",
    "F": "2 A 5 SM",
    "G": "2 A 5 SM",
    "H": "2 A 5 SM",
    "I": "5 A 10 SM",
    "J": "5 A 10 SM",
    "K": "5 A 10 SM",
    "L": "5 A 10 SM",
    "M": "5 A 10 SM",
    "N": "ACIMA DE 10 SM",
    "O": "ACIMA DE 10 SM",
    "P": "ACIMA DE 10 SM",
    "Q": "ACIMA DE 10 SM",
}

# TP_COR_RACA: 2023 adicionou o codigo 6 ("Nao dispoe da informacao"),
# harmonizado com o codigo 0 ("NAO DECLARADO") para comparabilidade entre 2020-2023.
COR_RACA_MAP: dict[int, str] = {
    0: "NAO DECLARADO",
    1: "BRANCA",
    2: "PRETA",
    3: "PARDA",
    4: "AMARELA",
    5: "INDIGENA",
    6: "NAO DECLARADO",
}

# TP_ESCOLA: 2020 possuia o codigo 4 ("EXTERIOR"), removido em 2021-2023.
TIPO_ESCOLA_MAP: dict[int, str] = {
    1: "NAO RESPONDEU",
    2: "PUBLICA",
    3: "PRIVADA",
    4: "EXTERIOR",
}

DEPENDENCIA_ADM_MAP: dict[int, str] = {
    1: "FEDERAL",
    2: "ESTADUAL",
    3: "MUNICIPAL",
    4: "PRIVADA",
}

SITUACAO_CONCLUSAO_MAP: dict[int, str] = {
    1: "JA CONCLUIU",
    2: "CONCLUINTE NO ANO",
    3: "CURSANDO (POS-ANO)",
    4: "NAO CONCLUIU E NAO CURSA",
}

SEXO_MAP: dict[str, str] = {
    "F": "FEMININO",
    "M": "MASCULINO",
}

# Regioes geograficas por UF
UF_REGIAO_MAP: dict[str, str] = {
    "AC": "NORTE", "AP": "NORTE", "AM": "NORTE", "PA": "NORTE", "RO": "NORTE", "RR": "NORTE", "TO": "NORTE",
    "AL": "NORDESTE", "BA": "NORDESTE", "CE": "NORDESTE", "MA": "NORDESTE", "PB": "NORDESTE",
    "PE": "NORDESTE", "PI": "NORDESTE", "RN": "NORDESTE", "SE": "NORDESTE",
    "DF": "CENTRO-OESTE", "GO": "CENTRO-OESTE", "MT": "CENTRO-OESTE", "MS": "CENTRO-OESTE",
    "ES": "SUDESTE", "MG": "SUDESTE", "RJ": "SUDESTE", "SP": "SUDESTE",
    "PR": "SUL", "RS": "SUL", "SC": "SUL",
}

# Colunas de texto longo (gabaritos e respostas item-a-item) descartadas na Silver
DROPPED_RAW_COLUMNS: tuple[str, ...] = (
    "TX_RESPOSTAS_CN",
    "TX_RESPOSTAS_CH",
    "TX_RESPOSTAS_LC",
    "TX_RESPOSTAS_MT",
    "TX_GABARITO_CN",
    "TX_GABARITO_CH",
    "TX_GABARITO_LC",
    "TX_GABARITO_MT",
)

# Colunas que NUNCA podem entrar como features no modelo preditivo de abstencao (anti-leakage)
LEAKAGE_COLUMNS: frozenset[str] = frozenset(
    {
        "TP_PRESENCA_CN",
        "TP_PRESENCA_CH",
        "TP_PRESENCA_LC",
        "TP_PRESENCA_MT",
        "CO_PROVA_CN",
        "CO_PROVA_CH",
        "CO_PROVA_LC",
        "CO_PROVA_MT",
        "NU_NOTA_CN",
        "NU_NOTA_CH",
        "NU_NOTA_LC",
        "NU_NOTA_MT",
        "TP_STATUS_REDACAO",
        "NU_NOTA_COMP1",
        "NU_NOTA_COMP2",
        "NU_NOTA_COMP3",
        "NU_NOTA_COMP4",
        "NU_NOTA_COMP5",
        "NU_NOTA_REDACAO",
        "NU_MEDIA_OBJETIVAS",
        "NU_MEDIA_GERAL",
        "IN_PRESENTE_DIA1",
        "IN_PRESENTE_DIA2",
        "IN_PRESENTE_TODOS",
        "IN_AUSENTE_TOTAL",
        "IN_AUSENTE_PARCIAL",
        "IN_AUSENTE_QUALQUER",
    }
)


def max_ano_concluiu_code(year: int) -> int:
    """Retorna o codigo de 'ANTES DE 2007' em TP_ANO_CONCLUIU para a edicao."""
    if year not in SALARIO_MINIMO_POR_ANO:
        raise ValueError(f"Ano nao suportado: {year}")
    return year - 2006


def harmonize_ano_concluiu(year: int, code: int | None) -> tuple[int | None, str]:
    """Recodifica TP_ANO_CONCLUIU para (ano_calendario, faixa_tempo_conclusao)."""
    if code is None or code <= 0:
        return None, "NAO INFORMADO"

    sentinel = max_ano_concluiu_code(year)
    if code >= sentinel:
        return 2006, "ANTES DE 2007"

    ano_calendario = year - code
    if code == 1:
        faixa = "1 ANO"
    elif code <= 3:
        faixa = "2 A 3 ANOS"
    elif code <= 5:
        faixa = "4 A 5 ANOS"
    elif code <= 10:
        faixa = "6 A 10 ANOS"
    else:
        faixa = "MAIS DE 10 ANOS"
    return ano_calendario, faixa


def harmonize_q006(code: str | None) -> tuple[int | None, str, float | None]:
    """Recodifica Q006 para (ordinal_0_16, faixa_sm, ponto_medio_sm)."""
    cleaned = normalize_text(code)
    if not cleaned or cleaned not in Q006_ORDINAL:
        return None, "NAO INFORMADO", None
    return Q006_ORDINAL[cleaned], Q006_FAIXA_SM[cleaned], Q006_PONTO_MEDIO_SM[cleaned]


def classify_absenteeism(
    presenca_cn: int | None,
    presenca_ch: int | None,
    presenca_lc: int | None,
    presenca_mt: int | None,
) -> dict[str, int]:
    """Calcula flags binarias de presenca e abstencao para uma inscricao."""
    p_cn = presenca_cn if presenca_cn is not None else -1
    p_ch = presenca_ch if presenca_ch is not None else -1
    p_lc = presenca_lc if presenca_lc is not None else -1
    p_mt = presenca_mt if presenca_mt is not None else -1

    presente_dia1 = int(p_ch == 1 and p_lc == 1)
    presente_dia2 = int(p_cn == 1 and p_mt == 1)
    presente_todos = int(presente_dia1 == 1 and presente_dia2 == 1)
    ausente_total = int(p_cn == 0 and p_ch == 0 and p_lc == 0 and p_mt == 0)
    ausente_qualquer = int(0 in (p_cn, p_ch, p_lc, p_mt))
    ausente_parcial = int(ausente_qualquer == 1 and ausente_total == 0)

    return {
        "IN_PRESENTE_DIA1": presente_dia1,
        "IN_PRESENTE_DIA2": presente_dia2,
        "IN_PRESENTE_TODOS": presente_todos,
        "IN_AUSENTE_TOTAL": ausente_total,
        "IN_AUSENTE_PARCIAL": ausente_parcial,
        "IN_AUSENTE_QUALQUER": ausente_qualquer,
    }
