"""Motor de calculo deterministico da inflacao pessoal, deflator reverso e projecao futura."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from src.bcb_client import (
    calcular_fator_acumulado_bcb,
    obter_cotacao_dolar_ano,
    obter_taxa_anual_serie,
)
from src.rules import (
    PerfilFamiliar,
    calcular_fator_educacao_composto,
    calcular_fator_saude_composto,
    exportar_perfil_dict,
    listar_eventos_demograficos_ano,
    perfil_padrao,
)
from src.schemas import (
    CATEGORIAS_OFICIAIS,
    CEM,
    DUAS_CASAS,
    ZERO,
    BenchmarksEconomicos,
    DadosCarregados,
    ItemGastoAtual,
    ItemOrcamentoBase,
    MetadadosRelatorio,
    ProjecaoAno,
    RelatorioInflacao,
    ResultadoCategoria,
    ResultadoReversoAno,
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


def resolver_fator_indexador(
    codigo: str,
    ano_inicio: int,
    ano_fim: int,
    dados: DadosCarregados,
    cache_bcb: dict[str, Any] | None = None,
    perfil: PerfilFamiliar | None = None,
) -> Decimal:
    """Resolve o fator acumulado entre ano_inicio e ano_fim via CSV manual ou BCB + regras."""
    if ano_inicio == ano_fim:
        return UM
    if ano_fim < ano_inicio:
        raise ValueError(f"ano_fim ({ano_fim}) nao pode ser menor que ano_inicio ({ano_inicio}).")

    if cache_bcb is None:
        chave_idx = (codigo, ano_inicio, ano_fim)
        if chave_idx not in dados.indexadores:
            raise KeyError(
                f"Indexador '{codigo}' nao encontrado para o periodo ({ano_inicio}, {ano_fim})."
            )
        return dados.indexadores[chave_idx].fator_acumulado

    anos_decorridos = ano_fim - ano_inicio
    perfil_efetivo = perfil if perfil is not None else perfil_padrao(ano_referencia=dados.ano_atual)

    if codigo == "ANS_SAUDE":
        fator_ipca = calcular_fator_acumulado_bcb(cache_bcb, "IPCA_GERAL", ano_inicio, ano_fim)
        return calcular_fator_saude_composto(
            fator_ipca_periodo=fator_ipca,
            anos_decorridos=anos_decorridos,
            perfil=perfil_efetivo,
            ano_inicio=ano_inicio,
            ano_fim=ano_fim,
        )

    if codigo == "EDUCACAO":
        fator_ipca = calcular_fator_acumulado_bcb(cache_bcb, "IPCA_GERAL", ano_inicio, ano_fim)
        return calcular_fator_educacao_composto(
            fator_ipca_periodo=fator_ipca,
            anos_decorridos=anos_decorridos,
            perfil=perfil_efetivo,
            ano_inicio=ano_inicio,
            ano_fim=ano_fim,
        )

    if codigo in cache_bcb.get("series_anuais", {}):
        return calcular_fator_acumulado_bcb(cache_bcb, codigo, ano_inicio, ano_fim)

    chave_csv = (codigo, ano_inicio, ano_fim)
    if chave_csv in dados.indexadores:
        return dados.indexadores[chave_csv].fator_acumulado

    # Para codigos customizados (ex: CUSTOM_50) em periodos diferentes do CSV, anualiza a taxa do CSV
    for (cod, ini, fim), idx_obj in dados.indexadores.items():
        if cod == codigo and fim > ini:
            taxa_anual_float = float(idx_obj.fator_acumulado) ** (1.0 / (fim - ini))
            return Decimal(str(round(taxa_anual_float, 6))) ** anos_decorridos

    return calcular_fator_acumulado_bcb(cache_bcb, "IPCA_GERAL", ano_inicio, ano_fim)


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


def calcular_benchmarks(
    cache_bcb: dict[str, Any],
    ano_base: int,
    ano_atual: int,
    total_base: Decimal,
    total_atual: Decimal,
) -> BenchmarksEconomicos:
    """Calcula benchmarks oficiais IPCA, IGP-M, Selic e Dolar PTAX para o periodo."""
    fator_ipca = calcular_fator_acumulado_bcb(cache_bcb, "IPCA_GERAL", ano_base, ano_atual)
    fator_igpm = calcular_fator_acumulado_bcb(cache_bcb, "IGPM", ano_base, ano_atual)
    fator_selic = calcular_fator_acumulado_bcb(cache_bcb, "SELIC", ano_base, ano_atual)
    dolar_base = obter_cotacao_dolar_ano(cache_bcb, ano_base)
    dolar_atual = obter_cotacao_dolar_ano(cache_bcb, ano_atual)

    return BenchmarksEconomicos(
        ipca_acumulado_pct=(fator_ipca - UM) * CEM,
        igpm_acumulado_pct=(fator_igpm - UM) * CEM,
        selic_acumulada_pct=(fator_selic - UM) * CEM,
        dolar_ano_base=dolar_base,
        dolar_ano_atual=dolar_atual,
        variacao_dolar_pct=_calcular_variacao_pct(dolar_atual, dolar_base),
        equivalente_usd_base=total_base / dolar_base if dolar_base > ZERO else ZERO,
        equivalente_usd_atual=total_atual / dolar_atual if dolar_atual > ZERO else ZERO,
    )


def calcular_simulador_reverso(
    dados: DadosCarregados,
    cache_bcb: dict[str, Any],
    perfil: PerfilFamiliar,
    anos_passados: tuple[int, ...] | None = None,
) -> tuple[ResultadoReversoAno, ...]:
    """Deflaciona o gasto atual para anos anteriores (quanto o padrao atual custaria no passado)."""
    anos_disponiveis = sorted(int(a) for a in cache_bcb["series_anuais"]["IPCA_GERAL"].keys())
    ano_min = max(anos_disponiveis[0], dados.ano_atual - 20)
    alvo_anos = (
        anos_passados
        if anos_passados is not None
        else tuple(range(ano_min, dados.ano_atual))
    )

    mapa_idx_sub = {
        (item.categoria, item.subcategoria): item.indexador_codigo for item in dados.orcamento_base
    }
    total_atual = sum((item.valor_mensal_atual for item in dados.gastos_atuais), ZERO)

    resultados: list[ResultadoReversoAno] = []
    for ano_passado in alvo_anos:
        if ano_passado >= dados.ano_atual or ano_passado < anos_disponiveis[0]:
            continue

        por_cat: dict[str, Decimal] = {cat: ZERO for cat in CATEGORIAS_OFICIAIS}
        total_passado = ZERO

        for item in dados.gastos_atuais:
            codigo = mapa_idx_sub.get((item.categoria, item.subcategoria), "IPCA_GERAL")
            fator = resolver_fator_indexador(
                codigo=codigo,
                ano_inicio=ano_passado,
                ano_fim=dados.ano_atual,
                dados=dados,
                cache_bcb=cache_bcb,
                perfil=perfil,
            )
            val_passado = item.valor_mensal_atual / fator if fator > ZERO else item.valor_mensal_atual
            por_cat[item.categoria] += val_passado
            total_passado += val_passado

        dolar_ano = obter_cotacao_dolar_ano(cache_bcb, ano_passado)
        fator_selic = calcular_fator_acumulado_bcb(cache_bcb, "SELIC", ano_passado, dados.ano_atual)
        fator_pessoal = total_atual / total_passado if total_passado > ZERO else UM

        resultados.append(
            ResultadoReversoAno(
                ano_passado=ano_passado,
                valor_equivalente_brl=total_passado,
                valor_equivalente_usd=total_passado / dolar_ano if dolar_ano > ZERO else ZERO,
                dolar_no_ano=dolar_ano,
                fator_inflacao_pessoal=fator_pessoal,
                inflacao_pessoal_ate_atual_pct=(fator_pessoal - UM) * CEM,
                selic_ate_atual_pct=(fator_selic - UM) * CEM,
                por_categoria={k: v for k, v in por_cat.items() if v > ZERO},
            )
        )

    return tuple(resultados)


def calcular_projecao_futura(
    dados: DadosCarregados,
    cache_bcb: dict[str, Any],
    perfil: PerfilFamiliar,
    horizonte_anos: int = 10,
) -> tuple[ProjecaoAno, ...]:
    """Projeta o orcamento mensal futuro ano a ano via Boletim Focus + regras ANS/Educacao."""
    if horizonte_anos <= 0:
        return ()

    mapa_idx_sub = {
        (item.categoria, item.subcategoria): item.indexador_codigo for item in dados.orcamento_base
    }
    valores_correntes: dict[tuple[str, str], Decimal] = {
        (item.categoria, item.subcategoria): item.valor_mensal_atual
        for item in dados.gastos_atuais
    }

    ipca_acumulado = UM
    projecoes: list[ProjecaoAno] = []

    for passo in range(1, horizonte_anos + 1):
        ano_proj = dados.ano_atual + passo
        ano_ant = ano_proj - 1

        fator_ipca_ano, _ = obter_taxa_anual_serie(cache_bcb, "IPCA_GERAL", ano_proj)
        ipca_acumulado *= fator_ipca_ano
        dolar_proj = obter_cotacao_dolar_ano(cache_bcb, ano_proj)

        por_cat: dict[str, Decimal] = {cat: ZERO for cat in CATEGORIAS_OFICIAIS}
        total_nominal = ZERO

        novos_valores: dict[tuple[str, str], Decimal] = {}
        for chave, valor_ant in valores_correntes.items():
            categoria, _sub = chave
            codigo = mapa_idx_sub.get(chave, "IPCA_GERAL")
            fator_ano = resolver_fator_indexador(
                codigo=codigo,
                ano_inicio=ano_ant,
                ano_fim=ano_proj,
                dados=dados,
                cache_bcb=cache_bcb,
                perfil=perfil,
            )
            valor_novo = valor_ant * fator_ano
            novos_valores[chave] = valor_novo
            por_cat[categoria] += valor_novo
            total_nominal += valor_novo

        valores_correntes = novos_valores
        eventos = tuple(listar_eventos_demograficos_ano(perfil, ano_proj))

        projecoes.append(
            ProjecaoAno(
                ano=ano_proj,
                total_nominal_brl=total_nominal,
                total_real_base_atual_brl=total_nominal / ipca_acumulado if ipca_acumulado > ZERO else total_nominal,
                total_usd=total_nominal / dolar_proj if dolar_proj > ZERO else ZERO,
                ipca_anual_pct=(fator_ipca_ano - UM) * CEM,
                dolar_projetado=dolar_proj,
                por_categoria={k: v for k, v in por_cat.items() if v >= ZERO and any(c == k for c, _ in valores_correntes)},
                eventos_demograficos=eventos,
            )
        )

    return tuple(projecoes)


def _compactar_series_para_dashboard(cache_bcb: dict[str, Any]) -> dict[str, Any]:
    """Compacta series anuais e Focus em formato leve para embutir no HTML interativo."""
    return {
        "ultima_atualizacao_iso": cache_bcb.get("ultima_atualizacao_iso"),
        "fonte": cache_bcb.get("fonte"),
        "metadados_series": cache_bcb.get("metadados_series", {}),
        "series_anuais": cache_bcb.get("series_anuais", {}),
        "focus": cache_bcb.get("focus", {}),
    }


def calcular_inflacao_pessoal(
    dados: DadosCarregados,
    data_geracao_iso: str | None = None,
    cache_bcb: dict[str, Any] | None = None,
    perfil: PerfilFamiliar | None = None,
    horizonte_projecao_anos: int = 10,
) -> RelatorioInflacao:
    """Calcula inflacao pessoal, benchmarks BCB, simulador reverso e projecao futura."""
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

    perfil_efetivo = (
        perfil
        if perfil is not None
        else (perfil_padrao(ano_referencia=dados.ano_atual) if cache_bcb is not None else None)
    )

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
            fator = resolver_fator_indexador(
                codigo=indexador_codigo,
                ano_inicio=dados.ano_base,
                ano_fim=dados.ano_atual,
                dados=dados,
                cache_bcb=cache_bcb,
                perfil=perfil_efetivo,
            )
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

    benchmarks: BenchmarksEconomicos | None = None
    reverso: tuple[ResultadoReversoAno, ...] = ()
    projecao: tuple[ProjecaoAno, ...] = ()
    series_embutidas: dict[str, Any] | None = None
    perfil_embutido: dict[str, Any] | None = None
    fonte_series = "CSV_MANUAL"

    if cache_bcb is not None and perfil_efetivo is not None:
        fonte_series = "BCB_SGS_E_FOCUS"
        benchmarks = calcular_benchmarks(
            cache_bcb=cache_bcb,
            ano_base=dados.ano_base,
            ano_atual=dados.ano_atual,
            total_base=total_base,
            total_atual=total_atual,
        )
        reverso = calcular_simulador_reverso(dados, cache_bcb, perfil_efetivo)
        projecao = calcular_projecao_futura(
            dados,
            cache_bcb,
            perfil_efetivo,
            horizonte_anos=horizonte_projecao_anos,
        )
        series_embutidas = _compactar_series_para_dashboard(cache_bcb)
        perfil_embutido = exportar_perfil_dict(perfil_efetivo)

    timestamp = (
        data_geracao_iso
        if data_geracao_iso is not None
        else datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )
    metadados = MetadadosRelatorio(
        ano_base=dados.ano_base,
        ano_atual=dados.ano_atual,
        data_geracao_iso=timestamp,
        fonte_series=fonte_series,
        horizonte_projecao_anos=len(projecao),
    )

    relatorio = RelatorioInflacao(
        metadados=metadados,
        resumo_geral=resumo,
        detalhamento_categorias=tuple(resultados_categorias),
        benchmarks=benchmarks,
        simulador_reverso=reverso,
        projecao_futura=projecao,
        series_bcb_embutidas=series_embutidas,
        perfil_familiar_embutido=perfil_embutido,
    )
    validar_consistencia_matematica(relatorio)
    return relatorio
