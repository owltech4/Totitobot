"""Rolling one-day VaR checks on hypothetical portfolios with fixed target weights."""
from dataclasses import replace
import math

import numpy as np

from src.risk import estimate, validate


def binomial_log(successes, total, probability):
    if not total:
        return 0.
    if probability == 0:
        return 0. if successes == 0 else -math.inf
    if probability == 1:
        return 0. if successes == total else -math.inf
    return successes*math.log(probability) + (total-successes)*math.log1p(-probability)


def coverage(exceptions, confidence):
    """Kupiec unconditional coverage and Christoffersen first-order independence."""
    if not .5 < confidence < 1:
        raise ValueError("invalid confidence")
    flags = [bool(flag) for flag in exceptions]
    n, count = len(flags), sum(flags)
    if not n:
        raise ValueError("backtest must have at least one forecast")
    alpha = 1-confidence
    uc = max(0.,2*(binomial_log(count,n,count/n)-binomial_log(count,n,alpha)))
    transitions = [[0,0],[0,0]]
    for a,b in zip(flags,flags[1:]):
        transitions[int(a)][int(b)] += 1
    n00,n01 = transitions[0]
    n10,n11 = transitions[1]
    ind = None
    # Both predecessor states must be observed, otherwise the test is unidentifiable.
    if n00+n01 and n10+n11:
        alternative = (binomial_log(n01,n00+n01,n01/(n00+n01))+
                       binomial_log(n11,n10+n11,n11/(n10+n11)))
        pooled = (n01+n11)/(n-1)
        ind = max(0.,2*(alternative-binomial_log(n01+n11,n-1,pooled)))
    return dict(observations=n, exceptions=count, expected_exceptions=n*alpha,
                exception_rate=count/n, kupiec_lr=uc,
                kupiec_pvalue=math.erfc(math.sqrt(uc/2)),
                independence_lr=ind,
                independence_pvalue=math.erfc(math.sqrt(ind/2)) if ind is not None else None,
                conditional_coverage_pvalue=math.exp(-(uc+ind)/2) if ind is not None else None,
                transitions=transitions,
                warning="Testes assintóticos exploratórios; poucos eventos e janelas sobrepostas limitam a inferência."
                if n*alpha < 5 or count < 5 else
                "Teste estatístico depende de hipóteses do modelo; ausência de rejeição não comprova segurança.")


def backtest_var(returns, dates, weights, method):
    data, weights = validate(returns, weights)
    count = len(data)-method.window
    if not 1 <= count <= 1000:
        raise ValueError("VaR backtest requires one to 1000 out-of-sample sessions")
    if len(dates) != len(data) or weights.ndim != 1 or len(weights) != data.shape[1]:
        raise ValueError("dates and portfolio shape mismatch")
    if (not np.isfinite(weights).all() or (weights <= 0).any() or
            not math.isclose(float(weights.sum()),1.,abs_tol=1e-12)):
        raise ValueError("backtest weights must be positive and sum to one")
    if any(a >= b for a,b in zip(dates,dates[1:])):
        raise ValueError("backtest sessions must be ordered and unique")
    forecasts = []
    names = ("historical","parametric","monte_carlo")
    for index in range(method.window,len(data)):
        # Each fit excludes the realized return. Seed sequence depends on index only.
        fit = estimate(data[index-method.window:index],weights,
                       replace(method,seed=(method.seed+index) % 2**32))
        realized_loss = -float(data[index] @ weights)
        if not math.isfinite(realized_loss):
            raise ValueError("non-finite realized loss")
        forecast = dict(fit_through=dates[index-1].isoformat(),
                        session=dates[index].isoformat(), realized_loss_fraction=realized_loss,
                        var_fraction={name:fit[name]["var"] for name in names})
        forecast["exceptions"] = {name:realized_loss > fit[name]["var"] for name in names}
        forecasts.append(forecast)
    return dict(portfolio_basis="hypothetical_daily_rebalanced_fixed_snapshot_weights",
                forecasts=forecasts,
                statistics={name:coverage([row["exceptions"][name] for row in forecasts],
                                          method.confidence) for name in names})
