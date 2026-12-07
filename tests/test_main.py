"""Testes unitarios e de integracao para a CLI src.main."""

import json
from pathlib import Path

from src.main import executar_pipeline, main


def test_executar_pipeline_ponta_a_ponta(tmp_path: Path) -> None:
    caminho_json, caminho_html = executar_pipeline(output_dir=tmp_path)

    assert caminho_json.exists()
    assert caminho_html.exists()

    dados_json = json.loads(caminho_json.read_text(encoding="utf-8"))
    assert dados_json["metadados"]["fonte_series"] == "BCB_SGS_E_FOCUS"
    assert dados_json["resumo_geral"]["total_base"] == 20000.0
    assert dados_json["resumo_geral"]["total_atual_real"] == 30000.0
    assert len(dados_json["detalhamento_categorias"]) == 7
    assert "benchmarks" in dados_json
    assert len(dados_json["projecao_futura"]) == 10


def test_cli_main_com_ano_base_dinamico_e_spreads_customizados(tmp_path: Path) -> None:
    codigo = main(
        [
            "--output-dir",
            str(tmp_path),
            "--ano-base",
            "2016",
            "--horizonte",
            "5",
            "--spread-saude",
            "6.0",
            "--spread-educacao",
            "4.0",
            "--log-level",
            "WARNING",
        ]
    )
    assert codigo == 0
    dados_json = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert dados_json["metadados"]["ano_base"] == 2016
    assert len(dados_json["projecao_futura"]) == 5
    assert dados_json["perfil_familiar"]["spread_saude_aa_pct"] == 6.0
    assert dados_json["perfil_familiar"]["spread_educacao_aa_pct"] == 4.0


def test_cli_main_somente_csv_retorna_zero(tmp_path: Path) -> None:
    codigo = main(["--output-dir", str(tmp_path), "--somente-csv", "--log-level", "WARNING"])
    assert codigo == 0
    dados_json = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert dados_json["metadados"]["fonte_series"] == "CSV_MANUAL"


def test_cli_main_retorna_um_em_diretorio_invalido(tmp_path: Path) -> None:
    pasta_inexistente = tmp_path / "nao_existe"
    codigo = main(["--data-dir", str(pasta_inexistente), "--output-dir", str(tmp_path)])
    assert codigo == 1
