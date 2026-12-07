"""CLI principal para execucao ponta a ponta do Simulador de Inflacao Pessoal."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from src.bcb_client import sincronizar_dados_bcb
from src.calculator import calcular_inflacao_pessoal
from src.loader import (
    DIR_DADOS_PADRAO,
    carregar_cache_bcb_opcional,
    carregar_dados,
    carregar_perfil_opcional,
)
from src.report_generator import DIR_OUTPUT_PADRAO, DIR_TEMPLATES_PADRAO, gerar_relatorios
from src.schemas import arredondar_decimal

logger = logging.getLogger(__name__)


def configurar_logging(nivel: str = "INFO") -> None:
    """Configura formato e nivel de logging da aplicacao."""
    nivel_numerico = getattr(logging, nivel.upper(), logging.INFO)
    logging.basicConfig(
        level=nivel_numerico,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        force=True,
    )


def criar_parser() -> argparse.ArgumentParser:
    """Constroi o parser de argumentos da linha de comando."""
    parser = argparse.ArgumentParser(
        description="Simulador e Comparador de Inflacao Pessoal por Categoria (BCB SGS + Focus)"
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DIR_DADOS_PADRAO,
        help="Diretorio contendo CSVs, series_bcb.json e perfil_familiar.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DIR_OUTPUT_PADRAO,
        help="Diretorio de destino para resultado.json e dashboard.html.",
    )
    parser.add_argument(
        "--templates-dir",
        type=Path,
        default=DIR_TEMPLATES_PADRAO,
        help="Diretorio contendo dashboard.html.j2.",
    )
    parser.add_argument(
        "--ano-base",
        type=int,
        default=None,
        help="Sobrescreve o ano-base da comparacao (usa series oficiais do BCB).",
    )
    parser.add_argument(
        "--horizonte",
        type=int,
        default=10,
        help="Horizonte da projecao futura em anos (padrao: 10).",
    )
    parser.add_argument(
        "--spread-saude",
        type=str,
        default=None,
        help="Override do spread anual de Saude acima do IPCA em %% (ex: 4.5).",
    )
    parser.add_argument(
        "--spread-educacao",
        type=str,
        default=None,
        help="Override do spread anual de Educacao acima do IPCA em %% (ex: 3.0).",
    )
    parser.add_argument(
        "--atualizar-bcb",
        action="store_true",
        help="Sincroniza novamente series SGS e Boletim Focus na API publica do BCB.",
    )
    parser.add_argument(
        "--somente-csv",
        action="store_true",
        help="Ignora o cache do BCB e usa exclusivamente os fatores de data/indexadores.csv.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Nivel de detalhamento dos logs.",
    )
    return parser


def executar_pipeline(
    data_dir: Path | None = None,
    output_dir: Path | None = None,
    templates_dir: Path | None = None,
    ano_base: int | None = None,
    horizonte: int = 10,
    spread_saude: Decimal | None = None,
    spread_educacao: Decimal | None = None,
    atualizar_bcb: bool = False,
    somente_csv: bool = False,
) -> tuple[Path, Path]:
    """Executa sincronizacao/carga, validacao, calculo e geracao de relatorios ponta a ponta."""
    pasta_dados = data_dir if data_dir is not None else DIR_DADOS_PADRAO
    pasta_saida = output_dir if output_dir is not None else DIR_OUTPUT_PADRAO
    pasta_templates = templates_dir if templates_dir is not None else DIR_TEMPLATES_PADRAO

    if horizonte < 0 or horizonte > 30:
        raise ValueError(f"Horizonte de projecao invalido (use entre 0 e 30 anos): {horizonte}")

    cache_bcb = None
    if not somente_csv:
        if atualizar_bcb:
            cache_bcb = sincronizar_dados_bcb(caminho_cache=pasta_dados / "series_bcb.json")
        else:
            cache_bcb = carregar_cache_bcb_opcional(pasta_dados)

    dados = carregar_dados(
        diretorio_dados=pasta_dados,
        ano_base_override=ano_base,
        permitir_resolucao_bcb=cache_bcb is not None,
    )

    perfil = None
    if cache_bcb is not None:
        perfil = carregar_perfil_opcional(pasta_dados, ano_referencia=dados.ano_atual)
        if spread_saude is not None:
            perfil = replace(perfil, spread_saude_aa_pct=spread_saude)
        if spread_educacao is not None:
            perfil = replace(perfil, spread_educacao_aa_pct=spread_educacao)

    relatorio = calcular_inflacao_pessoal(
        dados,
        cache_bcb=cache_bcb,
        perfil=perfil,
        horizonte_projecao_anos=horizonte,
    )
    caminho_json, caminho_html = gerar_relatorios(
        relatorio,
        diretorio_saida=pasta_saida if output_dir is not None else None,
        diretorio_templates=pasta_templates,
    )

    r = relatorio.resumo_geral
    logger.info(
        "Resumo (%d -> %d | %s): Base=R$ %.2f | Corrigido=R$ %.2f | Atual=R$ %.2f | "
        "Inflacao=%.2f%% | Efeito Inflacao=R$ %.2f | Estilo de Vida=R$ %.2f",
        relatorio.metadados.ano_base,
        relatorio.metadados.ano_atual,
        relatorio.metadados.fonte_series,
        arredondar_decimal(r.total_base),
        arredondar_decimal(r.total_corrigido_inflacao),
        arredondar_decimal(r.total_atual_real),
        arredondar_decimal(r.inflacao_pessoal_acumulada_pct),
        arredondar_decimal(r.efeito_inflacao_brl),
        arredondar_decimal(r.efeito_estilo_vida_brl),
    )
    return caminho_json, caminho_html


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da CLI."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    configurar_logging(args.log_level)

    try:
        spread_s = Decimal(args.spread_saude) if args.spread_saude is not None else None
        spread_e = Decimal(args.spread_educacao) if args.spread_educacao is not None else None
        output_arg = None if args.output_dir == DIR_OUTPUT_PADRAO else args.output_dir
        caminho_json, caminho_html = executar_pipeline(
            data_dir=args.data_dir,
            output_dir=output_arg,
            templates_dir=args.templates_dir,
            ano_base=args.ano_base,
            horizonte=args.horizonte,
            spread_saude=spread_s,
            spread_educacao=spread_e,
            atualizar_bcb=args.atualizar_bcb,
            somente_csv=args.somente_csv,
        )
    except (FileNotFoundError, ValueError, KeyError, AssertionError, RuntimeError) as exc:
        logger.error("Execucao interrompida por erro: %s", exc)
        return 1

    print(f"Relatorio JSON gerado em: {caminho_json}")
    print(f"Dashboard HTML gerado em: {caminho_html}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
