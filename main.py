"""Offline ranking CLI; no trading endpoints, live data or APIs."""
import argparse
import csv
from dataclasses import asdict
from datetime import date
import json
import logging
import os
from hashlib import sha256
from time import perf_counter
from pathlib import Path
import sys
from config import Method, ResearchError, VERSION, METHODOLOGY
from src.data_loader import load_csv, demo_csv
from src.indicators import add_indicators, contiguous_window
from src.strategy import analyze_stock
from src.ranking import build_ranking
from src.report import export_reports, research_reports
from src.research import backtest, enrich, fundamentals
from src.publication import transaction

log = logging.getLogger("totitobot")


def run(raw, as_of, source, method, top_n):
    return rank_loaded(load_csv(raw, as_of), as_of, source, method, top_n)


def rank_loaded(loaded, as_of, source, method, top_n):
    groups, rejected, universe, future, digest = loaded
    sessions = sorted({bar.date for bars in groups.values() for bar in bars})
    ordinals = {day: i for i, day in enumerate(sessions)}
    analyses = []
    gaps = {}
    for ticker, bars in groups.items():
        try:
            if not bars or bars[-1].date != as_of:
                raise ValueError("sem observação na data de corte")
            # No official trading calendar in v0.1; gaps > 4 calendar days
            # are flagged for manual validation rather than silently filled.
            gaps[ticker] = [
                [a.date.isoformat(), b.date.isoformat()]
                for a,b in zip(bars,bars[1:]) if (b.date-a.date).days > 4
            ]
            window_start = bars[max(0, len(bars) - method.min_obs)].date.isoformat()
            if any(end > window_start for _, end in gaps[ticker]):
                raise ValueError("lacuna superior a 4 dias corridos; validar calendário")
            if len(bars) >= method.min_obs and not contiguous_window(bars, method, ordinals):
                raise ValueError("sessão observada ausente na janela do sinal")
            indicators = add_indicators(bars, method)
            analyses.append(analyze_stock(ticker, bars, indicators, method))
        except (ValueError, ArithmeticError) as exc:
            rejected[ticker] = [str(exc)]
    metadata = {
        "source": source, "as_of": as_of.isoformat(), "input_sha256": digest,
        "version": VERSION, "methodology": METHODOLOGY, "method": asdict(method),
        "top_n": top_n, "universe_as_of": universe, "analyzed": len(analyses),
        "excluded": rejected, "future_rows_ignored": future, "calendar_gaps_gt_4_days": gaps,
        "status": "complete" if analyses and not rejected else "partial" if analyses else "failed",
        "notice": "Score descritivo experimental. Não representa previsão ou recomendação.",
        "price_convention": "input daily OHLCV in BRL, consistent adjustment required; not verified",
        "calendar": "observações fornecidas; calendário B3 e eventos corporativos não validados",
    }
    rows = build_ranking(analyses, top_n)
    for row in rows:
        row.update(source=source, methodology=METHODOLOGY, as_of=as_of.isoformat())
    metadata["ranked"] = len(rows)
    return rows, metadata


