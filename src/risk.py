"""One-session linear market VaR in portfolio currency, versioned assumptions."""
from dataclasses import dataclass
import math
from statistics import NormalDist

import numpy as np


@dataclass(frozen=True)
class RiskMethod:
    confidence: float = .99
    window: int = 250
    simulations: int = 20000
    seed: int = 2025

    def __post_init__(self):
        if type(self.confidence) not in (float, int) or not .5 < self.confidence < 1:
            raise ValueError("confidence must be between .5 and 1")
        if type(self.window) is not int or not 20 <= self.window <= 1260:
            raise ValueError("window must be 20 to 1260 daily returns")
        if type(self.simulations) is not int or not 1000 <= self.simulations <= 100000:
            raise ValueError("simulations must be 1000 to 100000")
        if type(self.seed) is not int or not 0 <= self.seed < 2**32:
            raise ValueError("seed must be an unsigned 32-bit integer")


def validate(returns, exposures):
    data = np.asarray(returns, dtype=float)
    exposure = np.asarray(exposures, dtype=float)
    if (data.ndim != 2 or exposure.ndim != 1 or data.shape[1] != len(exposure) or
            len(data) < 2 or not 1 <= len(exposure) <= 100):
        raise ValueError("invalid return matrix or exposures")
    if not np.isfinite(data).all() or not np.isfinite(exposure).all() or (exposure <= 0).any():
        raise ValueError("non-finite data or non-positive exposures")
    if (data < -1).any():
        raise ValueError("simple returns cannot be below -100 percent")
    return data, exposure


def empirical(position_losses, confidence):
    """Inverse empirical CDF. Average tied quantile scenarios for additive attribution."""
    totals = position_losses.sum(axis=1)
    order = np.argsort(totals, kind="stable")
    rank = math.ceil(confidence * len(order)) - 1
    raw = float(totals[order[rank]])
    components = position_losses[totals == raw].mean(axis=0)
    # Integrate the empirical upper tail, with fractional mass at its boundary.
    tail_mass = (1-confidence)*len(order)
    whole = int(math.floor(tail_mass))
    fraction = tail_mass-whole
    tail = float(totals[order[-whole:]].sum()) if whole else 0.
    if fraction:
        tail += fraction * float(totals[order[-whole-1]])
    return dict(var=max(0.,raw), raw_quantile=raw, expected_shortfall=max(0.,tail/tail_mass),
                components=components.tolist() if raw > 0 else [0.]*len(components))


def estimate(returns, exposures, method):
    data, exposure = validate(returns, exposures)
    if len(data) != method.window:
        raise ValueError("estimation data must match the configured window")
    if method.simulations * len(exposure) > 2000000:
        raise ValueError("simulation matrix exceeds two million cells")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        mu = data.mean(axis=0)
        centered = data-mu
        cov = centered.T @ centered / (len(data)-1)
        cov_exposure = cov @ exposure
        variance = float(exposure @ cov_exposure)
        sigma = math.sqrt(max(0.,variance))
        drift = float(exposure @ mu)
        z = NormalDist().inv_cdf(method.confidence)
        raw = -drift + z*sigma
        components = -exposure*mu
        if sigma > 0:
            components += z*exposure*cov_exposure/sigma
        parametric = dict(var=max(0.,raw), raw_quantile=raw,
                          expected_shortfall=max(0.,-drift+sigma*math.exp(-z*z/2)/
                                                 (math.sqrt(2*math.pi)*(1-method.confidence))),
                          components=components.tolist() if raw > 0 else [0.]*len(exposure))
        # Eigh supports rank-deficient covariance without artificial diagonal jitter.
        eigenvalues, eigenvectors = np.linalg.eigh(cov)
        if not np.isfinite(eigenvalues).all() or not math.isfinite(sigma):
            raise ValueError("invalid covariance")
        root = eigenvectors * np.sqrt(np.maximum(eigenvalues,0.))
        rng = np.random.default_rng(method.seed)
        draws = rng.standard_normal((method.simulations,len(exposure))) @ root.T + mu
        result = dict(historical=empirical(-data*exposure,method.confidence),
                      parametric=parametric,
                      monte_carlo=empirical(-draws*exposure,method.confidence))
    return result


def stress(exposures, tickers, scenarios):
    """Deterministic one-step shocks, explicitly hypothetical or supplied by the user."""
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 50:
        raise ValueError("supply one to fifty scenarios")
    results, names = [], set()
    for scenario in scenarios:
        if not isinstance(scenario,dict) or set(scenario) != {"name","shocks"}:
            raise ValueError("scenario requires name and shocks")
        name, shocks = scenario["name"], scenario["shocks"]
        if not isinstance(name,str) or not 1 <= len(name) <= 100 or name in names:
            raise ValueError("invalid scenario name")
        names.add(name)
        if not isinstance(shocks,dict) or set(shocks) != set(tickers):
            raise ValueError("each scenario must specify every held ticker exactly once")
        values = [shocks[t] for t in tickers]
        if any(type(v) not in (float,int) or not math.isfinite(v) or not -1 <= v <= 10 for v in values):
            raise ValueError("scenario shocks must be finite fractions from -1 to 10")
        losses = -np.asarray(exposures)*np.asarray(values)
        results.append(dict(name=name, loss=float(losses.sum()), shocks=shocks,
                            position_losses=losses.tolist()))
    return results
