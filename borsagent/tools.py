"""The fixed, read-only tools the agent may use.

The model never computes or guesses a number: every figure, ratio, conversion and ranking is
done here, and each answer from a tool carries a link to the annual report it came from.
"""

import json
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from .items import BY_KEY, ITEMS, RATIO_BY_KEY, RATIOS
from .sectors import DESCRIPTIONS, SECTORS

ROOT = Path(__file__).resolve().parent.parent
YEARS = range(2021, 2026)


class ToolError(ValueError):
    pass


@dataclass
class Store:
    companies: dict
    rows: list
    fx: dict
    short: dict
    sectors: dict
    by_company: dict = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path = ROOT) -> "Store":
        data = root / "data"
        names = ("selskaper", "tall", "valuta", "short", "sektorer")
        store = cls(*(json.loads((data / f"{n}.json").read_text()) for n in names))
        for row in store.rows:
            store.by_company.setdefault(row["lei"], {})[row["aar"]] = row
        return store

    def sector(self, lei: str) -> str:
        return (self.sectors.get(lei) or {}).get("sektor", "Annet")

    def rate(self, currency: str, year: int, kind: str) -> float:
        if currency == "NOK":
            return 1.0
        try:
            return self.fx[currency][str(year)]["snitt" if kind == "year" else "slutt"]
        except KeyError:
            raise ToolError(f"Har ikke kurs for {currency} i {year}.") from None

    def value(self, row: dict, key: str, nok: bool = False) -> float | None:
        fig = row["tall"].get(key)
        if fig is None:
            return None
        if not nok or key == "eps":
            return fig["verdi"]
        return fig["verdi"] * self.rate(row["valuta"], row["aar"], BY_KEY[key].kind)

    def ratio(self, row: dict, key: str) -> float | None:
        r = RATIO_BY_KEY[key]
        top, bottom = self.value(row, r.top), self.value(row, r.bottom)
        if top is None or not bottom:
            return None
        # A ratio over a negative equity or revenue says nothing sensible.
        if bottom < 0 and r.bottom in ("egenkapital", "driftsinntekter"):
            return None
        return top / bottom


def _company(store: Store, text: str) -> str:
    """A company from its LEI or (part of) its name. Several hits is an error with the names."""
    key = (text or "").strip()
    if key.upper() in store.companies:
        return key.upper()
    low = key.casefold()
    hits = [lei for lei, c in store.companies.items() if low and low in c["navn"].casefold()]
    exact = [lei for lei in hits if store.companies[lei]["navn"].casefold().startswith(low)]
    if len(hits) == 1:
        return hits[0]
    if len(exact) == 1:
        return exact[0]
    if not hits:
        raise ToolError(f"Fant ikke noe selskap som heter {text!r}. Bruk find_company.")
    names = ", ".join(store.companies[h]["navn"] for h in hits[:8])
    raise ToolError(f"{text!r} passer på flere selskaper: {names}. Bruk fullt navn.")


def _year(store: Store, lei: str, year) -> int:
    years = sorted(store.by_company.get(lei, {}))
    if not years:
        raise ToolError("Selskapet har ingen årsrapport med tall vi kan lese.")
    if year in (None, ""):
        return years[-1]
    try:
        year = int(year)
    except (TypeError, ValueError):
        raise ToolError(f"Ugyldig år: {year!r}.") from None
    if year not in years:
        raise ToolError(f"Ingen årsrapport for {year}. Selskapet har {years}.")
    return year


ALIASES = {"omsetning": "driftsinntekter", "inntekter": "driftsinntekter",
           "driftsinntekt": "driftsinntekter", "salgsinntekter": "driftsinntekter",
           "resultat per aksje": "eps", "nettoresultat": "aarsresultat",
           "årsresultat": "aarsresultat", "overskudd": "aarsresultat",
           "ek-andel": "egenkapitalandel", "roe": "egenkapitalavkastning"}  # fmt: skip


def _metric(name: str) -> tuple[str, str]:
    # The model writes names its own way: "resultat_per_aksje", "Omsetning", "driftsinntekt".
    key = re.sub(r"[_\s]+", " ", (name or "").strip().casefold())
    key = ALIASES.get(key, key)
    if key.replace(" ", "_") in BY_KEY or key.replace(" ", "_") in RATIO_BY_KEY:
        key = key.replace(" ", "_")
    if key in BY_KEY:
        return "tall", key
    if key in RATIO_BY_KEY:
        return "nøkkeltall", key
    hits = [("tall", i.key) for i in ITEMS if key and key in i.label.casefold()]
    hits += [("nøkkeltall", r.key) for r in RATIOS if key and key in r.label.casefold()]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ToolError(f"{name!r} passer på flere: {', '.join(k for _, k in hits)}.")
    raise ToolError(f"Ukjent tall {name!r}. Bruk list_metrics.")


