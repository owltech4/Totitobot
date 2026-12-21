"""Offline ranking CLI; no trading endpoints, live data or APIs."""
import argparse
import csv
from dataclasses import asdict
from datetime import date
import json
import logging
from pathlib import Path
import sys
from config import Method, VERSION, METHODOLOGY
from src.data_loader import load_csv, demo_csv
from src.indicators import add_indicators
from src.strategy import analyze_stock
from src.ranking import build_ranking
from src.report import export_reports

log = logging.getLogger("totitobot")


def run(raw, as_of, source, method, top_n):
    groups, rejected, universe, future, digest = load_csv(raw, as_of)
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
            if gaps[ticker]:
                raise ValueError("lacuna superior a 4 dias corridos; validar calendário")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    pick = parser.add_mutually_exclusive_group(required=True)
    pick.add_argument("--demo", action="store_true")
    pick.add_argument("--csv", type=Path, help="CSV próprio/autorizado, schema documentado")
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--top-n", type=int, default=5)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/demo"))
    parser.add_argument("--method", type=Path, help="JSON com parâmetros de Method")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if args.top_n < 1:
            raise ValueError("--top-n precisa ser positivo")
        method = Method(**json.loads(args.method.read_text(encoding="utf-8"))) if args.method else Method()
        raw = demo_csv(args.as_of) if args.demo else args.csv.read_bytes()
        rows, metadata = run(raw, args.as_of,
                             "SINTÉTICO — DEMONSTRAÇÃO" if args.demo else "CSV do usuário (autorização não verificada)",
                             method, args.top_n)
        # Refuse overwriting results from a previous run, especially on failure.
        args.output_dir.mkdir(parents=True, exist_ok=True)
        if any((args.output_dir/f).exists() for f in ("ranking.csv","ranking.xlsx","ranking.png","metadata.json")):
            raise ValueError("diretório já contém resultados; escolha uma nova pasta")
        if not rows:
            (args.output_dir/"metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            log.error("nenhum ativo válido; consulte metadata.json")
            return 2
        export_reports(rows, metadata, args.output_dir)
        log.info("estado=%s, ativos válidos=%d/%d; arquivos em %s",
                 metadata["status"], metadata["analyzed"], metadata["universe_as_of"], args.output_dir)
        if metadata["status"] == "partial":
            log.warning("cobertura parcial; consulte os ativos excluídos em metadata.json")
        for row in rows:
            print(f"{row['rank']:>2}. {row['ticker']:<16} {row['score']:7.2f}")
        return 0
    except (OSError, ValueError, TypeError, ArithmeticError, ImportError, csv.Error) as exc:
        log.error("%s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
