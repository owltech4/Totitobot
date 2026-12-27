"""Versioned, experimental methodology (not investment advice)."""
from dataclasses import dataclass
import math

VERSION = "0.2.0"
METHODOLOGY = "technical-descriptive-v1"


@dataclass(frozen=True)
class Method:
    short_window: int = 10
    long_window: int = 30
    rsi_window: int = 14
    momentum_window: int = 20
    volatility_window: int = 20
    trend_weight: float = 0.4
    momentum_weight: float = 0.4
    rsi_weight: float = 0.2

    def __post_init__(self):
        windows = (self.short_window, self.long_window, self.rsi_window,
                   self.momentum_window, self.volatility_window)
        if any(type(w) is not int or w < 2 for w in windows):
            raise ValueError("janelas devem ser inteiros >= 2")
        if self.short_window >= self.long_window:
            raise ValueError("janela curta deve ser menor que a longa")
        weights = (self.trend_weight, self.momentum_weight, self.rsi_weight)
        if any(type(w) not in (int, float) or not math.isfinite(w) or w < 0 for w in weights):
            raise ValueError("pesos devem ser finitos e não negativos")
        if not math.isclose(sum(weights), 1.0, rel_tol=0, abs_tol=1e-9):
            raise ValueError("a soma dos pesos deve ser 1")

    @property
    def min_obs(self):
        return max(self.long_window, self.rsi_window + 1,
                   self.momentum_window + 1, self.volatility_window + 1)


class ResearchError(ValueError):
    """Safe, fixed operator diagnostic independent of input contents."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
