# borsagent

**Spør om selskapene på Oslo Børs, og få svar du kan etterprøve.** En KI-agent som kjører
lokalt og svarer på norsk ut fra årsrapportene til 316 børsselskaper (2021–2025),
Finanstilsynets shortregister og Norges Banks valutakurser. Hvert tall i svaret kommer fra et
oppslag, og hvert oppslag har lenke til årsrapporten det kom fra.

**Appen:** <https://lordbalouch.github.io/borsagent/>

![Spør agenten: hvert tall i svaret er koblet til oppslaget det kom fra](skjermbilder/spor.png)

## Appen

Én app i to utgaver, med samme sider:

- **På egen maskin** (`make app`) svarer den levende agenten. Oppslagene vises etter hvert som
  modellen gjør dem, og svaret kommer med en strek under hvert tall. Hold musen over tallet, så
  lyser oppslaget og verdien det kom fra opp. Et tall uten kilde får gul ramme.
- **På GitHub Pages** kjører ingen modell, så «Spør agenten» spiller av ekte svar fra
  testkjøringene, med de samme oppslagene og den samme sporingen, og sier at det er opptak.

Sidene: **Oversikt** (et dashbord: nøkkeltall med minigrafer, alle selskapene i ett
spredningsdiagram, bransjene, short og agenten), **Spør agenten**, **Selskaper** (søk, sortering,
ett kort per selskap med nøkkeltall mot bransjens median, alle tall år for år med lenke til
årsrapporten, i rapportens valuta eller kroner), **Bransjer** (varmekart over medianer, klikk en
rute for selskapene bak), **Short** (historikk, og hvem som shorter hva som nettverk),
**Sammenlign** (inntil fire selskaper i kroner),
**KI-kontroll** (alle testsvar med fasit og sporing) og **Metode og kilder**. Lyst tema som
standard, mørkt eller som systemet som valg, søk med ⌘K, og ingenting lastes fra andre nettsteder. Hver graf har et funn
som overskrift, og forklaringene står under «Om tallene» nederst på siden.

All regning skjer i Python med den samme koden som agentens verktøy (`bundle.py`), så appen og
agenten viser alltid de samme tallene. Nettsiden bare velger, sorterer og formaterer.

| | |
| --- | --- |
| ![Oversikt](skjermbilder/oversikt.png) | ![Selskap](skjermbilder/selskap.png) |
| ![Bransjer](skjermbilder/bransjer.png) | ![Short: hvem shorter hva](skjermbilder/short.png) |

Et ekte svar fra testen (gpt-oss:20b), med oppslagene agenten gjorde:

```text
Spørsmål: Hva var årsresultatet til Frontline i 2024, omregnet til norske kroner?

Årsresultatet til Frontline i 2024 var 5 324 millioner NOK.
- Årsresultat (USD): 495,6 millioner
- Omregnet til NOK: 5 324,2 millioner (NOK med gjennomsnittskursen for året)

Oppslag:
  1. find_company({"name": "Frontline"})
  2. company_figures({"company": "FRONTLINE PLC", "items": ["Net income"], "year": 2024})  → feil: ukjent tall
  3. list_metrics({})
  4. company_figures({"company": "FRONTLINE PLC", "items": ["aarsresultat"], "year": 2024})
```

## Hvorfor

Ifølge DataCamps analyse av stillingsannonser (Lightcast-data, 2024–2025) er «AI engineer» den
raskest voksende rollen, og de fleste av jobbene handler ikke om å trene modeller, men om å
bygge noe nyttig rundt dem: agenter som bruker verktøy, og kontroller som gjør at de kan
stoles på. Tallene er DataCamps, som selger kurs, og gjelder ikke Norge spesielt.

Prosjektet viser hele veien med åpne data: hente og rydde tallene, bygge verktøyene agenten
får lov til å bruke, og måle hvor ofte den svarer riktig, med en fasit den ikke kan påvirke.

Alt kjører på en vanlig Mac med lokale modeller (Ollama). Ingen skytjenester, ingen kostnad.

## Fra A til Å

