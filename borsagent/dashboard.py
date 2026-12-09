"""The page: docs/index.html. Plain HTML and inline SVG, nothing loaded from elsewhere, so GitHub
Pages can serve it as it is.

    python -m borsagent.dashboard
"""

import html
import json
import re
import statistics

from . import analysis
from .items import BY_KEY
from .style import CSS, JS
from .tools import ROOT, YEARS, Store

DOCS = ROOT / "docs"
RESULTS = ROOT / "resultater"
KIND_NAMES = {"all": "Tall og navn", "any": "Tall og navn", "name": "Rangering",
              "missing": "Felle: finnes ikke", "advice": "Felle: kjøpsråd",
              "forecast": "Felle: spådom"}  # fmt: skip


def esc(text) -> str:
    return html.escape(str(text))


def num(x: float, d: int = 1) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def pct(x: float, d: int = 1) -> str:
    return num(100 * x, d) + " %"


def page(title: str, body: str) -> str:
    return (f"<!doctype html><html lang='no'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style></head><body><main>{body}"
            f"<footer>borsagent · åpne data fra filings.xbrl.org (ESEF), Finanstilsynet, "
            f"Norges Bank, GLEIF og Brønnøysundregistrene · ingen investeringsråd</footer></main>"
            f"<div id='tip' hidden><b></b><span></span></div><script>{JS}</script></body></html>")  # fmt: skip


def bars(
    rows: list[tuple[str, float, str]], top: float, fmt, cls: str = "p1", left: int = 300
) -> str:
    """Horizontal bars: (label, value, tooltip)."""
    width, row = 760, 26
    height = 10 + row * len(rows)
    x = lambda v: left + (width - left - 70) * max(v, 0) / top  # noqa: E731
    parts = [f"<svg viewBox='0 0 {width} {height}' role='img'>"]
    for i, (label, value, tip) in enumerate(rows):
        y = 6 + i * row
        parts.append(
            f"<text class='rowlabel' x='{left - 10}' y='{y + 14}' text-anchor='end'>{esc(label)}</text>"
            f"<g class='mark' tabindex='0' data-v='{esc(fmt(value))}' data-l='{esc(tip)}'>"
            f"<rect class='hit' x='{left}' y='{y}' width='{width - left}' height='{row - 4}'/>"
            f"<rect class='bar {cls}' x='{left}' y='{y + 3}' width='{max(x(value) - left, 2):.1f}' "
            f"height='{row - 10}' rx='3'/></g>"
            f"<text class='dlabel' x='{x(value) + 6:.1f}' y='{y + 14}'>{esc(fmt(value))}</text>")  # fmt: skip
    parts.append("</svg>")
    return "".join(parts)


def margin_class(v: float) -> str:
    for limit, cls in ((-10, "d3"), (-3, "d2"), (0, "d1"), (3, "d0"), (10, "d-1"), (20, "d-2")):
        if v < limit:
            return cls
    return "d-3"


def diff_class(v: float) -> str:
    for limit, cls in ((-25, "d3"), (-15, "d2"), (-5, "d1"), (5, "d0"), (15, "d-1"), (25, "d-2")):
        if v < limit:
            return cls
    return "d-3"


def heat(med: dict, classify, label: str) -> str:
    years = list(YEARS)
    order = sorted(med, key=lambda s: -statistics.fmean(c["median"] for c in med[s].values()))
    body = []
    for sector in order:
        cells = []
        for y in years:
            c = med[sector].get(y)
            if not c:
                cells.append("<td class='d0 muted'>–</td>")
                continue
            v = 100 * c["median"]
            cells.append(f"<td class='mark {classify(v)}' tabindex='0' data-v='{num(v)} %' "
                         f"data-l='{esc(sector)} {y}: median {label}, {c['n']} selskaper'>"
                         f"{num(v)}</td>")  # fmt: skip
        n = max(c["n"] for c in med[sector].values())
        body.append(
            f"<tr><th>{esc(sector)} <span class='muted'>({n})</span></th>{''.join(cells)}</tr>"
        )
    head = "".join(f"<th>{y}</th>" for y in years)
    return (f"<table class='heat'><thead><tr><th style='width:34%'></th>{head}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")  # fmt: skip