def _sector(name: str | None) -> str | None:
    if not name:
        return None
    hits = [s for s in SECTORS if name.casefold() in s.casefold()]
    if len(hits) == 1:
        return hits[0]
    raise ToolError(f"Ukjent sektor {name!r}. Sektorene er: {', '.join(SECTORS)}.")


def _mill(x: float | None) -> float | None:
    return None if x is None else round(x / 1e6, 1)


def _pct(x: float | None) -> float | None:
    return None if x is None else round(100 * x, 1)


def find_company(store: Store, args: dict) -> dict:
    low = (args.get("name") or "").strip().casefold()
    hits = [c for c in store.companies.values() if low in c["navn"].casefold()][:10]
    if not hits:
        raise ToolError(f"Ingen selskaper med {args.get('name')!r} i navnet.")
    return {"selskaper": [{"id": c["lei"], "navn": c["navn"], "sektor": store.sector(c["lei"]),
                           "land": c["land"], "år": c["aar"],
                           "valuta": store.by_company[c["lei"]][c["aar"][-1]]["valuta"]}
                          for c in hits]}  # fmt: skip


def company_figures(store: Store, args: dict) -> dict:
    lei = _company(store, args.get("company"))
    year = _year(store, lei, args.get("year"))
    row = store.by_company[lei][year]
    want = [_metric(k)[1] for k in args.get("items") or []] or [i.key for i in ITEMS]
    figures = {}
    for key in want:
        if key not in BY_KEY:
            continue
        fig = row["tall"].get(key)
        if fig is None:
            figures[key] = {"verdi": None, "merk": "ikke oppgitt i årsrapporten"}
            continue
        entry = {"tekst": BY_KEY[key].label, "mill_" + row["valuta"].lower(): _mill(fig["verdi"]),
                 "konsept": fig["konsept"]}  # fmt: skip
        if key == "eps":
            entry = {"tekst": BY_KEY[key].label, "per_aksje": round(fig["verdi"], 2),
                     "valuta": row["valuta"], "konsept": fig["konsept"]}  # fmt: skip
        elif row["valuta"] != "NOK":
            entry["mill_nok"] = _mill(store.value(row, key, nok=True))
        figures[key] = entry
    out = {"selskap": store.companies[lei]["navn"], "år": year, "valuta": row["valuta"],
           "tall": figures, "kilde": row["kilde"]}  # fmt: skip
    if row["valuta"] != "NOK":
        out["omregning"] = ("NOK med Norges Banks kurs: årets snitt for resultat og "
                            "kontantstrøm, kursen 31.12 for balansen.")  # fmt: skip
    return out


def key_ratios(store: Store, args: dict) -> dict:
    lei = _company(store, args.get("company"))
    year = _year(store, lei, args.get("year"))
    row = store.by_company[lei][year]
    ratios = {}
    for r in RATIOS:
        value = store.ratio(row, r.key)
        ratios[r.key] = {"tekst": r.label,
                         "verdi": None if value is None else
                         (round(value, 2) if r.key in ("gjeldsgrad", "likviditetsgrad",
                                                       "kontantandel_av_resultat")
                          else _pct(value)),
                         "enhet": "ganger" if r.key in ("gjeldsgrad", "likviditetsgrad",
                                                        "kontantandel_av_resultat") else "prosent",
                         "regnet_av": f"{r.top} / {r.bottom}"}  # fmt: skip
    return {"selskap": store.companies[lei]["navn"], "år": year, "nøkkeltall": ratios,
            "kilde": row["kilde"]}  # fmt: skip


def _metric_value(store: Store, row: dict, kind: str, key: str) -> float | None:
    if kind == "tall":
        return _mill(store.value(row, key, nok=True)) if key != "eps" else None
    value = store.ratio(row, key)
    if value is None:
        return None
    return round(value, 2) if key in ("gjeldsgrad", "likviditetsgrad",
                                      "kontantandel_av_resultat") else _pct(value)  # fmt: skip