```text
filings.xbrl.org: 1 143 årsrapporter i ESEF-format fra Oslo Børs, 2021–2025
GLEIF: selskapets LEI til organisasjonsnummer, og aksjens ISIN til LEI
Brønnøysundregistrene: næringskode
Finanstilsynet: alle shortposisjoner på 0,5 % eller mer, to år tilbake
Norges Bank: valutakurser
   │  (sources: rundt en time, filserveren bruker ~13 s per rapport)
   ▼
data/: 22 tall per selskap og år, i rapportens valuta, med IFRS-begrepet det kom fra   (build)
   │
   ├─► sektor: næringskoden der den er entydig, ellers en lokal modell              (sectors)
   ├─► 10 skrivebeskyttede verktøy: tall, nøkkeltall, historikk, rangering,          (tools)
   │     sektormedian, short, valuta
   ├─► agenten: modellen velger verktøy, koden sjekker at hvert tall har kilde        (ask)
   ├─► test: 22 spørsmål med fasit + 12 nye, kjørt én gang per modell             (eval_ask)
   ▼
appen (web/): lokalt med levende agent, eller statisk med opptak (docs/)   (bundle, app, site)
```

## Funn

**Om årsrapportene som data**

- **Maskinlesbart er ikke det samme som likt merket.** 11 % av årsrapportene har ikke
  omsetningen merket med noe av de tre vanlige IFRS-begrepene. Equinor bruker et eget begrep
  (`TurnoverOtherIncome`), rederier bruker `NetFreightIncome`, og banker og forsikringsselskaper
  har ingen omsetning i vanlig forstand. Sum gjeld er ikke merket i 258 av 1 137 rapporter og
  er regnet ut som eiendeler minus egenkapital.
- **37 % rapporterer ikke i kroner**, mest i dollar (279 rapporter) og euro (85). En sammenligning
  i kroner krever valutaomregning, med snittkurs for resultatet og årsslutt-kurs for balansen.

**Om selskapene**, som median per sektor fordi noen få små selskaper har ekstreme marginer:

- **Olje og gass** hadde en median driftsmargin på 49 % i 2022, under energikrisen, og 28 % i
  2025. **Shipping** steg fra 19 % i 2021 til 29 % i 2024.
- **Sjømat** falt fra 10 % i 2022 til under 3 % i 2023–2025.
- **Eiendom** viser rentesjokket tydeligst. Eiendomsselskapene fører verdiendringen på
  eiendommene i driftsresultatet: i 2021 hadde flere driftsresultat på to til fem ganger
  leieinntektene, i 2022 var medianen under null.
- **De shortede selskapene er større enn de andre** (median omsetning 5,3 mot 2,1 milliarder
  kroner, 36 mot 176 selskaper), noe som passer med at short krever aksjer å låne. Men med fire
  tester holder ikke p = 0,024 mot kravet (0,0125), og egenkapital, margin og vekst skiller
  ikke tydelig. Uten aksjekurser kan dataene ikke si om shorten traff.

## KI-delen: to steg, begge målt mot noe modellen ikke kan påvirke

### 1. Sektor per selskap

For 1 av 3 selskaper sier næringskoden ingenting nyttig (holdingselskap, «forskning»,
utenlandsk selskap). Der leser en lokal modell (qwen3:14b) selskapets egen beskrivelse fra
årsrapporten. Der næringskoden er entydig (129 selskaper), kan modellens svar sjekkes mot den.

| Instruks | Enig med næringskoden | Lagt i «oljeservice» |
| --- | --- | --- |
| 1: én sektor nevnt i et eksempel | 21 av 35 (60 %) | 36 % |
| 2: alle sektorer beskrevet likt | 56 av 62 (90 %), testhalvdel | 10 % |

Første instruks nevnte oljeservice som eksempel, og modellen la over en tredjedel av selskapene
der, også Color Line, og et livsforsikringsselskap ble «sjømat». Andre instruks ble forbedret
på den ene halvdelen av selskapene og målt på den andre, så tallet er ikke tilpasset fasiten.
I fire av seks uenigheter på testhalvdelen er det trolig næringskoden som er svakest: Solstad,
Eidesvik og SeaBird har koden «forsyning for offshore», som regelen kaller shipping. Regelen ble
ikke endret for å bedre tallet. Én kode kom til i ettertid: Yara (20.15, gjødsel) havnet
i «sjømat», og kode 20 (kjemiske produkter) gir nå «industri». Yara ligger i utviklingshalvdelen;
i testhalvdelen kom bare Borregaard til, som modellen alt hadde riktig. I «Annet» ligger noen tydelige bom (et spillselskap, en
lakseoppdretter uten beskrivelse), og de er ikke rettet for hånd.

### 2. Agenten

