"""Offline inputs. No market API, credentials or data redistribution."""
import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
import io
import math
import re

FIELDS = ("ticker", "date", "open", "high", "low", "close", "volume")
TICKER = re.compile(r"[A-Z0-9][A-Z0-9._-]{0,31}")


@dataclass(frozen=True)
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


def demo_csv(as_of: date) -> bytes:
    """Deterministic fictitious weekdays, not B3's actual trading calendar."""
    days = []
    day = as_of
    while len(days) < 90:
        if day.weekday() < 5 or day == as_of:
            days.append(day)
        day -= timedelta(days=1)
    days.reverse()
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    for ticker, slope in (("DEMO-A", .18), ("DEMO-B", .05), ("DEMO-C", -.10),
                          ("DEMO-D", .0), ("DEMO-E", .12)):
        for i, d in enumerate(days):
            close = round(30 + slope * i + .6 * math.sin(i / 4), 4)
            op = round(close + .1 * math.sin(i), 4)
            writer.writerow([ticker, d.isoformat(), op, round(max(op, close)+.25,4),
                             round(min(op, close)-.25,4),close,1000+i*10])
    return out.getvalue().encode("utf-8")


def load_csv(raw: bytes, as_of: date):
    """Return validated observations, rejections, counts and hash.
    Invalid rows with a parseable ticker reject the entire ticker as of cutoff.
    Rows after cutoff are ignored; unknown ticker/date cannot be safely scoped.
    """
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or any(
            col not in reader.fieldnames for col in FIELDS):
        raise ValueError("CSV requer cabeçalho único: " + ",".join(FIELDS))
    groups = defaultdict(dict)
    rejections = defaultdict(list)
    tickers = set()
    future_count = 0
    for line, row in enumerate(reader, 2):
        try:
            d = date.fromisoformat(row.get("date") or "")
            if d.isoformat() != row["date"]:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError(f"linha {line}: data inválida; não é possível determinar o corte")
        if d > as_of:
            future_count += 1
            continue
        if not (row.get('ticker') or '').isascii():
            raise ValueError(f"linha {line}: ticker deve usar caracteres ASCII")
        ticker = (row.get("ticker") or "").strip().upper()
        if not TICKER.fullmatch(ticker):
            raise ValueError(f"linha {line}: ticker inválido ou ausente")
        tickers.add(ticker)
        try:
            if None in row or any(row.get(field) is None for field in FIELDS):
                raise ValueError("colunas extras ou ausentes")
            op, hi, lo, close = (float(row[k]) for k in ("open", "high", "low", "close"))
            vol = int(row["volume"])
            if not all(math.isfinite(v) and v > 0 for v in (op, hi, lo, close)):
                raise ValueError("preços precisam ser positivos e finitos")
            if not (lo <= min(op, close) <= max(op, close) <= hi) or vol < 0:
                raise ValueError("OHLCV inconsistente")
            if d in groups[ticker]:
                raise ValueError("data duplicada")
            groups[ticker][d] = Bar(d, op, hi, lo, close, vol)
        except (ValueError, TypeError, OverflowError) as exc:
            rejections[ticker].append(f"linha {line}: OHLCV inválido, incompleto ou duplicado")
    result = {t: sorted(groups[t].values(), key=lambda b: b.date)
              for t in sorted(tickers) if t not in rejections}
    return result, dict(rejections), len(tickers), future_count, sha256(raw).hexdigest()
