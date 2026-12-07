"""Testes unitarios para o modulo src.calculator."""

from decimal import Decimal

import pytest

from src.calculator import (
    INDEXADOR_NOVO_GASTO,
    calcular_inflacao_pessoal,
    validar_consistencia_matematica,
)
from src.loader import carregar_cache_bcb_opcional, carregar_dados, carregar_perfil_opcional
from src.schemas import (
    DadosCarregados,
    Indexador,
    ItemGastoAtual,
    ItemOrcamentoBase,
    MetadadosRelatorio,
    RelatorioInflacao,
    ResumoGeral,
    arredondar_decimal,
)


def test_calculo_cenario_referencia_2020_2026() -> None:
    dados = carregar_dados()
    relatorio = calcular_inflacao_pessoal(dados, data_geracao_iso="2026-01-01T00:00:00+00:00")

    resumo = relatorio.resumo_geral
    assert resumo.total_base == Decimal("20000.00")
    assert resumo.total_corrigido_inflacao == Decimal("29128.00")
    assert resumo.total_atual_real == Decimal("30000.00")
    assert resumo.efeito_inflacao_brl == Decimal("9128.00")
    assert resumo.efeito_estilo_vida_brl == Decimal("872.00")
    assert arredondar_decimal(resumo.inflacao_pessoal_acumulada_pct) == Decimal("45.64")
    assert arredondar_decimal(resumo.variacao_total_real_pct) == Decimal("50.00")
    assert len(relatorio.detalhamento_categorias) == 7

    # Prova real exata em Decimal
    assert (
        resumo.total_base + resumo.efeito_inflacao_brl + resumo.efeito_estilo_vida_brl
        == resumo.total_atual_real
    )


def test_precisao_intermediaria_decimal_sem_perda_arredondamento() -> None:
    dados = DadosCarregados(
        ano_base=2020,
        ano_atual=2026,
        orcamento_base=(
            ItemOrcamentoBase(2020, "Moradia", "Item A", Decimal("333.33"), "IDX"),
            ItemOrcamentoBase(2020, "Moradia", "Item B", Decimal("333.33"), "IDX"),
            ItemOrcamentoBase(2020, "Moradia", "Item C", Decimal("333.34"), "IDX"),
        ),
        gastos_atuais=(
            ItemGastoAtual(2026, "Moradia", "Item A", Decimal("500.00")),
            ItemGastoAtual(2026, "Moradia", "Item B", Decimal("500.00")),
            ItemGastoAtual(2026, "Moradia", "Item C", Decimal("500.00")),
        ),
        indexadores={
            ("IDX", 2020, 2026): Indexador("IDX", "Teste", 2020, 2026, Decimal("1.3333"))
        },
    )

    relatorio = calcular_inflacao_pessoal(dados)
    # 1000.00 * 1.3333 = 1333.30 exato sem erro de arredondamento intermediario
    assert relatorio.resumo_geral.total_corrigido_inflacao == Decimal("1333.300000")
    assert arredondar_decimal(relatorio.resumo_geral.total_corrigido_inflacao) == Decimal("1333.30")
    assert (
        relatorio.resumo_geral.total_base
        + relatorio.resumo_geral.efeito_inflacao_brl
        + relatorio.resumo_geral.efeito_estilo_vida_brl
        == relatorio.resumo_geral.total_atual_real
    )