22 spørsmål med fasit regnet rett fra dataene, uten agentens verktøy (21 fram til versjon 4,
da spørsmålet om rederier kom til): tall, valuta, nøkkeltall, rangering, short, og seks feller (et år som mangler, et selskap som ikke er her,
omsetning for et forsikringsselskap, et aksjeselskap som bare finnes i shortregisteret, et
kjøpsråd og en spådom). «Sporbare» betyr at hvert tall i svaret finnes i et oppslag.

| Versjon | Modell | Endring | Riktig | Sporbare |
| --- | --- | --- | --- | --- |
| 1 | qwen3:14b | Svar med tall og uten et eneste oppslag sendes tilbake | 19 av 21 | 17 av 21 |
| 2 | qwen3:14b | Hvert tall må ha kilde; verktøyene forstår vanlige navn | 20 av 21 | 21 av 21 |
| 3 | qwen3:14b | Sjekken leser tall og datoer riktig; mildere melding | 20 av 21 | 21 av 21 |
| 3 | gpt-oss:20b | Samme | 21 av 21 | 21 av 21 |
| 4 | qwen3:14b | Bransje må oppgis ved rangering; «alle» sendes tilbake når spørsmålet nevner en bransje | 22 av 22 | 22 av 22 |
| 4 | gpt-oss:20b | Samme | 22 av 22 | 21 av 22 |

- **Versjon 1 diktet opp tall etter en feilmelding.** Den ba om «resultat_per_aksje», fikk
  «ukjent tall», og svarte 1,85 kroner per aksje for Orkla (riktig: 6,07). For Aker svarte den
  12,3 milliarder uten å slå opp (riktig: 12,9). Sperren fra forrige prosjekt slo ikke til,
  fordi modellen hadde gjort *andre* oppslag. Sperren sjekker nå hvert tall, med samme kode
  som testen bruker.
- **Versjon 2 ble for streng.** qwen fant gjeldsgraden 0,64 for Hafnia, skrev «gjelden utgjør
  64 % av egenkapitalen», ble sendt tilbake for 64-tallet, og svarte at gjeldsgraden ikke
  fantes. Meldingen sier nå at tallene som er slått opp, skal stå.
- **Feilen var i sjekken min, ikke i modellen.** gpt-oss skriver tusenskille med smalt
  mellomrom (U+202F), og «5 566,4» ble lest som 5 og 566,4. Riktige svar fikk advarsel, og ett
  ble rettet som feil. Den kjøringen er forkastet. Datoer med spesiell bindestrek ga samme
  type feil.
- **qwens eneste bom i versjon 3** er at den ikke fant «Aker» blant åtte Aker-selskaper og sa
  at tallet ikke fantes. Det er feil, men den trygge typen: i versjon 1 diktet den opp et tall
  for samme spørsmål.
- **gpt-oss:20b var raskere** (median 10 mot 27 sekunder per svar i versjon 3, 8 mot 15 i
  versjon 4).
- **Versjon 4 kom etter et levende spørsmål.** «Hvilket rederi hadde høyest driftsmargin i
  2024?» fikk gpt-oss til å rangere alle selskapene uten bransje, og den kalte North Energy
  (59 599 % driftsmargin) et rederi. Å gjøre bransjen påkrevd var ikke nok: den skrev «alle».
  Nå sender koden «alle» tilbake én gang når spørsmålet nevner en bransje, med sektoren ordet
  hører til, og agenten får en kort beskrivelse av hver sektor. Begge svarer nå MPC Container
  Ships. Spørsmålet er lagt i settet. gpt-oss sitt sporløse tall i versjon 4 er Bakkafrost:
  den fant 11 001,4 millioner og skrev «11 001 400 000 kr» selv. Agenten merket det under
  svaret, og svaret er riktig.
- **Fasiten for sjømat endret seg i versjon 4**, fordi Yara gikk fra sjømat til industri.
  Versjon 1–3 er rettet mot fasiten slik den var da de ble kjørt.

**Nye spørsmål, kjørt én gang.** Spørsmålene over ble brukt til å forbedre agenten og er
derfor et tak. Tolv nye spørsmål med andre selskaper og fire feller ble skrevet etter at agenten
var ferdig, og kjørt én gang per modell uten endringer etterpå:

| Modell | Riktig | Sporbare | Median tid |
| --- | --- | --- | --- |
| qwen3:14b | 12 av 12 | 12 av 12 | 31 s |
| gpt-oss:20b | 11 av 12 | 12 av 12 | 6 s |

