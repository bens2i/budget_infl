# GEMINI.md — Simulador e Comparador de Inflação Pessoal por Categoria

## 1. Objetivo e Escopo do Projeto
Construir um sistema modular em Python que calcula a **inflação pessoal familiar** entre qualquer ano-base e ano-alvo, aplicando indexadores oficiais do Banco Central do Brasil (IPCA geral e subgrupos, IGP-M, Dólar PTAX, Selic) e regras setoriais/demográficas específicas para Saúde e Educação, permitindo:
1. **Decomposição Passado → Atual:** separar **Efeito Inflação / Reajuste Setorial** do **Efeito Estilo de Vida (Lifestyle Creep / Upgrade)** com escolha livre do ano-base.
2. **Simulador Reverso (Atual → Passado):** deflacionar o gasto atual para descobrir quanto esse padrão de vida custaria em qualquer ano do passado (em Reais, em Dólares PTAX e comparado à Selic).
3. **Projeção Futura (1 a 15 anos):** projetar o orçamento mensal futuro usando o **Boletim Focus (BCB Olinda)** como base inicial, com cenários/sliders editáveis e impacto automático de faixas etárias (ANS) e ciclos escolares.
4. **Transparência Metodológica:** aba dedicada de **Metodologia** dentro do próprio dashboard HTML (mesma aba, sem perder o estado da simulação).

**Fora de escopo:**
* Coleta automática de extratos bancários/faturas PDF (os dados entram consolidados em CSV/JSON ou via controles do dashboard).
* Recomendação de investimentos ou planejamento tributário.

**Critério objetivo de sucesso:**
* A partir dos CSVs em `data/`, do cache oficial do BCB (`data/series_bcb.json`) e do perfil familiar (`data/perfil_familiar.json`), o sistema gera `output/resultado.json` e `output/dashboard.html` autocontido, garantindo precisão matemática absoluta (`abs(soma_categorias - total_geral) < 0.01`).

---

## 2. Ambiente, Agente e Stack Técnica
* **Sistema Operacional e Terminal:** Windows (PowerShell).
* **Linguagem:** Python 3.14.
* **Agente Executor:** O próprio **Antigravity IDE/CLI** atua como agente orquestrador e executor do projeto. **NÃO** utilizar SDK `google-genai`, `GEMINI_API_KEY` ou chamadas externas a APIs de LLM.
* **Bibliotecas Permitidas:**
  * Padrão Python (`csv`, `json`, `pathlib`, `dataclasses`, `decimal`, `datetime`, `logging`, `urllib.request`, `urllib.parse`, `argparse`).
  * `pandas` (manipulação tabular e agregações).
  * `jinja2` (renderização do relatório HTML estático/interativo).
  * `pytest` (testes unitários e de validação).
* **APIs Públicas Autorizadas (gratuitas, sem chave, com cache local offline obrigatório):**
  * **BCB SGS:** `https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json`
    * `433` (IPCA mensal %), `189` (IGP-M mensal %), `3698` (Dólar PTAX venda média mensal), `4390` (Selic mensal %), e subgrupos IPCA `1635` (Alimentação), `1636` (Habitação), `1639` (Transportes), `1641` (Saúde), `1642` (Despesas Pessoais), `1643` (Educação).
  * **BCB Olinda (Boletim Focus):** `https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais` (`IPCA`, `IGP-M`, `Câmbio`, `Selic`).
* **Bibliotecas Proibidas:** `google-genai`, `openai`, `langchain`, ou qualquer dependência de API paga/LLM.

---

