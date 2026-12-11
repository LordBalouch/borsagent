"""Put each company in one of a few sectors, and measure how far the model can be trusted.

    python -m borsagent.sectors [--model qwen3:14b]

Two sources, kept apart:
- A rule on the industry code (NACE) in Brreg, used only where the code says something
  unambiguous: 50 is shipping, 03 is fish farming. Holding companies (64.2), research (72) and
  consulting (71) say nothing about what the group does, and get no rule.
- A local language model reading the company's own description in its annual report, plus
  its name and code. It labels every company, also those that have a rule.

The rule wins where it exists. Where both exist, the share that agree is our estimate of how
often the model is right on the companies only the model could label. Every disagreement is
kept in the file, so it can be read instead of trusted.
"""

import argparse
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

SECTORS = [
    "Sjømat", "Shipping", "Olje og gass", "Oljeservice og offshore", "Kraft og fornybar",
    "Bank, finans og forsikring", "Eiendom", "Teknologi", "Helse og bioteknologi",
    "Industri", "Handel og forbruk", "Telekom og media", "Bygg og anlegg",
    "Transport og logistikk", "Annet",
]  # fmt: skip

# One line per sector, the same length and kind. Used in the instruction below, and given to
# the agent so it knows what each sector holds (it once read "rederi" as every company).
DESCRIPTIONS = {
    "Sjømat": "oppdrett, fiske, fiskefôr og foredling av sjømat.",
    "Shipping": "eier eller driver skip som frakter gods eller passasjerer.",
    "Olje og gass": "leter etter og produserer olje og gass selv.",
    "Oljeservice og offshore": "rigger, boring, utstyr og tjenester til olje- og gassfelt.",
    "Kraft og fornybar": "produserer eller selger strøm, fjernvarme, sol, vind eller hydrogen.",
    "Bank, finans og forsikring": "bank, kreditt, forsikring, fond og inkasso.",
    "Eiendom": "eier, leier ut eller utvikler eiendom.",
    "Teknologi": "programvare, IT-tjenester, elektronikk og nettjenester.",
    "Helse og bioteknologi": "legemidler, medisinsk utstyr, helsetjenester og bioteknologi.",
    "Industri": "produserer maskiner, materialer eller andre varer, og ingeniørtjenester.",
    "Handel og forbruk": "butikker, netthandel, merkevarer, mat og drikke, hotell og reise.",
    "Telekom og media": "telefoni, nett, TV, aviser og annonseplattformer.",
    "Bygg og anlegg": "bygger hus, veier og anlegg.",
    "Transport og logistikk": "transport på land og i luften, havner og lager.",
    "Annet": "passer ikke i noen av de andre.",
}  # fmt: skip
assert list(DESCRIPTIONS) == SECTORS

# Words in a question that name a sector. Used by the agent: if a question says "rederi" and
# the model ranks every company ("alle"), the lookup is sent back once with the sector to use.
# gpt-oss did that for "Hvilket rederi hadde høyest driftsmargin i 2024?" and named an
# investment company. A word that fits two sectors (olje, energi) is left out.
WORDS = {
    "Sjømat": r"\bsjømat\w*|\boppdrett\w*|\blakse\w*|\bfiskeri\w*",
    "Shipping": r"\w*rederi\w*|\bshipping\w*",
    "Olje og gass": r"\boljeselskap\w*|\bolje- og gass\w*",
    "Oljeservice og offshore": r"\boljeservice\w*|\boffshore\w*|\briggselskap\w*",
    "Kraft og fornybar": r"\bkraftselskap\w*|\bfornybar\w*",
    "Bank, finans og forsikring": r"\bbank(?:er|en|ene)?\b|\bsparebank\w*|\bforsikring\w*|"
    r"\bfinansselskap\w*",
    "Eiendom": r"\beiendom\w*",
    "Teknologi": r"\bteknologi\w*|\bprogramvare\w*|\bit-selskap\w*",
    "Helse og bioteknologi": r"\bhelse\w*|\bbioteknologi\w*|\bbiotek\w*|\blegemiddel\w*",
    "Industri": r"\bindustri\w*",
    "Handel og forbruk": r"\bhandel\w*|\bdetaljhandel\w*|\bbutikk\w*",
    "Telekom og media": r"\btelekom\w*|\bmedie\w*|\bmedia\b",
    "Bygg og anlegg": r"\bbygg\w*|\banleggs\w*",
    "Transport og logistikk": r"\btransport\w*|\blogistikk\w*|\bflyselskap\w*",
}  # fmt: skip


