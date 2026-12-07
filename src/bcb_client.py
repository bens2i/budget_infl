"""Cliente oficial das APIs publicas do Banco Central (SGS e Olinda/Focus) com cache offline."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from src.schemas import CEM, QUATRO_CASAS, ZERO, arredondar_decimal

logger = logging.getLogger(__name__)

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
CACHE_BCB_PADRAO = RAIZ_PROJETO / "data" / "series_bcb.json"

UM = Decimal("1")
ANO_INICIAL_PADRAO = 2000

SERIES_SGS_PERCENTUAIS: dict[str, dict[str, Any]] = {
    "IPCA_GERAL": {"codigo": 433, "descricao": "IPCA Geral (IBGE - mensal %)"},
    "IGPM": {"codigo": 189, "descricao": "IGP-M (FGV - mensal %)"},
    "SELIC": {"codigo": 4390, "descricao": "Taxa Selic acumulada no mes (%)"},
    "IPCA_ALIM": {"codigo": 1635, "descricao": "IPCA - Alimentacao e Bebidas (mensal %)"},
    "IPCA_HAB": {"codigo": 1636, "descricao": "IPCA - Habitacao (mensal %)"},
    "IPCA_TRANSP": {"codigo": 1639, "descricao": "IPCA - Transportes (mensal %)"},
    "IPCA_SAUDE": {"codigo": 1641, "descricao": "IPCA - Saude e Cuidados Pessoais (mensal %)"},
    "IPCA_DESP_PESS": {"codigo": 1642, "descricao": "IPCA - Despesas Pessoais (mensal %)"},
    "IPCA_EDUC": {"codigo": 1643, "descricao": "IPCA - Educacao (mensal %)"},
}

SERIE_DOLAR_PTAX = {
    "codigo_interno": "DOLAR_PTAX",
    "codigo": 3698,
    "descricao": "Dolar Comercial PTAX Venda - Media Mensal (R$/US$)",
}

INDICADORES_FOCUS: dict[str, str] = {
    "IPCA_GERAL": "IPCA",
    "IGPM": "IGP-M",
    "DOLAR_PTAX": "Câmbio",
    "SELIC": "Selic",
}

SGS_BASE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
FOCUS_BASE_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    "ExpectativasMercadoAnuais"
)

FetcherFn = Callable[[str], Any]


@dataclass(frozen=True)
class SerieAnualPonto:
    """Ponto anual consolidado de uma serie economica."""

    ano: int
    fator_anual: Decimal
    taxa_anual_pct: Decimal
    meses_disponiveis: int
    valor_medio: Decimal | None = None
    origem: str = "BCB_SGS"


def _http_get_json(url: str, timeout: int = 20) -> Any:
    """Realiza requisicao GET retornando JSON decodificado usando apenas stdlib."""
    req = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "InflacaoPessoalSimulador/2.0",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Falha ao consultar API do BCB ({url}): {exc}") from exc


def _parse_decimal_seguro(valor: Any) -> Decimal | None:
    if valor is None:
        return None
    texto = str(valor).strip().replace(",", ".")
    if not texto:
        return None
    try:
        d = Decimal(texto)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def buscar_serie_sgs_mensal(
    codigo: int,
    ano_inicio: int = ANO_INICIAL_PADRAO,
    ano_fim: int | None = None,
    fetcher: FetcherFn = _http_get_json,
) -> list[tuple[int, int, Decimal]]:
    """Consulta uma serie mensal do BCB SGS em janelas de 10 anos para respeitar limites da API."""
    ultimo_ano = ano_fim if ano_fim is not None else datetime.now(timezone.utc).year
    observacoes: dict[tuple[int, int], Decimal] = {}

    bloco_inicio = ano_inicio
    while bloco_inicio <= ultimo_ano:
        bloco_fim = min(bloco_inicio + 9, ultimo_ano)
        url = (
            f"{SGS_BASE_URL.format(codigo=codigo)}"
            f"?formato=json&dataInicial=01/01/{bloco_inicio}&dataFinal=31/12/{bloco_fim}"
        )
        try:
            registros = fetcher(url)
        except RuntimeError as exc:
            logger.warning(
                "Bloco %d-%d da serie SGS %d indisponivel: %s",
                bloco_inicio,
                bloco_fim,
                codigo,
                exc,
            )
            bloco_inicio = bloco_fim + 1
            continue

        if isinstance(registros, list):
            for reg in registros:
                data_str = str(reg.get("data", "")).strip()
                val = _parse_decimal_seguro(reg.get("valor"))
                if val is None or len(data_str) < 10:
                    continue
                partes = data_str.split("/")
                if len(partes) != 3:
                    continue
                try:
                    mes = int(partes[1])
                    ano = int(partes[2])
                except ValueError:
                    continue
                observacoes[(ano, mes)] = val

        bloco_inicio = bloco_fim + 1

    return [(ano, mes, observacoes[(ano, mes)]) for ano, mes in sorted(observacoes.keys())]


def compor_serie_percentual_anual(
    observacoes: list[tuple[int, int, Decimal]],
) -> dict[str, dict[str, Any]]:
    """Compoe observacoes percentuais mensais em fatores e taxas anuais em Decimal."""
    por_ano: dict[int, list[Decimal]] = {}
    for ano, _mes, taxa_mensal in observacoes:
        por_ano.setdefault(ano, []).append(taxa_mensal)

    resultado: dict[str, dict[str, Any]] = {}
    for ano in sorted(por_ano.keys()):
        fator = UM
        for taxa in por_ano[ano]:
            fator *= UM + (taxa / CEM)
        taxa_anual = (fator - UM) * CEM
        resultado[str(ano)] = {
            "fator_anual": str(fator.quantize(Decimal("0.000001"))),
            "taxa_anual_pct": str(arredondar_decimal(taxa_anual, QUATRO_CASAS)),
            "meses_disponiveis": len(por_ano[ano]),
            "origem": "BCB_SGS",
        }
    return resultado


def agregar_dolar_anual(
    observacoes: list[tuple[int, int, Decimal]],
) -> dict[str, dict[str, Any]]:
    """Agrega cotacao media mensal do Dolar PTAX em media anual e variacao ano contra ano."""
    por_ano: dict[int, list[Decimal]] = {}
    for ano, _mes, cotacao in observacoes:
        por_ano.setdefault(ano, []).append(cotacao)

    resultado: dict[str, dict[str, Any]] = {}
    media_anterior: Decimal | None = None

    for ano in sorted(por_ano.keys()):
        valores = por_ano[ano]
        media = sum(valores, ZERO) / Decimal(len(valores))
        if media_anterior is not None and media_anterior > ZERO:
            fator = media / media_anterior
        else:
            fator = UM
        taxa_anual = (fator - UM) * CEM
        resultado[str(ano)] = {
            "valor_medio": str(arredondar_decimal(media, QUATRO_CASAS)),
            "valor_fim_ano": str(arredondar_decimal(valores[-1], QUATRO_CASAS)),
            "fator_anual": str(fator.quantize(Decimal("0.000001"))),
            "taxa_anual_pct": str(arredondar_decimal(taxa_anual, QUATRO_CASAS)),
            "meses_disponiveis": len(valores),
            "origem": "BCB_SGS",
        }
        media_anterior = media

    return resultado


def buscar_focus_anual(fetcher: FetcherFn = _http_get_json) -> dict[str, Any]:
    """Busca as expectativas medianas mais recentes do Boletim Focus (API Olinda/BCB)."""
    expectativas: dict[str, dict[str, dict[str, str]]] = {}
    data_referencia_coleta: str | None = None

    for codigo_interno, indicador_olinda in INDICADORES_FOCUS.items():
        filtro = quote(f"Indicador eq '{indicador_olinda}' and baseCalculo eq 0", safe="")
        url = (
            f"{FOCUS_BASE_URL}?$format=json"
            f"&$filter={filtro}"
            f"&$orderby=Data%20desc&$top=30"
        )
        try:
            payload = fetcher(url)
        except RuntimeError as exc:
            logger.warning("Focus indisponivel para %s: %s", indicador_olinda, exc)
            expectativas[codigo_interno] = {}
            continue

        registros = payload.get("value", []) if isinstance(payload, dict) else []
        por_ano: dict[str, dict[str, str]] = {}

        if registros:
            data_mais_recente = str(registros[0].get("Data", ""))
            if data_referencia_coleta is None or data_mais_recente > data_referencia_coleta:
                data_referencia_coleta = data_mais_recente

            for reg in registros:
                if str(reg.get("Data", "")) != data_mais_recente:
                    continue
                ano_ref = str(reg.get("DataReferencia", "")).strip()
                mediana = _parse_decimal_seguro(reg.get("Mediana"))
                if not ano_ref.isdigit() or mediana is None:
                    continue
                if ano_ref not in por_ano:
                    por_ano[ano_ref] = {
                        "mediana": str(arredondar_decimal(mediana, QUATRO_CASAS)),
                        "data_focus": data_mais_recente,
                    }

        expectativas[codigo_interno] = dict(sorted(por_ano.items()))

    return {
        "data_publicacao": data_referencia_coleta,
        "indicadores": expectativas,
    }


def sincronizar_dados_bcb(
    caminho_cache: Path = CACHE_BCB_PADRAO,
    ano_inicio: int = ANO_INICIAL_PADRAO,
    ano_fim: int | None = None,
    fetcher: FetcherFn = _http_get_json,
) -> dict[str, Any]:
    """Baixa todas as series SGS e expectativas Focus do BCB e grava cache local JSON."""
    series_anuais: dict[str, dict[str, Any]] = {}
    metadados_series: dict[str, dict[str, Any]] = {}

    for codigo_interno, info in SERIES_SGS_PERCENTUAIS.items():
        obs = buscar_serie_sgs_mensal(
            codigo=info["codigo"],
            ano_inicio=ano_inicio,
            ano_fim=ano_fim,
            fetcher=fetcher,
        )
        if not obs:
            raise RuntimeError(
                f"Nenhum dado retornado pelo BCB SGS para {codigo_interno} (serie {info['codigo']})."
            )
        series_anuais[codigo_interno] = compor_serie_percentual_anual(obs)
        metadados_series[codigo_interno] = {
            "codigo_sgs": info["codigo"],
            "descricao": info["descricao"],
            "tipo": "percentual_mensal",
        }

    obs_dolar = buscar_serie_sgs_mensal(
        codigo=int(SERIE_DOLAR_PTAX["codigo"]),
        ano_inicio=ano_inicio,
        ano_fim=ano_fim,
        fetcher=fetcher,
    )
    if not obs_dolar:
        raise RuntimeError("Nenhum dado retornado pelo BCB SGS para DOLAR_PTAX (serie 3698).")

    series_anuais["DOLAR_PTAX"] = agregar_dolar_anual(obs_dolar)
    metadados_series["DOLAR_PTAX"] = {
        "codigo_sgs": SERIE_DOLAR_PTAX["codigo"],
        "descricao": SERIE_DOLAR_PTAX["descricao"],
        "tipo": "cotacao_media_mensal",
    }

    focus = buscar_focus_anual(fetcher=fetcher)

    payload = {
        "ultima_atualizacao_iso": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "fonte": "Banco Central do Brasil (SGS + Olinda/Focus)",
        "metadados_series": metadados_series,
        "series_anuais": series_anuais,
        "focus": focus,
    }

    caminho_cache.parent.mkdir(parents=True, exist_ok=True)
    caminho_cache.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logger.info("Cache BCB salvo com sucesso em %s", caminho_cache)
    return payload


def carregar_cache_bcb(caminho_cache: Path = CACHE_BCB_PADRAO) -> dict[str, Any]:
    """Carrega o cache offline de series do BCB validando estrutura minima."""
    if not caminho_cache.exists() or not caminho_cache.is_file():
        raise FileNotFoundError(
            f"Cache BCB nao encontrado em {caminho_cache}. Execute com --atualizar-bcb."
        )
    dados = json.loads(caminho_cache.read_text(encoding="utf-8"))
    if "series_anuais" not in dados or "IPCA_GERAL" not in dados["series_anuais"]:
        raise ValueError(f"Cache BCB invalido ou corrompido: {caminho_cache}")
    return dados


def obter_taxa_anual_serie(
    cache_bcb: dict[str, Any],
    codigo_serie: str,
    ano: int,
) -> tuple[Decimal, str]:
    """Retorna (fator_anual, origem) para um ano especifico, usando SGS e fallback Focus."""
    series = cache_bcb.get("series_anuais", {})
    if codigo_serie not in series:
        raise KeyError(f"Serie '{codigo_serie}' nao encontrada no cache BCB.")

    serie = series[codigo_serie]
    chave_ano = str(ano)

    # 1) Dado realizado completo (12 meses) no SGS tem prioridade maxima
    if chave_ano in serie:
        ponto = serie[chave_ano]
        meses = int(ponto.get("meses_disponiveis", 12))
        if meses >= 12:
            return Decimal(str(ponto["fator_anual"])), "BCB_SGS"

    # 2) Para ano em curso (parcial) ou futuro, tenta Focus do proprio ano ou longo prazo
    focus_ind = cache_bcb.get("focus", {}).get("indicadores", {})
    serie_focus = focus_ind.get(codigo_serie) or focus_ind.get("IPCA_GERAL", {})

    if codigo_serie == "DOLAR_PTAX":
        if chave_ano in serie:
            return Decimal(str(serie[chave_ano]["fator_anual"])), "BCB_SGS_PARCIAL"
        if chave_ano in serie_focus:
            alvo = Decimal(str(serie_focus[chave_ano]["mediana"]))
            anos_disp = sorted(int(a) for a in serie.keys())
            ultimo_real = Decimal(str(serie[str(anos_disp[-1])]["valor_medio"]))
            if ultimo_real > ZERO:
                return alvo / ultimo_real, "BCB_FOCUS"
        return UM, "FALLBACK_NEUTRO"

    if chave_ano in serie_focus:
        taxa_pct = Decimal(str(serie_focus[chave_ano]["mediana"]))
        return UM + (taxa_pct / CEM), "BCB_FOCUS"

    # 3) Se ano existe parcialmente no SGS (sem Focus para aquele ano), usa o realizado parcial
    if chave_ano in serie:
        return Decimal(str(serie[chave_ano]["fator_anual"])), "BCB_SGS_PARCIAL"

    # 4) Para anos futuros alem da janela Focus, repete a taxa de longo prazo do ultimo ano Focus
    if serie_focus:
        ultimo_ano_focus = sorted(serie_focus.keys())[-1]
        taxa_lp = Decimal(str(serie_focus[ultimo_ano_focus]["mediana"]))
        return UM + (taxa_lp / CEM), "BCB_FOCUS_LP"

    raise KeyError(f"Sem dados SGS ou Focus para '{codigo_serie}' no ano {ano}.")


def obter_cotacao_dolar_ano(cache_bcb: dict[str, Any], ano: int) -> Decimal:
    """Retorna a cotacao media anual do Dolar PTAX para um ano (com fallback Focus)."""
    serie_dolar = cache_bcb.get("series_anuais", {}).get("DOLAR_PTAX", {})
    chave_ano = str(ano)
    if chave_ano in serie_dolar and "valor_medio" in serie_dolar[chave_ano]:
        return Decimal(str(serie_dolar[chave_ano]["valor_medio"]))

    focus_cambio = cache_bcb.get("focus", {}).get("indicadores", {}).get("DOLAR_PTAX", {})
    if chave_ano in focus_cambio:
        return Decimal(str(focus_cambio[chave_ano]["mediana"]))
    if focus_cambio:
        ultimo_ano_focus = sorted(focus_cambio.keys())[-1]
        return Decimal(str(focus_cambio[ultimo_ano_focus]["mediana"]))
    if serie_dolar:
        ultimo_ano = sorted(serie_dolar.keys())[-1]
        return Decimal(str(serie_dolar[ultimo_ano]["valor_medio"]))
    raise KeyError(f"Cotacao do Dolar indisponivel para o ano {ano}.")


def calcular_fator_acumulado_bcb(
    cache_bcb: dict[str, Any],
    codigo_serie: str,
    ano_inicio: int,
    ano_fim: int,
) -> Decimal:
    """Calcula fator composto exato em Decimal de ano_inicio ate ano_fim."""
    if ano_fim < ano_inicio:
        raise ValueError(f"ano_fim ({ano_fim}) nao pode ser menor que ano_inicio ({ano_inicio}).")
    if ano_inicio == ano_fim:
        return UM

    if codigo_serie == "DOLAR_PTAX":
        dolar_inicio = obter_cotacao_dolar_ano(cache_bcb, ano_inicio)
        dolar_fim = obter_cotacao_dolar_ano(cache_bcb, ano_fim)
        if dolar_inicio <= ZERO:
            raise ValueError(f"Cotacao de dolar invalida para {ano_inicio}: {dolar_inicio}")
        return dolar_fim / dolar_inicio

    fator = UM
    for ano in range(ano_inicio + 1, ano_fim + 1):
        fator_anual, _origem = obter_taxa_anual_serie(cache_bcb, codigo_serie, ano)
        fator *= fator_anual
    return fator
