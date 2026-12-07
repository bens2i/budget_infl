"""Contratos de dados, constantes de negocio e validadores em Decimal."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CATEGORIAS_OFICIAIS: tuple[str, ...] = (
    "Moradia",
    "Alimentacao",
    "Saude",
    "Educacao",
    "Transporte",
    "Lazer",
    "Servicos_Outros",
)
CATEGORIAS_SET: frozenset[str] = frozenset(CATEGORIAS_OFICIAIS)

COLUNAS_ORCAMENTO_BASE: tuple[str, ...] = (
    "ano_base",
    "categoria",
    "subcategoria",
    "valor_mensal_base",
    "indexador_codigo",
)
COLUNAS_GASTOS_ATUAIS: tuple[str, ...] = (
    "ano_atual",
    "categoria",
    "subcategoria",
    "valor_mensal_atual",
)
COLUNAS_INDEXADORES: tuple[str, ...] = (
    "indexador_codigo",
    "descricao",
    "ano_inicio",
    "ano_fim",
    "fator_acumulado",
)

DUAS_CASAS = Decimal("0.01")
QUATRO_CASAS = Decimal("0.0001")
ZERO = Decimal("0")
CEM = Decimal("100")


def arredondar_decimal(valor: Decimal, precisao: Decimal = DUAS_CASAS) -> Decimal:
    """Arredonda um Decimal finito usando ROUND_HALF_UP."""
    if not isinstance(valor, Decimal) or not valor.is_finite():
        raise ValueError(f"Valor Decimal invalido para arredondamento: {valor!r}")
    return valor.quantize(precisao, rounding=ROUND_HALF_UP)


def validar_categoria(categoria: object) -> str:
    """Garante que a categoria pertence a lista fechada oficial de 7 categorias."""
    if not isinstance(categoria, str):
        raise ValueError(f"Categoria deve ser texto, recebido: {type(categoria).__name__}")
    valor = categoria.strip()
    if valor not in CATEGORIAS_SET:
        raise ValueError(
            f"Categoria invalida: {categoria!r}. Categorias permitidas: {', '.join(CATEGORIAS_OFICIAIS)}"
        )
    return valor


def validar_texto_nao_vazio(valor: object, campo: str) -> str:
    """Garante que um campo textual obrigatorio nao seja nulo ou vazio."""
    if not isinstance(valor, str):
        raise ValueError(f"Campo '{campo}' deve ser texto nao vazio, recebido: {valor!r}")
    texto = valor.strip()
    if not texto or texto.lower() == "nan":
        raise ValueError(f"Campo '{campo}' nao pode ser vazio ou nulo.")
    return texto


def validar_ano(valor: object, campo: str) -> int:
    """Valida ano inteiro no formato YYYY."""
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f"Campo '{campo}' invalido: {valor!r}")
    if isinstance(valor, int):
        ano = valor
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto or not texto.isdigit():
            raise ValueError(f"Campo '{campo}' deve ser um inteiro YYYY, recebido: {valor!r}")
        ano = int(texto)
    else:
        raise ValueError(f"Campo '{campo}' deve ser inteiro YYYY, recebido: {valor!r}")

    if ano < 1000 or ano > 9999:
        raise ValueError(f"Campo '{campo}' fora do formato YYYY: {ano}")
    return ano


def parse_decimal(valor: object, campo: str) -> Decimal:
    """Converte entrada para Decimal finito, rejeitando NaN, nulos e textos invalidos."""
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f"Campo '{campo}' nao pode ser nulo ou booleano: {valor!r}")

    if isinstance(valor, Decimal):
        resultado = valor
    elif isinstance(valor, (int, str)):
        texto = str(valor).strip()
        if not texto:
            raise ValueError(f"Campo '{campo}' nao pode ser vazio.")
        try:
            resultado = Decimal(texto)
        except InvalidOperation as exc:
            raise ValueError(f"Campo '{campo}' possui valor numerico invalido: {valor!r}") from exc
    else:
        raise ValueError(
            f"Campo '{campo}' deve ser Decimal, int ou str numerica, recebido: {type(valor).__name__}"
        )

    if not resultado.is_finite():
        raise ValueError(f"Campo '{campo}' deve ser um numero finito, recebido: {valor!r}")
    return resultado


def parse_decimal_nao_negativo(valor: object, campo: str) -> Decimal:
    """Converte entrada para Decimal >= 0.00."""
    resultado = parse_decimal(valor, campo)
    if resultado < ZERO:
        raise ValueError(f"Campo '{campo}' nao pode ser negativo: {resultado}")
    return resultado


def parse_fator_positivo(valor: object, campo: str = "fator_acumulado") -> Decimal:
    """Converte entrada para fator multiplicador Decimal > 0."""
    resultado = parse_decimal(valor, campo)
    if resultado <= ZERO:
        raise ValueError(f"Campo '{campo}' deve ser estritamente positivo (> 0), recebido: {resultado}")
    return resultado


@dataclass(frozen=True)
class ItemOrcamentoBase:
    """Representa uma linha validada de data/orcamento_base.csv."""

    ano_base: int
    categoria: str
    subcategoria: str
    valor_mensal_base: Decimal
    indexador_codigo: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "ano_base", validar_ano(self.ano_base, "ano_base"))
        object.__setattr__(self, "categoria", validar_categoria(self.categoria))
        object.__setattr__(self, "subcategoria", validar_texto_nao_vazio(self.subcategoria, "subcategoria"))
        object.__setattr__(
            self,
            "valor_mensal_base",
            parse_decimal_nao_negativo(self.valor_mensal_base, "valor_mensal_base"),
        )
        object.__setattr__(
            self,
            "indexador_codigo",
            validar_texto_nao_vazio(self.indexador_codigo, "indexador_codigo"),
        )


@dataclass(frozen=True)
class ItemGastoAtual:
    """Representa uma linha validada de data/gastos_atuais.csv."""

    ano_atual: int
    categoria: str
    subcategoria: str
    valor_mensal_atual: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "ano_atual", validar_ano(self.ano_atual, "ano_atual"))
        object.__setattr__(self, "categoria", validar_categoria(self.categoria))
        object.__setattr__(self, "subcategoria", validar_texto_nao_vazio(self.subcategoria, "subcategoria"))
        object.__setattr__(
            self,
            "valor_mensal_atual",
            parse_decimal_nao_negativo(self.valor_mensal_atual, "valor_mensal_atual"),
        )


@dataclass(frozen=True)
class Indexador:
    """Representa uma linha validada de data/indexadores.csv."""

    indexador_codigo: str
    descricao: str
    ano_inicio: int
    ano_fim: int
    fator_acumulado: Decimal

    def __post_init__(self) -> None:
        codigo = validar_texto_nao_vazio(self.indexador_codigo, "indexador_codigo")
        descricao = validar_texto_nao_vazio(self.descricao, "descricao")
        ano_inicio = validar_ano(self.ano_inicio, "ano_inicio")
        ano_fim = validar_ano(self.ano_fim, "ano_fim")
        if ano_fim < ano_inicio:
            raise ValueError(
                f"ano_fim ({ano_fim}) nao pode ser menor que ano_inicio ({ano_inicio}) "
                f"no indexador '{codigo}'."
            )
        fator = parse_fator_positivo(self.fator_acumulado, "fator_acumulado")

        object.__setattr__(self, "indexador_codigo", codigo)
        object.__setattr__(self, "descricao", descricao)
        object.__setattr__(self, "ano_inicio", ano_inicio)
        object.__setattr__(self, "ano_fim", ano_fim)
        object.__setattr__(self, "fator_acumulado", fator)


@dataclass(frozen=True)
class DadosCarregados:
    """Conjunto consolidado e validado dos tres CSVs de entrada."""

    ano_base: int
    ano_atual: int
    orcamento_base: tuple[ItemOrcamentoBase, ...]
    gastos_atuais: tuple[ItemGastoAtual, ...]
    indexadores: dict[tuple[str, int, int], Indexador]

    def __post_init__(self) -> None:
        ano_base = validar_ano(self.ano_base, "ano_base")
        ano_atual = validar_ano(self.ano_atual, "ano_atual")
        if ano_atual < ano_base:
            raise ValueError(f"ano_atual ({ano_atual}) nao pode ser menor que ano_base ({ano_base}).")
        object.__setattr__(self, "ano_base", ano_base)
        object.__setattr__(self, "ano_atual", ano_atual)


@dataclass(frozen=True)
class ResultadoSubcategoria:
    """Resultado detalhado de inflacao e estilo de vida para uma subcategoria."""

    categoria: str
    subcategoria: str
    indexador_codigo: str
    fator_acumulado: Decimal
    valor_mensal_base: Decimal
    valor_corrigido_inflacao: Decimal
    valor_mensal_atual: Decimal
    inflacao_pessoal_acumulada_pct: Decimal
    variacao_total_real_pct: Decimal
    efeito_inflacao_brl: Decimal
    efeito_estilo_vida_brl: Decimal


@dataclass(frozen=True)
class ResultadoCategoria:
    """Resultado agregado de uma das 7 categorias oficiais."""

    categoria: str
    total_base: Decimal
    total_corrigido_inflacao: Decimal
    total_atual_real: Decimal
    inflacao_pessoal_acumulada_pct: Decimal
    variacao_total_real_pct: Decimal
    efeito_inflacao_brl: Decimal
    efeito_estilo_vida_brl: Decimal
    subcategorias: tuple[ResultadoSubcategoria, ...]


@dataclass(frozen=True)
class ResumoGeral:
    """Resumo consolidado do orcamento familiar."""

    total_base: Decimal
    total_corrigido_inflacao: Decimal
    total_atual_real: Decimal
    inflacao_pessoal_acumulada_pct: Decimal
    variacao_total_real_pct: Decimal
    efeito_inflacao_brl: Decimal
    efeito_estilo_vida_brl: Decimal


@dataclass(frozen=True)
class MetadadosRelatorio:
    """Metadados de execucao do relatorio."""

    ano_base: int
    ano_atual: int
    data_geracao_iso: str
    fonte_series: str = "CSV_MANUAL"
    horizonte_projecao_anos: int = 0


@dataclass(frozen=True)
class BenchmarksEconomicos:
    """Benchmarks oficiais do BCB (IPCA, IGP-M, Selic e Dolar PTAX) no periodo."""

    ipca_acumulado_pct: Decimal
    igpm_acumulado_pct: Decimal
    selic_acumulada_pct: Decimal
    dolar_ano_base: Decimal
    dolar_ano_atual: Decimal
    variacao_dolar_pct: Decimal
    equivalente_usd_base: Decimal
    equivalente_usd_atual: Decimal


@dataclass(frozen=True)
class ResultadoReversoAno:
    """Equivalencia do gasto atual deflacionado para um ano do passado."""

    ano_passado: int
    valor_equivalente_brl: Decimal
    valor_equivalente_usd: Decimal
    dolar_no_ano: Decimal
    fator_inflacao_pessoal: Decimal
    inflacao_pessoal_ate_atual_pct: Decimal
    selic_ate_atual_pct: Decimal
    por_categoria: dict[str, Decimal]


@dataclass(frozen=True)
class ProjecaoAno:
    """Projecao anual futura do orcamento familiar com eventos demograficos."""

    ano: int
    total_nominal_brl: Decimal
    total_real_base_atual_brl: Decimal
    total_usd: Decimal
    ipca_anual_pct: Decimal
    dolar_projetado: Decimal
    por_categoria: dict[str, Decimal]
    eventos_demograficos: tuple[dict[str, object], ...]


@dataclass(frozen=True)
class RelatorioInflacao:
    """Estrutura completa do relatorio final antes da serializacao."""

    metadados: MetadadosRelatorio
    resumo_geral: ResumoGeral
    detalhamento_categorias: tuple[ResultadoCategoria, ...]
    benchmarks: BenchmarksEconomicos | None = None
    simulador_reverso: tuple[ResultadoReversoAno, ...] = ()
    projecao_futura: tuple[ProjecaoAno, ...] = ()
    series_bcb_embutidas: dict[str, object] | None = None
    perfil_familiar_embutido: dict[str, object] | None = None
