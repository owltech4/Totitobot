"""CLI for reproducible one-day market risk of a long-only cash portfolio."""
import argparse
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import csv
import json
import logging
import os
from pathlib import Path

import numpy as np

from main import bounded_read
from src.portfolio import demo, prepare
from src.publication import transaction
from src.risk import RiskMethod, estimate, stress
from src.var_backtest import backtest_var

log = logging.getLogger("totitobot.risk")


def build_report(prices, positions, cutoff, method, currency, scenarios=None, with_backtest=False):
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
        raise ValueError("currency must be a three-letter uppercase code")
    book = prepare(prices,positions,cutoff,method.window)
    history = book["returns"][-method.window:]
    risk = estimate(history,book["exposures"],method)
    rows = []
    means = history.mean(axis=0)
    volatility = history.std(axis=0,ddof=1)
    from statistics import NormalDist
    z = NormalDist().inv_cdf(method.confidence)
    for i,ticker in enumerate(book["tickers"]):
        exposure = float(book["exposures"][i])
        rows.append(dict(ticker=ticker,quantity=book["quantities"][i],
                         last_close=float(book["prices"][i]), market_value=exposure,
                         weight=exposure/book["value"], volatility_daily=float(volatility[i]),
                         standalone_parametric_var=max(0.,exposure*(-means[i]+z*volatility[i])),
                         component_var={name:result["components"][i] for name,result in risk.items()}))
    if scenarios is None:
        scenarios = [dict(name="Hipótese de crise: queda uniforme de 20%",
                          shocks={t:-.20 for t in book["tickers"]}),
                     dict(name="Hipótese severa: queda uniforme de 40%",
                          shocks={t:-.40 for t in book["tickers"]})]
    stress_results = stress(book["exposures"],book["tickers"],scenarios)
    backtest = backtest_var(book["returns"],book["dates"],book["exposures"]/book["value"],method) if with_backtest else None
    return dict(schema_version="portfolio-risk-v1", source="CSV fornecido; autorização não verificada", as_of=cutoff.isoformat(), currency=currency,
                horizon_sessions=1, method=asdict(method), portfolio_value=book["value"],
                prices_sha256=book["input_sha256"], positions_sha256=book["positions_sha256"],
                scenarios_sha256=sha256(json.dumps(scenarios,sort_keys=True,allow_nan=False).encode()).hexdigest(),
                sample=dict(first_session=book["dates"][-method.window].isoformat(),
                            last_session=book["dates"][-1].isoformat(),returns=method.window),
                positions=rows, models=risk, scenarios=stress_results, backtest=backtest,
                warnings=[
                    f"Amostra de cauda histórica: {method.window*(1-method.confidence):.2f} observações esperadas. Poucos eventos tornam o quantil impreciso.",
                    "VaR é um quantil de perda, não a perda máxima possível. Valores monetários na moeda declarada.",
                    "Modelos lineares de um dia; preços e quantidades devem ter a mesma base de ajuste.",
                    "Normal e Monte Carlo usam média e covariância amostrais; caudas e mudanças de regime podem ser subestimadas.",
                    "Monte Carlo usa retornos normais correlacionados, sem truncamento; pode simular perdas acima do capital.",
                    "Atribuições empíricas usam os cenários do quantil; podem ser instáveis e ter parcelas negativas.",
                    "Backtest usa pesos atuais constantes em uma carteira hipotética rebalanceada diariamente.",
                    "Cenários padrão são hipóteses sintéticas, sem probabilidades e sem reproduzir crises históricas.",
                    "Custos, spread, liquidez de saída, impostos, derivativos, posições vendidas e câmbio estão fora do modelo.",
                    "Universo histórico e calendário dependem dos insumos; a composição atual pode introduzir viés de sobrevivência.",
                    "Análise experimental; sem recomendação de investimento."
                ])


def export_risk(report, destination):
    names = ("risk.json","risk.html","risk_positions.csv","risk_backtest.csv")
    with transaction(destination,names) as root:
        payload = json.dumps(report,ensure_ascii=True,indent=2,allow_nan=False)
        template = Path(__file__).parent/"src/risk_dashboard.html"
        html = template.read_text(encoding="utf-8").replace("__DATA__",payload.replace("<","\\u003c"))
        (root/"risk.json").write_text(payload+"\n",encoding="utf-8")
        (root/"risk.html").write_text(html,encoding="utf-8")
        with (root/"risk_positions.csv").open("w",newline="",encoding="utf-8") as stream:
            fields = ("ticker","quantity","last_close","market_value","weight","volatility_daily",
                      "standalone_parametric_var","historical","parametric","monte_carlo")
            writer = csv.DictWriter(stream,fieldnames=fields)
            writer.writeheader()
            for row in report["positions"]:
                writer.writerow({**{k:row[k] for k in fields if k in row},**row["component_var"]})
        if report["backtest"]:
            with (root/"risk_backtest.csv").open("w",newline="",encoding="utf-8") as stream:
                writer = csv.writer(stream)
                names = ("historical","parametric","monte_carlo")
                writer.writerow(["fit_through","session","realized_loss_fraction",
                                 *[name+"_var" for name in names], *[name+"_exception" for name in names]])
                for row in report["backtest"]["forecasts"]:
                    writer.writerow([row["fit_through"],row["session"],row["realized_loss_fraction"],
                                     *[row["var_fraction"][name] for name in names],
                                     *[row["exceptions"][name] for name in names]])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo",action="store_true")
    source.add_argument("--csv",type=Path)
    parser.add_argument("--positions",type=Path)
    parser.add_argument("--as-of",required=True,type=date.fromisoformat)
    parser.add_argument("--currency",default="BRL")
    parser.add_argument("--window",type=int,default=250)
    parser.add_argument("--confidence",type=float,default=.99)
    parser.add_argument("--simulations",type=int,default=20000)
    parser.add_argument("--seed",type=int,default=2025)
    parser.add_argument("--scenarios",type=Path)
    parser.add_argument("--backtest",action="store_true")
    parser.add_argument("--output-dir",type=Path,default=Path("outputs/risk"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,format="%(message)s")
    try:
        method = RiskMethod(args.confidence,args.window,args.simulations,args.seed)
        if args.demo and args.positions:
            raise ValueError("demo already provides synthetic positions")
        if not args.demo and not args.positions:
            raise ValueError("CSV requires a positions file")
        limit = int(os.getenv("TOTITO_MAX_BYTES","33554432"))
        if not 1 <= limit <= 134217728:
            raise ValueError("invalid file size limit")
        prices, positions = demo(args.as_of) if args.demo else (
            bounded_read(args.csv,limit),bounded_read(args.positions,65536))
        scenarios = json.loads(bounded_read(args.scenarios,65536)) if args.scenarios else None
        report = build_report(prices,positions,args.as_of,method,args.currency,scenarios,args.backtest)
        report["source"] = "SINTÉTICO — DEMONSTRAÇÃO" if args.demo else "CSV do usuário; autorização não verificada"
        export_risk(report,args.output_dir)
        log.info(json.dumps(dict(event="portfolio_risk",status="complete",positions=len(report["positions"]))))
        return 0
    except (OSError,ValueError,TypeError,ArithmeticError,RecursionError,csv.Error,np.linalg.LinAlgError) as exc:
        log.error(json.dumps(dict(event="portfolio_risk_failed",error=type(exc).__name__)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