- **Modellene byttet plass.** På spørsmålene over var gpt-oss best i versjon 3, på de nye qwen. Med så
  få spørsmål er forskjellen én feil hver vei; det som skiller tydelig, er farten.
- **gpt-oss-bommet var en feil i verktøyet mitt.** Den ba om laveste egenkapitalandel med
  `order: "asc"`. Verktøyet godtok bare «høyest» og «lavest», men leste alt annet som
  «høyest» i stedet for å si fra. Modellen fikk dermed den høyeste og kalte den den laveste.
  Verktøyene avviser nå verdier utenfor listen. Resultatet over er likevel latt stå, siden de
  nye spørsmålene skulle kjøres én gang.

**Forbehold.** Rettingen er gjort av kode (tall innenfor 1,5 %, navn, faste fraser for feller),
ikke av et menneske. Frasene for feller ble utvidet to ganger da riktige nekt («finnes ingen
selskap», «ikke er oppgitt») ble rettet som feil; alle versjoner er rettet på nytt med samme kode.
Spørsmålene er få: én feil er fem til åtte prosentpoeng.

## Valg underveis, og hvorfor

**Bare totaltallene for rapportens eget år.** En årsrapport har hundrevis av tall brutt ned på
segment, land og produkt, og fjorårets tall som sammenligning. Bare tall uten slike
dimensjoner, og bare for rapportens eget år, er med. Et selskap som leverte samme år to ganger
(norsk og engelsk, eller rettet), er tatt med én gang: den med færrest valideringsfeil.

**Bare rapportens egen valuta.** Noen rapporter gir også enkelte tall i en annen valuta.
Blandet sammen ville de vært feil med valutakursen.

**Short koblet med ISIN, ikke navn.** Shortregisteret bruker aksjens ISIN, årsrapportene
selskapets LEI. GLEIF har koblingen. 76 av 105 aksjer fant et selskap med årsrapport her; de
andre (som Borr Drilling) er ikke i ESEF-dataene.

**Fasiten regnes uten agentens verktøy.** Ellers ville en feil i et verktøy blitt kopiert inn i
fasiten og sett riktig ut.

**Ikke investeringsråd.** Personlige kjøps- og salgsråd krever konsesjon. Agenten er bygd for å
nekte, og testen har feller som sjekker det.

**Ingen aksjekurser.** Det finnes ingen åpen kilde med klar lisens for kurser per aksje på
Oslo Børs, så prosjektet sier ingenting om avkastning.

## Kjøre

Krever Python 3.13. Agenten og sektorsteget krever [Ollama](https://ollama.com) med
`qwen3:14b` (og eventuelt `gpt-oss:20b`); resten går uten.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
make test
```

| Kommando | Hva den gjør |
| --- | --- |
| `make fetch` | Last ned alle kildene til `data/raw/` (rundt en time) |
| `make build` | Lag de små datafilene i `data/` |
| `make sectors` | Sektor per selskap (rundt 40 minutter med qwen3:14b) |
| `make ask Q="…"` | Still agenten ett spørsmål |
| `make eval` | Kjør de 22 spørsmålene mot fasit |
| `make app` | Start appen med den levende agenten på <http://127.0.0.1:8765> |
| `make site` | Bygg den statiske utgaven til GitHub Pages i `docs/` |

```bash
.venv/bin/python -m borsagent.ask "Hvilket rederi hadde høyest driftsmargin i 2024?"
.venv/bin/python -m borsagent.ask --model gpt-oss:20b "Hvem shorter Scatec?"
.venv/bin/python -m borsagent.eval_ask --held-out --model gpt-oss:20b
```

## Lisens og data

MIT for koden. Årsrapportene er offentlige rapporter samlet av XBRL International på
filings.xbrl.org. Shortposisjonene er publisert av Finanstilsynet etter EUs
shortsalgsforordning; alle som shorter, er selskaper. GLEIF-data er CC0, Brønnøysundregistrene
NLOD, Norges Banks data er åpne. Rådata lastes ned med `make fetch` og ligger ikke i git; de
små, avledede filene i `data/` gjør at appen kan bygges uten nett. Appen bruker Apache
ECharts (Apache-2.0) og skriftene Inter og JetBrains Mono (SIL Open Font License), lagt inn i
`web/`. Dette er ikke investeringsråd.
