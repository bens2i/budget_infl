"""Geracao dos artefatos auditaveis output/resultado.json e output/dashboard.html."""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.calculator import validar_consistencia_matematica
from src.schemas import (
    DUAS_CASAS,
    QUATRO_CASAS,
    BenchmarksEconomicos,
    ProjecaoAno,
    RelatorioInflacao,
    ResultadoCategoria,
    ResultadoReversoAno,
    ResultadoSubcategoria,
    arredondar_decimal,
)

logger = logging.getLogger(__name__)

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
DIR_TEMPLATES_PADRAO = RAIZ_PROJETO / "templates"
DIR_OUTPUT_PADRAO = RAIZ_PROJETO / "output"
DIR_DOCS_PADRAO = RAIZ_PROJETO / "docs"


def _fmt_num(valor: Decimal, precisao: Decimal = DUAS_CASAS) -> float:
    """Aplica ROUND_HALF_UP na exportacao final e converte para float JSON."""
    return float(arredondar_decimal(valor, precisao))


def _serializar_subcategoria(sub: ResultadoSubcategoria) -> dict[str, Any]:
    return {
        "categoria": sub.categoria,
        "subcategoria": sub.subcategoria,
        "indexador_codigo": sub.indexador_codigo,
        "fator_acumulado": _fmt_num(sub.fator_acumulado, QUATRO_CASAS),
        "valor_mensal_base": _fmt_num(sub.valor_mensal_base),
        "valor_corrigido_inflacao": _fmt_num(sub.valor_corrigido_inflacao),
        "valor_mensal_atual": _fmt_num(sub.valor_mensal_atual),
        "inflacao_pessoal_acumulada_pct": _fmt_num(sub.inflacao_pessoal_acumulada_pct),
        "variacao_total_real_pct": _fmt_num(sub.variacao_total_real_pct),
        "efeito_inflacao_brl": _fmt_num(sub.efeito_inflacao_brl),
        "efeito_estilo_vida_brl": _fmt_num(sub.efeito_estilo_vida_brl),
    }


def _serializar_categoria(cat: ResultadoCategoria) -> dict[str, Any]:
    return {
        "categoria": cat.categoria,
        "total_base": _fmt_num(cat.total_base),
        "total_corrigido_inflacao": _fmt_num(cat.total_corrigido_inflacao),
        "total_atual_real": _fmt_num(cat.total_atual_real),
        "inflacao_pessoal_acumulada_pct": _fmt_num(cat.inflacao_pessoal_acumulada_pct),
        "variacao_total_real_pct": _fmt_num(cat.variacao_total_real_pct),
        "efeito_inflacao_brl": _fmt_num(cat.efeito_inflacao_brl),
        "efeito_estilo_vida_brl": _fmt_num(cat.efeito_estilo_vida_brl),
        "subcategorias": [_serializar_subcategoria(sub) for sub in cat.subcategorias],
    }


def _serializar_benchmarks(bench: BenchmarksEconomicos) -> dict[str, Any]:
    return {
        "ipca_acumulado_pct": _fmt_num(bench.ipca_acumulado_pct),
        "igpm_acumulado_pct": _fmt_num(bench.igpm_acumulado_pct),
        "selic_acumulada_pct": _fmt_num(bench.selic_acumulada_pct),
        "dolar_ano_base": _fmt_num(bench.dolar_ano_base, QUATRO_CASAS),
        "dolar_ano_atual": _fmt_num(bench.dolar_ano_atual, QUATRO_CASAS),
        "variacao_dolar_pct": _fmt_num(bench.variacao_dolar_pct),
        "equivalente_usd_base": _fmt_num(bench.equivalente_usd_base),
        "equivalente_usd_atual": _fmt_num(bench.equivalente_usd_atual),
    }


def _serializar_reverso(item: ResultadoReversoAno) -> dict[str, Any]:
    return {
        "ano_passado": item.ano_passado,
        "valor_equivalente_brl": _fmt_num(item.valor_equivalente_brl),
        "valor_equivalente_usd": _fmt_num(item.valor_equivalente_usd),
        "dolar_no_ano": _fmt_num(item.dolar_no_ano, QUATRO_CASAS),
        "fator_inflacao_pessoal": _fmt_num(item.fator_inflacao_pessoal, QUATRO_CASAS),
        "inflacao_pessoal_ate_atual_pct": _fmt_num(item.inflacao_pessoal_ate_atual_pct),
        "selic_ate_atual_pct": _fmt_num(item.selic_ate_atual_pct),
        "por_categoria": {cat: _fmt_num(val) for cat, val in item.por_categoria.items()},
    }


def _serializar_projecao(item: ProjecaoAno) -> dict[str, Any]:
    return {
        "ano": item.ano,
        "total_nominal_brl": _fmt_num(item.total_nominal_brl),
        "total_real_base_atual_brl": _fmt_num(item.total_real_base_atual_brl),
        "total_usd": _fmt_num(item.total_usd),
        "ipca_anual_pct": _fmt_num(item.ipca_anual_pct),
        "dolar_projetado": _fmt_num(item.dolar_projetado, QUATRO_CASAS),
        "por_categoria": {cat: _fmt_num(val) for cat, val in item.por_categoria.items()},
        "eventos_demograficos": list(item.eventos_demograficos),
    }


