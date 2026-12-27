"""Indicators use only validated observations up to the requested date."""
from math import isfinite
from statistics import mean, stdev
from config import Method


def rsi_simple(closes, window):
    """Cutler/simple RSI: mean gains and losses of trailing window changes."""
    changes = [b-a for a, b in zip(closes[-window-1:-1], closes[-window:])]
    gain = mean(max(x, 0) for x in changes)
    loss = mean(max(-x, 0) for x in changes)
    if not loss:
        return 100.0 if gain else 50.0
    return 100 - 100 / (1 + gain/loss)


def add_indicators(bars, method: Method):
    if len(bars) < method.min_obs:
        raise ValueError(f"histórico insuficiente ({len(bars)}; mínimo {method.min_obs})")
    closes = [b.close for b in bars]
    returns = [b/a - 1 for a, b in zip(closes[-method.volatility_window-1:-1],
                                       closes[-method.volatility_window:])]
    if not all(isfinite(value) for value in returns):
        raise ValueError("retorno diário fora da faixa numérica")
    return {
        "sma_short": mean(closes[-method.short_window:]),
        "sma_long": mean(closes[-method.long_window:]),
        "rsi": rsi_simple(closes, method.rsi_window),
        "momentum": closes[-1] / closes[-method.momentum_window-1] - 1,
        "volatility_daily": stdev(returns),
    }


def contiguous_window(bars, method, ordinals):
    """Require consecutive observed market sessions in the signal window."""
    return (len(bars) >= method.min_obs and
            ordinals[bars[-1].date] - ordinals[bars[-method.min_obs].date] == method.min_obs - 1)
