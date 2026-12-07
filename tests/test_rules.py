"""Testes unitarios para o modulo src.rules (faixas ANS e ciclos escolares)."""

from decimal import Decimal

import pytest

from src.rules import (
    FAIXAS_ANS_PADRAO,
    MembroFamilia,
    PerfilFamiliar,
    calcular_fator_ciclo_escolar_periodo,
    calcular_fator_educacao_composto,
    calcular_fator_etaria_ans_periodo,
    calcular_fator_saude_composto,
    carregar_perfil_familiar,
    listar_eventos_demograficos_ano,
    obter_ciclo_escolar,
    obter_faixa_ans,
)


def test_tabela_ans_respeita_regras_regulatorias_rn63() -> None:
    assert len(FAIXAS_ANS_PADRAO) == 10
    fator_primeira = FAIXAS_ANS_PADRAO[0][3]
    fator_setima = FAIXAS_ANS_PADRAO[6][3]
    fator_decima = FAIXAS_ANS_PADRAO[9][3]

    # Ultima faixa <= 6x a primeira
    assert fator_decima <= fator_primeira * Decimal("6.00")
    # Variacao 7a -> 10a <= variacao 1a -> 7a
    var_1_7 = (fator_setima / fator_primeira) - Decimal("1")
    var_7_10 = (fator_decima / fator_setima) - Decimal("1")
    assert var_7_10 <= var_1_7


def test_carregar_perfil_familiar_padrao() -> None:
    perfil = carregar_perfil_familiar()
    assert perfil.ano_referencia == 2026
    assert perfil.spread_saude_aa_pct == Decimal("4.50")
    assert perfil.spread_educacao_aa_pct == Decimal("3.00")
    assert len(perfil.membros) == 4


def test_transicao_faixa_etaria_ans_e_eventos() -> None:
    perfil = PerfilFamiliar(
        ano_referencia=2026,
        spread_saude_aa_pct=Decimal("4.50"),
        spread_educacao_aa_pct=Decimal("3.00"),
        membros=(MembroFamilia("Titular", "titular", 43, Decimal("1.00"), False),),
    )
    # Em 2026: 43 anos (39-43 -> 2.10). Em 2027: 44 anos (44-48 -> 2.55)
    assert obter_faixa_ans(43) == ("39-43", Decimal("2.10"))
    assert obter_faixa_ans(44) == ("44-48", Decimal("2.55"))

    fator_etaria = calcular_fator_etaria_ans_periodo(perfil, 2026, 2027)
    assert fator_etaria == Decimal("2.55") / Decimal("2.10")

    fator_saude = calcular_fator_saude_composto(
        fator_ipca_periodo=Decimal("1.05"),
        anos_decorridos=1,
        perfil=perfil,
        ano_inicio=2026,
        ano_fim=2027,
    )
    esperado = Decimal("1.05") * Decimal("1.045") * (Decimal("2.55") / Decimal("2.10"))
    assert fator_saude == esperado

    eventos = listar_eventos_demograficos_ano(perfil, 2027)
    assert len(eventos) == 1
    assert eventos[0]["tipo"] == "ANS_FAIXA_ETARIA"
    assert "44-48" in eventos[0]["descricao"]


def test_transicao_ciclo_escolar_e_encerramento_pos_graduacao() -> None:
    perfil = PerfilFamiliar(
        ano_referencia=2026,
        spread_saude_aa_pct=Decimal("4.50"),
        spread_educacao_aa_pct=Decimal("3.00"),
        membros=(MembroFamilia("Filho", "filho", 22, Decimal("0.50"), True),),
    )
    assert obter_ciclo_escolar(22) == ("Graduacao", Decimal("1.75"))
    assert obter_ciclo_escolar(23) == ("Formado (Encerrado)", Decimal("0.00"))

    # Em 2027, filho faz 23 anos -> mensalidade encerra (fator 0)
    fator_ciclo = calcular_fator_ciclo_escolar_periodo(perfil, 2026, 2027)
    assert fator_ciclo == Decimal("0")

    fator_educ = calcular_fator_educacao_composto(
        fator_ipca_periodo=Decimal("1.04"),
        anos_decorridos=1,
        perfil=perfil,
        ano_inicio=2026,
        ano_fim=2027,
    )
    assert fator_educ == Decimal("0")

    eventos = listar_eventos_demograficos_ano(perfil, 2027)
    assert any(e["tipo"] == "CICLO_ESCOLAR" and "encerramento" in e["descricao"] for e in eventos)


def test_validacao_perfil_invalido() -> None:
    with pytest.raises(ValueError):
        MembroFamilia("Teste", "desconhecido", 30, Decimal("1.00"))

    with pytest.raises(ValueError):
        PerfilFamiliar(2026, Decimal("99.0"), Decimal("3.0"), ())