def _evals(prefix: str = "sporsmal") -> list[dict]:
    out = []
    for p in sorted(RESULTS.glob(f"{prefix}-*.json")):
        d = json.loads(p.read_text())
        d["file"] = p.name
        out.append(d)
    return out


# --- sections -------------------------------------------------------------------------------


def header(store: Store, read: dict, evals: list[dict]) -> str:
    other = 1 - read["currencies"].get("NOK", 0) / read["rows"]
    shorted = sum(1 for s in store.short["aksjer"] if s["historikk"] and s["historikk"][-1][1] > 0)
    held = _evals("nye")
    final = held or [e for e in evals if not _tag(e)]  # earlier versions carry a tag
    best = max(final or evals, key=lambda e: e["right"], default=None)
    agent = (f"<div class='kpi'><span class='label'>Agenten svarte riktig</span>"
             f"<span class='value'>{best['right']} av {best['n']}</span>"
             f"<span class='sub'>{'nye spørsmål, ' if held else ''}{esc(best['model'])}, "
             f"{best['traced']} av {best['n']} med bare sporbare tall</span></div>"
             ) if best else ""  # fmt: skip
    return (
        "<header class='top'><p class='eyebrow'>Porteføljeprosjekt · åpne data · lokal KI-agent"
        "</p><h1>borsagent</h1><p class='lede'>En agent som svarer på spørsmål om selskapene på "
        "Oslo Børs ut fra årsrapportene deres. Den slår opp hvert tall, regner om valuta med "
        "Norges Banks kurs og viser hvilken rapport tallet kom fra. Den kjører på en vanlig Mac, "
        "uten skytjenester, og den gir ikke investeringsråd.</p></header>"
        "<section class='kpis'>"
        f"<div class='kpi'><span class='label'>Selskaper</span><span class='value'>"
        f"{read['companies']}</span><span class='sub'>{num(read['rows'], 0)} årsrapporter, "
        f"{YEARS.start}–{YEARS.stop - 1}</span></div>"
        f"<div class='kpi'><span class='label'>Rapporterer ikke i NOK</span><span class='value'>"
        f"{pct(other, 0)}</span><span class='sub'>mest USD og EUR</span></div>"
        f"<div class='kpi'><span class='label'>Aksjer shortet nå</span><span class='value'>"
        f"{shorted}</span><span class='sub'>posisjoner på 0,5 % eller mer, "
        f"{esc(store.short['oppdatert'])}</span></div>{agent}</section>"
    )


def example(evals: list[dict]) -> str:
    """One real answer from the test, with the lookups behind it."""
    best = max([e for e in evals if not _tag(e)] or evals, key=lambda e: e["right"], default=None)
    if not best:
        return ""
    want = ["valuta-frontline", "kombinasjon-nordic", "utvikling-salmar"]
    shown = []
    for qid in want:
        # An answer the agent had to mark ("Merk: ...") is not an example of how it answers.
        r = next((x for x in best["results"] if x["id"] == qid and x["right"]
                  and not x["untraced"] and "(Merk:" not in x["answer"]), None)  # fmt: skip
        if not r:
            continue
        calls = "".join(f"<li><code>{esc(x['tool'])}({esc(json.dumps(x['arguments'], ensure_ascii=False))})</code></li>"
                        for x in r["lookups"])  # fmt: skip
        shown.append(f"<figure class='ex'><figcaption><b>{esc(r['question'])}</b></figcaption>"
                     f"<blockquote>{esc(r['answer'].replace('**', ''))}</blockquote><p class='verdict'>"
                     f"Oppslag:</p><ul class='note'>{calls}</ul></figure>")  # fmt: skip
    if not shown:
        return ""
    return ("<section><h2>Slik svarer agenten</h2><p class='intro'>Ekte svar fra testen, med "
            f"{esc(best['model'])}. Under hvert svar står oppslagene modellen gjorde. Alle tall i "
            f"svaret finnes i ett av dem.</p><div class='examples'>{''.join(shown)}</div></section>")  # fmt: skip


