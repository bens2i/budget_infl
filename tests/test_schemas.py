"""Testes unitarios para o modulo src.schemas."""

from decimal import Decimal

import pytest

from src.schemas import (
    BenchmarksEconomicos,
    CATEGORIAS_OFICIAIS,
    DadosCarregados,
    Indexador,
    ItemGastoAtual,
    ItemOrcamentoBase,
    MetadadosRelatorio,
    ProjecaoAno,
    ResultadoReversoAno,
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


def test_dataclasses_fase2_benchmarks_reverso_e_projecao() -> None:
    meta = MetadadosRelatorio(2020, 2026, "2026-12-07T00:00:00+00:00", "BCB_SGS_E_FOCUS", 10)
    assert meta.fonte_series == "BCB_SGS_E_FOCUS"
    assert meta.horizonte_projecao_anos == 10

    bench = BenchmarksEconomicos(
        ipca_acumulado_pct=Decimal("40.02"),
        igpm_acumulado_pct=Decimal("35.42"),
        selic_acumulada_pct=Decimal("90.03"),
        dolar_ano_base=Decimal("5.15"),
        dolar_ano_atual=Decimal("5.19"),
        variacao_dolar_pct=Decimal("0.72"),
        equivalente_usd_base=Decimal("3883.50"),
        equivalente_usd_atual=Decimal("5780.35"),
    )
    assert bench.selic_acumulada_pct == Decimal("90.03")

    rev = ResultadoReversoAno(
        ano_passado=2018,
        valor_equivalente_brl=Decimal("18500.00"),
        valor_equivalente_usd=Decimal("5068.49"),
        dolar_no_ano=Decimal("3.65"),
        fator_inflacao_pessoal=Decimal("1.6216"),
        inflacao_pessoal_ate_atual_pct=Decimal("62.16"),
        selic_ate_atual_pct=Decimal("105.40"),
        por_categoria={"Moradia": Decimal("5800.00")},
    )
    assert rev.ano_passado == 2018

    proj = ProjecaoAno(
        ano=2028,
        total_nominal_brl=Decimal("33800.00"),
        total_real_base_atual_brl=Decimal("30900.00"),
        total_usd=Decimal("6132.08"),
        ipca_anual_pct=Decimal("4.00"),
        dolar_projetado=Decimal("5.512"),
        por_categoria={"Saude": Decimal("5100.00")},
        eventos_demograficos=({"tipo": "ANS_FAIXA_ETARIA", "descricao": "Titular 44-48"},),
    )
    assert proj.ano == 2028

