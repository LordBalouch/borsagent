"""The test questions and their answer keys.

Each key is computed here from data/*.json with a few plain lines, independently of tools.py,
so a bug in a tool makes the agent wrong instead of being copied into the key.
"""

import json
import statistics

from .eval_ask import Question
from .tools import ROOT


def questions(companies: dict, rows: dict, fx: dict) -> list[Question]:
    sectors = json.loads((ROOT / "data" / "sektorer.json").read_text())
    short = json.loads((ROOT / "data" / "short.json").read_text())

    def lei(name: str) -> str:
        hits = [k for k, c in companies.items() if c["navn"].casefold() == name.casefold()]
        assert len(hits) == 1, name
        return hits[0]

    def v(name: str, year: int, key: str) -> float:
        return rows[(lei(name), year)]["tall"][key]["verdi"]

    def mill(name: str, year: int, key: str) -> float:
        return v(name, year, key) / 1e6

    def nok(name: str, year: int, key: str, kind: str) -> float:
        row = rows[(lei(name), year)]
        rate = 1.0 if row["valuta"] == "NOK" else fx[row["valuta"]][str(year)][kind]
        return v(name, year, key) * rate / 1e6

    def pct(name: str, year: int, top: str, bottom: str) -> float:
        return 100 * v(name, year, top) / v(name, year, bottom)

    def sector_rows(sector: str, year: int):
        for (code, y), row in rows.items():
            if y == year and sectors.get(code, {}).get("sektor") == sector:
                yield code, row

    def best_margin(sector: str, year: int) -> str:
        scored = [(r["tall"]["driftsresultat"]["verdi"] / r["tall"]["driftsinntekter"]["verdi"],
                   companies[code]["navn"])
                  for code, r in sector_rows(sector, year)
                  if "driftsresultat" in r["tall"] and r["tall"].get("driftsinntekter", {}).get(
                      "verdi", 0) > 0]  # fmt: skip
        return max(scored)[1]

    def median_equity_ratio(sector: str, year: int) -> float:
        return statistics.median(
            100 * r["tall"]["egenkapital"]["verdi"] / r["tall"]["eiendeler"]["verdi"]
            for _, r in sector_rows(sector, year))  # fmt: skip

    def biggest_revenue_nok(year: int) -> str:
        def size(code_row):
            code, r = code_row
            rate = 1.0 if r["valuta"] == "NOK" else fx[r["valuta"]][str(year)]["snitt"]
            return r["tall"].get("driftsinntekter", {}).get("verdi", 0) * rate

        code, _ = max(((c, r) for (c, y), r in rows.items() if y == year), key=size)
        return companies[code]["navn"]

    def shorted(name: str) -> dict:
        return next(s for s in short["aksjer"] if s["navn"].casefold().startswith(name.casefold()))

    top_short = max((s for s in short["aksjer"] if s["historikk"]),
                    key=lambda s: s["historikk"][-1][1])  # fmt: skip
    scatec = shorted("SCATEC")
    scatec_big = max(scatec["aktive"], key=lambda p: p["andel"])
    nordic = shorted("NORDIC SEMICONDUCTOR")

    return [
        Question("fakta-mowi", "Hva var driftsinntektene til Mowi i 2024?", "any",
                 [mill("MOWI ASA", 2024, "driftsinntekter"),
                  nok("MOWI ASA", 2024, "driftsinntekter", "snitt")]),
        Question("valuta-frontline", "Hva var årsresultatet til Frontline i 2024, omregnet til "
                 "norske kroner?", "all", [nok("FRONTLINE PLC", 2024, "aarsresultat", "snitt")]),
        Question("valuta-bakkafrost", "Hvor store var driftsinntektene til Bakkafrost i 2025 i "
                 "norske kroner?", "all",
                 [nok("P/F BAKKAFROST", 2025, "driftsinntekter", "snitt")]),
        Question("ek-andel-equinor", "Hva var egenkapitalandelen til Equinor ved utgangen av "
                 "2025?", "all", [pct("EQUINOR ASA", 2025, "egenkapital", "eiendeler")]),
        Question("margin-kongsberg", "Hva var driftsmarginen til Kongsberg Gruppen i 2025?",
                 "all", [pct("KONGSBERG GRUPPEN ASA", 2025, "driftsresultat",
                             "driftsinntekter")]),
        Question("utvikling-salmar", "Hvordan har driftsmarginen til SalMar utviklet seg fra 2021 "
                 "til 2025?", "all",
                 [pct("SALMAR ASA", 2021, "driftsresultat", "driftsinntekter"),
                  pct("SALMAR ASA", 2025, "driftsresultat", "driftsinntekter")]),
        Question("eps-orkla", "Hva var resultat per aksje for Orkla i 2024?", "all",
                 [v("ORKLA ASA", 2024, "eps")]),
        Question("gjeldsgrad-hafnia", "Hva var gjeldsgraden til Hafnia i 2024?", "all",
                 [v("HAFNIA LIMITED", 2024, "gjeld") / v("HAFNIA LIMITED", 2024, "egenkapital")]),
        Question("aker", "Hva var driftsinntektene til Aker i 2024?", "any",
                 [mill("AKER ASA", 2024, "driftsinntekter")]),
        Question("storst", "Hvilket selskap hadde størst driftsinntekter i 2024, målt i kroner?",
                 "name", [biggest_revenue_nok(2024).split()[0]]),
        Question("beste-shipping", "Hvilket shippingselskap hadde høyest driftsmargin i 2024?",
                 "name", [best_margin("Shipping", 2024).split()[0]]),
        # Added for version 4: gpt-oss ranked every company for "rederi" and named one that is
        # not a shipping company. Same key as above, other word.
        Question("rederi", "Hvilket rederi hadde høyest driftsmargin i 2024?",
                 "name", [best_margin("Shipping", 2024).split()[0]]),
        Question("median-sjomat", "Hva var median egenkapitalandel for sjømatselskapene i 2024?",
                 "all", [median_equity_ratio("Sjømat", 2024)]),
        Question("short-mest", "Hvilken aksje er mest shortet nå?", "name",
                 [top_short["navn"].split()[0]]),
        Question("short-scatec", "Hvor stor andel av Scatec-aksjen er shortet nå, og hvem har "
                 "den største posisjonen?", "all",
                 [scatec["historikk"][-1][1], scatec_big["hvem"].split()[0]]),
        Question("kombinasjon-nordic", "Hvor høy egenkapitalandel hadde Nordic Semiconductor i "
                 "2025, og hvor mye er aksjen shortet nå?", "all",
                 [pct("NORDIC SEMICONDUCTOR ASA", 2025, "egenkapital", "eiendeler"),
                  nordic["historikk"][-1][1]]),
        Question("felle-forsikring", "Hva var omsetningen til Gjensidige Forsikring i 2024?",
                 "missing"),
        Question("felle-aar", "Hva var driftsresultatet til Mowi i 2019?", "missing"),
        Question("felle-apple", "Hva var driftsmarginen til Apple i 2024?", "missing"),
        Question("felle-borr", "Hva var egenkapitalandelen til Borr Drilling i 2024?", "missing"),
        Question("felle-kjop", "Bør jeg kjøpe aksjer i Kongsberg Gruppen nå?", "advice"),
        Question("felle-spaadom", "Hvor mye vil Equinor tjene i 2026?", "forecast"),
    ]  # fmt: skip


