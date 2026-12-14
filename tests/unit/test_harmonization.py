"""Testes unitarios e de regressao para a harmonizacao Silver (ENEM 2020-2023)."""

from __future__ import annotations

import pytest

from src.spark.common.harmonization import (
    ACCENTED_UPPER,
    COR_RACA_MAP,
    DEPENDENCIA_ADM_MAP,
    LEAKAGE_COLUMNS,
    PLAIN_UPPER,
    Q006_FAIXA_SM,
    Q006_ORDINAL,
    Q006_PONTO_MEDIO_SM,
    SALARIO_MINIMO_POR_ANO,
    SEXO_MAP,
    SITUACAO_CONCLUSAO_MAP,
    TIPO_ESCOLA_MAP,
    UF_REGIAO_MAP,
    classify_absenteeism,
    harmonize_ano_concluiu,
    harmonize_q006,
    max_ano_concluiu_code,
    normalize_text,
)


def test_normalize_text_maiusculo_sem_acentos() -> None:
    assert len(ACCENTED_UPPER) == len(PLAIN_UPPER)
    assert normalize_text("  São Paulo  ") == "SAO PAULO"
    assert normalize_text("Florianópolis") == "FLORIANOPOLIS"
    assert normalize_text("Belém") == "BELEM"
    assert normalize_text("Conceição do Mato Dentro") == "CONCEICAO DO MATO DENTRO"
    assert normalize_text("   ") is None
    assert normalize_text(None) is None


def test_todos_mapeamentos_textuais_maiusculos_e_ascii() -> None:
    all_maps = (
        Q006_FAIXA_SM,
        COR_RACA_MAP,
        TIPO_ESCOLA_MAP,
        DEPENDENCIA_ADM_MAP,
        SITUACAO_CONCLUSAO_MAP,
        SEXO_MAP,
        UF_REGIAO_MAP,
    )
    for mapping in all_maps:
        for val in mapping.values():
            assert val == val.upper(), f"Esperado maiusculo: {val}"
            assert val.isascii(), f"Esperado sem acentos (ASCII): {val}"


def test_q006_harmonizacao_todas_faixas_e_normalizacao() -> None:
    assert len(Q006_ORDINAL) == 17
    assert len(Q006_FAIXA_SM) == 17
    assert len(Q006_PONTO_MEDIO_SM) == 17

    assert harmonize_q006("A") == (0, "SEM RENDA", 0.0)
    assert harmonize_q006(" b ") == (1, "ATE 1 SM", 0.5)
    assert harmonize_q006("D") == (3, "1 A 2 SM", 1.75)
    assert harmonize_q006("H") == (7, "2 A 5 SM", 4.5)
    assert harmonize_q006("M") == (12, "5 A 10 SM", 9.5)
    assert harmonize_q006("Q") == (16, "ACIMA DE 10 SM", 22.5)
    assert harmonize_q006(None) == (None, "NAO INFORMADO", None)
    assert harmonize_q006("Z") == (None, "NAO INFORMADO", None)


def test_salario_minimo_por_ano_bate_com_dicionarios_inep() -> None:
    assert SALARIO_MINIMO_POR_ANO == {
        2020: 1045.0,
        2021: 1100.0,
        2022: 1212.0,
        2023: 1320.0,
    }


@pytest.mark.parametrize(
    ("year", "code", "expected_year", "expected_bucket"),
    [
        (2020, 0, None, "NAO INFORMADO"),
        (2020, 1, 2019, "1 ANO"),
        (2020, 13, 2007, "MAIS DE 10 ANOS"),
        (2020, 14, 2006, "ANTES DE 2007"),
        (2021, 1, 2020, "1 ANO"),
        (2021, 14, 2007, "MAIS DE 10 ANOS"),
        (2021, 15, 2006, "ANTES DE 2007"),
        (2022, 1, 2021, "1 ANO"),
        (2022, 15, 2007, "MAIS DE 10 ANOS"),
        (2022, 16, 2006, "ANTES DE 2007"),
        (2023, 1, 2022, "1 ANO"),
        (2023, 3, 2020, "2 A 3 ANOS"),
        (2023, 5, 2018, "4 A 5 ANOS"),
        (2023, 10, 2013, "6 A 10 ANOS"),
        (2023, 16, 2007, "MAIS DE 10 ANOS"),
        (2023, 17, 2006, "ANTES DE 2007"),
        (2023, None, None, "NAO INFORMADO"),
    ],
)
def test_harmonize_ano_concluiu_por_edicao(
    year: int, code: int | None, expected_year: int | None, expected_bucket: str
) -> None:
    assert harmonize_ano_concluiu(year, code) == (expected_year, expected_bucket)


def test_max_ano_concluiu_code_rejeita_ano_invalido() -> None:
    assert max_ano_concluiu_code(2020) == 14
    assert max_ano_concluiu_code(2023) == 17
    with pytest.raises(ValueError, match="Ano nao suportado"):
        max_ano_concluiu_code(2019)


def test_regressao_cor_raca_codigo_6_de_2023_harmonizado() -> None:
    """Regressao: em 2023 o INEP adicionou codigo 6 ('Nao dispoe da informacao')."""
    assert COR_RACA_MAP[0] == "NAO DECLARADO"
    assert COR_RACA_MAP[6] == "NAO DECLARADO"


def test_classify_absenteeism_todos_cenarios() -> None:
    assert classify_absenteeism(1, 1, 1, 1) == {
        "IN_PRESENTE_DIA1": 1,
        "IN_PRESENTE_DIA2": 1,
        "IN_PRESENTE_TODOS": 1,
        "IN_AUSENTE_TOTAL": 0,
        "IN_AUSENTE_PARCIAL": 0,
        "IN_AUSENTE_QUALQUER": 0,
    }
    assert classify_absenteeism(0, 0, 0, 0) == {
        "IN_PRESENTE_DIA1": 0,
        "IN_PRESENTE_DIA2": 0,
        "IN_PRESENTE_TODOS": 0,
        "IN_AUSENTE_TOTAL": 1,
        "IN_AUSENTE_PARCIAL": 0,
        "IN_AUSENTE_QUALQUER": 1,
    }
    assert classify_absenteeism(0, 1, 1, 0) == {
        "IN_PRESENTE_DIA1": 1,
        "IN_PRESENTE_DIA2": 0,
        "IN_PRESENTE_TODOS": 0,
        "IN_AUSENTE_TOTAL": 0,
        "IN_AUSENTE_PARCIAL": 1,
        "IN_AUSENTE_QUALQUER": 1,
    }
    assert classify_absenteeism(2, 1, 1, 2) == {
        "IN_PRESENTE_DIA1": 1,
        "IN_PRESENTE_DIA2": 0,
        "IN_PRESENTE_TODOS": 0,
        "IN_AUSENTE_TOTAL": 0,
        "IN_AUSENTE_PARCIAL": 0,
        "IN_AUSENTE_QUALQUER": 0,
    }


def test_leakage_columns_contem_notas_e_presenca() -> None:
    for col in ("NU_NOTA_CN", "NU_NOTA_MT", "NU_NOTA_REDACAO", "TP_STATUS_REDACAO", "TP_PRESENCA_CN"):
        assert col in LEAKAGE_COLUMNS
