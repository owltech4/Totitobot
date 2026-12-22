---
name: totitobot-ranking
description: Calcula um ranking técnico descritivo a partir de CSV diário autorizado ou de uma amostra sintética offline.
---
# Pesquisa técnica de ativos

Execute scripts/rank.py com Python 3.11 ou 3.12 na sessão local. A demonstração não requer dados nem credenciais.

    python rank.py --demo --as-of 2025-12-31 --top-n 3

Para arquivo local autorizado, troque --demo por --csv CAMINHO. O CSV UTF-8 contém ticker,date,open,high,low,close,volume. Use a mesma moeda e a mesma convenção de ajuste em toda a série. Retorne o JSON com origem, data, cobertura, exclusões e pesos. Descreva o score como medida experimental e informe a ausência de validação econômica. A versão independente oferece análise fundamentalista, backtest e relatórios gráficos.
