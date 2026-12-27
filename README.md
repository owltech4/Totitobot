# Totitobot · pesquisa quantitativa offline

O Totitobot produz rankings técnicos reprodutíveis, compara indicadores fundamentalistas publicados até a data escolhida e simula carteiras experimentais com custos. Funciona localmente, com dados sintéticos ou CSV autorizado. A interface mostra origem, cobertura, período e critérios do score. O produto não executa ordens.

## Risco de carteira

O motor de carteira calcula VaR histórico, normal paramétrico e Monte Carlo normal correlacionado, contribuições por posição, perdas em cenários de crise hipotéticos e backtesting diário do VaR com cobertura e independência. A demo usa apenas dados sintéticos.

```sh
python portfolio_risk.py --demo --backtest --as-of 2025-12-31 --output-dir outputs/risk
python serve.py --reports outputs/risk
```

Abra http://127.0.0.1:8080 ou outputs/risk/risk.html. As posições próprias são informadas por CSV ticker,quantity. O relatório identifica moeda, horizonte, hipóteses, hashes, perdas e contribuições. Consulte [metodologia, exemplos e limites do motor](docs/RISCO_CARTEIRA.md).

## Instalação e demonstração

Use Python 3.12 e uma pasta de trabalho local. No Windows, execute no PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python serve.py
```

No Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
sh start.sh
```

Abra http://127.0.0.1:8080. O servidor prepara uma demonstração de cinco ativos fictícios e exibe os três primeiros. A pesquisa e o filtro atuam no top N exportado. A comparação permite selecionar dois ativos. Interrompa com Ctrl+C. Com a venv ativa no Windows, `./start.ps1` também inicia o serviço.

Para manter os relatórios em disco e abrir o dashboard diretamente no navegador:

```sh
python main.py --demo --research --backtest --top-n 3 --cost-bps 10 --as-of 2025-12-31 --output-dir outputs/study
python serve.py --reports outputs/study
```

Em `outputs/study`, abra `index.html`. Mantenha os arquivos irmãos na mesma pasta para usar os downloads. O HTML inclui os dados exibidos. Compartilhe todo relatório conforme a licença dos insumos. A CLI simples continua gerando apenas CSV, XLSX, PNG e metadata.json. O modo de pesquisa acrescenta HTML e PDF paginado. A simulação registra cada período em backtest.json. Saída 0 indica resultado completo ou parcial; saída 2 indica falha. Examine o status e as exclusões antes de usar um resultado parcial.

## Dados próprios e simulação

```sh
python main.py --csv prices.csv --fundamentals filings.csv --research --backtest --historical-universe --as-of 2025-12-31 --top-n 5 --cost-bps 10 --output-dir outputs/sample
```

Fundamentos são opcionais. O schema é `ticker,available_on,eps_ttm,book_per_share`. Forneça lucro dos últimos 12 meses e patrimônio por ação na moeda e base acionária do preço. `available_on` é a primeira sessão em cujo fechamento o dado estava publicamente disponível. Se a publicação ocorreu após o fechamento, use a próxima sessão. Preserve as versões antigas após retificações. O relatório usa a última publicação até o corte e informa a data. Mostra lucro/preço e preço/patrimônio. Patrimônio não positivo ou dado ausente deixa o múltiplo em branco. Os fundamentos e o drawdown histórico complementam o score técnico.

Se o corte não tiver ranking e houver histórico simulável, a CLI publica `backtest.json` e `metadata.json` com estado parcial e saída 0. O JSON identifica origem, hash, parâmetros e limites do período efetivamente simulado. Os arquivos de ranking exigem observações no corte.

O backtest usa a série histórica fornecida e as sessões observadas. A opção `--historical-universe` declara que o CSV próprio contém os ativos historicamente elegíveis, incluindo saídas. O software não consegue detectar símbolos inteiramente omitidos pelo fornecedor. Veja as hipóteses de execução e inferência em [Arquitetura e operação](docs/OPERACAO.md).

## Distribuição e testes

