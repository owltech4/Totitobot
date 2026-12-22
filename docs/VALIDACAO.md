# Relatório de validação

## Ambiente e linha de base

A árvore Git dos arquivos recuperados da branch feat/v0.1-ranking-engine coincidiu com 27babe5f37370a5b2404fc4b276eefac202f0fba, do commit f8e4b93. A revisão cobriu a CLI, configurações, ingestão, indicadores, score, ranking, exportação, workflow, requisitos e testes presentes naquela árvore. O relatório se limita ao código e aos cenários examinados.

Em Windows com Python 3.11.0, a primeira execução da base teve 18 aprovações e um erro de importação de openpyxl. Disponibilizando openpyxl 3.1.5 e et_xmlfile 2.0.0 já instalados localmente, os 19 testes passaram, e a CLI original gerou CSV/XLSX/PNG/JSON para cinco ativos. O ambiente de teste local usou matplotlib 3.11.1 e numpy 2.4.6. A instalação limpa das versões de requirements.txt é uma verificação separada da matriz de CI em Python 3.12.

## Executados nesta entrega

Comando: `python -m unittest discover -s tests -v`. Foram descobertos 32 testes: **31 passaram e um foi ignorado** por falta do SDK opcional de tracing. Tempo local da suíte: 11,492 s. A demo ampliada produziu os sete arquivos esperados, com três ativos no ranking de um universo de cinco. O serviço HTTP foi exercitado em loopback.

| Área | Evidência |
|---|---|
| Compatibilidade | Todos os 19 testes anteriores passaram, incluindo leitura real do XLSX, assinatura PNG, recusa de sobrescrita e falha total com exit 2 |
| Quantitativo | Fixture calculada manualmente para custos e benchmark, corte de publicação, lucro negativo, patrimônio zero, drawdown, IPO tardio, choque futuro e recusa de simulação com cotação ausente |
| Falhas e segurança | Isolamento de ativo com valores finitos que produzem overflow no retorno, rejeição de insumo grande, bloqueio de gravação concorrente, limpeza após exceção, recusa de rota desconhecida e ranking offline com conexão simulada indisponível |
| Ponta a ponta HTTP | Subprocesso CLI → snapshot → requisições reais para HTML, saúde, PDF, CSV, XLSX, backtest, ETag/304, 404 e métricas |
| Distribuição | ZIP Agensi extraído; script executado isoladamente com Python -I e comparado com o resultado integral do motor |
| Desempenho | Ranking de 200 ativos × 90 observações em 0,312 s em uma execução local; exclui exportação e bootstrap. Sem SLA derivado dessa medição |

## Cobertura pendente e reprodução

O runner local não tinha Docker nem o SDK OTLP. O teste de navegador com Playwright e Edge não concluiu na sandbox do Windows (falha ao iniciar e desconexão ao tentar CDP). A matriz de CI instala os requisitos e executa a suíte em Windows/Linux. O job Linux ainda exercita Chromium em 390 e 1280 px, downloads, build Compose e health check. Consulte o status do commit no PR para os resultados dessas etapas. O teste de tracing usa um receptor OTLP local e verifica IDs de trace e pai.

Não foram usados dados reais, licença de provedor, marketplace ao vivo nem conta de cobrança. Validação econômica independente, revisão das licenças e teste de carga multiusuário permanecem abertos. O CI Linux inclui pip-audit para as dependências Python.


## Revisão técnica do PR nº 2

A revisão sobre o commit 52b6dc9 adicionou oito regressões para histórico sem ranking terminal, volume zero, expiração do sinal, sessões ausentes na janela, invariância da seleção ao preço de execução, composição após perda extrema, autoridades HTTP e diagnósticos da CLI. A fixture de composição usa Decimal como cálculo independente. No Windows local, 39 dos 40 testes passaram e apenas o teste opcional de OTLP foi ignorado. Tempo de suíte de 11,816 s. O CI verifica também o comportamento do Chromium ao carregar o dashboard via HTTP com a política de scripts ativa. Consulte os checks do HEAD do PR para os resultados remotos desta revisão.