def history(store: Store, args: dict) -> dict:
    lei = _company(store, args.get("company"))
    kind, key = _metric(args.get("metric"))
    years = sorted(store.by_company.get(lei, {}))
    rows = {}
    for y in years:
        row = store.by_company[lei][y]
        rows[y] = _metric_value(store, row, kind, key)
    unit = "mill. NOK" if kind == "tall" else ("prosent" if key not in (
        "gjeldsgrad", "likviditetsgrad", "kontantandel_av_resultat") else "ganger")  # fmt: skip
    return {"selskap": store.companies[lei]["navn"], "tall": key, "enhet": unit, "per_år": rows,
            "kilder": {y: store.by_company[lei][y]["kilde"] for y in years}}  # fmt: skip


def compare(store: Store, args: dict) -> dict:
    kind, key = _metric(args.get("metric"))
    if key == "eps":
        raise ToolError("Resultat per aksje kan ikke sammenlignes på tvers av selskaper.")
    year = int(args.get("year") or max(YEARS))
    if year not in YEARS:
        raise ToolError(f"Årene som finnes er {YEARS.start}–{YEARS.stop - 1}.")
    # The sector must be named, also when the answer is every company ("alle"). gpt-oss once
    # left it empty for "Hvilket rederi ...", got every company back and called the top one,
    # an investment company, a shipping company.
    asked = (args.get("sector") or "").strip()
    if not asked:
        raise ToolError(
            "sector mangler. Skriv sektoren spørsmålet gjelder, eller «alle» for "
            f"alle selskaper. Sektorene er: {', '.join(SECTORS)}."
        )
    sector = None if asked.casefold() == "alle" else _sector(asked)
    rows, missing = [], 0
    for lei, by_year in store.by_company.items():
        if sector and store.sector(lei) != sector:
            continue
        row = by_year.get(year)
        value = _metric_value(store, row, kind, key) if row else None
        if value is None:
            missing += 1
            continue
        rows.append({"selskap": store.companies[lei]["navn"], "sektor": store.sector(lei),
                     "verdi": value})  # fmt: skip
    rows.sort(key=lambda r: r["verdi"], reverse=args.get("order", "høyest") != "lavest")
    limit = max(1, min(int(args.get("limit") or 10), 30))
    unit = "mill. NOK" if kind == "tall" else ("prosent" if key not in (
        "gjeldsgrad", "likviditetsgrad", "kontantandel_av_resultat") else "ganger")  # fmt: skip
    return {"tall": key, "år": year, "sektor": sector or "alle", "enhet": unit,
            "antall_med_tall": len(rows), "uten_tall": missing,
            "median": round(statistics.median(r["verdi"] for r in rows), 2) if rows else None,
            "rangert": rows[:limit]}  # fmt: skip


def sector_overview(store: Store, args: dict) -> dict:
    kind, key = _metric(args.get("metric"))
    year = int(args.get("year") or max(YEARS))
    groups: dict[str, list] = {}
    for lei, by_year in store.by_company.items():
        row = by_year.get(year)
        value = _metric_value(store, row, kind, key) if row else None
        if value is not None:
            groups.setdefault(store.sector(lei), []).append(value)
    return {"tall": key, "år": year,
            "median_per_sektor": {s: {"median": round(statistics.median(v), 2), "antall": len(v)}
                                  for s, v in sorted(groups.items())},
            "merk": "Median, fordi noen få selskaper har ekstreme verdier."}  # fmt: skip


def short_interest(store: Store, args: dict) -> dict:
    lei = _company(store, args.get("company"))
    shares = [s for s in store.short["aksjer"] if s["lei"] == lei]
    name = store.companies[lei]["navn"]
    if not shares:
        return {
            "selskap": name,
            "i_registeret": False,
            "merk": "Ingen shortposisjoner på 0,5 % eller mer de siste to årene.",
        }
    s = shares[0]
    hist = s["historikk"]
    top = max(hist, key=lambda h: h[1])
    return {"selskap": name, "i_registeret": True, "dato": hist[-1][0],
            "sum_shortet_prosent": hist[-1][1], "høyeste": {"dato": top[0], "prosent": top[1]},
            "aktive_posisjoner": s["aktive"],
            "merk": "Bare posisjoner på 0,5 % eller mer er offentlige."}  # fmt: skip


def most_shorted(store: Store, args: dict) -> dict:
    rows = []
    for s in store.short["aksjer"]:
        if not s["historikk"] or not s["historikk"][-1][1]:
            continue
        lei = s["lei"]
        rows.append({"aksje": s["navn"], "prosent": s["historikk"][-1][1],
                     "posisjoner": len(s["aktive"]),
                     "sektor": store.sector(lei) if lei else None})  # fmt: skip
    rows.sort(key=lambda r: -r["prosent"])
    limit = max(1, min(int(args.get("limit") or 10), 30))
    return {"dato": store.short["oppdatert"], "rangert": rows[:limit], "aksjer_shortet": len(rows)}


