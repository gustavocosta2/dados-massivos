"""Testes unitarios e de regressao para a harmonizacao Silver (ENEM 2020-2023)."""

from __future__ import annotations

import pytest

from src.spark.common.harmonization import (
    COR_RACA_MAP,
    LEAKAGE_COLUMNS,
    Q006_FAIXA_SM,
    Q006_ORDINAL,
    Q006_PONTO_MEDIO_SM,
    SALARIO_MINIMO_POR_ANO,
    classify_absenteeism,
    harmonize_ano_concluiu,
    harmonize_q006,
    max_ano_concluiu_code,
)


def test_q006_harmonizacao_todas_faixas_e_normalizacao() -> None:
    assert len(Q006_ORDINAL) == 17
    assert len(Q006_FAIXA_SM) == 17
    assert len(Q006_PONTO_MEDIO_SM) == 17

    assert harmonize_q006("A") == (0, "Sem renda", 0.0)
    assert harmonize_q006(" b ") == (1, "Ate 1 SM", 0.5)
    assert harmonize_q006("D") == (3, "1 a 2 SM", 1.75)
    assert harmonize_q006("H") == (7, "2 a 5 SM", 4.5)
    assert harmonize_q006("M") == (12, "5 a 10 SM", 9.5)
    assert harmonize_q006("Q") == (16, "Acima de 10 SM", 22.5)
    assert harmonize_q006(None) == (None, "Nao informado", None)
    assert harmonize_q006("Z") == (None, "Nao informado", None)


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
        (2020, 0, None, "Nao informado"),
        (2020, 1, 2019, "1 ano"),
        (2020, 13, 2007, "Mais de 10 anos"),
        (2020, 14, 2006, "Antes de 2007"),
        (2021, 1, 2020, "1 ano"),
        (2021, 14, 2007, "Mais de 10 anos"),
        (2021, 15, 2006, "Antes de 2007"),
        (2022, 1, 2021, "1 ano"),
        (2022, 15, 2007, "Mais de 10 anos"),
        (2022, 16, 2006, "Antes de 2007"),
        (2023, 1, 2022, "1 ano"),
        (2023, 3, 2020, "2 a 3 anos"),
        (2023, 5, 2018, "4 a 5 anos"),
        (2023, 10, 2013, "6 a 10 anos"),
        (2023, 16, 2007, "Mais de 10 anos"),
        (2023, 17, 2006, "Antes de 2007"),
        (2023, None, None, "Nao informado"),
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
    assert COR_RACA_MAP[0] == "Nao declarado"
    assert COR_RACA_MAP[6] == "Nao declarado"


def test_classify_absenteeism_todos_cenarios() -> None:
    # Presente nos dois dias
    assert classify_absenteeism(1, 1, 1, 1) == {
        "IN_PRESENTE_DIA1": 1,
        "IN_PRESENTE_DIA2": 1,
        "IN_PRESENTE_TODOS": 1,
        "IN_AUSENTE_TOTAL": 0,
        "IN_AUSENTE_PARCIAL": 0,
        "IN_AUSENTE_QUALQUER": 0,
    }

    # Ausente nos dois dias
    assert classify_absenteeism(0, 0, 0, 0) == {
        "IN_PRESENTE_DIA1": 0,
        "IN_PRESENTE_DIA2": 0,
        "IN_PRESENTE_TODOS": 0,
        "IN_AUSENTE_TOTAL": 1,
        "IN_AUSENTE_PARCIAL": 0,
        "IN_AUSENTE_QUALQUER": 1,
    }

    # Presente no Dia 1 (CH/LC) e faltou ao Dia 2 (CN/MT) -> ausente parcial
    assert classify_absenteeism(0, 1, 1, 0) == {
        "IN_PRESENTE_DIA1": 1,
        "IN_PRESENTE_DIA2": 0,
        "IN_PRESENTE_TODOS": 0,
        "IN_AUSENTE_TOTAL": 0,
        "IN_AUSENTE_PARCIAL": 1,
        "IN_AUSENTE_QUALQUER": 1,
    }

    # Eliminado (codigo 2) nao conta como ausente nem presente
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