## 3. Arquitetura de Pastas e Módulos
```text
inflacao_pessoal/
├── GEMINI.md
├── requirements.txt
├── .gitignore
├── data/
│   ├── orcamento_base.csv          # Gastos mensais medios do ano-base por categoria
│   ├── gastos_atuais.csv           # Gastos mensais medios atuais por categoria
│   ├── indexadores.csv             # Fatores manuais/fallback por indexador e periodo
│   ├── series_bcb.json             # Cache local offline das series SGS e Focus do BCB
│   └── perfil_familiar.json        # Membros, idades e spreads padrao (editaveis)
├── src/
│   ├── __init__.py
│   ├── schemas.py                  # Dataclasses, tipos Decimal e validadores
│   ├── bcb_client.py               # Coleta BCB SGS + Olinda Focus e cache offline
│   ├── rules.py                    # Regras de Saude (ANS + faixas etarias) e Educacao (ciclos)
│   ├── loader.py                   # Leitura UTF-8 e validacao rigida dos arquivos de entrada
│   ├── calculator.py               # Motor deterministico (comparador, reverso e projecao)
│   ├── report_generator.py         # Geracao de output/resultado.json e output/dashboard.html
│   └── main.py                     # CLI principal (--ano-base, --atualizar-bcb, --horizonte)
├── templates/
│   └── dashboard.html.j2           # Dashboard autocontido com 4 abas (incl. Metodologia)
├── output/
│   ├── resultado.json              # Saida estruturada auditavel
│   └── dashboard.html              # Relatorio visual interativo sem dependencia de servidor
└── tests/
    ├── conftest.py
    ├── test_schemas.py
    ├── test_bcb_client.py
    ├── test_rules.py
    ├── test_loader.py
    ├── test_calculator.py
    ├── test_report_generator.py
    └── test_main.py
```

---

## 4. Contratos de Entrada e Saída (Schemas)
Todos os arquivos CSV devem usar encoding UTF-8, separador `,` (vírgula), ponto `.` como separador decimal e anos no formato inteiro `YYYY`.

### 4.1. `data/orcamento_base.csv`
Colunas obrigatórias: `ano_base` (int), `categoria` (str, lista fechada), `subcategoria` (str não vazio), `valor_mensal_base` (Decimal >= 0.00), `indexador_codigo` (str).

### 4.2. `data/gastos_atuais.csv`
Colunas obrigatórias: `ano_atual` (int >= `ano_base`), `categoria` (str, lista fechada), `subcategoria` (str), `valor_mensal_atual` (Decimal >= 0.00).

### 4.3. `data/indexadores.csv`
Colunas obrigatórias: `indexador_codigo` (str), `descricao` (str), `ano_inicio` (int), `ano_fim` (int), `fator_acumulado` (Decimal > 0).

### 4.4. `data/series_bcb.json`
Cache offline com `ultima_atualizacao_iso`, `series_anuais` (taxas anuais compostas em string Decimal para IPCA, IGP-M, Dólar PTAX médio anual, Selic anual e subgrupos IPCA, de 2000 em diante) e `focus` (expectativas anuais mais recentes de IPCA, IGP-M, Câmbio e Selic).

### 4.5. `data/perfil_familiar.json`
Configuração inicial editável contendo `spread_saude_aa_pct` (padrão sugerido `4.50`), `spread_educacao_aa_pct` (padrão sugerido `3.00`), `tabela_faixas_ans` (10 faixas oficiais com fatores relativos padrão editáveis), `multiplicadores_ciclo_escolar` e `membros` (`nome`, `papel`, `idade_atual`, `peso_plano_saude`, `em_idade_escolar`).

### 4.6. `output/resultado.json`
Deve conter:
* `metadados`: `ano_base`, `ano_atual`, `data_geracao_iso`, `fonte_series`, `horizonte_projecao_anos`.
* `resumo_geral`: `total_base`, `total_corrigido_inflacao`, `total_atual_real`, `inflacao_pessoal_acumulada_pct`, `variacao_total_real_pct`, `efeito_inflacao_brl`, `efeito_estilo_vida_brl`, além de benchmarks (`selic_acumulada_pct`, `dolar_base`, `dolar_atual`, `equivalente_usd_base`, `equivalente_usd_atual`).
* `detalhamento_categorias`: lista com os mesmos campos calculados por categoria e subcategoria.
* `simulador_reverso`: exemplos/curva de equivalência do gasto atual em anos anteriores.
* `projecao_futura`: trajetória anual projetada (base Focus + regras ANS/Educação) com eventos demográficos por ano.

---

## 5. Regras de Negócio e Fórmulas Determinísticas

### 5.1. Lista Fechada de Categorias
Exclusivamente 7 categorias oficiais:
`Moradia`, `Alimentacao`, `Saude`, `Educacao`, `Transporte`, `Lazer`, `Servicos_Outros`.
Qualquer categoria fora dessa lista dispara `ValueError` na etapa de carga.

