"""Testes unitarios para o modulo src.bcb_client (offline via mocks)."""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from src.bcb_client import (
    agregar_dolar_anual,
    calcular_fator_acumulado_bcb,
    carregar_cache_bcb,
    compor_serie_percentual_anual,
    obter_cotacao_dolar_ano,
    sincronizar_dados_bcb,
)
from src.schemas import arredondar_decimal


def _fake_fetcher(url: str) -> Any:
    if "ExpectativasMercadoAnuais" in url:
        if "IPCA" in url:
            return {
                "value": [
                    {"Data": "2026-05-01", "DataReferencia": "2026", "Mediana": 4.5},
                    {"Data": "2026-05-01", "DataReferencia": "2027", "Mediana": 4.0},
                ]
            }
        if "IGP-M" in url:
            return {
                "value": [
                    {"Data": "2026-05-01", "DataReferencia": "2026", "Mediana": 5.0},
                    {"Data": "2026-05-01", "DataReferencia": "2027", "Mediana": 4.5},
                ]
            }
        if "Selic" in url:
            return {
                "value": [
                    {"Data": "2026-05-01", "DataReferencia": "2026", "Mediana": 12.0},
                    {"Data": "2026-05-01", "DataReferencia": "2027", "Mediana": 10.5},
                ]
            }
        return {
            "value": [
                {"Data": "2026-05-01", "DataReferencia": "2026", "Mediana": 5.8},
                {"Data": "2026-05-01", "DataReferencia": "2027", "Mediana": 5.9},
            ]
        }

    if "bcdata.sgs.3698" in url:
        return [
            {"data": "01/01/2020", "valor": "5.00"},
            {"data": "01/02/2020", "valor": "5.00"},
            {"data": "01/01/2021", "valor": "5.50"},
            {"data": "01/02/2021", "valor": "5.50"},
        ]

    # Series percentuais: 12 meses de 1.00% em 2021 (fator = 1.01^12)
    return [
        {"data": f"01/{mes:02d}/2020", "valor": "0.50"} for mes in range(1, 13)
    ] + [
        {"data": f"01/{mes:02d}/2021", "valor": "1.00"} for mes in range(1, 13)
    ]


def test_compor_serie_percentual_anual_em_decimal() -> None:
    obs = [(2021, mes, Decimal("1.00")) for mes in range(1, 13)]
    composta = compor_serie_percentual_anual(obs)
    fator = Decimal(composta["2021"]["fator_anual"])
    esperado = (Decimal("1.01") ** 12).quantize(Decimal("0.000001"))
    assert fator == esperado
    assert composta["2021"]["meses_disponiveis"] == 12


def test_agregar_dolar_anual() -> None:
    obs = [
        (2020, 1, Decimal("4.00")),
        (2020, 2, Decimal("6.00")),
        (2021, 1, Decimal("5.50")),
        (2021, 2, Decimal("5.50")),
    ]
    agregado = agregar_dolar_anual(obs)
    assert Decimal(agregado["2020"]["valor_medio"]) == Decimal("5.0000")
    assert Decimal(agregado["2021"]["valor_medio"]) == Decimal("5.5000")
    assert Decimal(agregado["2021"]["fator_anual"]) == Decimal("1.100000")


def test_sincronizar_e_carregar_cache_bcb_offline(tmp_path: Path) -> None:
    cache_path = tmp_path / "series_bcb.json"
    dados = sincronizar_dados_bcb(
        caminho_cache=cache_path,
        ano_inicio=2020,
        ano_fim=2021,
        fetcher=_fake_fetcher,
    )
    assert cache_path.exists()
    carregado = carregar_cache_bcb(cache_path)
    assert carregado["series_anuais"]["IPCA_GERAL"]["2021"]["meses_disponiveis"] == 12
    assert carregado["focus"]["indicadores"]["IPCA_GERAL"]["2027"]["mediana"] == "4.0000"

    # Fator 2020 -> 2021 para IPCA_GERAL: 1.01^12 ~= 1.126825
    fator_ipca = calcular_fator_acumulado_bcb(carregado, "IPCA_GERAL", 2020, 2021)
    assert arredondar_decimal(fator_ipca) == Decimal("1.13")

    # Dolar 2020 -> 2021: 5.50 / 5.00 = 1.10
    fator_dolar = calcular_fator_acumulado_bcb(carregado, "DOLAR_PTAX", 2020, 2021)
    assert fator_dolar == Decimal("1.1")
    assert obter_cotacao_dolar_ano(dados, 2027) == Decimal("5.9000")


def test_carregar_cache_ausente_dispara_erro(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        carregar_cache_bcb(tmp_path / "inexistente.json")
