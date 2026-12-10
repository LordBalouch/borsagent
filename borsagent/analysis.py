"""The analysis on the page: how readable the reports are, the sectors over five years, and what
sets the shorted companies apart. Everything is computed from data/*.json with the same
value and ratio code the agent's tools use (`Store`), so the page and the agent agree.
"""

import math
import random
import statistics
from collections import Counter

from .items import BY_KEY, ITEMS
from .sectors import SECTORS
from .tools import YEARS, Store


def readability(store: Store) -> dict:
    """How often each figure is tagged with a standard IFRS concept we can read. A figure we
    derived ourselves (total debt as assets minus equity) does not count as tagged."""
    n = len(store.rows)

    def tagged(row: dict, key: str) -> bool:
        fig = row["tall"].get(key)
        return fig is not None and not fig["konsept"].startswith("utledet")

    items = {i.key: sum(1 for r in store.rows if tagged(r, i.key)) / n for i in ITEMS}
    revenue = Counter(r["tall"].get("driftsinntekter", {}).get("konsept", "mangler")
                      for r in store.rows)  # fmt: skip
    currencies = Counter(r["valuta"] for r in store.rows)
    derived = sum(1 for r in store.rows if r["tall"].get("gjeld", {}).get("konsept", "")
                  .startswith("utledet"))  # fmt: skip
    return {"rows": n, "items": items, "revenue": dict(revenue), "currencies": dict(currencies),
            "validation_errors": sum(1 for r in store.rows if r["valideringsfeil"]),
            "conflicts": sum(1 for r in store.rows if r["avvik"]), "derived_debt": derived,
            "companies": len(store.companies)}  # fmt: skip


def sector_medians(store: Store, ratio: str) -> dict:
    """Median of one ratio per sector and year, with how many companies it rests on."""
    out: dict = {}
    for sector in SECTORS:
        for year in YEARS:
            values = [v for lei, by_year in store.by_company.items()
                      if store.sector(lei) == sector and (row := by_year.get(year))
                      and (v := store.ratio(row, ratio)) is not None]  # fmt: skip
            if len(values) >= 3:
                out.setdefault(sector, {})[year] = {"median": statistics.median(values),
                                                    "n": len(values)}  # fmt: skip
    return out


def _latest(store: Store, lei: str) -> dict | None:
    by_year = store.by_company.get(lei) or {}
    return by_year[max(by_year)] if by_year else None


def permutation_p(a: list[float], b: list[float], runs: int = 10000, seed: int = 2026) -> float:
    """Two-sided p-value for a difference in medians, by shuffling the group labels."""
    observed = abs(statistics.median(a) - statistics.median(b))
    pooled = a + b
    rng = random.Random(seed)
    hits = 0
    for _ in range(runs):
        rng.shuffle(pooled)
        x, y = pooled[: len(a)], pooled[len(a) :]
        hits += abs(statistics.median(x) - statistics.median(y)) >= observed - 1e-12
    return (hits + 1) / (runs + 1)


def shorted_vs_rest(store: Store) -> dict:
    """Companies shorted now against companies never in the register, on their latest report.

    Descriptive: it says what the shorted companies look like, not that the figures cause the
    shorting, and not what the share price did afterwards (we have no prices).
    """
    now = {s["lei"] for s in store.short["aksjer"] if s["lei"] and s["historikk"]
           and s["historikk"][-1][1] > 0}  # fmt: skip
    ever = {s["lei"] for s in store.short["aksjer"] if s["lei"]}
    metrics = {
        "egenkapitalandel": lambda r: store.ratio(r, "egenkapitalandel"),
        "driftsmargin": lambda r: store.ratio(r, "driftsmargin"),
        "driftsinntekter_mrd_nok": lambda r: (v / 1e9 if (v := store.value(
            r, "driftsinntekter", nok=True)) is not None else None),
        "vekst": lambda r: _growth(store, r),
    }  # fmt: skip
    out = {"shorted": len(now), "never": 0, "metrics": {}}
    groups = {"shorted": [], "never": []}
    for lei in store.companies:
        row = _latest(store, lei)
        if row is None or row["aar"] < 2024:
            continue
        if lei in now:
            groups["shorted"].append(row)
        elif lei not in ever:
            groups["never"].append(row)
    out["never"] = len(groups["never"])
    out["shorted"] = len(groups["shorted"])
    for name, f in metrics.items():
        a = [v for r in groups["shorted"] if (v := f(r)) is not None and math.isfinite(v)]
        b = [v for r in groups["never"] if (v := f(r)) is not None and math.isfinite(v)]
        if len(a) >= 5 and len(b) >= 5:
            out["metrics"][name] = {"shorted": statistics.median(a), "never": statistics.median(b),
                                    "n": [len(a), len(b)], "p": permutation_p(a, b)}  # fmt: skip
    return out


def _growth(store: Store, row: dict) -> float | None:
    before = store.by_company[row["lei"]].get(row["aar"] - 1)
    if not before:
        return None
    a, b = store.value(before, "driftsinntekter"), store.value(row, "driftsinntekter")
    if not a or a <= 0 or b is None or before["valuta"] != row["valuta"]:
        return None
    return b / a - 1


def short_by_sector(store: Store) -> dict:
    out = Counter()
    for s in store.short["aksjer"]:
        if s["historikk"] and s["historikk"][-1][1] > 0:
            out[store.sector(s["lei"]) if s["lei"] else "Uten årsrapport her"] += 1
    return dict(out.most_common())


def top_holders(store: Store, limit: int = 8) -> list:
    count = Counter(p["hvem"] for s in store.short["aksjer"] for p in s["aktive"])
    return count.most_common(limit)


def label_note() -> str:
    return BY_KEY["driftsinntekter"].note
