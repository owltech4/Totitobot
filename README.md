# Totitobot v0.1 — Ranking Engine (experimental)

Projeto Python de análise quantitativa descritiva para ações brasileiras. A versão
inicial do repositório previa dados históricos, indicadores, score e ranking.
Esta entrega implementa um motor **offline** com dados sintéticos ou CSV que o
usuário tem direito de processar. Não fornece sinais de compra/venda, previsões,
recomendações ou ordens. Os pesos não foram otimizados nem validados no mercado.

## Executar

Python 3.12 (testado em 3.12.16 no ambiente Linux disponível). No Windows,
substitua `python3` por `py -3.12` se necessário. Crie um ambiente virtual e
instale as dependências fixadas (a instalação pode exigir internet).

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py --demo --as-of 2025-12-31 --top-n 5 --output-dir outputs/demo
```

A demo, após instalação, não usa internet ou credenciais. Os símbolos DEMO-A
etc. são fictícios. O diretório de saída deve ser novo (ou não conter os quatro
artefatos esperados); o CLI não sobrescreve resultados existentes.

Arquivos: `ranking.csv`, `ranking.xlsx`, `ranking.png`, `metadata.json`.
O último contém hash dos dados, data de corte, método, cobertura, rejeições e
avisos, e é gravado por último. Todos os relatórios carregam identificação de
origem. O gráfico mostra no máximo os 25 primeiros resultados; CSV/Excel
contêm todo o top N solicitado.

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
histórico insuficiente são excluídos. Lacunas acima de quatro dias corridos
excluem conservadoramente o ativo, inclusive possíveis feriados longos; lacunas
menores NÃO são verificadas contra calendário e nenhum preço é imputado. Datas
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

## Arquitetura

```
CSV / demo -> validação e corte -> indicadores -> scoring -> ranking -> relatórios
                    |                                             |
                    +-------------- metadados --------------------+
```

Testes unitários e integração via unittest; CI no GitHub Actions com Python 3.12.
A validação local usa as versões instaladas e fixadas; instalação em ambiente
limpo e CI remoto devem ser confirmados antes de release. Não há chamada de IA,
API de dados, negociação, backtesting econômico ou monetização.

Veja [handoff técnico](docs/CODEX_HANDOFF.md) para próximos marcos.
