"""Validated, synchronized daily marks for a long-only cash equity portfolio."""
import csv
from datetime import date, timedelta
from hashlib import sha256
from io import StringIO
import math

import numpy as np

from src.data_loader import FIELDS, TICKER, load_csv


def positions_csv(raw):
    reader = csv.DictReader(StringIO(raw.decode("utf-8-sig")), strict=True)
    if reader.fieldnames != ["ticker", "quantity"]:
        raise ValueError("positions schema must be ticker,quantity")
    positions = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("incomplete position")
        original = row["ticker"]
        ticker = original.strip().upper()
        if not original.isascii() or not TICKER.fullmatch(ticker) or ticker in positions:
            raise ValueError("invalid or duplicate position")
        quantity = float(row["quantity"])
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError("quantities must be finite and positive")
        positions[ticker] = quantity
    if not 1 <= len(positions) <= 100:
        raise ValueError("portfolio must contain 1 to 100 positions")
    return positions


def prepare(prices_raw, positions_raw, cutoff, window):
    positions = positions_csv(positions_raw)
    groups, rejected, _, _, _ = load_csv(prices_raw, cutoff)
    tickers = sorted(positions)
    if any(ticker in rejected or ticker not in groups for ticker in tickers):
        raise ValueError("missing or invalid held asset")
    # Union includes non-held symbols: an observed session may never be silently removed.
    sessions = sorted({bar.date for series in groups.values() for bar in series})
    start = max(groups[ticker][0].date for ticker in tickers)
    sessions = [day for day in sessions if day >= start]
    if not sessions or sessions[-1] != cutoff:
        raise ValueError("all held assets must be marked on the cutoff session")
    if len(sessions) > 5001 or len(sessions) < window + 1:
        raise ValueError("history must have window+1 to 5001 synchronized marks")
    if any((b-a).days > 4 for a,b in zip(sessions,sessions[1:])):
        raise ValueError("unverified calendar gap over four days")
    closes = []
    for ticker in tickers:
        marks = {bar.date: bar.close for bar in groups[ticker]}
        if any(day not in marks for day in sessions):
            raise ValueError("held asset has missing sessions; prices are never forward-filled")
        closes.append([marks[day] for day in sessions])
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        matrix = np.asarray(closes, dtype=float).T
        returns = matrix[1:] / matrix[:-1] - 1
        exposures = matrix[-1] * np.array([positions[t] for t in tickers])
        value = float(exposures.sum())
    if not np.isfinite(returns).all() or not math.isfinite(value) or value <= 0:
        raise ValueError("non-finite returns or portfolio value")
    return dict(tickers=tickers, quantities=[positions[t] for t in tickers],
                prices=matrix[-1], exposures=exposures, value=value,
                returns=returns, dates=sessions[1:],
                input_sha256=sha256(prices_raw).hexdigest(),
                positions_sha256=sha256(positions_raw).hexdigest())


def demo(cutoff):
    """Correlated fictitious marks; no named historical event is reconstructed."""
    rng = np.random.default_rng(417)
    days, day = [], cutoff
    while len(days) < 321:
        if day.weekday() < 5 or day == cutoff:
            days.append(day)
        day -= timedelta(days=1)
    days.reverse()
    common = rng.normal(.0002, .012, len(days))
    out = StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    for i, ticker in enumerate(("DEMO-A", "DEMO-B", "DEMO-C")):
        price = 35. + i*15
        for j, day in enumerate(days):
            op = price
            price *= math.exp(common[j]*(.7+.2*i) + rng.normal(0,.006))
            writer.writerow([ticker,str(day),op,max(op,price)*1.002,
                             min(op,price)*.998,price,100000])
    positions = b"ticker,quantity\nDEMO-A,100\nDEMO-B,75\nDEMO-C,50\n"
    return out.getvalue().encode(), positions
