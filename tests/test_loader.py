"""Testes unitarios para o modulo src.loader."""

from decimal import Decimal
from pathlib import Path

import pytest

from src.loader import carregar_cache_bcb_opcional, carregar_dados, carregar_perfil_opcional


def _escrever_csvs_validos(pasta: Path) -> None:
    (pasta / "orcamento_base.csv").write_text(
        "ano_base,categoria,subcategoria,valor_mensal_base,indexador_codigo\n"
        "2020,Moradia,Aluguel,4000.00,IGPM\n"
        "2020,Alimentacao,Supermercado,2000.00,IPCA_ALIM\n",
        encoding="utf-8",
    )
    (pasta / "gastos_atuais.csv").write_text(
        "ano_atual,categoria,subcategoria,valor_mensal_atual\n"
        "2026,Moradia,Aluguel,6200.00\n"
        "2026,Alimentacao,Supermercado,3100.00\n",
        encoding="utf-8",
    )
    (pasta / "indexadores.csv").write_text(
        "indexador_codigo,descricao,ano_inicio,ano_fim,fator_acumulado\n"
        "IGPM,IGP-M Acumulado,2020,2026,1.5000\n"
        "IPCA_ALIM,IPCA Alimentacao,2020,2026,1.4600\n",
        encoding="utf-8",
    )


def test_carregar_dados_exemplo_padrao() -> None:
    dados = carregar_dados()
    assert dados.ano_base == 2020
    assert dados.ano_atual == 2026
    assert sum(item.valor_mensal_base for item in dados.orcamento_base) == Decimal("20000.00")
    assert sum(item.valor_mensal_atual for item in dados.gastos_atuais) == Decimal("30000.00")
    assert len(dados.indexadores) == 7


def test_erro_arquivo_ausente(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "indexadores.csv").unlink()

    with pytest.raises(FileNotFoundError):
        carregar_dados(tmp_path)


def test_erro_arquivo_vazio_ou_colunas_faltantes(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "orcamento_base.csv").write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="vazio"):
        carregar_dados(tmp_path)

    _escrever_csvs_validos(tmp_path)
    (tmp_path / "gastos_atuais.csv").write_text(
        "ano_atual,categoria,subcategoria\n2026,Moradia,Aluguel\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Colunas obrigatorias faltantes"):
        carregar_dados(tmp_path)


def test_erro_categoria_fora_da_lista_fechada(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "orcamento_base.csv").write_text(
        "ano_base,categoria,subcategoria,valor_mensal_base,indexador_codigo\n"
        "2020,Criptomoedas,Bitcoin,1000.00,IGPM\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Categoria invalida"):
        carregar_dados(tmp_path)


def test_erro_integridade_referencial_indexador_ausente(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "orcamento_base.csv").write_text(
        "ano_base,categoria,subcategoria,valor_mensal_base,indexador_codigo\n"
        "2020,Moradia,Aluguel,4000.00,INDICE_INEXISTENTE\n",
        encoding="utf-8",
    )

    with pytest.raises(KeyError, match="INDICE_INEXISTENTE"):
        carregar_dados(tmp_path)


def test_erro_indexador_periodo_divergente(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "indexadores.csv").write_text(
        "indexador_codigo,descricao,ano_inicio,ano_fim,fator_acumulado\n"
        "IGPM,IGP-M Acumulado,2020,2025,1.5000\n"
        "IPCA_ALIM,IPCA Alimentacao,2020,2026,1.4600\n",
        encoding="utf-8",
    )

    with pytest.raises(KeyError, match="IGPM"):
        carregar_dados(tmp_path)


def test_erro_valores_negativos_nan_ou_texto_invalido(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "orcamento_base.csv").write_text(
        "ano_base,categoria,subcategoria,valor_mensal_base,indexador_codigo\n"
        "2020,Moradia,Aluguel,-100.00,IGPM\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="negativo"):
        carregar_dados(tmp_path)

    _escrever_csvs_validos(tmp_path)
    (tmp_path / "gastos_atuais.csv").write_text(
        "ano_atual,categoria,subcategoria,valor_mensal_atual\n"
        "2026,Moradia,Aluguel,NaN\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="finito"):
        carregar_dados(tmp_path)

    _escrever_csvs_validos(tmp_path)
    (tmp_path / "indexadores.csv").write_text(
        "indexador_codigo,descricao,ano_inicio,ano_fim,fator_acumulado\n"
        "IGPM,IGP-M Acumulado,2020,2026,invalido\n"
        "IPCA_ALIM,IPCA Alimentacao,2020,2026,1.4600\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="numerico invalido"):
        carregar_dados(tmp_path)


def test_erro_ano_atual_menor_que_ano_base(tmp_path: Path) -> None:
    _escrever_csvs_validos(tmp_path)
    (tmp_path / "gastos_atuais.csv").write_text(
        "ano_atual,categoria,subcategoria,valor_mensal_atual\n"
        "2019,Moradia,Aluguel,6200.00\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="nao pode ser menor"):
        carregar_dados(tmp_path)


def test_carregar_dados_com_ano_base_override_e_contexto_bcb() -> None:
    dados = carregar_dados(ano_base_override=2015, permitir_resolucao_bcb=True)
    assert dados.ano_base == 2015
    assert dados.ano_atual == 2026

    cache = carregar_cache_bcb_opcional()
    assert cache is not None
    assert "IPCA_GERAL" in cache["series_anuais"]

    perfil = carregar_perfil_opcional()
    assert perfil.spread_saude_aa_pct == Decimal("4.50")
    assert perfil.spread_educacao_aa_pct == Decimal("3.00")

