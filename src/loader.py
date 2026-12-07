"""Leitura UTF-8 e validacao rigida dos arquivos CSV de entrada."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from src.bcb_client import SERIES_SGS_PERCENTUAIS, carregar_cache_bcb
from src.rules import PerfilFamiliar, carregar_perfil_familiar, perfil_padrao
from src.schemas import (
    COLUNAS_GASTOS_ATUAIS,
    COLUNAS_INDEXADORES,
    COLUNAS_ORCAMENTO_BASE,
    DadosCarregados,
    Indexador,
    ItemGastoAtual,
    ItemOrcamentoBase,
    validar_ano,
)

INDEXADORES_DINAMICOS_SUPORTADOS: frozenset[str] = frozenset(
    set(SERIES_SGS_PERCENTUAIS.keys()) | {"DOLAR_PTAX", "ANS_SAUDE", "EDUCACAO"}
)

logger = logging.getLogger(__name__)

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
DIR_DADOS_PADRAO = RAIZ_PROJETO / "data"


def _ler_csv_rigido(caminho: Path, colunas_obrigatorias: tuple[str, ...]) -> pd.DataFrame:
    """Le um CSV em UTF-8 preservando strings exatas e valida existencia, conteudo e schema."""
    if not caminho.exists() or not caminho.is_file():
        msg = f"Arquivo CSV obrigatorio ausente: {caminho}"
        logger.error(msg)
        raise FileNotFoundError(msg)

    try:
        df = pd.read_csv(
            caminho,
            sep=",",
            encoding="utf-8",
            dtype=str,
            keep_default_na=False,
        )
    except EmptyDataError as exc:
        msg = f"Arquivo CSV vazio (sem cabecalho): {caminho}"
        logger.error(msg)
        raise ValueError(msg) from exc
    except ParserError as exc:
        msg = f"Erro de formatacao CSV em {caminho}: {exc}"
        logger.error(msg)
        raise ValueError(msg) from exc

    colunas_encontradas = [str(col).strip() for col in df.columns]
    df.columns = colunas_encontradas

    faltantes = [col for col in colunas_obrigatorias if col not in colunas_encontradas]
    if faltantes:
        msg = f"Colunas obrigatorias faltantes em {caminho.name}: {', '.join(faltantes)}"
        logger.error(msg)
        raise ValueError(msg)

    if df.empty:
        msg = f"Arquivo CSV nao possui linhas de dados: {caminho}"
        logger.error(msg)
        raise ValueError(msg)

    return df


def carregar_orcamento_base(caminho: Path) -> tuple[ItemOrcamentoBase, ...]:
    """Carrega e valida data/orcamento_base.csv."""
    df = _ler_csv_rigido(caminho, COLUNAS_ORCAMENTO_BASE)
    itens: list[ItemOrcamentoBase] = []
    chaves_vistas: set[tuple[str, str]] = set()
    anos_encontrados: set[int] = set()

    for idx, linha in df.iterrows():
        numero_linha = int(idx) + 2
        try:
            item = ItemOrcamentoBase(
                ano_base=linha["ano_base"],
                categoria=linha["categoria"],
                subcategoria=linha["subcategoria"],
                valor_mensal_base=linha["valor_mensal_base"],
                indexador_codigo=linha["indexador_codigo"],
            )
        except ValueError as exc:
            msg = f"Erro em {caminho.name} (linha {numero_linha}): {exc}"
            logger.error(msg)
            raise ValueError(msg) from exc

        chave = (item.categoria, item.subcategoria)
        if chave in chaves_vistas:
            msg = (
                f"Subcategoria duplicada em {caminho.name} (linha {numero_linha}): "
                f"{item.categoria} / {item.subcategoria}"
            )
            logger.error(msg)
            raise ValueError(msg)

        chaves_vistas.add(chave)
        anos_encontrados.add(item.ano_base)
        itens.append(item)

    if len(anos_encontrados) != 1:
        msg = f"Multiplos valores de ano_base encontrados em {caminho.name}: {sorted(anos_encontrados)}"
        logger.error(msg)
        raise ValueError(msg)

    return tuple(itens)


def carregar_gastos_atuais(caminho: Path) -> tuple[ItemGastoAtual, ...]:
    """Carrega e valida data/gastos_atuais.csv."""
    df = _ler_csv_rigido(caminho, COLUNAS_GASTOS_ATUAIS)
    itens: list[ItemGastoAtual] = []
    chaves_vistas: set[tuple[str, str]] = set()
    anos_encontrados: set[int] = set()

    for idx, linha in df.iterrows():
        numero_linha = int(idx) + 2
        try:
            item = ItemGastoAtual(
                ano_atual=linha["ano_atual"],
                categoria=linha["categoria"],
                subcategoria=linha["subcategoria"],
                valor_mensal_atual=linha["valor_mensal_atual"],
            )
        except ValueError as exc:
            msg = f"Erro em {caminho.name} (linha {numero_linha}): {exc}"
            logger.error(msg)
            raise ValueError(msg) from exc

        chave = (item.categoria, item.subcategoria)
        if chave in chaves_vistas:
            msg = (
                f"Subcategoria duplicada em {caminho.name} (linha {numero_linha}): "
                f"{item.categoria} / {item.subcategoria}"
            )
            logger.error(msg)
            raise ValueError(msg)

        chaves_vistas.add(chave)
        anos_encontrados.add(item.ano_atual)
        itens.append(item)

    if len(anos_encontrados) != 1:
        msg = f"Multiplos valores de ano_atual encontrados em {caminho.name}: {sorted(anos_encontrados)}"
        logger.error(msg)
        raise ValueError(msg)

    return tuple(itens)


def carregar_indexadores(caminho: Path) -> dict[tuple[str, int, int], Indexador]:
    """Carrega e valida data/indexadores.csv indexado por (codigo, ano_inicio, ano_fim)."""
    df = _ler_csv_rigido(caminho, COLUNAS_INDEXADORES)
    indexadores: dict[tuple[str, int, int], Indexador] = {}

    for idx, linha in df.iterrows():
        numero_linha = int(idx) + 2
        try:
            indexador = Indexador(
                indexador_codigo=linha["indexador_codigo"],
                descricao=linha["descricao"],
                ano_inicio=linha["ano_inicio"],
                ano_fim=linha["ano_fim"],
                fator_acumulado=linha["fator_acumulado"],
            )
        except ValueError as exc:
            msg = f"Erro em {caminho.name} (linha {numero_linha}): {exc}"
            logger.error(msg)
            raise ValueError(msg) from exc

        chave = (indexador.indexador_codigo, indexador.ano_inicio, indexador.ano_fim)
        if chave in indexadores:
            msg = (
                f"Indexador duplicado em {caminho.name} (linha {numero_linha}): "
                f"{indexador.indexador_codigo} ({indexador.ano_inicio}-{indexador.ano_fim})"
            )
            logger.error(msg)
            raise ValueError(msg)

        indexadores[chave] = indexador

    return indexadores


def carregar_cache_bcb_opcional(diretorio_dados: Path | None = None) -> dict[str, Any] | None:
    """Carrega data/series_bcb.json se existir; caso contrario retorna None."""
    pasta = diretorio_dados if diretorio_dados is not None else DIR_DADOS_PADRAO
    caminho = pasta / "series_bcb.json"
    if not caminho.exists():
        return None
    return carregar_cache_bcb(caminho)


def carregar_perfil_opcional(
    diretorio_dados: Path | None = None,
    ano_referencia: int = 2026,
) -> PerfilFamiliar:
    """Carrega data/perfil_familiar.json se existir; caso contrario usa o perfil padrao."""
    pasta = diretorio_dados if diretorio_dados is not None else DIR_DADOS_PADRAO
    caminho = pasta / "perfil_familiar.json"
    if not caminho.exists():
        return perfil_padrao(ano_referencia=ano_referencia)
    return carregar_perfil_familiar(caminho)


def carregar_dados(
    diretorio_dados: Path | None = None,
    arquivo_base: Path | None = None,
    arquivo_atuais: Path | None = None,
    arquivo_indexadores: Path | None = None,
    ano_base_override: int | None = None,
    permitir_resolucao_bcb: bool = False,
) -> DadosCarregados:
    """Carrega todos os CSVs e valida integridade temporal e referencial."""
    pasta = diretorio_dados if diretorio_dados is not None else DIR_DADOS_PADRAO
    caminho_base = arquivo_base if arquivo_base is not None else pasta / "orcamento_base.csv"
    caminho_atuais = arquivo_atuais if arquivo_atuais is not None else pasta / "gastos_atuais.csv"
    caminho_indexadores = (
        arquivo_indexadores if arquivo_indexadores is not None else pasta / "indexadores.csv"
    )

    orcamento_base = carregar_orcamento_base(caminho_base)
    gastos_atuais = carregar_gastos_atuais(caminho_atuais)
    indexadores = carregar_indexadores(caminho_indexadores)

    ano_base = (
        validar_ano(ano_base_override, "ano_base_override")
        if ano_base_override is not None
        else orcamento_base[0].ano_base
    )
    ano_atual = gastos_atuais[0].ano_atual

    if ano_atual < ano_base:
        msg = f"ano_atual ({ano_atual}) nao pode ser menor que ano_base ({ano_base})."
        logger.error(msg)
        raise ValueError(msg)

    for item in orcamento_base:
        chave_idx = (item.indexador_codigo, ano_base, ano_atual)
        tem_csv = chave_idx in indexadores
        tem_dinamico = permitir_resolucao_bcb and (
            item.indexador_codigo in INDEXADORES_DINAMICOS_SUPORTADOS
            or any(cod == item.indexador_codigo for cod, _, _ in indexadores)
        )
        if not tem_csv and not tem_dinamico:
            msg = (
                f"Indexador '{item.indexador_codigo}' nao encontrado em {caminho_indexadores.name} "
                f"para o periodo ({ano_base}, {ano_atual})."
            )
            logger.error(msg)
            raise KeyError(msg)

    logger.info(
        "Dados carregados com sucesso: %d itens base (%d), %d itens atuais (%d), %d indexadores.",
        len(orcamento_base),
        ano_base,
        len(gastos_atuais),
        ano_atual,
        len(indexadores),
    )

    return DadosCarregados(
        ano_base=ano_base,
        ano_atual=ano_atual,
        orcamento_base=orcamento_base,
        gastos_atuais=gastos_atuais,
        indexadores=indexadores,
    )