def test_subcategoria_nova_em_gastos_atuais_e_extinta_no_atual() -> None:
    dados = DadosCarregados(
        ano_base=2020,
        ano_atual=2026,
        orcamento_base=(
            ItemOrcamentoBase(2020, "Lazer", "TV a Cabo", Decimal("300.00"), "IPCA"),
        ),
        gastos_atuais=(
            ItemGastoAtual(2026, "Lazer", "Clube", Decimal("500.00")),
        ),
        indexadores={
            ("IPCA", 2020, 2026): Indexador("IPCA", "IPCA", 2020, 2026, Decimal("1.4000"))
        },
    )

    relatorio = calcular_inflacao_pessoal(dados)
    cat_lazer = relatorio.detalhamento_categorias[0]
    por_nome = {sub.subcategoria: sub for sub in cat_lazer.subcategorias}

    # Subcategoria extinta: base=300, corrigido=420, atual=0 -> estilo_vida=-420
    assert por_nome["TV a Cabo"].valor_mensal_atual == Decimal("0")
    assert por_nome["TV a Cabo"].efeito_inflacao_brl == Decimal("120.0000")
    assert por_nome["TV a Cabo"].efeito_estilo_vida_brl == Decimal("-420.0000")

    # Subcategoria nova: base=0, corrigido=0, atual=500 -> estilo_vida=+500
    assert por_nome["Clube"].indexador_codigo == INDEXADOR_NOVO_GASTO
    assert por_nome["Clube"].valor_mensal_base == Decimal("0")
    assert por_nome["Clube"].efeito_inflacao_brl == Decimal("0")
    assert por_nome["Clube"].efeito_estilo_vida_brl == Decimal("500.00")

    # Total Lazer: base=300, corrigido=420, atual=500 -> inflacao=+120, estilo_vida=+80
    assert cat_lazer.total_base == Decimal("300.00")
    assert cat_lazer.total_corrigido_inflacao == Decimal("420.0000")
    assert cat_lazer.total_atual_real == Decimal("500.00")
    assert cat_lazer.efeito_estilo_vida_brl == Decimal("80.0000")


def test_validar_consistencia_detecta_adulteracao() -> None:
    relatorio_inconsistente = RelatorioInflacao(
        metadados=MetadadosRelatorio(2020, 2026, "2026-01-01T00:00:00+00:00"),
        resumo_geral=ResumoGeral(
            total_base=Decimal("1000.00"),
            total_corrigido_inflacao=Decimal("1400.00"),
            total_atual_real=Decimal("1500.00"),
            inflacao_pessoal_acumulada_pct=Decimal("40.00"),
            variacao_total_real_pct=Decimal("50.00"),
            efeito_inflacao_brl=Decimal("400.00"),
            efeito_estilo_vida_brl=Decimal("99.00"),  # Divergente em R$ 1.00
        ),
        detalhamento_categorias=(),
    )

    with pytest.raises(AssertionError):
        validar_consistencia_matematica(relatorio_inconsistente)


def test_calculo_completo_com_bcb_reverso_e_projecao_futura() -> None:
    dados = carregar_dados(permitir_resolucao_bcb=True)
    cache_bcb = carregar_cache_bcb_opcional()
    perfil = carregar_perfil_opcional()
    assert cache_bcb is not None

    relatorio = calcular_inflacao_pessoal(
        dados,
        cache_bcb=cache_bcb,
        perfil=perfil,
        horizonte_projecao_anos=10,
    )

    assert relatorio.metadados.fonte_series == "BCB_SGS_E_FOCUS"
    assert relatorio.benchmarks is not None
    assert relatorio.benchmarks.ipca_acumulado_pct > Decimal("30")
    assert relatorio.benchmarks.selic_acumulada_pct > Decimal("50")
    assert relatorio.benchmarks.dolar_ano_atual > Decimal("3")

    # Simulador reverso deve gerar equivalentes menores no passado que hoje
    assert len(relatorio.simulador_reverso) >= 10
    reverso_2020 = next(r for r in relatorio.simulador_reverso if r.ano_passado == 2020)
    assert reverso_2020.valor_equivalente_brl < relatorio.resumo_geral.total_atual_real
    assert reverso_2020.valor_equivalente_usd > Decimal("0")

    # Projecao futura de 10 anos (2027..2036) com eventos demograficos ANS e escolares
    assert len(relatorio.projecao_futura) == 10
    assert relatorio.projecao_futura[0].ano == 2027
    assert relatorio.projecao_futura[-1].ano == 2036
    assert relatorio.projecao_futura[-1].total_nominal_brl > relatorio.resumo_geral.total_atual_real

    todos_eventos = [e for p in relatorio.projecao_futura for e in p.eventos_demograficos]
    assert any(e["tipo"] == "ANS_FAIXA_ETARIA" for e in todos_eventos)
    assert any(e["tipo"] == "CICLO_ESCOLAR" for e in todos_eventos)