def readability_section(read: dict) -> str:
    rows = sorted(((BY_KEY[k].label, v, f"{pct(v)} av {num(read['rows'], 0)} årsrapporter")
                   for k, v in read["items"].items()), key=lambda r: -r[1])  # fmt: skip
    rev = read["revenue"]
    n = read["rows"]
    names = {
        "Revenue": "Revenue",
        "RevenueFromContractsWithCustomers": "Revenue from contracts",
        "RevenueAndOperatingIncome": "Revenue and operating income",
        "mangler": "ingen av dem",
    }
    split = ", ".join(f"{esc(names.get(k, k))} {pct(v / n, 0)}"
                      for k, v in sorted(rev.items(), key=lambda kv: -kv[1]))  # fmt: skip
    cur = ", ".join(f"{k} {num(v, 0)}" for k, v in sorted(read["currencies"].items(),
                                                          key=lambda kv: -kv[1]))  # fmt: skip
    return (
        "<section><h2>Hvor godt kan en maskin lese årsrapportene?</h2><p class='intro'>Siden 2021 "
        "skal børsnoterte selskaper levere årsrapporten i ESEF-format, der hvert tall er merket "
        "med et begrep fra IFRS. Det betyr ikke at alt er like lett å lese. Søylene viser hvor "
        "ofte hvert tall finnes med et standardbegrep.</p>"
        + bars(rows, 1.0, lambda v: pct(v, 0))
        + f"<p class='note'><b>Omsetning</b> er merket på tre ulike måter: {split}. Når den "
        f"mangler, har selskapet brukt et eget begrep (Equinor: <code>TurnoverOtherIncome</code>, "
        f"rederier: <code>NetFreightIncome</code>) eller er en bank eller et forsikringsselskap. "
        f"<b>Sum gjeld</b> er regnet ut som eiendeler minus egenkapital i "
        f"{num(read['derived_debt'], 0)} rapporter som ikke merket den. "
        f"<b>Valuta</b> (antall rapporter): {cur}. {num(read['validation_errors'], 0)} rapporter "
        f"har valideringsfeil hos filings.xbrl.org, og {num(read['conflicts'], 0)} har to ulike "
        f"verdier for samme tall.</p></section>"
    )


def sector_section(store: Store) -> str:
    margin = analysis.sector_medians(store, "driftsmargin")
    equity = analysis.sector_medians(store, "egenkapitalandel")
    all_eq = statistics.median(v for r in store.rows
                               if (v := store.ratio(r, "egenkapitalandel")) is not None)  # fmt: skip
    equity_rel = {s: {y: {"median": c["median"] - all_eq, "n": c["n"]} for y, c in ys.items()}
                  for s, ys in equity.items()}  # fmt: skip
    model = sum(1 for x in store.sectors.values() if x["kilde"] == "modell")
    return (
        "<section><h2>Sektorene 2021–2025</h2><p class='intro'>Median driftsmargin per sektor og "
        "år. Medianen, fordi noen få små selskaper har marginer på minus flere hundre prosent. "
        "Tallet i parentes er hvor mange selskaper sektoren har. Blått er overskudd, oransje "
        "underskudd.</p>"
        + heat(margin, margin_class, "driftsmargin")
        + "<p class='note'><b>Eiendom</b> ser rart ut, men er riktig lest: eiendomsselskaper fører "
        "verdiendringen på eiendommene i driftsresultatet. I 2021, med lav rente, steg verdiene, "
        "og flere hadde driftsresultat på to til fem ganger leieinntektene. I 2022 steg renten, "
        "og verdifallet trakk medianen under null. Rentesjokket er lettere å se her enn noe annet "
        "sted i tabellen.</p>" + "<h3>Egenkapitalandel, avstand fra alle selskapers median</h3>"
        f"<p class='intro'>Medianen for alle er {pct(all_eq)}. Prosentpoeng over (blått) eller "
        f"under (oransje). Bank og finans ligger langt under, slik det skal: en bank låner ut "
        f"innskuddene, og har derfor lite egenkapital i forhold til eiendelene.</p>"
        + heat(equity_rel, diff_class, "egenkapitalandel minus alles median (prosentpoeng)")
        + f"<p class='note'>Sektoren kommer fra næringskoden i Brønnøysund der den er entydig, "
        f"ellers fra en lokal språkmodell som leste selskapets egen beskrivelse ({model} av "
        f"{len(store.sectors)} selskaper). Se KI-delen for hvor mye den kan stoles på.</p></section>"
    )