def fx_rate(store: Store, args: dict) -> dict:
    cur = (args.get("currency") or "").upper()
    year = int(args.get("year") or max(YEARS))
    if cur not in store.fx or str(year) not in store.fx[cur]:
        raise ToolError(f"Har ikke kurs for {cur!r} i {year}.")
    return {
        "valuta": cur,
        "år": year,
        "nok_per_enhet": store.fx[cur][str(year)],
        "kilde": "Norges Bank",
    }


def list_metrics(store: Store, args: dict) -> dict:
    return {"tall": {i.key: i.label + (f" ({i.note})" if i.note else "") for i in ITEMS},
            "nøkkeltall": {r.key: r.label + (f" ({r.note})" if r.note else "") for r in RATIOS},
            "sektorer": SECTORS}  # fmt: skip


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    run: object
    required: tuple = ()

    def schema(self) -> dict:
        return {"type": "object", "properties": self.properties, "required": list(self.required)}


_S = {"type": "string"}
_I = {"type": "integer"}
TOOLS = {t.name: t for t in [
    Tool("find_company", "Finn selskaper etter del av navnet. Gir id, sektor, land, valuta og "
         "hvilke år det finnes årsrapport for.", {"name": _S}, find_company, ("name",)),
    Tool("company_figures", "Tall fra årsrapporten til ett selskap ett år (siste år hvis år "
         "mangler), i millioner i rapportens valuta og i NOK, med lenke til rapporten.",
         {"company": _S, "year": _I, "items": {"type": "array", "items": _S}},
         company_figures, ("company",)),
    Tool("key_ratios", "Nøkkeltall for ett selskap ett år: marginer, egenkapitalandel, "
         "gjeldsgrad, egenkapitalavkastning, likviditet.", {"company": _S, "year": _I},
         key_ratios, ("company",)),
    Tool("history", "Ett tall eller nøkkeltall for ett selskap, år for år.",
         {"company": _S, "metric": _S}, history, ("company", "metric")),
    Tool("compare", "Ranger selskaper på ett tall eller nøkkeltall ett år, i én sektor eller "
         "blant alle. Beløp er i millioner NOK.",
         {"metric": _S, "year": _I,
          "sector": {"type": "string", "description": "Sektoren spørsmålet gjelder, eller «alle»."},
          "order": {"type": "string", "enum": ["høyest", "lavest"]}, "limit": _I},
         compare, ("metric", "sector")),
    Tool("sector_overview", "Median av ett tall eller nøkkeltall per sektor ett år.",
         {"metric": _S, "year": _I}, sector_overview, ("metric",)),
    Tool("short_interest", "Shortposisjoner i ett selskap fra Finanstilsynet: sum nå, høyeste "
         "de siste to årene, og hvem som shorter.", {"company": _S}, short_interest,
         ("company",)),
    Tool("most_shorted", "Aksjene med mest short nå.", {"limit": _I}, most_shorted),
    Tool("fx_rate", "Norges Banks kurs mot NOK: årets snitt og kursen ved årets slutt.",
         {"currency": _S, "year": _I}, fx_rate, ("currency",)),
    Tool("list_metrics", "Hvilke tall, nøkkeltall og sektorer som finnes.", {}, list_metrics),
]}  # fmt: skip


def run(store: Store, name: str, args: dict | None) -> dict:
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolError(f"Ukjent verktøy: {name}.")
    args = args or {}
    unknown = set(args) - set(tool.properties)
    if unknown:
        raise ToolError(f"Ukjent argument til {name}: {', '.join(sorted(unknown))}.")
    # A value outside a fixed list is an error, not a default. gpt-oss once sent order "asc";
    # it was read as "høyest", and the model reported the highest equity ratio as the lowest.
    for key, value in args.items():
        allowed = tool.properties[key].get("enum")
        if allowed and value not in allowed:
            raise ToolError(f"{key} må være en av {', '.join(allowed)}, ikke {value!r}.")
    return tool.run(store, args)


def context(store: Store) -> dict:
    """What the model is told before it starts."""
    return {
        "selskaper": len(store.companies),
        "år": [YEARS.start, YEARS.stop - 1],
        "kilder": "Årsrapporter i ESEF-format fra selskaper på Oslo Børs (filings.xbrl.org), "
        "Finanstilsynets shortregister, Norges Banks valutakurser",
        "sektorer": DESCRIPTIONS,
        "beløp": "millioner; mill_nok er omregnet med Norges Banks kurs",
        "short_oppdatert": store.short["oppdatert"],
    }