def bounded_read(path, limit):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ResearchError("input_too_large", "Arquivo excede o limite configurado.")
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    pick = parser.add_mutually_exclusive_group(required=True)
    pick.add_argument("--demo", action="store_true")
    pick.add_argument("--csv", type=Path, help="CSV próprio/autorizado, schema documentado")
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--top-n", type=int, default=os.getenv('TOTITO_TOP_N', '5'))
    parser.add_argument("--output-dir", type=Path, default=Path(os.getenv("TOTITO_OUTPUT_DIR","outputs/demo")))
    parser.add_argument("--method", type=Path, help="JSON com parâmetros de Method")
    parser.add_argument("--research", action="store_true", help="gerar dashboard e PDF")
    parser.add_argument("--fundamentals", type=Path)
    parser.add_argument("--backtest", action="store_true")
    parser.add_argument("--historical-universe", action="store_true", help="CSV inclui o universo histórico, inclusive deslistados")
    parser.add_argument("--cost-bps", type=float, default=os.getenv("TOTITO_COST_BPS", "10"))
    args = parser.parse_args(argv)
    start = perf_counter()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if args.top_n < 1:
            raise ValueError("--top-n precisa ser positivo")
        limit = int(os.getenv("TOTITO_MAX_BYTES", "33554432"))
        if limit < 1:
            raise ValueError("TOTITO_MAX_BYTES precisa ser positivo")
        if args.backtest and args.csv and not args.historical_universe:
            raise ResearchError("historical_universe_required", "Confirme o universo histórico com --historical-universe.")
        method = Method(**json.loads(bounded_read(args.method, 65536))) if args.method else Method()
        raw = demo_csv(args.as_of) if args.demo else bounded_read(args.csv, limit)
        source = "SINTÉTICO — DEMONSTRAÇÃO" if args.demo else "CSV do usuário (autorização não verificada)"
        loaded = load_csv(raw, args.as_of)
        invalid_history = bool(loaded[1])
        rows, metadata = rank_loaded(loaded, args.as_of, source, method, args.top_n)
        extended = args.research or args.fundamentals or args.backtest
        names = ("ranking.csv","ranking.xlsx","ranking.png","metadata.json","index.html","ranking.pdf","backtest.json")
        with transaction(args.output_dir, names) as stage:
            bt = None
            metadata["ranking_status"] = metadata["status"]
            if args.backtest:
                if invalid_history:
                    raise ValueError("corrija os históricos inválidos antes de simular")
                bt = backtest(loaded[0], method, args.top_n, args.cost_bps)
                bt.update(source=source, as_of=args.as_of.isoformat(), input_sha256=loaded[4],
                          methodology=METHODOLOGY, method=asdict(method), top_n=args.top_n,
                          universe_basis="synthetic" if args.demo else "user_attested_historical")
                metadata["backtest"] = True
            if not rows:
                if bt:
                    metadata["status"] = "partial"
                    (stage/"backtest.json").write_text(json.dumps(bt, allow_nan=False, indent=2), encoding="utf-8")
                (stage/"metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                if extended:
                    snapshots = {}
                    if args.fundamentals or args.demo:
                        if args.fundamentals:
                            data = bounded_read(args.fundamentals, limit)
                        else:
                            lines = ["ticker,available_on,eps_ttm,book_per_share"]
                            lines.extend(f"{ticker},{args.as_of},1.2,12" for ticker in loaded[0])
                            data = "\n".join(lines).encode()
                        snapshots = fundamentals(data, args.as_of)
                        metadata["fundamentals_sha256"] = sha256(data).hexdigest()
                        metadata["fundamentals_source"] = "CSV do usuário" if args.fundamentals else "sintético"
                    enrich(rows, snapshots, loaded[0])
                    metadata["backtest"] = bool(bt)
                export_reports(rows, metadata, stage)
                if extended:
                    research_reports(rows, metadata, bt, stage)
        log.info(json.dumps(dict(event="ranking", status=metadata["status"], ranked=len(rows),
                                 elapsed_ms=round((perf_counter()-start)*1000), paid_api_calls=0)))
        for row in rows:
            print(f"{row['rank']:>2}. {row['ticker']:<16} {row['score']:7.2f}")
        return 0 if rows or bt else 2
    except (OSError, ValueError, TypeError, ArithmeticError, ImportError, csv.Error, RecursionError) as exc:
        # Do not echo input values, filesystem locations or credentials to logs.
        failure = dict(event="ranking_failed", error=type(exc).__name__)
        if isinstance(exc, ResearchError):
            failure.update(code=exc.code, detail=str(exc))
        log.error(json.dumps(failure))
        return 2


if __name__ == "__main__":
    sys.exit(main())