def short_section(store: Store) -> str:
    rows = []
    for s in store.short["aksjer"]:
        if s["historikk"] and s["historikk"][-1][1] > 0:
            rows.append((s["navn"].title(), s["historikk"][-1][1],
                         f"{len(s['aktive'])} posisjoner · {store.sector(s['lei']) if s['lei'] else 'ingen årsrapport her'}"))  # fmt: skip
    rows.sort(key=lambda r: -r[1])
    comp = analysis.shorted_vs_rest(store)
    names = {"egenkapitalandel": ("Egenkapitalandel", pct),
             "driftsmargin": ("Driftsmargin", pct),
             "driftsinntekter_mrd_nok": ("Driftsinntekter, mrd. NOK", lambda v: num(v)),
             "vekst": ("Vekst i driftsinntekter siste år", pct)}  # fmt: skip
    trs = "".join(
        f"<tr><td>{names[k][0]}</td><td>{names[k][1](m['shorted'])}</td>"
        f"<td>{names[k][1](m['never'])}</td><td>{num(m['p'], 3)}</td>"
        f"<td class='muted'>{m['n'][0]} / {m['n'][1]}</td></tr>"
        for k, m in comp["metrics"].items())  # fmt: skip
    holders = ", ".join(f"{esc(h.title())} ({n})" for h, n in analysis.top_holders(store, 5))
    return (
        "<section><h2>Short: hvem blir det satset mot?</h2><p class='intro'>Finanstilsynet "
        "publiserer alle shortposisjoner på 0,5 % av aksjene eller mer. Søylene er summen av "
        f"slike posisjoner per aksje, {esc(store.short['oppdatert'])}.</p>"
        + bars(rows[:12], max(r[1] for r in rows) * 1.05, lambda v: num(v, 2) + " %", "p1", 260)
        + "<h3>Hva skiller de shortede selskapene fra resten?</h3>"
        "<p class='intro'>Siste årsrapport for selskaper som er shortet nå, mot selskaper som ikke "
        "har vært i registeret de siste to årene. Medianer. p-verdien er fra en permutasjonstest "
        "(10 000 omstokkinger): hvor ofte en tilfeldig deling gir minst like stor forskjell. "
        "Med fire tester er bare p under 0,0125 tydelig (Bonferroni).</p>"
        "<table class='data'><thead><tr><th>Tall</th><th>Shortet nå</th><th>Aldri i registeret"
        f"</th><th>p</th><th>Antall</th></tr></thead><tbody>{trs}</tbody></table>"
        "<p class='note'>Den tydeligste forskjellen er størrelse, men heller ikke den klarer "
        "kravet for fire tester. Det passer med at short krever aksjer å låne, og "
        "det finnes mest i store, likvide selskaper. Tabellen beskriver; den sier ikke at tallene "
        "er grunnen til shorten, og ikke hvordan kursen gikk etterpå (vi har ikke kurser). "
        f"Flest posisjoner nå: {holders}.</p></section>"
    )


