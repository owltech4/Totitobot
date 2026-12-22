"""Offline walk-forward experiment and point-in-time fundamentals."""
import csv
from collections import defaultdict, deque
from datetime import date
from io import StringIO
from math import isfinite
from random import Random
from statistics import mean

from src.data_loader import TICKER
from src.indicators import add_indicators
from src.ranking import build_ranking
from src.strategy import analyze_stock


def fundamentals(raw, cutoff):
    """One snapshot per publication date. Values per share in quote currency."""
    reader = csv.DictReader(StringIO(raw.decode("utf-8-sig")), strict=True)
    if reader.fieldnames != ["ticker", "available_on", "eps_ttm", "book_per_share"]:
        raise ValueError("cabeçalho fundamentalista inválido")
    latest, seen = {}, set()
    for i, row in enumerate(reader, 2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"campos ausentes ou extras na linha {i}")
        day = date.fromisoformat(row["available_on"])
        if day > cutoff:
            continue
        ticker = row["ticker"].strip().upper()
        if not row["ticker"].isascii() or not TICKER.fullmatch(ticker) or (ticker, day) in seen or None in row:
            raise ValueError(f"registro fundamentalista inválido na linha {i}")
        seen.add((ticker, day))
        eps, book = float(row["eps_ttm"]), float(row["book_per_share"])
        if not all(map(isfinite, (eps, book))):
            raise ValueError(f"valor fundamentalista inválido na linha {i}")
        if ticker not in latest or day > latest[ticker][0]:
            latest[ticker] = (day, eps, book)
    return latest


def enrich(rows, snapshots, groups):
    for row in rows:
        bars = groups[row["ticker"]]
        peak, worst = bars[0].close, 0.
        for bar in bars:
            peak = max(peak, bar.close)
            worst = min(worst, bar.close / peak - 1)
        snap = snapshots.get(row["ticker"])
        row.update(max_drawdown=worst, fundamental_date=None, earnings_yield=None, price_book=None)
        if snap:
            day, eps, book = snap
            ratios = (eps / bars[-1].close, bars[-1].close / book if book > 0 else None)
            if any(v is not None and not isfinite(v) for v in ratios):
                raise ValueError("indicador fundamentalista fora da faixa")
            row.update(fundamental_date=day.isoformat(), earnings_yield=ratios[0], price_book=ratios[1])


def block_interval(values):
    """Circular moving-block bootstrap of mean paired daily excess, fixed seed."""
    n = len(values)
    if n < 20:
        return None
    rng = Random(2025)
    block = max(2, round(n ** (1/3)))
    draws = []
    for _ in range(500):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(values[(start + j) % n] for j in range(block))
        draws.append(mean(sample[:n]))
    draws.sort()
    return [draws[12], draws[487]]


def backtest(groups, method, top_n, cost_bps):
    """Rank at close t, equal cash allocations at open t+1, liquidate at its close."""
    if not isfinite(cost_bps) or not 0 <= cost_bps < 10000:
        raise ValueError("custos devem estar entre 0 e 10000 bps (exclusive)")
    sessions = defaultdict(dict)
    for ticker, bars in groups.items():
        for bar in bars:
            sessions[bar.date][ticker] = bar
    history = defaultdict(lambda: deque(maxlen=method.min_obs))
    fee = cost_bps / 10000
    days = sorted(sessions)
    wealth = benchmark = peak = 1.
    worst = 0.
    periods = []
    for signal_day, trade_day in zip(days, days[1:]):
        analyses = []
        for ticker, bar in sessions[signal_day].items():
            window = history[ticker]
            if window and (signal_day - window[-1].date).days > 4:
                window.clear()
            window.append(bar)
            if len(window) == method.min_obs:
                indicators = add_indicators(window, method)
                analyses.append(analyze_stock(ticker, window, indicators, method))
        if not analyses:
            continue
        realized = {}
        for item in analyses:
            ticker = item["ticker"]
            trade = sessions[trade_day].get(ticker)
            if trade is None or (trade_day - signal_day).days > 4:
                raise ValueError("backtest interrompido: sessão ausente; verificar suspensão ou deslistagem")
            realized[ticker] = trade.close / trade.open * (1 - fee) / (1 + fee) - 1
        selected = [r["ticker"] for r in build_ranking(analyses, top_n)]
        ret = mean(realized[t] for t in selected)
        ref = mean(realized.values())
        wealth *= 1 + ret
        benchmark *= 1 + ref
        if not all(map(isfinite, (wealth, benchmark))):
            raise ValueError("patrimônio simulado fora da faixa")
        peak = max(peak, wealth)
        worst = min(worst, wealth / peak - 1)
        periods.append(dict(signal=signal_day.isoformat(), session=trade_day.isoformat(),
                            selected=selected, eligible=len(realized), net=ret, benchmark=ref))
    if not periods:
        raise ValueError("histórico insuficiente para o backtest")
    excess = [p["net"] - p["benchmark"] for p in periods]
    return dict(periods=periods, cost_bps_per_side=cost_bps, net_return=wealth-1,
                benchmark_return=benchmark-1, max_drawdown=worst,
                mean_daily_excess=mean(excess), bootstrap_95=block_interval(excess))
