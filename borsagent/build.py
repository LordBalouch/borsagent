"""Raw downloads -> the small files the agent and the pages read (in git).

    python -m borsagent.build

- data/selskaper.json: one row per company: name, country, organisation number, industry code,
  the company's own description of what it does, and the years we have.
- data/tall.json: one row per company and year: the figures in `items.py`, in the currency of
  the report, each with the IFRS concept it came from and a link to the report.
- data/valuta.json: the year's average and the year-end rate to NOK for each currency.
- data/short.json: the short positions, per share, matched to the companies where possible.
"""

import gzip
import json
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from .items import CONCEPTS, ITEMS
from .sources import FILINGS, RAW, XBRL, chosen

DATA = Path("data")
_PLAIN = {"concept", "entity", "period", "unit", "language"}
DESCRIPTION = "ifrs-full:DescriptionOfNatureOfEntitysOperationsAndPrincipalActivities"


def _day(text: str) -> date:
    return date.fromisoformat(text[:10])


def read_filing(raw: dict, period_end: str) -> dict:
    """The facts for the report's own year, without breakdowns (no extra dimensions).

    In xBRL-JSON a year is "2024-01-01T00:00:00/2025-01-01T00:00:00" and a balance on
    31 December 2024 is "2025-01-01T00:00:00": the end is the start of the next day.
    """
    end = _day(period_end) + timedelta(days=1)
    found: dict[str, set] = defaultdict(set)
    units: Counter = Counter()
    texts: dict[str, str] = {}
    for fact in raw["facts"].values():
        dims = fact["dimensions"]
        concept = dims.get("concept", "")
        if not set(dims) <= _PLAIN:
            continue
        if concept == DESCRIPTION:
            texts[dims.get("language", "")[:2]] = str(fact["value"])
            continue
        if not concept.startswith("ifrs-full:"):
            continue
        name = concept.split(":", 1)[1]
        period = dims.get("period", "")
        if "/" in period:
            start, stop = (_day(p) for p in period.split("/"))
            if stop != end or not 330 <= (stop - start).days <= 400:
                continue
        elif _day(period) != end:
            continue
        unit = dims.get("unit", "")
        if unit.startswith("iso4217:") and "/" not in unit:
            units[unit.split(":")[1]] += 1
        if name in CONCEPTS and fact.get("value") not in (None, ""):
            try:
                found[name].add((float(fact["value"]), unit))
            except ValueError:
                continue
    return {"facts": found, "currency": units.most_common(1)[0][0] if units else None,
            "description": texts.get("en") or texts.get("nb") or texts.get("no")
            or next(iter(texts.values()), None)}  # fmt: skip


def pick(facts: dict, currency: str | None) -> tuple[dict, list[str]]:
    """One value per item, the first accepted concept that has one. Conflicts are reported.

    Only values in the report's own currency count: some reports also give a figure in a
    second currency for convenience, and mixing them would be wrong by the exchange rate.
    """
    out, problems = {}, []
    for item in ITEMS:
        for concept in item.concepts:
            values = {(v, u) for v, u in facts.get(concept, ())
                      if u.split("/")[0] == f"iso4217:{currency}"}  # fmt: skip
            if not values:
                continue
            numbers = sorted({v for v, _ in values})
            if len(numbers) > 1:
                problems.append(f"{concept}: {len(numbers)} ulike verdier")
            out[item.key] = {"verdi": numbers[-1] if len(numbers) == 1 else statistics.median(numbers),
                             "konsept": concept}  # fmt: skip
            break
    if "gjeld" not in out and "egenkapital" in out:
        total = [v for v, u in facts.get("EquityAndLiabilities") or facts.get("Assets") or ()
                 if u == f"iso4217:{currency}"]  # fmt: skip
        if total:
            out["gjeld"] = {"verdi": max(total) - out["egenkapital"]["verdi"],
                            "konsept": "utledet: eiendeler minus egenkapital"}  # fmt: skip
    return out, problems


def build_fx() -> dict:
    raw = json.loads((RAW / "fx.json").read_text())
    out = {"NOK": {}}
    for cur, series in raw.items():
        years = defaultdict(list)
        for day, value in sorted(series.items()):
            years[day[:4]].append(value)
        out[cur] = {y: {"snitt": round(statistics.fmean(v), 6), "slutt": v[-1]}
                    for y, v in years.items()}  # fmt: skip
    return out