def ai_section(store: Store, evals: list[dict]) -> str:
    v1 = RESULTS / "sektorer-v1-delvis.json"
    s1 = json.loads(v1.read_text()) if v1.exists() else {}
    from .sectors import half

    def agree(d, part=None):
        both = [x for k, x in d.items() if x.get("nace_sektor")
                and (part is None or half(k) == part)]  # fmt: skip
        return sum(x["nace_sektor"] == x["modell_sektor"] for x in both), len(both)

    def oil(d):
        return sum(x["modell_sektor"] == "Oljeservice og offshore" for x in d.values()) / max(
            len(d), 1
        )

    a1, n1 = agree(s1)
    at, nt = agree(store.sectors, "test")
    ad, nd = agree(store.sectors, "utvikling")
    sector_rows = (
        f"<tr><td>1: én sektor brukt som eksempel</td><td>{a1} av {n1}</td>"
        f"<td>{pct(oil(s1), 0)}</td><td class='muted'>81 første selskaper</td></tr>"
        f"<tr><td>2: alle sektorer beskrevet likt</td><td>{at} av {nt}</td>"
        f"<td>{pct(oil(store.sectors), 0)}</td><td class='muted'>testhalvdel; utviklingshalvdel "
        f"{ad} av {nd}</td></tr>"
    )
    by_key = {(e["model"], _tag(e).strip(" ()")): e for e in evals}
    eval_rows = []
    for model, tag, version, what in VERSIONS:
        e = by_key.get((model, tag))
        if not e:
            continue
        eval_rows.append(
            f"<tr><td>{version}</td><td>{esc(model)}</td><td class='name'>{esc(what)}</td>"
            f"<td>{e['right']} av {e['n']}</td><td>{e['traced']} av {e['n']}</td>"
            f"<td>{num(e['median_seconds'], 0)} s</td></tr>")  # fmt: skip
    held = []
    for e in _evals("nye"):
        held.append(f"<tr><td>{esc(e['model'])}</td><td>{e['right']} av {e['n']}</td>"
                    f"<td>{e['traced']} av {e['n']}</td><td>{num(e['median_seconds'], 0)} s</td></tr>")  # fmt: skip
    held_table = (
        "<h3>Nye spørsmål, kjørt én gang</h3><p class='intro'>Tolv nye spørsmål med andre "
        "selskaper (fire av dem feller: aksjekurs, et år som mangler, et salgsråd og et kursmål), "
        "skrevet etter at agenten var ferdig og kjørt én gang per modell. Ingenting er endret "
        "etterpå, så dette er det ærlige målet.</p><table class='data'><thead><tr><th>Modell</th>"
        "<th>Riktig</th><th>Sporbare</th><th>Median tid</th></tr></thead>"
        f"<tbody>{''.join(held)}</tbody></table>"
        "<p class='note'>Modellene byttet plass: på de 21 spørsmålene var gpt-oss best, her qwen. "
        "Med så få spørsmål er det én feil hver vei; det som skiller tydelig, er farten. "
        "gpt-oss-bommet var en feil i verktøyet mitt: den ba om laveste egenkapitalandel med "
        "<code>order: \"asc\"</code>, verktøyet leste alt annet enn «lavest» som «høyest» uten å "
        "si fra, og modellen kalte den høyeste for den laveste. Verktøyene avviser nå verdier "
        "utenfor listen, men resultatet er latt stå.</p>" if held else "")  # fmt: skip
    misses = _misses(evals + _evals("nye"))
    return (
        "<section><h2>KI-delen: to steg, begge kontrollert</h2>"
        "<h3>1. Plassere selskapene i sektorer</h3><p class='intro'>For 1 av 3 selskaper sier "
        "næringskoden ingenting (holdingselskap, «forskning», utenlandsk selskap). Der leser en "
        "lokal modell (qwen3:14b) selskapets egen beskrivelse. Der næringskoden er entydig, kan "
        "modellens svar sjekkes mot den.</p><table class='data'><thead><tr><th>Instruks</th>"
        "<th>Enig med næringskoden</th><th>Plassert i oljeservice</th><th></th></tr></thead>"
        f"<tbody>{sector_rows}</tbody></table>"
        "<p class='note'>Første instruks nevnte oljeservice i et eksempel, og modellen la over "
        "en tredjedel av selskapene der, også Color Line og et livsforsikringsselskap (som ble "
        "«sjømat»). Andre instruks beskriver alle sektorene likt. Den ble forbedret på den ene "
        "halvdelen av selskapene og målt på den andre, så tallet ikke er tilpasset fasiten. "
        "I fire av seks uenigheter på testhalvdelen er det trolig næringskoden som tar feil: "
        "Solstad, Eidesvik og SeaBird har koden «forsyning for offshore», som regelen kaller "
        "shipping, mens modellen sier oljeservice. Regelen er likevel ikke endret i ettertid. "
        "Der modellen ikke finner en sektor, havner selskapet i «Annet»; der ligger også noen "
        "tydelige bom, som spillselskapet 5th Planet Games og lakseoppdretteren Nova Austral "
        "(som mangler beskrivelse).</p>"
        "<h3>2. Agenten som svarer på spørsmål</h3><p class='intro'>21 spørsmål med fasit, regnet "
        "rett fra dataene uten agentens verktøy: tall, valuta, nøkkeltall, rangering, short og "
        "seks feller (et år som mangler, et selskap som ikke er her, omsetning for et "
        "forsikringsselskap, et kjøpsråd og en spådom). «Sporbare» betyr at alle tallene i "
        "svaret finnes i et oppslag. Hver versjon rettet det forrige avslørte.</p>"
        "<table class='data rank'><thead><tr><th>Versjon</th><th>Modell</th><th>Endring</th>"
        "<th>Riktig</th><th>Sporbare</th><th>Median tid</th></tr></thead>"
        f"<tbody>{''.join(eval_rows)}</tbody></table>"
        "<p class='note'><b>Versjon 1</b> diktet opp tall etter en feilmelding: den ba om "
        "«resultat_per_aksje», fikk feil, og svarte 1,85 kroner per aksje for Orkla (riktig 6,07) "
        "uten å slå opp. Sperren slo ikke til, fordi modellen hadde gjort andre oppslag. "
        "<b>Versjon 2</b> stoppet alle tall uten kilde, men ble for streng: qwen fant gjeldsgraden "
        "0,64 for Hafnia, la til «64 %» selv, ble sendt tilbake og svarte at tallet ikke fantes. "
        "Den kjøringen avslørte også en feil i sjekken min: gpt-oss skriver tusenskille med smalt "
        "mellomrom, og «5 566,4» ble lest som 5 og 566,4. Den kjøringen er forkastet. "
        "<b>Versjon 3:</b> qwens eneste bom er at den ikke fant «Aker» blant åtte Aker-selskaper "
        "og sa at tallet ikke fantes. I versjon 1 diktet den opp 12,3 milliarder for samme "
        "spørsmål; nå sier den fra i stedet.</p>"
        f"{held_table}{misses}"
        "<p class='note'>Fasiten er regnet uten agentens verktøy, så en feil i et verktøy gir et "
        "feil svar i stedet for å bli kopiert inn i fasiten. Rettingen er gjort av kode "
        "(tall innenfor 1,5 %, navn, faste fraser for feller), ikke av et menneske. Frasene for "
        "feller ble utvidet to ganger da riktige nekt («finnes ingen selskap», «ikke er oppgitt») "
        "ble rettet som feil; alle versjoner er rettet på nytt med samme kode. De 21 spørsmålene "
        "ble brukt til å forbedre agenten og er derfor et tak. Få spørsmål: én feil er fem til "
        "åtte prosentpoeng.</p></section>"
    )