def serializar_relatorio(
    relatorio: RelatorioInflacao,
    incluir_series_bcb: bool = False,
) -> dict[str, Any]:
    """Valida consistencia matematica obrigatoria e serializa o relatorio em dict."""
    validar_consistencia_matematica(relatorio)
    resumo = relatorio.resumo_geral

    payload: dict[str, Any] = {
        "metadados": {
            "ano_base": relatorio.metadados.ano_base,
            "ano_atual": relatorio.metadados.ano_atual,
            "data_geracao_iso": relatorio.metadados.data_geracao_iso,
            "fonte_series": relatorio.metadados.fonte_series,
            "horizonte_projecao_anos": relatorio.metadados.horizonte_projecao_anos,
        },
        "resumo_geral": {
            "total_base": _fmt_num(resumo.total_base),
            "total_corrigido_inflacao": _fmt_num(resumo.total_corrigido_inflacao),
            "total_atual_real": _fmt_num(resumo.total_atual_real),
            "inflacao_pessoal_acumulada_pct": _fmt_num(resumo.inflacao_pessoal_acumulada_pct),
            "variacao_total_real_pct": _fmt_num(resumo.variacao_total_real_pct),
            "efeito_inflacao_brl": _fmt_num(resumo.efeito_inflacao_brl),
            "efeito_estilo_vida_brl": _fmt_num(resumo.efeito_estilo_vida_brl),
        },
        "detalhamento_categorias": [
            _serializar_categoria(cat) for cat in relatorio.detalhamento_categorias
        ],
    }

    if relatorio.benchmarks is not None:
        payload["benchmarks"] = _serializar_benchmarks(relatorio.benchmarks)
    if relatorio.simulador_reverso:
        payload["simulador_reverso"] = [_serializar_reverso(r) for r in relatorio.simulador_reverso]
    if relatorio.projecao_futura:
        payload["projecao_futura"] = [_serializar_projecao(p) for p in relatorio.projecao_futura]
    if relatorio.perfil_familiar_embutido is not None:
        payload["perfil_familiar"] = relatorio.perfil_familiar_embutido
    if incluir_series_bcb and relatorio.series_bcb_embutidas is not None:
        payload["series_bcb"] = relatorio.series_bcb_embutidas

    return payload


def gerar_json(relatorio: RelatorioInflacao, caminho_saida: Path | None = None) -> Path:
    """Valida provas reais e grava output/resultado.json em UTF-8."""
    destino = caminho_saida if caminho_saida is not None else DIR_OUTPUT_PADRAO / "resultado.json"
    destino.parent.mkdir(parents=True, exist_ok=True)

    payload = serializar_relatorio(relatorio, incluir_series_bcb=False)

    soma_cat_base = sum(Decimal(str(c["total_base"])) for c in payload["detalhamento_categorias"])
    resumo_base = Decimal(str(payload["resumo_geral"]["total_base"]))
    resumo_infl = Decimal(str(payload["resumo_geral"]["efeito_inflacao_brl"]))
    resumo_estilo = Decimal(str(payload["resumo_geral"]["efeito_estilo_vida_brl"]))
    resumo_atual = Decimal(str(payload["resumo_geral"]["total_atual_real"]))

    assert abs(soma_cat_base - resumo_base) < DUAS_CASAS
    assert abs((resumo_base + resumo_infl + resumo_estilo) - resumo_atual) < DUAS_CASAS

    destino.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logger.info("Relatorio JSON gerado com sucesso em %s", destino)
    return destino


def gerar_dashboard_html(
    relatorio: RelatorioInflacao,
    caminho_saida: Path | None = None,
    diretorio_templates: Path | None = None,
) -> Path:
    """Renderiza output/dashboard.html autocontido com 4 abas e series BCB inline."""
    destino = caminho_saida if caminho_saida is not None else DIR_OUTPUT_PADRAO / "dashboard.html"
    pasta_templates = (
        diretorio_templates if diretorio_templates is not None else DIR_TEMPLATES_PADRAO
    )
    destino.parent.mkdir(parents=True, exist_ok=True)

    payload_dashboard = serializar_relatorio(relatorio, incluir_series_bcb=True)
    dados_json_inline = json.dumps(payload_dashboard, ensure_ascii=False).replace("</", "<\\/")

    env = Environment(
        loader=FileSystemLoader(str(pasta_templates)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("dashboard.html.j2")
    html_renderizado = template.render(
        relatorio=payload_dashboard,
        dados_json_inline=dados_json_inline,
    )

    destino.write_text(html_renderizado, encoding="utf-8")
    logger.info("Dashboard HTML gerado com sucesso em %s", destino)
    return destino


def gerar_relatorios(
    relatorio: RelatorioInflacao,
    diretorio_saida: Path | None = None,
    diretorio_templates: Path | None = None,
    diretorio_docs: Path | None = None,
) -> tuple[Path, Path]:
    """Gera resultado.json, dashboard.html e sincroniza docs/index.html para GitHub Pages."""
    pasta_saida = diretorio_saida if diretorio_saida is not None else DIR_OUTPUT_PADRAO
    caminho_json = gerar_json(relatorio, pasta_saida / "resultado.json")
    caminho_html = gerar_dashboard_html(
        relatorio,
        pasta_saida / "dashboard.html",
        diretorio_templates=diretorio_templates,
    )

    pasta_docs = (
        diretorio_docs
        if diretorio_docs is not None
        else (DIR_DOCS_PADRAO if diretorio_saida is None else None)
    )
    if pasta_docs is not None:
        pasta_docs.mkdir(parents=True, exist_ok=True)
        destino_pages = pasta_docs / "index.html"
        destino_pages.write_text(caminho_html.read_text(encoding="utf-8"), encoding="utf-8")
        nojekyll = pasta_docs / ".nojekyll"
        if not nojekyll.exists():
            nojekyll.write_text("", encoding="utf-8")
        logger.info("Pagina GitHub Pages sincronizada em %s", destino_pages)

    return caminho_json, caminho_html
