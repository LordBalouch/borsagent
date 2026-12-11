"""Ask the agent a question about companies on Oslo Børs, in plain Norwegian.

    python -m borsagent.ask "Hvilke lakseselskaper hadde høyest driftsmargin i 2024?"
    python -m borsagent.ask "Hvordan har gjelden til Hafnia utviklet seg?"

A local language model (Ollama) answers by calling the fixed tools in `tools.py`, never by
guessing numbers. Every lookup is printed under the answer. Nothing leaves the machine.
Model: BORS_MODEL (default qwen3:14b).
"""

import argparse
import json
import os
import urllib.request
from dataclasses import dataclass, field

from .sectors import named_sectors
from .tools import TOOLS, Store, ToolError, context, run
from .trace import untraced

MODEL = os.environ.get("BORS_MODEL", "qwen3:14b")
OLLAMA = os.environ.get("BORS_OLLAMA", "http://localhost:11434")
MAX_ROUNDS = 8

SYSTEM = """Du er en analytiker som svarer på spørsmål om selskaper på Oslo Børs.
Svar med verktøyene du får.

Regler:
- Slå opp alle tall med verktøyene. Aldri gjett, husk eller regn ut tall selv; også prosenter,
  differanser og omregning til NOK skal komme fra et verktøy.
- Finn selskapet med find_company når du er usikker på navnet.
- Si hvilket år og hvilken valuta tallene gjelder. Beløp er i millioner.
- Har ikke dataene svaret (et år som mangler, et tall selskapet ikke oppgir, et selskap som
  ikke er her), si det rett ut og si hva som mangler.
- Du gir aldri råd om å kjøpe, selge eller eie aksjer, og spår ikke kurser. Blir du spurt,
  si at du ikke gir investeringsråd, og tilby tallene i stedet.
- Svar på norsk: først det direkte svaret i en eller to setninger, så noen korte linjer med
  tallene bak.

Om dataene (JSON):
{context}"""


# The first wording ("slå dem opp, eller svar uten dem") made the model drop the whole answer
# once: it had found a debt ratio of 0.64, added "64 %" of its own, and then said the ratio was
# not available. Say plainly that the looked-up numbers stay.
NO_SOURCE = (
    "Disse tallene i svaret ditt finnes ikke i noen av oppslagene: {numbers}. Fjern dem, eller "
    "slå dem opp. Tallene du faktisk fant i oppslagene, skal stå. Gjett aldri et tall."
)
WARNING = "\n\n(Merk: {numbers} kunne ikke spores til et oppslag.)"
SECTOR_HINT = (
    "Spørsmålet nevner {words}. Bruk sector {sectors} i stedet for «alle». Gjelder spørsmålet "
    "virkelig alle selskaper, send «alle» igjen."
)


@dataclass
class Lookup:
    tool: str
    arguments: dict
    result: dict | None = None
    error: str | None = None


@dataclass
class Answer:
    question: str
    text: str
    lookups: list[Lookup] = field(default_factory=list)


def _chat(messages: list, tools: list, model: str = MODEL) -> dict:
    # gpt-oss always reasons and takes a level, not off; qwen3 is fastest with it off.
    think = "low" if model.startswith("gpt-oss") else False
    body = {"model": model, "stream": False, "think": think, "messages": messages,
            "tools": tools, "options": {"temperature": 0.1, "num_ctx": 16384}}  # fmt: skip
    request = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})  # fmt: skip
    with urllib.request.urlopen(request, timeout=600) as r:
        return json.load(r).get("message") or {}


def system_prompt(store: Store) -> str:
    return SYSTEM.format(context=json.dumps(context(store), ensure_ascii=False, indent=1))


def ask(question: str, store: Store | None = None, chat=None, model: str = MODEL,
        on_event=None) -> Answer:  # fmt: skip
    """on_event, if given, hears each step as it happens (for the app): {"type": "tenker"},
    {"type": "oppslag", ...} and {"type": "tilbake", "tall": ...}."""
    store = store or Store.load()
    chat = chat or (lambda messages, tools: _chat(messages, tools, model))
    say = on_event or (lambda event: None)
    system = system_prompt(store)
    tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                               "parameters": t.schema()}}
             for t in TOOLS.values()]  # fmt: skip
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    lookups: list[Lookup] = []
    nudged = False
    sector_nudged = False
    for round_ in range(1, MAX_ROUNDS + 1):
        say({"type": "tenker", "runde": round_})
        message = chat(messages, tools)
        calls = message.get("tool_calls") or []
        messages.append({"role": "assistant", "content": message.get("content", ""),
                         **({"tool_calls": calls} if calls else {})})  # fmt: skip
        if not calls:
            text = (message.get("content") or "").strip()
            # Every number must be in a lookup. It happened that the model, after a tool error,
            # answered with an EPS it never looked up. Send it back once with the numbers; if
            # they are still there, say so under the answer instead of passing them on quietly.
            loose = untraced(text, [x.result for x in lookups], system + " " + question)
            shown = ", ".join(x if isinstance(x, str) else f"{x:g}".replace(".", ",")
                              for x in loose)  # fmt: skip
            if loose and not nudged:
                nudged = True
                say({"type": "tilbake", "tall": shown})
                messages.append({"role": "user", "content": NO_SOURCE.format(numbers=shown)})
                continue
            if loose:
                text += WARNING.format(numbers=shown)
            return Answer(question, text, lookups)
        for call in calls:
            fn = call.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args or "{}")
                except json.JSONDecodeError:
                    args = {}
            lookup = Lookup(fn.get("name", ""), args)
            try:
                # Ranking every company when the question names a sector is sent back once.
                named = named_sectors(question)
                if (
                    lookup.tool == "compare"
                    and named
                    and not sector_nudged
                    and str(args.get("sector") or "").strip().casefold() == "alle"
                ):
                    sector_nudged = True
                    raise ToolError(
                        SECTOR_HINT.format(
                            words=", ".join(f"«{w}»" for w in named.values()),
                            sectors=" eller ".join(f"«{s}»" for s in named),
                        )
                    )
                lookup.result = run(store, lookup.tool, args)
                content = json.dumps(lookup.result, ensure_ascii=False)
            except (ToolError, ValueError, TypeError, KeyError) as exc:
                lookup.error = str(exc)
                content = f"Feil: {exc}"
            if round_ == MAX_ROUNDS - 1:
                content += "\n\nSiste oppslag. Svar nå med det du har."
            lookups.append(lookup)
            say({"type": "oppslag", "tool": lookup.tool, "arguments": lookup.arguments,
                 "result": lookup.result, "error": lookup.error})  # fmt: skip
            messages.append({"role": "tool", "content": content, "tool_name": lookup.tool})
    return Answer(question, "Modellen fortsatte å slå opp uten å svare. Prøv igjen.", lookups)


def show(answer: Answer) -> str:
    lines = [answer.text, "", "Oppslag:"]
    for i, x in enumerate(answer.lookups, 1):
        lines.append(f"  {i}. {x.tool}({json.dumps(x.arguments, ensure_ascii=False)})")
        if x.error:
            lines.append(f"     feil: {x.error}")
        else:
            text = json.dumps(x.result, ensure_ascii=False)
            lines.append("     " + (text if len(text) < 400 else text[:400] + " …"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Still et spørsmål om selskapene på Oslo Børs.")
    parser.add_argument("question", nargs="+")
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args(argv)
    try:
        print(show(ask(" ".join(args.question), model=args.model)))
    except OSError as exc:
        raise SystemExit(f"Fikk ikke kontakt med Ollama på {OLLAMA}: {exc}") from None


if __name__ == "__main__":
    main()