def named_sectors(question: str) -> dict[str, str]:
    """Sector -> the word in the question that names it. "Norges Bank" (the exchange rates) is
    not a sector."""
    text = re.sub(r"norges bank\w*", " ", question.casefold())
    hits = {}
    for sector, pattern in WORDS.items():
        m = re.search(pattern, text)
        if m:
            hits[sector] = m.group(0)
    return hits


# Prefix of the NACE code -> sector. Longest prefix wins. Only codes that leave no doubt.
RULES = {
    "03": "Sjømat", "10.2": "Sjømat", "50": "Shipping", "06": "Olje og gass",
    "09": "Oljeservice og offshore", "35.1": "Kraft og fornybar", "35.3": "Kraft og fornybar",
    "64.1": "Bank, finans og forsikring", "65": "Bank, finans og forsikring",
    "66": "Bank, finans og forsikring", "68": "Eiendom", "62": "Teknologi", "63": "Teknologi",
    "58.2": "Teknologi", "61": "Telekom og media", "41": "Bygg og anlegg",
    "42": "Bygg og anlegg", "43": "Bygg og anlegg", "21": "Helse og bioteknologi",
    "86": "Helse og bioteknologi", "47": "Handel og forbruk", "49": "Transport og logistikk",
    "51": "Transport og logistikk", "53": "Transport og logistikk",
    # Added after the first runs: the model put Yara (20.15, fertiliser) in seafood.
    "20": "Industri",
}  # fmt: skip

MODEL = os.environ.get("BORS_MODEL", "qwen3:14b")
PROMPT_VERSION = 2
OLLAMA = os.environ.get("BORS_OLLAMA", "http://localhost:11434")
OUT = Path("data/sektorer.json")

# Every sector gets one line of the same length and kind. The first version named one sector
# as an example, and the model then put a quarter of all companies there (see the README).
PROMPT = """Plasser selskapet i én sektor ut fra hva konsernet tjener pengene sine på.
Et holdingselskap plasseres etter virksomheten i datterselskapene.

Sektorene:
{sector_lines}

Svar med JSON: sektor og en kort begrunnelse på norsk (én setning).

{facts}"""
PROMPT = PROMPT.replace("{sector_lines}", "\n".join(f"- {k}: {v}" for k, v in DESCRIPTIONS.items()))


def half(lei: str) -> str:
    """A fixed half of the companies for improving the instructions ("utvikling"), and the other
    half for reporting how well they work ("test"). Reporting on the half we tuned on would
    flatter the model."""
    return "test" if int(hashlib.sha1(lei.encode()).hexdigest(), 16) % 2 else "utvikling"


def rule(nace: str | None) -> str | None:
    if not nace:
        return None
    hits = [p for p in RULES if nace.startswith(p)]
    return RULES[max(hits, key=len)] if hits else None


def ask_model(company: dict, model: str = MODEL) -> dict:
    facts = {"navn": company["navn"], "land": company["land"],
             "næringskode": company.get("nace_tekst"),
             "egen beskrivelse": company.get("beskrivelse")}  # fmt: skip
    schema = {"type": "object", "required": ["sektor", "begrunnelse"],
              "properties": {"sektor": {"type": "string", "enum": SECTORS},
                             "begrunnelse": {"type": "string"}}}  # fmt: skip
    body = {"model": model, "stream": False, "think": False, "format": schema,
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": PROMPT.format(
                facts=json.dumps(facts, ensure_ascii=False, indent=1))}]}  # fmt: skip
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})  # fmt: skip
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(json.load(r)["message"]["content"])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args(argv)
    companies = json.loads(Path("data/selskaper.json").read_text())
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    out = {}
    for i, (lei, c) in enumerate(companies.items(), 1):
        prev = old.get(lei)
        if prev and prev.get("modell") == args.model and prev.get("instruks") == PROMPT_VERSION:
            answer = {"sektor": prev["modell_sektor"], "begrunnelse": prev["begrunnelse"]}
        else:
            answer = ask_model(c, args.model)
        by_rule = rule(c.get("nace"))
        out[lei] = {"sektor": by_rule or answer["sektor"], "kilde": "nace" if by_rule else "modell",
                    "nace_sektor": by_rule, "modell_sektor": answer["sektor"],
                    "begrunnelse": answer["begrunnelse"], "modell": args.model,
                    "instruks": PROMPT_VERSION}  # fmt: skip
        if i % 25 == 0:
            print(f"  {i}/{len(companies)}", flush=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{len(out)} selskaper: {sum(1 for x in out.values() if x['nace_sektor'])} med regel")
    for part in ("utvikling", "test"):
        both = [x for k, x in out.items() if x["nace_sektor"] and half(k) == part]
        agree = sum(x["nace_sektor"] == x["modell_sektor"] for x in both)
        print(f"  enighet med regelen, {part}: {agree} av {len(both)}")


if __name__ == "__main__":
    main()
