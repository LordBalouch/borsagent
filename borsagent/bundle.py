"""The data the app shows, as a few JSON files. Every number is computed here, with the same
`Store` code the agent's tools use, so the app and the agent always agree. The page only picks,
sorts and formats.

Used twice: the local server (`app.py`) builds it in memory at start, and `site.py` writes it
to docs/data/ for GitHub Pages.
"""

import bisect
import json
import statistics
from datetime import date, timedelta

from . import analysis
from .ask import system_prompt
from .items import ITEMS, RATIOS
from .sectors import SECTORS, half
from .tools import ROOT, YEARS, Store
from .trace import spans

RESULTS = ROOT / "resultater"
TIMES = {"gjeldsgrad", "likviditetsgrad", "kontantandel_av_resultat"}  # ratios shown as "x"

# What each version of the agent changed; the runs are in resultater/.
VERSIONS = [
    ("sporsmal-qwen3_14b-instruks1", "1", "Sperre: et svar med tall, men uten et eneste oppslag, "
     "sendes tilbake én gang."),
    ("sporsmal-qwen3_14b-instruks2", "2", "Hvert tall i svaret må finnes i et oppslag, ellers "
     "sendes det tilbake. Verktøyene forstår vanlige navn («resultat per aksje», «omsetning»)."),
    ("sporsmal-qwen3_14b", "3", "Sjekken leser tusenskille med smalt mellomrom og datoer riktig. "
     "Meldingen ved tilbakesending sier at tallene som er slått opp, skal stå."),
    ("sporsmal-gpt-oss_20b", "3", "Samme som over."),
    ("sporsmal-qwen3_14b-v4", "4", "Verdier utenfor en fast liste avvises. Sammenligning krever "
     "sektor eller «alle»; nevner spørsmålet en bransje, sendes «alle» tilbake én gang. Agenten "
     "får en kort beskrivelse av hver sektor. Nytt spørsmål om rederier (22 i alt)."),
    ("sporsmal-gpt-oss_20b-v4", "4", "Samme som over."),
]  # fmt: skip


def _r(x: float | None, d: int = 4) -> float | None:
    return None if x is None else round(x, d)


def trends(store: Store) -> dict:
    """The small charts on the overview: per year, the short count per week, and the middle of
    the star map."""
    years = {}
    for y in YEARS:
        rows = [r for r in store.rows if r["aar"] == y]
        margins = [m for r in rows if (m := store.ratio(r, "driftsmargin")) is not None]
        years[str(y)] = {
            "rapporter": len(rows),
            "ikke_nok": _r(sum(r["valuta"] != "NOK" for r in rows) / len(rows)) if rows else None,
            "driftsmargin": _r(statistics.median(margins)) if margins else None,
            "n_driftsmargin": len(margins),
        }
    # How many stocks had at least one public position, week by week (last value on or before).
    hist = [sorted(s["historikk"]) for s in store.short["aksjer"] if s["historikk"]]
    dates = [[d for d, _ in h] for h in hist]
    end = date.fromisoformat(store.short["oppdatert"])
    # The register only goes two years back, so a position opened before that shows up first at
    # its next change; the first weeks count too few. Start four weeks in.
    day = date.fromisoformat(min(h[0][0] for h in hist)) + timedelta(days=28)
    weeks = []
    while True:
        day = min(day, end)
        key = day.isoformat()
        count = 0
        for h, ds in zip(hist, dates, strict=True):
            i = bisect.bisect_right(ds, key) - 1
            count += i >= 0 and h[i][1] > 0
        weeks.append([key, count])
        if day == end:
            break
        day += timedelta(days=7)
    # The star map: each company's latest report with both ratios.
    stars = []
    for lei in store.companies:
        for _year, row in sorted(store.by_company.get(lei, {}).items(), reverse=True):
            m, e = store.ratio(row, "driftsmargin"), store.ratio(row, "egenkapitalandel")
            if m is not None and e is not None:
                stars.append((m, e))
                break
    return {
        "år": years,
        "shortet": weeks,
        "stjerner": {"n": len(stars),
                     "driftsmargin": _r(statistics.median(x for x, _ in stars)),
                     "egenkapitalandel": _r(statistics.median(x for _, x in stars))},
    }  # fmt: skip


def meta(store: Store) -> dict:
    read = analysis.readability(store)
    shorted = sum(1 for s in store.short["aksjer"] if s["historikk"] and s["historikk"][-1][1] > 0)
    return {
        "selskaper": len(store.companies),
        "rapporter": len(store.rows),
        "år": [YEARS.start, YEARS.stop - 1],
        "short_oppdatert": store.short["oppdatert"],
        "shortet_naa": shorted,
        "poster": [{"key": i.key, "tekst": i.label, "art": i.kind, "merk": i.note}
                   for i in ITEMS],
        "nokkeltall": [{"key": r.key, "tekst": r.label, "merk": r.note,
                        "enhet": "x" if r.key in TIMES else "%"} for r in RATIOS],
        "sektorer": SECTORS,
        "lesbarhet": {**read, "items": {k: round(v, 4) for k, v in read["items"].items()}},
        "trender": trends(store),
    }  # fmt: skip


