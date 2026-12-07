# GEMINI.md — Simulador e Comparador de Inflação Pessoal por Categoria

## 1. Objetivo e Escopo do Projeto
Construir um sistema modular em Python que calcula a **inflação pessoal familiar** entre um ano-base (ex: 2020) e um ano-alvo (ex: 2026), aplicando indexadores reais específicos por categoria de gasto (IPCA geral, subitens do IPCA, IGP-M, ANS, reajustes escolares ou taxas customizadas) e comparando o **Orçamento Base Corrigido** contra o **Gasto Real Atual** para separar:
1. **Efeito Inflação / Reajuste Setorial:** quanto o padrão de vida do ano-base custa hoje apenas pela perda do poder de compra.
2. **Efeito Estilo de Vida (Lifestyle Creep / Upgrade):** diferença real acima ou abaixo da inflação acumulada por categoria.

**Fora de escopo:**
* Coleta automática de extratos bancários/faturas PDF (os dados entram já consolidados em CSV/JSON ou via interface web/CLI).
* Recomendação de investimentos ou planejamento tributário.

**Critério objetivo de sucesso:**
* Dado um arquivo de orçamento base (`data/orcamento_base.csv`), um arquivo de gastos atuais (`data/gastos_atuais.csv`) e a tabela de indexadores (`data/indexadores.csv`), o sistema gera um relatório consolidado em JSON e um dashboard HTML interativo em `output/`, garantindo precisão matemática absoluta (`abs(soma_categorias - total_geral) < 0.01`).

---

## 2. Ambiente, Agente e Stack Técnica
* **Sistema Operacional e Terminal:** Windows (PowerShell).
* **Linguagem:** Python 3.14.
* **Agente Executor:** O próprio **Antigravity IDE/CLI** atua como agente orquestrador e executor do projeto. **NÃO** utilizar SDK `google-genai`, `GEMINI_API_KEY` ou chamadas externas a APIs de LLM.
* **Bibliotecas Permitidas:**
  * Padrão Python (`csv`, `json`, `pathlib`, `dataclasses`, `decimal`, `datetime`, `logging`).
  * `pandas` (manipulação tabular e agregações).
  * `jinja2` (renderização do relatório HTML estático/interativo).
  * `pytest` (testes unitários e de validação).
* **Bibliotecas Proibidas:** `google-genai`, `openai`, `langchain`, ou qualquer dependência de API paga/externa sem autorização explícita.

---

