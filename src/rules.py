"""Regras setoriais e demograficas para Saude (ANS) e Educacao (ciclo escolar)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from src.schemas import CEM, ZERO, parse_decimal, parse_decimal_nao_negativo, validar_ano, validar_texto_nao_vazio

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PERFIL_FAMILIAR_PADRAO = RAIZ_PROJETO / "data" / "perfil_familiar.json"

UM = Decimal("1")

# 10 faixas oficiais da ANS (RN 63 / RN 563) respeitando:
# 1) Ultima faixa <= 6x primeira faixa (5.80 <= 6.00)
# 2) Variacao acumulada da 7a (2.55) a 10a (5.80) = +127.45% <= 1a a 7a (+155.00%)
FAIXAS_ANS_PADRAO: tuple[tuple[str, int, int, Decimal], ...] = (
    ("0-18", 0, 18, Decimal("1.00")),
    ("19-23", 19, 23, Decimal("1.18")),
    ("24-28", 24, 28, Decimal("1.36")),
    ("29-33", 29, 33, Decimal("1.56")),
    ("34-38", 34, 38, Decimal("1.80")),
    ("39-43", 39, 43, Decimal("2.10")),
    ("44-48", 44, 48, Decimal("2.55")),
    ("49-53", 49, 53, Decimal("3.15")),
    ("54-58", 54, 58, Decimal("3.95")),
    ("59+", 59, 200, Decimal("5.80")),
)

# Ciclos escolares por idade dos dependentes em idade escolar
CICLOS_ESCOLARES_PADRAO: tuple[tuple[str, int, int, Decimal], ...] = (
    ("Creche", 0, 2, Decimal("0.85")),
    ("Educacao Infantil", 3, 5, Decimal("1.00")),
    ("Fundamental I", 6, 10, Decimal("1.15")),
    ("Fundamental II", 11, 14, Decimal("1.28")),
    ("Ensino Medio", 15, 17, Decimal("1.45")),
    ("Graduacao", 18, 22, Decimal("1.75")),
    ("Formado (Encerrado)", 23, 200, Decimal("0.00")),
)

PAPEIS_VALIDOS = frozenset({"titular", "conjuge", "filho", "dependente"})


@dataclass(frozen=True)
class MembroFamilia:
    """Representa um membro da familia para calculo de faixas ANS e ciclo escolar."""

    nome: str
    papel: str
    idade_atual: int
    peso_plano_saude: Decimal
    em_idade_escolar: bool = False

    def __post_init__(self) -> None:
        nome = validar_texto_nao_vazio(self.nome, "nome")
        papel = validar_texto_nao_vazio(self.papel, "papel").lower()
        if papel not in PAPEIS_VALIDOS:
            raise ValueError(f"Papel familiar invalido: {papel!r}. Aceitos: {sorted(PAPEIS_VALIDOS)}")
        if isinstance(self.idade_atual, bool) or not isinstance(self.idade_atual, int) or self.idade_atual < 0:
            raise ValueError(f"idade_atual deve ser inteiro >= 0, recebido: {self.idade_atual!r}")
        peso = parse_decimal_nao_negativo(self.peso_plano_saude, "peso_plano_saude")

        object.__setattr__(self, "nome", nome)
        object.__setattr__(self, "papel", papel)
        object.__setattr__(self, "peso_plano_saude", peso)
        object.__setattr__(self, "em_idade_escolar", bool(self.em_idade_escolar))

    def idade_no_ano(self, ano: int, ano_referencia: int) -> int:
        return self.idade_atual + (ano - ano_referencia)


@dataclass(frozen=True)
class PerfilFamiliar:
    """Configuracao demografica e spreads setoriais (editaveis pelo usuario)."""

    ano_referencia: int
    spread_saude_aa_pct: Decimal
    spread_educacao_aa_pct: Decimal
    membros: tuple[MembroFamilia, ...]
    aplicar_faixa_etaria_ans: bool = True
    aplicar_ciclo_escolar: bool = True

    def __post_init__(self) -> None:
        ano_ref = validar_ano(self.ano_referencia, "ano_referencia")
        spread_s = parse_decimal(self.spread_saude_aa_pct, "spread_saude_aa_pct")
        spread_e = parse_decimal(self.spread_educacao_aa_pct, "spread_educacao_aa_pct")
        if spread_s < Decimal("-20") or spread_s > Decimal("50"):
            raise ValueError(f"spread_saude_aa_pct fora da faixa aceitavel [-20, 50]: {spread_s}")
        if spread_e < Decimal("-20") or spread_e > Decimal("50"):
            raise ValueError(f"spread_educacao_aa_pct fora da faixa aceitavel [-20, 50]: {spread_e}")

        object.__setattr__(self, "ano_referencia", ano_ref)
        object.__setattr__(self, "spread_saude_aa_pct", spread_s)
        object.__setattr__(self, "spread_educacao_aa_pct", spread_e)
        object.__setattr__(self, "membros", tuple(self.membros))
        object.__setattr__(self, "aplicar_faixa_etaria_ans", bool(self.aplicar_faixa_etaria_ans))
        object.__setattr__(self, "aplicar_ciclo_escolar", bool(self.aplicar_ciclo_escolar))


def perfil_padrao(ano_referencia: int = 2026) -> PerfilFamiliar:
    """Retorna um perfil familiar padrao caso o arquivo JSON nao esteja presente."""
    return PerfilFamiliar(
        ano_referencia=ano_referencia,
        spread_saude_aa_pct=Decimal("4.50"),
        spread_educacao_aa_pct=Decimal("3.00"),
        aplicar_faixa_etaria_ans=True,
        aplicar_ciclo_escolar=True,
        membros=(
            MembroFamilia("Titular", "titular", 42, Decimal("1.00"), False),
            MembroFamilia("Conjuge", "conjuge", 40, Decimal("1.00"), False),
            MembroFamilia("Filho 1", "filho", 13, Decimal("0.50"), True),
            MembroFamilia("Filho 2", "filho", 9, Decimal("0.50"), True),
        ),
    )


def carregar_perfil_familiar(caminho: Path = PERFIL_FAMILIAR_PADRAO) -> PerfilFamiliar:
    """Carrega e valida data/perfil_familiar.json."""
    if not caminho.exists() or not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de perfil familiar nao encontrado: {caminho}")
    raw = json.loads(caminho.read_text(encoding="utf-8"))
    membros = tuple(
        MembroFamilia(
            nome=m["nome"],
            papel=m["papel"],
            idade_atual=int(m["idade_atual"]),
            peso_plano_saude=Decimal(str(m["peso_plano_saude"])),
            em_idade_escolar=bool(m.get("em_idade_escolar", False)),
        )
        for m in raw.get("membros", [])
    )
    return PerfilFamiliar(
        ano_referencia=int(raw["ano_referencia"]),
        spread_saude_aa_pct=Decimal(str(raw.get("spread_saude_aa_pct", "4.50"))),
        spread_educacao_aa_pct=Decimal(str(raw.get("spread_educacao_aa_pct", "3.00"))),
        membros=membros,
        aplicar_faixa_etaria_ans=bool(raw.get("aplicar_faixa_etaria_ans", True)),
        aplicar_ciclo_escolar=bool(raw.get("aplicar_ciclo_escolar", True)),
    )


def obter_faixa_ans(idade: int) -> tuple[str, Decimal]:
    """Retorna (rotulo_faixa, fator_relativo) oficial da ANS para a idade informada."""
    if idade < 0:
        return ("Nao nascido", ZERO)
    for rotulo, min_i, max_i, fator in FAIXAS_ANS_PADRAO:
        if min_i <= idade <= max_i:
            return rotulo, fator
    return FAIXAS_ANS_PADRAO[-1][0], FAIXAS_ANS_PADRAO[-1][3]


def obter_ciclo_escolar(idade: int) -> tuple[str, Decimal]:
    """Retorna (nome_ciclo, multiplicador_relativo) para a idade informada."""
    if idade < 0:
        return ("Nao nascido", ZERO)
    for rotulo, min_i, max_i, fator in CICLOS_ESCOLARES_PADRAO:
        if min_i <= idade <= max_i:
            return rotulo, fator
    return CICLOS_ESCOLARES_PADRAO[-1][0], CICLOS_ESCOLARES_PADRAO[-1][3]


def calcular_peso_etaria_ans_no_ano(perfil: PerfilFamiliar, ano: int) -> Decimal:
    """Calcula a soma ponderada dos fatores de faixa etaria ANS da familia em um ano."""
    total = ZERO
    for membro in perfil.membros:
        if membro.peso_plano_saude <= ZERO:
            continue
        idade = membro.idade_no_ano(ano, perfil.ano_referencia)
        if idade < 0:
            continue
        _, fator_faixa = obter_faixa_ans(idade)
        total += membro.peso_plano_saude * fator_faixa
    return total


def calcular_fator_etaria_ans_periodo(
    perfil: PerfilFamiliar,
    ano_inicio: int,
    ano_fim: int,
) -> Decimal:
    """Retorna o multiplicador demografico ANS entre ano_inicio e ano_fim."""
    if not perfil.aplicar_faixa_etaria_ans or not perfil.membros or ano_inicio == ano_fim:
        return UM
    peso_inicio = calcular_peso_etaria_ans_no_ano(perfil, ano_inicio)
    peso_fim = calcular_peso_etaria_ans_no_ano(perfil, ano_fim)
    if peso_inicio <= ZERO:
        return UM
    return peso_fim / peso_inicio


def calcular_peso_ciclo_escolar_no_ano(perfil: PerfilFamiliar, ano: int) -> Decimal:
    """Calcula a soma dos multiplicadores de ciclo escolar dos filhos no ano informado."""
    total = ZERO
    for membro in perfil.membros:
        if not membro.em_idade_escolar:
            continue
        idade = membro.idade_no_ano(ano, perfil.ano_referencia)
        if idade < 0:
            continue
        _, mult = obter_ciclo_escolar(idade)
        total += mult
    return total


def calcular_fator_ciclo_escolar_periodo(
    perfil: PerfilFamiliar,
    ano_inicio: int,
    ano_fim: int,
) -> Decimal:
    """Retorna o multiplicador de transicao de ciclo escolar entre ano_inicio e ano_fim."""
    if not perfil.aplicar_ciclo_escolar or ano_inicio == ano_fim:
        return UM
    estudantes = [m for m in perfil.membros if m.em_idade_escolar]
    if not estudantes:
        return UM
    peso_inicio = calcular_peso_ciclo_escolar_no_ano(perfil, ano_inicio)
    peso_fim = calcular_peso_ciclo_escolar_no_ano(perfil, ano_fim)
    if peso_inicio <= ZERO:
        return UM
    return peso_fim / peso_inicio


def calcular_fator_saude_composto(
    fator_ipca_periodo: Decimal,
    anos_decorridos: int,
    perfil: PerfilFamiliar,
    ano_inicio: int,
    ano_fim: int,
) -> Decimal:
    """Calcula fator composto de Saude: IPCA * (1 + spread_saude)^n * fator_faixa_ans."""
    fator_spread = (UM + (perfil.spread_saude_aa_pct / CEM)) ** anos_decorridos
    fator_etaria = calcular_fator_etaria_ans_periodo(perfil, ano_inicio, ano_fim)
    return fator_ipca_periodo * fator_spread * fator_etaria


def calcular_fator_educacao_composto(
    fator_ipca_periodo: Decimal,
    anos_decorridos: int,
    perfil: PerfilFamiliar,
    ano_inicio: int,
    ano_fim: int,
) -> Decimal:
    """Calcula fator composto de Educacao: IPCA * (1 + spread_educacao)^n * fator_ciclo_escolar."""
    fator_spread = (UM + (perfil.spread_educacao_aa_pct / CEM)) ** anos_decorridos
    fator_ciclo = calcular_fator_ciclo_escolar_periodo(perfil, ano_inicio, ano_fim)
    return fator_ipca_periodo * fator_spread * fator_ciclo


def listar_eventos_demograficos_ano(perfil: PerfilFamiliar, ano: int) -> list[dict[str, Any]]:
    """Lista mudancas de faixa etaria ANS e transicoes de ciclo escolar ocorridas no ano."""
    eventos: list[dict[str, Any]] = []
    for membro in perfil.membros:
        idade_ant = membro.idade_no_ano(ano - 1, perfil.ano_referencia)
        idade_atual = membro.idade_no_ano(ano, perfil.ano_referencia)

        if perfil.aplicar_faixa_etaria_ans and membro.peso_plano_saude > ZERO and idade_ant >= 0:
            faixa_ant, fator_ant = obter_faixa_ans(idade_ant)
            faixa_nova, fator_novo = obter_faixa_ans(idade_atual)
            if faixa_nova != faixa_ant and fator_ant > ZERO:
                var_pct = ((fator_novo / fator_ant) - UM) * CEM
                eventos.append(
                    {
                        "ano": ano,
                        "tipo": "ANS_FAIXA_ETARIA",
                        "membro": membro.nome,
                        "idade": idade_atual,
                        "descricao": (
                            f"{membro.nome} ({idade_atual}a): faixa ANS {faixa_ant} -> {faixa_nova} "
                            f"(+{var_pct:.1f}%)"
                        ),
                    }
                )

        if perfil.aplicar_ciclo_escolar and membro.em_idade_escolar and idade_ant >= 0:
            ciclo_ant, mult_ant = obter_ciclo_escolar(idade_ant)
            ciclo_novo, mult_novo = obter_ciclo_escolar(idade_atual)
            if ciclo_novo != ciclo_ant:
                if mult_novo == ZERO:
                    detalhe = "encerramento da mensalidade"
                elif mult_ant > ZERO:
                    var_pct = ((mult_novo / mult_ant) - UM) * CEM
                    detalhe = f"{var_pct:+.1f}% no ciclo"
                else:
                    detalhe = "inicio do ciclo"
                eventos.append(
                    {
                        "ano": ano,
                        "tipo": "CICLO_ESCOLAR",
                        "membro": membro.nome,
                        "idade": idade_atual,
                        "descricao": f"{membro.nome} ({idade_atual}a): {ciclo_ant} -> {ciclo_novo} ({detalhe})",
                    }
                )
    return eventos


def exportar_perfil_dict(perfil: PerfilFamiliar) -> dict[str, Any]:
    """Serializa o perfil familiar e tabelas de referencia para embutir no JSON/Dashboard."""
    return {
        "ano_referencia": perfil.ano_referencia,
        "spread_saude_aa_pct": float(perfil.spread_saude_aa_pct),
        "spread_educacao_aa_pct": float(perfil.spread_educacao_aa_pct),
        "aplicar_faixa_etaria_ans": perfil.aplicar_faixa_etaria_ans,
        "aplicar_ciclo_escolar": perfil.aplicar_ciclo_escolar,
        "membros": [
            {
                "nome": m.nome,
                "papel": m.papel,
                "idade_atual": m.idade_atual,
                "peso_plano_saude": float(m.peso_plano_saude),
                "em_idade_escolar": m.em_idade_escolar,
            }
            for m in perfil.membros
        ],
        "faixas_ans": [
            {"faixa": rotulo, "min": min_i, "max": max_i, "fator": float(fator)}
            for rotulo, min_i, max_i, fator in FAIXAS_ANS_PADRAO
        ],
        "ciclos_escolares": [
            {"ciclo": rotulo, "min": min_i, "max": max_i, "fator": float(fator)}
            for rotulo, min_i, max_i, fator in CICLOS_ESCOLARES_PADRAO
        ],
    }