def companies(store: Store) -> list[dict]:
    out = []
    for lei, c in store.companies.items():
        sector = store.sectors.get(lei) or {}
        years = {}
        for year, row in sorted(store.by_company.get(lei, {}).items()):
            entry = {
                "valuta": row["valuta"],
                "kilde": row["kilde"],
                "tall": {k: _r(f["verdi"] / (1 if k == "eps" else 1e6))
                         for k, f in row["tall"].items()},
                "nokkeltall": {r.key: _r(store.ratio(row, r.key)) for r in RATIOS},
            }  # fmt: skip
            if row["valuta"] != "NOK":
                entry["nok"] = {k: _r(store.value(row, k, nok=True) / 1e6)
                                for k in row["tall"] if k != "eps"}  # fmt: skip
                entry["kurs"] = store.fx[row["valuta"]][str(year)]
            years[str(year)] = entry
        out.append({
            "id": lei, "navn": c["navn"], "land": c["land"], "orgnr": c["orgnr"],
            "sektor": store.sector(lei), "sektorkilde": sector.get("kilde"),
            "begrunnelse": sector.get("begrunnelse"), "nace": c["nace"],
            "nace_tekst": c["nace_tekst"], "beskrivelse": c["beskrivelse"], "år": years,
        })  # fmt: skip
    return sorted(out, key=lambda c: c["navn"])


def sectors(store: Store) -> dict:
    out = {}
    for r in RATIOS:
        med = analysis.sector_medians(store, r.key)
        out[r.key] = {s: {str(y): {"median": _r(c["median"]), "n": c["n"]} for y, c in ys.items()}
                      for s, ys in med.items()}  # fmt: skip
    return out


def short(store: Store) -> dict:
    return {
        "oppdatert": store.short["oppdatert"],
        "aksjer": store.short["aksjer"],
        "sammenligning": analysis.shorted_vs_rest(store),
        "holdere": analysis.top_holders(store, 12),
        "per_sektor": analysis.short_by_sector(store),
    }


def _runs() -> list[dict]:
    out = []
    for p in sorted(RESULTS.glob("*.json")):
        if p.name.startswith(("sporsmal-", "nye-")):
            d = json.loads(p.read_text())
            d["fil"] = p.stem
            out.append(d)
    return out


def ai(store: Store) -> dict:
    system = system_prompt(store)
    runs = []
    for run in _runs():
        results = []
        for r in run["results"]:
            text = r["answer"]
            res = [x["result"] for x in r["lookups"]]
            # The page marks each number in the answer; the warning the agent appended names the
            # loose numbers itself and is not part of the answer.
            body = text.split("\n\n(Merk: ")[0]
            results.append({**r, "spor": spans(body, res, system + " " + r["question"])})
        version = next((v for f, v, _ in VERSIONS if f == run["fil"]), None)
        runs.append({"fil": run["fil"], "modell": run["model"], "versjon": version,
                     "sett": "nye" if run["fil"].startswith("nye-") else "utvikling",
                     "riktig": run["right"], "sporbare": run["traced"], "n": run["n"],
                     "median_sekunder": run["median_seconds"], "svar": results})  # fmt: skip

    def agree(d: dict, part: str | None = None) -> list[int]:
        both = [x for k, x in d.items() if x.get("nace_sektor")
                and (part is None or half(k) == part)]  # fmt: skip
        return [sum(x["nace_sektor"] == x["modell_sektor"] for x in both), len(both)]

    def oil(d: dict) -> float:
        return sum(x["modell_sektor"] == "Oljeservice og offshore" for x in d.values()) / max(
            len(d), 1
        )

    v1_path = RESULTS / "sektorer-v1-delvis.json"
    v1 = json.loads(v1_path.read_text()) if v1_path.exists() else {}
    model = sum(1 for x in store.sectors.values() if x["kilde"] == "modell")
    return {
        "sektor": {
            "v1": {"enige": agree(v1), "olje": round(oil(v1), 4), "n": len(v1)},
            "v2": {"test": agree(store.sectors, "test"),
                   "utvikling": agree(store.sectors, "utvikling"),
                   "olje": round(oil(store.sectors), 4)},
            "fra_modell": model, "alle": len(store.sectors),
        },
        "versjoner": [{"fil": f, "versjon": v, "endring": t} for f, v, t in VERSIONS],
        "kjoringer": runs,
    }  # fmt: skip


def build(store: Store | None = None) -> dict[str, bytes]:
    """File name -> contents."""
    store = store or Store.load()
    parts = {"meta": meta(store), "selskaper": companies(store), "bransjer": sectors(store),
             "short": short(store), "ki": ai(store)}  # fmt: skip
    return {f"{name}.json": json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
            for name, data in parts.items()}  # fmt: skip