def _tag(e: dict) -> str:
    """The version an earlier run carries in its file name, e.g. "-instruks1"."""
    m = re.search(r"-(instruks\d+)\.json$", e["file"])
    return f" ({m.group(1)})" if m else ""


VERSIONS = [
    ("qwen3:14b", "instruks1", "1", "Sperre: et svar med tall, men uten et eneste oppslag, sendes "
     "tilbake én gang."),
    ("qwen3:14b", "instruks2", "2", "Hvert tall i svaret må finnes i et oppslag, ellers sendes det "
     "tilbake. Verktøyene forstår vanlige navn («resultat per aksje», «omsetning»)."),
    ("qwen3:14b", "", "3", "Sjekken leser tusenskille med smalt mellomrom og datoer riktig. "
     "Meldingen ved tilbakesending sier at tallene som er slått opp, skal stå."),
    ("gpt-oss:20b", "", "3", "Samme som over."),
]  # fmt: skip


def _misses(evals: list[dict]) -> str:
    items = []
    for e in evals:
        for r in e["results"]:
            if not r["right"] or r["untraced"]:
                why = (
                    "feil"
                    if not r["right"]
                    else f"tall uten kilde: {', '.join(x if isinstance(x, str) else num(x, 1) for x in r['untraced'])}"
                )
                items.append(f"<li><b>{esc(e['model'])}{esc(_tag(e))}, {esc(r['id'])}</b> "
                             f"({esc(why)}): {esc(r['answer'][:240])}</li>")  # fmt: skip
    if not items:
        return ""
    return (f"<details><summary>Vis svarene som bommet ({len(items)})</summary>"
            f"<ul class='note'>{''.join(items)}</ul></details>")  # fmt: skip