### 5.2. Fórmulas Determinísticas (`Decimal`)
Usar `decimal.Decimal` com precisão completa nos cálculos intermediários e arredondamento `ROUND_HALF_UP` (2 casas) apenas na exibição/exportação final:
* **Comparador (Passado → Atual):**
  * `valor_corrigido = valor_mensal_base * fator_acumulado`
  * `efeito_inflacao = valor_corrigido - valor_mensal_base`
  * `efeito_estilo_vida = valor_mensal_atual - valor_corrigido`
  * Prova real obrigatória: `valor_mensal_base + efeito_inflacao + efeito_estilo_vida == valor_mensal_atual`.
* **Deflator Reverso (Atual → Passado):**
  * `valor_equivalente_passado = valor_mensal_atual / fator_acumulado(ano_passado -> ano_atual)`
* **Saúde (`ANS_SAUDE`):**
  * Fator anual composto: `(1 + ipca_anual) * (1 + spread_saude_aa)` multiplicado pelo fator de transição de faixa etária ANS (RN 63/563: `0-18`, `19-23`, `24-28`, `29-33`, `34-38`, `39-43`, `44-48`, `49-53`, `54-58`, `59+`) ponderado pelos membros da família.
* **Educação (`EDUCACAO`):**
  * Fator anual composto: `(1 + ipca_anual) * (1 + spread_educacao_aa)` multiplicado pelo fator de transição de ciclo escolar por idade dos filhos (`0-5` Infantil, `6-10` Fund. I, `11-14` Fund. II, `15-17` Médio, `18-22` Graduação, `23+` encerramento).

### 5.3. Requisitos do Dashboard HTML (`output/dashboard.html`)
Autocontido (Chart.js via CDN, dados JSON e séries BCB embutidos inline, sem erro de CORS ao abrir via `file://`), com **4 abas na mesma página** (sem perder o estado dos sliders ao alternar):
1. **Comparador (Passado → Atual):** seletor dinâmico de `ano_base`, cards de resumo (incl. Selic e Dólar PTAX), gráfico de barras agrupadas, decomposição e sliders "E se?" (incluindo spreads editáveis de Saúde e Educação).
2. **Simulador Reverso (Atual → Passado):** seletor de ano passado alvo para deflacionar o gasto atual por categoria, em Reais e em Dólares da época.
3. **Projeção Futura:** base Focus, presets (Conservador / Base / Estresse), sliders de premissas (IPCA, IGP-M, Dólar, Selic, spreads de Saúde/Educação) e editor de idades da família, com gráfico anual e marcação de eventos de faixa etária ANS e ciclo escolar.
4. **Metodologia:** explicação completa na mesma aba com códigos SGS/Olinda do BCB, fórmulas matemáticas, tabela de faixas ANS, regras de ciclo escolar e premissas da projeção.

---

## 6. Validações Obrigatórias e Tratamento de Erros
* **Integridade de Arquivos:** CSV ausente, vazio ou com colunas faltantes dispara `FileNotFoundError` ou `ValueError` com log explícito.
* **Integridade Referencial:** Todo `indexador_codigo` usado deve existir em `indexadores.csv` ou ser resolvido pelas séries/regras oficiais. Caso contrário, abortar com `KeyError`.
* **Valores Negativos ou Nulos:** Rejeitar qualquer valor negativo, `NaN` ou texto inválido em colunas numéricas.
* **Consistência Matemática:** Antes de gravar `output/resultado.json`, validar via `assert`:
  * `abs(sum(cat.total_base) - resumo.total_base) < Decimal("0.01")`
  * `abs((resumo.total_base + resumo.efeito_inflacao_brl + resumo.efeito_estilo_vida_brl) - resumo.total_atual_real) < Decimal("0.01")`

---

## 7. Guardrails, Git e Fluxo Incremental
* Manter `.gitignore` ignorando `__pycache__/`, `.pytest_cache/`, `.venv/` e `.env`.
* Nunca hardcodar caminhos absolutos do Windows; usar sempre `pathlib.Path` relativo à raiz do projeto.
* Implementar um módulo por vez, rodar `pytest -v` no PowerShell e, somente com 100% dos testes passando, executar `git add` e `git commit` imediatamente antes de avançar.
