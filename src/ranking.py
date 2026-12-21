"""Stable ranking with deterministic tie-breaking."""
def build_ranking(analyses, top_n):
    if type(top_n) is not int or top_n < 1:
        raise ValueError("top N precisa ser positivo")
    ranked = sorted(analyses, key=lambda r: (-r["score"], r["ticker"]))
    return [{"rank": i, **row} for i, row in enumerate(ranked[:top_n], 1)]
