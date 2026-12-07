"""Testes unitarios e de integracao para a CLI src.main."""

import json
from pathlib import Path

from src.main import executar_pipeline, main


def test_executar_pipeline_ponta_a_ponta(tmp_path: Path) -> None:
    caminho_json, caminho_html = executar_pipeline(output_dir=tmp_path)

    assert caminho_json.exists()
    assert caminho_html.exists()

    dados_json = json.loads(caminho_json.read_text(encoding="utf-8"))
    assert dados_json["resumo_geral"]["total_base"] == 20000.0
    assert dados_json["resumo_geral"]["total_atual_real"] == 30000.0
    assert len(dados_json["detalhamento_categorias"]) == 7


def test_cli_main_retorna_zero_em_sucesso(tmp_path: Path) -> None:
    codigo = main(["--output-dir", str(tmp_path), "--log-level", "WARNING"])
    assert codigo == 0
    assert (tmp_path / "resultado.json").exists()
    assert (tmp_path / "dashboard.html").exists()


def test_cli_main_retorna_um_em_diretorio_invalido(tmp_path: Path) -> None:
    pasta_inexistente = tmp_path / "nao_existe"
    codigo = main(["--data-dir", str(pasta_inexistente), "--output-dir", str(tmp_path)])
    assert codigo == 1
