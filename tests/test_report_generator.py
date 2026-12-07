"""Testes unitarios para o modulo src.report_generator."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from src.calculator import calcular_inflacao_pessoal
from src.loader import carregar_cache_bcb_opcional, carregar_dados, carregar_perfil_opcional
from src.report_generator import gerar_dashboard_html, gerar_json, gerar_relatorios
from src.schemas import MetadadosRelatorio, RelatorioInflacao, ResumoGeral


def test_gerar_json_estrutura_e_precisao_matematica(tmp_path: Path) -> None:
    dados = carregar_dados()
    relatorio = calcular_inflacao_pessoal(dados, data_geracao_iso="2026-06-01T12:00:00+00:00")

    caminho_json = gerar_json(relatorio, tmp_path / "resultado.json")
    assert caminho_json.exists()

    conteudo = json.loads(caminho_json.read_text(encoding="utf-8"))
    assert conteudo["metadados"] == {
        "ano_base": 2020,
        "ano_atual": 2026,
        "data_geracao_iso": "2026-06-01T12:00:00+00:00",
        "fonte_series": "CSV_MANUAL",
        "horizonte_projecao_anos": 0,
    }

    resumo = conteudo["resumo_geral"]
    assert resumo["total_base"] == 20000.0
    assert resumo["total_corrigido_inflacao"] == 29128.0
    assert resumo["total_atual_real"] == 30000.0
    assert resumo["inflacao_pessoal_acumulada_pct"] == 45.64
    assert resumo["variacao_total_real_pct"] == 50.0
    assert resumo["efeito_inflacao_brl"] == 9128.0
    assert resumo["efeito_estilo_vida_brl"] == 872.0

    categorias = conteudo["detalhamento_categorias"]
    assert len(categorias) == 7
    soma_base = sum(Decimal(str(c["total_base"])) for c in categorias)
    assert abs(soma_base - Decimal(str(resumo["total_base"]))) < Decimal("0.01")


def test_gerar_dashboard_html_autocontido_com_chartjs_e_simulador(tmp_path: Path) -> None:
    dados = carregar_dados()
    relatorio = calcular_inflacao_pessoal(dados, data_geracao_iso="2026-06-01T12:00:00+00:00")

    caminho_html = gerar_dashboard_html(relatorio, tmp_path / "dashboard.html")
    assert caminho_html.exists()

    html = caminho_html.read_text(encoding="utf-8")
    assert "chart.js" in html.lower()
    assert 'id="dados-relatorio"' in html
    assert '"total_base": 20000.0' in html
    assert 'id="comparisonChart"' in html
    assert 'id="sliderProjInflacao"' in html
    assert 'id="categorySliders"' in html
    assert "Restaurar Cenario Real" in html


def test_gerar_relatorios_cria_ambos_arquivos(tmp_path: Path) -> None:
    dados = carregar_dados()
    relatorio = calcular_inflacao_pessoal(dados)

    caminho_json, caminho_html = gerar_relatorios(
        relatorio,
        diretorio_saida=tmp_path,
        diretorio_docs=tmp_path / "docs",
    )
    assert (tmp_path / "docs" / "index.html").exists()
    assert (tmp_path / "docs" / ".nojekyll").exists()
    assert (tmp_path / "docs" / "index.html").read_text(encoding="utf-8") == caminho_html.read_text(
        encoding="utf-8"
    )
    assert caminho_json == tmp_path / "resultado.json"
    assert caminho_html == tmp_path / "dashboard.html"
    assert caminho_json.stat().st_size > 0
    assert caminho_html.stat().st_size > 0


def test_gerar_json_bloqueia_relatorio_inconsistente(tmp_path: Path) -> None:
    invalido = RelatorioInflacao(
        metadados=MetadadosRelatorio(2020, 2026, "2026-01-01T00:00:00+00:00"),
        resumo_geral=ResumoGeral(
            total_base=Decimal("20000.00"),
            total_corrigido_inflacao=Decimal("29000.00"),
            total_atual_real=Decimal("30000.00"),
            inflacao_pessoal_acumulada_pct=Decimal("45.00"),
            variacao_total_real_pct=Decimal("50.00"),
            efeito_inflacao_brl=Decimal("9000.00"),
            efeito_estilo_vida_brl=Decimal("500.00"),  # Diverge em R$ 500
        ),
        detalhamento_categorias=(),
    )

    with pytest.raises(AssertionError):
        gerar_json(invalido, tmp_path / "resultado.json")
    assert not (tmp_path / "resultado.json").exists()


def test_gerar_dashboard_fase2_quatro_abas_bcb_e_metodologia(tmp_path: Path) -> None:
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
    caminho_json, caminho_html = gerar_relatorios(
        relatorio,
        diretorio_saida=tmp_path,
        diretorio_docs=tmp_path / "docs",
    )
    assert (tmp_path / "docs" / "index.html").exists()
    assert (tmp_path / "docs" / ".nojekyll").exists()
    assert (tmp_path / "docs" / "index.html").read_text(encoding="utf-8") == caminho_html.read_text(
        encoding="utf-8"
    )

    conteudo_json = json.loads(caminho_json.read_text(encoding="utf-8"))
    assert conteudo_json["metadados"]["fonte_series"] == "BCB_SGS_E_FOCUS"
    assert "benchmarks" in conteudo_json
    assert len(conteudo_json["simulador_reverso"]) >= 10
    assert len(conteudo_json["projecao_futura"]) == 10

    html = caminho_html.read_text(encoding="utf-8")
    assert 'data-tab="comparador"' in html
    assert 'data-tab="reverso"' in html
    assert 'data-tab="projecao"' in html
    assert 'data-tab="metodologia"' in html
    assert 'id="selectAnoBase"' in html
    assert 'id="selectAnoReverso"' in html
    assert 'id="inputTotalBaseMensal"' in html
    assert 'id="inputTotalAtualMensal"' in html
    assert 'id="inputRevAtualMensal"' in html
    assert 'id="sliderSpreadSaude"' in html
    assert 'id="sliderSpreadEducacao"' in html
    assert 'id="familyEditor"' in html
    assert 'id="metodFooterMeta"' in html
    assert 'id="metodSyncStatus"' in html
    assert 'id="btnAtualizarDados"' in html
    assert "sincronizarDadosBcbAoVivo" in html
    assert 'data-goatcounter="https://bens2i.goatcounter.com/count"' in html
    assert "TOTAL ANUAL (x12 meses)" in html
    assert "Atual Anual (x12)" not in html
    assert "mobile-scroll-hint" in html
    assert "RN 63 / RN 563" in html
    assert "BCB SGS" not in html
    assert "Series oficiais do Banco Central" not in html