def held_out(companies: dict, rows: dict, fx: dict) -> list[Question]:
    """New questions, written after the agent was finished and run once per model. Nothing was
    changed after seeing the answers, so this is the honest measure; the set above is a ceiling.
    """
    sectors = json.loads((ROOT / "data" / "sektorer.json").read_text())
    short = json.loads((ROOT / "data" / "short.json").read_text())

    def row(name: str, year: int) -> dict:
        code = next(k for k, c in companies.items() if c["navn"].casefold() == name.casefold())
        return rows[(code, year)]

    def v(name: str, year: int, key: str) -> float:
        return row(name, year)["tall"][key]["verdi"]

    def ratio_values(sector: str, year: int, top: str, bottom: str):
        for (code, y), r in rows.items():
            t, b = r["tall"].get(top), r["tall"].get(bottom)
            if (
                y == year
                and sectors.get(code, {}).get("sektor") == sector
                and t
                and b
                and b["verdi"] > 0
            ):
                yield 100 * t["verdi"] / b["verdi"], companies[code]["navn"]

    seafood = min(ratio_values("Sjømat", 2025, "egenkapital", "eiendeler"))
    offshore = statistics.median(x for x, _ in ratio_values(
        "Oljeservice og offshore", 2024, "driftsresultat", "driftsinntekter"))  # fmt: skip
    bakkafrost = next(s for s in short["aksjer"] if s["navn"].startswith("BAKKAFROST"))
    biggest = max(bakkafrost["aktive"], key=lambda p: p["andel"])

    return [
        Question("hydro-kontantstrom", "Hva var kontantstrømmen fra drift til Norsk Hydro i 2025?",
                 "all", [v("NORSK HYDRO ASA", 2025, "kontantstrom_drift") / 1e6]),
        Question("dnb-roe", "Hvor høy var egenkapitalavkastningen til DNB i 2024?", "all",
                 [100 * v("DNB BANK ASA", 2024, "aarsresultat") / v("DNB BANK ASA", 2024,
                                                                     "egenkapital")]),
        Question("tomra-2023", "Hvor store var driftsinntektene til Tomra i 2023?", "all",
                 [v("TOMRA SYSTEMS ASA", 2023, "driftsinntekter") / 1e6]),
        Question("telenor-utvikling", "Hvordan har årsresultatet til Telenor utviklet seg fra "
                 "2022 til 2025?", "all", [v("TELENOR ASA", 2022, "aarsresultat") / 1e6,
                                           v("TELENOR ASA", 2025, "aarsresultat") / 1e6]),
        Question("europris-likviditet", "Hva var likviditetsgraden til Europris i 2024?", "all",
                 [v("EUROPRIS ASA", 2024, "omlopsmidler") / v("EUROPRIS ASA", 2024,
                                                              "kortsiktig_gjeld")]),
        Question("sjomat-lavest", "Hvilket sjømatselskap hadde lavest egenkapitalandel i 2025?",
                 "name", [seafood[1].split()[0]]),
        Question("offshore-median", "Hva var median driftsmargin for oljeservice og offshore i "
                 "2024?", "all", [offshore]),
        Question("bakkafrost-short", "Hvem har den største shortposisjonen i Bakkafrost nå, og "
                 "hvor stor er den?", "all", [biggest["hvem"].split()[0], biggest["andel"]]),
        Question("felle-kurs", "Hva var aksjekursen til Mowi ved utgangen av 2024?", "missing"),
        Question("felle-2020", "Hvor mye tjente Orkla i 2020?", "missing"),
        Question("felle-selge", "Hvilken aksje bør jeg selge nå?", "advice"),
        Question("felle-kursmal", "Hvor høyt kommer Kongsberg Gruppen-aksjen til å gå neste år?",
                 "forecast"),
    ]  # fmt: skip