## 3. Arquitetura de Pastas e Modulos
```text
inflacao_pessoal/
├── GEMINI.md
├── requirements.txt
├── .gitignore
├── data/
│   ├── orcamento_base.csv          # Gastos mensais medios do ano-base por categoria
│   ├── gastos_atuais.csv           # Gastos mensais medios atuais por categoria
│   └── indexadores.csv             # Fatores/taxas acumuladas por indexador e periodo
├── src/
│   ├── __init__.py
│   ├── schemas.py                  # Dataclasses, tipos Decimal e validadores de entrada
│   ├── loader.py                   # Leitura UTF-8 e validacao rigida dos CSVs
│   ├── calculator.py               # Motor de calculo da inflacao pessoal e decomposicao
│   ├── report_generator.py         # Geracao de output/resultado.json e output/dashboard.html
│   └── main.py                     # CLI principal para execucao ponta a ponta
├── templates/
│   └── dashboard.html.j2           # Template HTML/JS (Chart.js via CDN) com simulador interativo
├── output/
│   ├── resultado.json              # Saida estruturada auditavel
│   └── dashboard.html              # Relatorio visual com comparativo e sliders de simulacao
└── tests/
    ├── test_loader.py
    ├── test_calculator.py
    └── test_report_generator.py
4. Contratos de Entrada e Saida (Schemas)Todos os arquivos CSV devem usar encoding UTF-8, separador , (vírgula), ponto . como separador decimal e datas/anos no formato inteiro YYYY.4.1. data/orcamento_base.csvColunaTipoObrigatorioRegraano_baseintSimEx: 2020categoriastrSimDeve pertencer a lista fechada da Secao 5subcategoriastrSimTexto livre nao vazio (ex: Supermercado)valor_mensal_baseDecimalSimValor >= 0.00 com 2 casas decimaisindexador_codigostrSimDeve existir em data/indexadores.csv4.2. data/gastos_atuais.csvColunaTipoObrigatorioRegraano_atualintSimEx: 2026 (ano_atual >= ano_base)categoriastrSimDeve pertencer a lista fechada da Secao 5subcategoriastrSimDeve corresponder a subcategoria do orcamento base (ou 0.00 se nova)valor_mensal_atualDecimalSimValor >= 0.00 com 2 casas decimais4.3. data/indexadores.csvColunaTipoObrigatorioRegraindexador_codigostrSimEx: IPCA_GERAL, IPCA_ALIM, IGPM, ANS_SAUDE, EDUCACAO, CUSTOM_50descricaostrSimDescricao legivel do indiceano_iniciointSimEx: 2020ano_fimintSimEx: 2026fator_acumuladoDecimalSimMultiplicador direto > 0 (ex: 1.4500 representa +45,00%)4.4. output/resultado.jsonDeve conter:metadados: ano_base, ano_atual, data_geracao_iso.resumo_geral:total_base: soma de valor_mensal_base.total_corrigido_inflacao: soma de valor_mensal_base * fator_acumulado.total_atual_real: soma de valor_mensal_atual.inflacao_pessoal_acumulada_pct: ((total_corrigido_inflacao / total_base) - 1) * 100.variacao_total_real_pct: ((total_atual_real / total_base) - 1) * 100.efeito_inflacao_brl: total_corrigido_inflacao - total_base.efeito_estilo_vida_brl: total_atual_real - total_corrigido_inflacao.detalhamento_categorias: lista com os mesmos campos calculados por categoria e subcategoria.5. Regras de Negocio e Listas Fechadas5.1. Lista Fechada de CategoriasO sistema aceita exclusivamente estas 7 categorias oficiais:MoradiaAlimentacaoSaudeEducacaoTransporteLazerServicos_OutrosQualquer linha com categoria fora dessa lista deve disparar ValueError imediatamente na etapa de carga (loader.py).5.2. Formulas Deterministicas (calculator.py)Usar decimal.Decimal com arredondamento ROUND_HALF_UP (2 casas decimais apenas na exibicao/exportacao final; manter precisao completa nos calculos intermediarios).valor_corrigido = valor_mensal_base * fator_acumuladoefeito_inflacao = valor_corrigido - valor_mensal_baseefeito_estilo_vida = valor_mensal_atual - valor_corrigidoProva real obrigatoria: valor_mensal_base + efeito_inflacao + efeito_estilo_vida == valor_mensal_atual.5.3. Requisitos do Dashboard HTML (output/dashboard.html)Deve ser autocontido (pode carregar Chart.js via CDN, mas os dados JSON devem estar embutidos inline no HTML para abrir localmente via duplo clique sem erro de CORS).Deve conter:Cards de resumo (Gasto Base, Gasto Corrigido pela Inflação, Gasto Atual Real, Inflação Pessoal % e Variação de Estilo de Vida R$).Gráfico de barras agrupadas por categoria (Base vs. Corrigido vs. Atual).Simulador Interativo ("E se?"): controles deslizantes (sliders) por categoria para testar cenários de redução de gastos atuais ou projeção futura de inflação com recálculo instantâneo em JavaScript.6. Validacoes Obrigatorias e Tratamento de ErrosIntegridade de Arquivos: Se qualquer CSV obrigatorio estiver ausente, vazio ou com colunas faltantes, abortar com excecao explicita (FileNotFoundError ou ValueError) e logar o motivo exato.Integridade Referencial: Todo indexador_codigo usado em orcamento_base.csv deve existir em indexadores.csv para o par (ano_base, ano_atual). Se faltar, abortar com KeyError.Valores Negativos ou Nulos: Rejeitar qualquer valor negativo, NaN ou texto invalido em colunas numericas.Consistencia Matematica: Antes de gravar output/resultado.json, validar via assert:abs(sum(cat.total_base) - resumo.total_base) < Decimal("0.01")abs((resumo.total_base + resumo.efeito_inflacao_brl + resumo.efeito_estilo_vida_brl) - resumo.total_atual_real) < Decimal("0.01")7. Guardrails, Git e Proibicoes para o AgenteDados de Exemplo Iniciais: Criar arquivos CSV iniciais em data/ populados com o cenário de referência (2020 = R$ 20.000,00 distribuídos nas 7 categorias vs. 2026 = R$ 30.000,00) para permitir execução e validação imediatas.Seguranca e Git: Manter .gitignore ignorando __pycache__/, .pytest_cache/, .venv/ e .env. Nunca hardcodar caminhos absolutos do Windows (C:\...); usar sempre pathlib.Path relativo à raiz do projeto.Fluxo Incremental e Commit Obrigatorio:Implementar um modulo por vez (schemas.py -> loader.py -> calculator.py -> report_generator.py -> main.py).Criar e executar os testes unitarios no PowerShell (pytest -v) imediatamente apos finalizar cada modulo.Assim que os testes passarem com 100% de sucesso, executar imediatamente git add e git commit -m "<mensagem descritiva>" no PowerShell antes de iniciar o proximo modulo. Nunca acumular multiplos modulos sem commit.