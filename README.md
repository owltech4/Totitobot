# TotitoBot v1

TotitoBot é um projeto em Python para análise inicial de ações da bolsa brasileira.
A proposta do v1 é:

- baixar dados históricos de ações
- calcular indicadores técnicos básicos
- aplicar uma estratégia simples de score
- gerar um ranking de oportunidades

## Estrutura

- `main.py`: ponto de entrada
- `config.py`: configurações do projeto
- `src/data_loader.py`: download de dados
- `src/indicators.py`: cálculo de indicadores
- `src/strategy.py`: regras de score e sinal
- `src/ranking.py`: montagem do ranking final
- `src/report.py`: exportação dos resultados

## Instalação

```bash
pip install -r requirements.txt