def build_short(companies: dict) -> dict:
    """Short positions per share, matched to a company through GLEIF (ISIN to LEI).

    A share whose company has no annual report here stays in the file with `lei: null`.
    """
    isin = json.loads((RAW / "isin.json").read_text())
    raw = json.loads((RAW / "short.json").read_text())
    out = []
    for share in raw:
        events = sorted(share["events"], key=lambda e: e["date"])
        out.append({
            "isin": share["isin"],
            "navn": share["issuerName"],
            "lei": isin.get(share["isin"]) if isin.get(share["isin"]) in companies else None,
            "historikk": [[e["date"][:10], e["shortPercent"]] for e in events],
            "aktive": [{"hvem": p["positionHolder"], "andel": p["shortPercent"],
                        "dato": p["date"][:10]}
                       for p in (events[-1]["activePositions"] if events else [])],
        })  # fmt: skip
    return {"oppdatert": max((s["historikk"][-1][0] for s in out if s["historikk"]), default=None),
            "aksjer": out}  # fmt: skip


def main() -> None:
    index = json.loads((RAW / "filings_no.json").read_text())
    lei = json.loads((RAW / "lei.json").read_text())
    brreg = json.loads((RAW / "brreg.json").read_text())
    entities = {k: v["identifier"] for k, v in index["entities"].items()}

    companies: dict[str, dict] = {}
    rows: dict[tuple, dict] = {}
    skipped = Counter()
    for filing in chosen(index):
        a = filing["attributes"]
        code = entities[filing["relationships"]["entity"]["data"]["id"]]
        path = FILINGS / f"{filing['id']}.json.gz"
        if not path.exists():
            skipped["ikke lastet ned"] += 1
            continue
        parsed = read_filing(json.loads(gzip.decompress(path.read_bytes())), a["period_end"])
        figures, problems = pick(parsed["facts"], parsed["currency"])
        if not figures:
            skipped["ingen tall vi kjenner"] += 1
            continue
        year = int(a["period_end"][:4])
        row = {"lei": code, "aar": year, "periode_slutt": a["period_end"],
               "valuta": parsed["currency"], "tall": figures, "avvik": problems,
               "valideringsfeil": a.get("error_count") or 0,
               "kilde": XBRL + a["viewer_url"]}  # fmt: skip
        if (code, year) not in rows or a["period_end"] > rows[(code, year)]["periode_slutt"]:
            rows[(code, year)] = row
        info = lei.get(code, {})
        company = companies.setdefault(code, {
            "lei": code, "navn": info.get("navn") or index["entities"][
                filing["relationships"]["entity"]["data"]["id"]]["name"],
            "land": info.get("land"), "orgnr": (brreg.get(code) or {}).get("orgnr"),
            "nace": (brreg.get(code) or {}).get("nace"),
            "nace_tekst": (brreg.get(code) or {}).get("nace_tekst"),
            "beskrivelse": None, "aar": []})  # fmt: skip
        if parsed["description"] and year >= max(company["aar"], default=0):
            company["beskrivelse"] = parsed["description"][:600]
        company["aar"] = sorted(set(company["aar"]) | {year})

    DATA.mkdir(exist_ok=True)
    tall = sorted(rows.values(), key=lambda r: (r["lei"], r["aar"]))
    (DATA / "selskaper.json").write_text(
        json.dumps(
            dict(sorted(companies.items(), key=lambda kv: kv[1]["navn"])),
            ensure_ascii=False,
            indent=1,
        )
    )
    (DATA / "tall.json").write_text(json.dumps(tall, ensure_ascii=False, indent=0))
    (DATA / "valuta.json").write_text(json.dumps(build_fx(), indent=1))
    short = build_short(companies)
    (DATA / "short.json").write_text(json.dumps(short, ensure_ascii=False, indent=0))
    matched = sum(1 for s in short["aksjer"] if s["lei"])
    print(f"{len(companies)} selskaper, {len(tall)} selskapsår, hoppet over: {dict(skipped)}")
    print(f"short: {matched} av {len(short['aksjer'])} aksjer koblet til et selskap")


if __name__ == "__main__":
    main()
