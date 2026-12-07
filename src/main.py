"""CLI principal para execucao ponta a ponta do Simulador de Inflacao Pessoal."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from src.calculator import calcular_inflacao_pessoal
from src.loader import DIR_DADOS_PADRAO, carregar_dados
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
        description="Simulador e Comparador de Inflacao Pessoal por Categoria"
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DIR_DADOS_PADRAO,
        help="Diretorio contendo orcamento_base.csv, gastos_atuais.csv e indexadores.csv.",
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
) -> tuple[Path, Path]:
    """Executa carga, validacao, calculo e geracao de relatorios ponta a ponta."""
    pasta_dados = data_dir if data_dir is not None else DIR_DADOS_PADRAO
    pasta_saida = output_dir if output_dir is not None else DIR_OUTPUT_PADRAO
    pasta_templates = templates_dir if templates_dir is not None else DIR_TEMPLATES_PADRAO

    dados = carregar_dados(diretorio_dados=pasta_dados)
    relatorio = calcular_inflacao_pessoal(dados)
    caminho_json, caminho_html = gerar_relatorios(
        relatorio,
        diretorio_saida=pasta_saida,
        diretorio_templates=pasta_templates,
    )

    r = relatorio.resumo_geral
    logger.info(
        "Resumo (%d -> %d): Base=R$ %.2f | Corrigido=R$ %.2f | Atual=R$ %.2f | "
        "Inflacao=%.2f%% | Efeito Inflacao=R$ %.2f | Estilo de Vida=R$ %.2f",
        relatorio.metadados.ano_base,
        relatorio.metadados.ano_atual,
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
        caminho_json, caminho_html = executar_pipeline(
            data_dir=args.data_dir,
            output_dir=args.output_dir,
            templates_dir=args.templates_dir,
        )
    except (FileNotFoundError, ValueError, KeyError, AssertionError) as exc:
        logger.error("Execucao interrompida por erro de validacao: %s", exc)
        return 1

    print(f"Relatorio JSON gerado em: {caminho_json}")
    print(f"Dashboard HTML gerado em: {caminho_html}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
