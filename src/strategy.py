"""Deterministic descriptive score; weights are experimental, not optimized."""
import math
from config import Method


def clamp(score):
    return max(0., min(100., score))


def analyze_stock(ticker, bars, indicators, method: Method):
    trend = indicators["sma_short"]/indicators["sma_long"] - 1
    # Fixed calibration hypotheses, NOT return expectations:
    # trend +/-10%, momentum +/-20% map to [0, 100].
    trend_score = clamp(50 + 500*trend)
    momentum_score = clamp(50 + 250*indicators["momentum"])
    rsi_score = indicators["rsi"]
    score = (method.trend_weight*trend_score +
             method.momentum_weight*momentum_score + method.rsi_weight*rsi_score)
    values = {**indicators, "trend": trend, "trend_score": trend_score,
              "momentum_score": momentum_score, "rsi_score": rsi_score,
              "score": score, "last_close": bars[-1].close}
    if not all(math.isfinite(v) for v in values.values()):
        raise ValueError("indicador não finito")
    return {"ticker": ticker, "effective_date": bars[-1].date.isoformat(),
            "observations": len(bars), **{k: round(v, 8) for k, v in values.items()}}