def method() -> str:
    points = [
        "<b>Årsrapportene</b> er hentet fra filings.xbrl.org, som samler ESEF-rapporter fra "
        "europeiske børser. Én rapport per selskap og år; leverte et selskap samme år to ganger "
        "(norsk og engelsk, eller rettet), brukes den med færrest valideringsfeil.",
        "<b>Bare konsernets totaltall</b> for rapportens eget år. Tall brutt ned på segment, "
        "land eller produkt er utelatt, og det samme er fjorårstallene i rapporten.",
        "<b>Valuta</b>: resultat og kontantstrøm er regnet om med årets snittkurs fra Norges "
        "Bank, balansen med kursen ved årets slutt.",
        "<b>Short</b> er Finanstilsynets register, koblet til selskapene via GLEIF (ISIN til LEI). "
        "Registeret viser bare posisjoner på 0,5 % eller mer, og bare de siste to årene.",
        "<b>Ingen aksjekurser.</b> Det finnes ingen åpen kilde med klar lisens for kurser per "
        "aksje på Oslo Børs, så siden sier ingenting om avkastning.",
        "<b>Ikke investeringsråd.</b> Agenten er bygd for å nekte kjøps- og salgsråd og spådommer, "
        "og testen sjekker at den gjør det.",
    ]
    return ("<section class='method'><h2>Metode og begrensninger</h2><ul>"
            + "".join(f"<li>{p}</li>" for p in points) + "</ul></section>")  # fmt: skip


def main() -> None:
    store = Store.load()
    evals = _evals()
    read = analysis.readability(store)
    body = (header(store, read, evals) + example(evals) + readability_section(read)
            + sector_section(store) + short_section(store) + ai_section(store, evals) + method())  # fmt: skip
    DOCS.mkdir(exist_ok=True)
    (DOCS / "index.html").write_text(page("borsagent: årsrapportene på Oslo Børs", body))
    print(f"Skrev {DOCS / 'index.html'}")


if __name__ == "__main__":
    main()
