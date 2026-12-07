"""Motor de calculo deterministico da inflacao pessoal e decomposicao por categoria."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from src.schemas import (
    CATEGORIAS_OFICIAIS,
    CEM,
    DUAS_CASAS,
    ZERO,
    DadosCarregados,
    ItemGastoAtual,
    ItemOrcamentoBase,
    MetadadosRelatorio,
    RelatorioInflacao,
    ResultadoCategoria,
    ResultadoSubcategoria,
    ResumoGeral,
)

UM = Decimal("1")
INDEXADOR_NOVO_GASTO = "NOVO_GASTO"
FATOR_NEUTRO = Decimal("1.0000")


def _calcular_variacao_pct(valor_final: Decimal, valor_base: Decimal) -> Decimal:
    """Calcula ((valor_final / valor_base) - 1) * 100 mantendo precisao total em Decimal."""
    if valor_base == ZERO:
        return ZERO
    return ((valor_final / valor_base) - UM) * CEM


def validar_consistencia_matematica(relatorio: RelatorioInflacao) -> None:
    """Executa provas reais e asserts obrigatorios de consistencia matematica."""
    resumo = relatorio.resumo_geral
    categorias = relatorio.detalhamento_categorias

    soma_cat_base = sum((cat.total_base for cat in categorias), ZERO)
    soma_cat_corrigido = sum((cat.total_corrigido_inflacao for cat in categorias), ZERO)
    soma_cat_atual = sum((cat.total_atual_real for cat in categorias), ZERO)

    assert abs(soma_cat_base - resumo.total_base) < DUAS_CASAS, (
        f"Inconsistencia em total_base: soma categorias={soma_cat_base}, resumo={resumo.total_base}"
    )
    assert abs(soma_cat_corrigido - resumo.total_corrigido_inflacao) < DUAS_CASAS, (
        f"Inconsistencia em total_corrigido: soma categorias={soma_cat_corrigido}, "
        f"resumo={resumo.total_corrigido_inflacao}"
    )
    assert abs(soma_cat_atual - resumo.total_atual_real) < DUAS_CASAS, (
        f"Inconsistencia em total_atual_real: soma categorias={soma_cat_atual}, "
        f"resumo={resumo.total_atual_real}"
    )
    assert (
        abs((resumo.total_base + resumo.efeito_inflacao_brl + resumo.efeito_estilo_vida_brl) - resumo.total_atual_real)
        < DUAS_CASAS
    ), (
        "Prova real geral falhou: "
        f"{resumo.total_base} + {resumo.efeito_inflacao_brl} + {resumo.efeito_estilo_vida_brl} "
        f"!= {resumo.total_atual_real}"
    )

    for cat in categorias:
        soma_sub_base = sum((sub.valor_mensal_base for sub in cat.subcategorias), ZERO)
        soma_sub_corrigido = sum((sub.valor_corrigido_inflacao for sub in cat.subcategorias), ZERO)
        soma_sub_atual = sum((sub.valor_mensal_atual for sub in cat.subcategorias), ZERO)

        assert abs(soma_sub_base - cat.total_base) < DUAS_CASAS
        assert abs(soma_sub_corrigido - cat.total_corrigido_inflacao) < DUAS_CASAS
        assert abs(soma_sub_atual - cat.total_atual_real) < DUAS_CASAS
        assert (
            abs((cat.total_base + cat.efeito_inflacao_brl + cat.efeito_estilo_vida_brl) - cat.total_atual_real)
            < DUAS_CASAS
        )

        for sub in cat.subcategorias:
            assert (
                sub.valor_mensal_base + sub.efeito_inflacao_brl + sub.efeito_estilo_vida_brl
                == sub.valor_mensal_atual
            ), (
                f"Prova real falhou em {sub.categoria}/{sub.subcategoria}: "
                f"{sub.valor_mensal_base} + {sub.efeito_inflacao_brl} + {sub.efeito_estilo_vida_brl} "
                f"!= {sub.valor_mensal_atual}"
            )


def calcular_inflacao_pessoal(
    dados: DadosCarregados,
    data_geracao_iso: str | None = None,
) -> RelatorioInflacao:
    """Calcula inflacao pessoal e decompoe efeitos por subcategoria, categoria e total geral."""
    mapa_base: dict[tuple[str, str], ItemOrcamentoBase] = {
        (item.categoria, item.subcategoria): item for item in dados.orcamento_base
    }
    mapa_atual: dict[tuple[str, str], ItemGastoAtual] = {
        (item.categoria, item.subcategoria): item for item in dados.gastos_atuais
    }

    chaves_ordenadas: list[tuple[str, str]] = list(mapa_base.keys())
    for chave in mapa_atual:
        if chave not in mapa_base:
            chaves_ordenadas.append(chave)

    subcategorias_por_cat: dict[str, list[ResultadoSubcategoria]] = {
        cat: [] for cat in CATEGORIAS_OFICIAIS
    }

    for chave in chaves_ordenadas:
        categoria, subcategoria = chave
        item_base = mapa_base.get(chave)
        item_atual = mapa_atual.get(chave)

        if item_base is not None:
            valor_base = item_base.valor_mensal_base
            indexador_codigo = item_base.indexador_codigo
            chave_idx = (indexador_codigo, dados.ano_base, dados.ano_atual)
            if chave_idx not in dados.indexadores:
                raise KeyError(
                    f"Indexador '{indexador_codigo}' nao encontrado para o periodo "
                    f"({dados.ano_base}, {dados.ano_atual})."
                )
            fator = dados.indexadores[chave_idx].fator_acumulado
        else:
            valor_base = ZERO
            indexador_codigo = INDEXADOR_NOVO_GASTO
            fator = FATOR_NEUTRO

        valor_atual = item_atual.valor_mensal_atual if item_atual is not None else ZERO

        valor_corrigido = valor_base * fator
        efeito_inflacao = valor_corrigido - valor_base
        efeito_estilo_vida = valor_atual - valor_corrigido

        inflacao_pct = _calcular_variacao_pct(valor_corrigido, valor_base)
        variacao_real_pct = _calcular_variacao_pct(valor_atual, valor_base)

        sub_resultado = ResultadoSubcategoria(
            categoria=categoria,
            subcategoria=subcategoria,
            indexador_codigo=indexador_codigo,
            fator_acumulado=fator,
            valor_mensal_base=valor_base,
            valor_corrigido_inflacao=valor_corrigido,
            valor_mensal_atual=valor_atual,
            inflacao_pessoal_acumulada_pct=inflacao_pct,
            variacao_total_real_pct=variacao_real_pct,
            efeito_inflacao_brl=efeito_inflacao,
            efeito_estilo_vida_brl=efeito_estilo_vida,
        )
        subcategorias_por_cat[categoria].append(sub_resultado)

    resultados_categorias: list[ResultadoCategoria] = []
    for categoria in CATEGORIAS_OFICIAIS:
        subs = tuple(subcategorias_por_cat[categoria])
        if not subs:
            continue

        cat_base = sum((s.valor_mensal_base for s in subs), ZERO)
        cat_corrigido = sum((s.valor_corrigido_inflacao for s in subs), ZERO)
        cat_atual = sum((s.valor_mensal_atual for s in subs), ZERO)
        cat_inflacao_brl = cat_corrigido - cat_base
        cat_estilo_vida_brl = cat_atual - cat_corrigido

        resultados_categorias.append(
            ResultadoCategoria(
                categoria=categoria,
                total_base=cat_base,
                total_corrigido_inflacao=cat_corrigido,
                total_atual_real=cat_atual,
                inflacao_pessoal_acumulada_pct=_calcular_variacao_pct(cat_corrigido, cat_base),
                variacao_total_real_pct=_calcular_variacao_pct(cat_atual, cat_base),
                efeito_inflacao_brl=cat_inflacao_brl,
                efeito_estilo_vida_brl=cat_estilo_vida_brl,
                subcategorias=subs,
            )
        )

    total_base = sum((c.total_base for c in resultados_categorias), ZERO)
    total_corrigido = sum((c.total_corrigido_inflacao for c in resultados_categorias), ZERO)
    total_atual = sum((c.total_atual_real for c in resultados_categorias), ZERO)
    efeito_inflacao_total = total_corrigido - total_base
    efeito_estilo_vida_total = total_atual - total_corrigido

    resumo = ResumoGeral(
        total_base=total_base,
        total_corrigido_inflacao=total_corrigido,
        total_atual_real=total_atual,
        inflacao_pessoal_acumulada_pct=_calcular_variacao_pct(total_corrigido, total_base),
        variacao_total_real_pct=_calcular_variacao_pct(total_atual, total_base),
        efeito_inflacao_brl=efeito_inflacao_total,
        efeito_estilo_vida_brl=efeito_estilo_vida_total,
    )

    timestamp = (
        data_geracao_iso
        if data_geracao_iso is not None
        else datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )
    metadados = MetadadosRelatorio(
        ano_base=dados.ano_base,
        ano_atual=dados.ano_atual,
        data_geracao_iso=timestamp,
    )

    relatorio = RelatorioInflacao(
        metadados=metadados,
        resumo_geral=resumo,
        detalhamento_categorias=tuple(resultados_categorias),
    )
    validar_consistencia_matematica(relatorio)
    return relatorio
