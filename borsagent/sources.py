"""Download the open sources into data/raw/ (not in git; rebuilt with `make fetch`).

    python -m borsagent.sources            # everything
    python -m borsagent.sources filings    # one source: index, filings, lei, brreg, short, fx

- filings.xbrl.org: the index of annual reports from companies on Oslo Børs (ESEF), and one
  xBRL-JSON file per company and year. Free, no key.
- GLEIF: each company's legal identifier (LEI) to its organisation number, for Norwegian ones.
- Brreg: the industry code (NACE) for those organisation numbers.
- Finanstilsynet: the short sale register, every position of 0.5 % or more; GLEIF again for
  the company behind each share (ISIN to LEI).
- Norges Bank: daily exchange rates to NOK, for the currencies the reports use.
"""

import gzip
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from .net import get, get_json

RAW = Path("data/raw")
FILINGS = RAW / "filings"
XBRL = "https://filings.xbrl.org"
GLEIF = "https://api.gleif.org/api/v1/lei-records/"
BRREG = "https://data.brreg.no/enhetsregisteret/api/enheter/"
SHORT = "https://ssr.finanstilsynet.no/api/v2/instruments"
FX = "https://data.norges-bank.no/api/data/EXR/B.{}.NOK.SP?format=csv&startPeriod=2020-01-01"
CURRENCIES = ["USD", "EUR", "DKK", "SEK", "GBP", "CHF", "JPY", "CAD", "AUD", "CNY", "SGD"]


def fetch_index() -> dict:
    """Every Norwegian filing and its company, page by page."""
    rows, entities = [], {}
    url = f"{XBRL}/api/filings?filter%5Bcountry%5D=NO&page%5Bsize%5D=500&include=entity"
    while url:
        page = get_json(url, gap=0.5)
        rows += page["data"]
        for item in page.get("included", []):
            entities[item["id"]] = item["attributes"]
        url = page.get("links", {}).get("next")
    index = {"filings": rows, "entities": entities}
    (RAW / "filings_no.json").write_text(json.dumps(index))
    print(f"indeks: {len(rows)} rapporter, {len(entities)} selskaper")
    return index


def chosen(index: dict) -> list[dict]:
    """One filing per company and period end.

    A company sometimes files the same year twice, in English and Norwegian, or corrected.
    We keep the one with the fewest validation errors, and of those the most recently added.
    """
    best: dict[tuple, dict] = {}
    for row in index["filings"]:
        a = row["attributes"]
        if not a.get("json_url"):
            continue
        key = (row["relationships"]["entity"]["data"]["id"], a["period_end"])
        rank = (-(a.get("error_count") or 0), a.get("date_added") or "")
        if key not in best or rank > best[key][0]:
            best[key] = (rank, row)
    return [row for _, row in sorted(best.values(), key=lambda x: x[1]["id"])]


def fetch_filings(index: dict, workers: int = 4) -> None:
    """One xBRL-JSON per filing. The server takes about 13 seconds per file, so we fetch four
    at a time; more would be impolite to a free service."""
    FILINGS.mkdir(parents=True, exist_ok=True)
    rows = [r for r in chosen(index) if not (FILINGS / f"{r['id']}.json.gz").exists()]

    def one(row: dict) -> None:
        try:
            # Some file names have spaces or Norwegian letters, which a URL must escape.
            data = get(XBRL + quote(row["attributes"]["json_url"]), gap=0.0)
            (FILINGS / f"{row['id']}.json.gz").write_bytes(gzip.compress(data))
        except Exception as exc:  # one broken file must not stop the other thousand
            print(f"  hoppet over {row['id']}: {exc}", flush=True)

    with ThreadPoolExecutor(workers) as pool:
        for i, _ in enumerate(pool.map(one, rows), 1):
            if i % 50 == 0:
                print(f"  {i}/{len(rows)}", flush=True)
    print(f"rapporter: {len(list(FILINGS.glob('*.json.gz')))} av {len(chosen(index))} lastet ned")


def fetch_lei(index: dict) -> dict:
    out = {}
    for entity in index["entities"].values():
        lei = entity["identifier"]
        try:
            a = get_json(GLEIF + lei, gap=0.3)["data"]["attributes"]
        except Exception as exc:
            print(f"  GLEIF {lei}: {exc}")
            continue
        legal = a["entity"]
        out[lei] = {
            "navn": legal["legalName"]["name"],
            "land": legal["jurisdiction"],
            "orgnr": legal.get("registeredAs"),
        }
    (RAW / "lei.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"LEI: {len(out)}")
    return out


def fetch_brreg(lei: dict) -> None:
    out = {}
    for code, x in lei.items():
        nr = (x.get("orgnr") or "").replace(" ", "")
        if x.get("land") != "NO" or not nr.isdigit():
            continue
        try:
            unit = get_json(BRREG + nr, gap=0.2)
        except Exception as exc:
            print(f"  Brreg {nr}: {exc}")
            continue
        out[code] = {
            "orgnr": nr,
            "nace": (unit.get("naeringskode1") or {}).get("kode"),
            "nace_tekst": (unit.get("naeringskode1") or {}).get("beskrivelse"),
        }
    (RAW / "brreg.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"Brreg: {len(out)}")


def fetch_short() -> None:
    (RAW / "short.json").write_bytes(get(SHORT, gap=1))
    print("shortregister: lastet ned")


def fetch_isin() -> None:
    """The company (LEI) behind each share in the short register, from GLEIF's ISIN mapping."""
    out = {}
    for share in json.loads((RAW / "short.json").read_text()):
        isin = share["isin"]
        try:
            found = get_json(GLEIF[:-1] + f"?filter%5Bisin%5D={isin}", gap=0.3)["data"]
        except Exception as exc:
            print(f"  GLEIF {isin}: {exc}")
            continue
        out[isin] = found[0]["id"] if found else None
    (RAW / "isin.json").write_text(json.dumps(out, indent=1))
    print(f"ISIN: {sum(1 for v in out.values() if v)} av {len(out)} fant et LEI")


def fetch_fx() -> None:
    out = {}
    for cur in CURRENCIES:
        text = get(FX.format(cur), gap=0.5).decode("utf-8-sig")
        lines = text.strip().splitlines()
        head = lines[0].split(";")
        t, v, mult = head.index("TIME_PERIOD"), head.index("OBS_VALUE"), head.index("UNIT_MULT")
        series = {}
        for line in lines[1:]:
            cells = line.split(";")
            if cells[v]:
                # Some currencies are quoted per 100 units (UNIT_MULT 2): convert to per 1.
                series[cells[t]] = float(cells[v]) / 10 ** int(cells[mult] or 0)
        out[cur] = series
    (RAW / "fx.json").write_text(json.dumps(out))
    print(f"valuta: {', '.join(f'{k} {len(v)}' for k, v in out.items())}")


def main(argv: list[str]) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    want = set(argv) or {"index", "filings", "lei", "brreg", "short", "fx"}
    path = RAW / "filings_no.json"
    index = fetch_index() if "index" in want or not path.exists() else json.loads(path.read_text())
    if "filings" in want:
        fetch_filings(index)
    lei = fetch_lei(index) if "lei" in want else None
    if "brreg" in want:
        fetch_brreg(lei or json.loads((RAW / "lei.json").read_text()))
    if "short" in want:
        fetch_short()
        fetch_isin()
    if "fx" in want:
        fetch_fx()


if __name__ == "__main__":
    main(sys.argv[1:])