```sh
docker compose up --build
python -m unittest discover -s tests -v
python packaging/build.py totitobot-agensi.zip
```

O Compose expõe o dashboard no loopback. O ZIP de Agensi contém instruções e um script autônomo de ranking em Python padrão, gerado do mesmo motor e testado por paridade. É uma adaptação reduzida. Aceitação no marketplace continua pendente. [Formato de empacotamento](https://www.agensi.io/docs/packaging)

Consulte [configuração, arquitetura, custos e checklist](docs/OPERACAO.md) e o [relatório de testes](docs/VALIDACAO.md).

## Usar CSV próprio (apenas dados autorizados)

```bash
python main.py --csv /caminho/dados.csv --as-of 2025-12-31 --top-n 10 --output-dir outputs/run1
```

Schema diário: `ticker,date,open,high,low,close,volume`. Ticker ASCII alfanumérico
com ponto, hífen ou underscore; normalizado para maiúsculas. Data ISO YYYY-MM-DD
interpreta a sessão de negociação local (America/Sao_Paulo para B3); não há
conversão de timezone porque a entrada é diária, sem horário. Mercado e moeda
pretendidos: B3/BRL, **não** verificados pelo motor; forneça preços com convenção
de ajuste homogênea, incluindo eventos corporativos quando pertinente. Não
misture ajustes, moedas ou dados intradiários. Não há calendário oficial B3 nem
ajuste de proventos/desdobramentos automático.

Valores numéricos finitos e positivos para preços; volume inteiro não negativo.
Máximas/mínimas devem conter abertura e fechamento. Cabeçalho obrigatório,
duplicatas ou OHLCV inválido excluem o ticker. Datas inválidas inviabilizam o corte
e geram erro. O universo de análise contém tickers com observações até o corte;
linhas futuras são ignoradas. Ativos sem cotação na data de corte ou com
histórico insuficiente são excluídos. O sinal exige uma janela completa de sessões consecutivas observadas no CSV.
Uma pausa superior a quatro dias corridos reinicia o aquecimento. O calendário
é a união das sessões dos ativos válidos. Uma sessão ausente para todos os ativos
pode passar despercebida. Nenhum preço é imputado. Datas
fora de ordem são ordenadas. Cobertura parcial é registrada; falha total gera
código de saída 2. Revise metadata.json antes de interpretar resultados.

O adaptador yfinance do projeto original não está ativado nesta versão. Sua
documentação alerta sobre a finalidade pessoal dos dados; não utilize uma fonte
ou redistribua seus dados sem verificar autorização específica.

## Metodologia

Os parâmetros abaixo são hipóteses explícitas e configuráveis (não resultados
de otimização). Para variar, use `--method arquivo.json`, com campos de
`config.Method`. Janelas medem observações, não dias corridos.

| Métrica | Definição | Padrão |
|---|---|---:|
| SMA curta | média das últimas n observações de close | 10 |
| SMA longa | média das últimas n observações de close | 30 |
| RSI simples (Cutler) | 100 - 100/(1 + média dos ganhos/média das perdas), últimos n deltas; 50 quando ambos zero, 100 se perdas zero e ganhos positivos | 14 |
| Momentum | close atual / close de n observações antes - 1 | 20 |
| Volatilidade | desvio-padrão amostral de n retornos diários simples; não anualizado | 20 |

Mínimo: max(SMA longa, RSI+1, momentum+1, volatilidade+1), por padrão 30.
Trend = SMA curta / SMA longa - 1. Componentes experimentais:
trend_score = clamp(50 + 500*trend, 0, 100),
momentum_score = clamp(50 + 250*momentum, 0, 100),
rsi_score = RSI. Volatilidade é apenas informativa.
Score = 0.4*trend_score + 0.4*momentum_score + 0.2*rsi_score.
Pesos devem ser finitos, não negativos e somar 1. Curto deve ser menor que longo.
Valores de saída são arredondados a 8 casas; ordenação pelo score arredondado
decrescente e ticker crescente. Top N é inteiro positivo. O score mede aderência
à fórmula e não probabilidade de ganho nem rentabilidade futura.
