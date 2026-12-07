"""Testes unitarios para o modulo src.schemas."""

from decimal import Decimal

import pytest

from src.schemas import (
    CATEGORIAS_OFICIAIS,
    DadosCarregados,
    Indexador,
    ItemGastoAtual,
    ItemOrcamentoBase,
    arredondar_decimal,
    parse_decimal_nao_negativo,
    parse_fator_positivo,
    validar_ano,
    validar_categoria,
)


def test_lista_fechada_de_sete_categorias() -> None:
    assert len(CATEGORIAS_OFICIAIS) == 7
    assert CATEGORIAS_OFICIAIS == (
        "Moradia",
        "Alimentacao",
        "Saude",
        "Educacao",
        "Transporte",
        "Lazer",
        "Servicos_Outros",
    )


def test_validar_categoria_aceita_oficiais_e_rejeita_desconhecida() -> None:
    for categoria in CATEGORIAS_OFICIAIS:
        assert validar_categoria(categoria) == categoria
    assert validar_categoria("  Moradia  ") == "Moradia"

    with pytest.raises(ValueError, match="Categoria invalida"):
        validar_categoria("Investimentos")


def test_arredondar_decimal_round_half_up() -> None:
    assert arredondar_decimal(Decimal("10.005")) == Decimal("10.01")
    assert arredondar_decimal(Decimal("10.015")) == Decimal("10.02")
    assert arredondar_decimal(Decimal("10.004")) == Decimal("10.00")

    with pytest.raises(ValueError):
        arredondar_decimal(Decimal("NaN"))


def test_validadores_numericos_e_ano() -> None:
    assert validar_ano(2020, "ano_base") == 2020
    assert validar_ano("2026", "ano_atual") == 2026

    for invalido in [None, True, 99, 10000, "20a6", ""]:
        with pytest.raises(ValueError):
            validar_ano(invalido, "ano")

    assert parse_decimal_nao_negativo("0.00", "valor") == Decimal("0.00")
    assert parse_decimal_nao_negativo("1234.56", "valor") == Decimal("1234.56")
    for invalido in ["-0.01", "NaN", "Infinity", "abc", "", None, True, 10.5]:
        with pytest.raises(ValueError):
            parse_decimal_nao_negativo(invalido, "valor")

    assert parse_fator_positivo("1.4500") == Decimal("1.4500")
    for invalido in ["0", "0.0000", "-1.20", "NaN", "texto"]:
        with pytest.raises(ValueError):
            parse_fator_positivo(invalido)


def test_dataclasses_de_entrada_validam_campos() -> None:
    item_base = ItemOrcamentoBase(
        ano_base=2020,
        categoria="Alimentacao",
        subcategoria="Supermercado",
        valor_mensal_base=Decimal("2600.00"),
        indexador_codigo="IPCA_ALIM",
    )
    assert item_base.valor_mensal_base == Decimal("2600.00")

    item_atual = ItemGastoAtual(
        ano_atual=2026,
        categoria="Alimentacao",
        subcategoria="Supermercado",
        valor_mensal_atual=Decimal("4000.00"),
    )
    assert item_atual.valor_mensal_atual == Decimal("4000.00")

    indexador = Indexador(
        indexador_codigo="IPCA_ALIM",
        descricao="IPCA Alimentacao",
        ano_inicio=2020,
        ano_fim=2026,
        fator_acumulado=Decimal("1.4600"),
    )
    assert indexador.fator_acumulado == Decimal("1.4600")

    with pytest.raises(ValueError):
        Indexador(
            indexador_codigo="IPCA",
            descricao="Invalido",
            ano_inicio=2026,
            ano_fim=2020,
            fator_acumulado=Decimal("1.10"),
        )

    with pytest.raises(ValueError):
        DadosCarregados(
            ano_base=2026,
            ano_atual=2020,
            orcamento_base=(item_base,),
            gastos_atuais=(item_atual,),
            indexadores={("IPCA_ALIM", 2020, 2026): indexador},
        )
