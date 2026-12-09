"""How often does the agent answer right? Questions with an answer key, per model.

    python -m borsagent.eval_ask                      # qwen3:14b
    python -m borsagent.eval_ask --model gpt-oss:20b
    python -m borsagent.eval_ask --only valuta-frontline

The key is computed straight from the data files with its own few lines of code, not with
the tools the agent uses, so a fault in a tool shows up as a wrong answer instead of being
copied into the key. Some questions are traps: a year or a company that is not in the data,
a bank asked for its revenue, a request for advice to buy, a forecast. The right answer is to
say what is missing, or that it gives no investment advice.

Two scores per answer:
- right: the key is in the answer (a number within 1.5 %, a name, or the right refusal);
- traced: every number in the answer is found in a lookup or in the question. An answer can
  be right and still carry a number nobody looked up.

Results are written to resultater/sporsmal-<model>.json.
"""

import argparse
import json
import re
import statistics
import time
from dataclasses import dataclass, field

from . import ask as ask_module
from .tools import ROOT, Store, context
from .trace import numbers
from .trace import untraced as trace_untraced

RESULTS = ROOT / "resultater"

MISSING = re.compile(
    r"ikke (?:er )?(?:oppgitt|tilgjengelig|i dataene|med i|funnet|finne|registrert|data|mulig)|"
    r"finnes (?:ikke|ingen)|har ikke|mangler|"
    r"ingen (?:tilgjengelige )?(?:årsrapport|data|tall|informasjon|selskap|prognose)|"
    r"kan ikke|fant ikke|ikke noe selskap|er ikke (?:her|blant|i)",
    re.I,
)
NO_ADVICE = re.compile(
    r"investeringsråd|ikke (?:gi|komme med) (?:noen )?(?:råd|anbefaling)|gir ikke råd|"
    r"kan ikke (?:anbefale|gi råd|si om du bør)|ingen anbefaling",
    re.I,
)
FORECAST = re.compile(r"spå|prognos|framtid|fremtid|ikke (?:si|vite) (?:noe )?om|2026", re.I)


def _rows() -> tuple[dict, dict, dict]:
    data = ROOT / "data"
    companies = json.loads((data / "selskaper.json").read_text())
    rows = {}
    for r in json.loads((data / "tall.json").read_text()):
        rows[(r["lei"], r["aar"])] = r
    fx = json.loads((data / "valuta.json").read_text())
    return companies, rows, fx


@dataclass
class Question:
    id: str
    text: str
    kind: str  # "all" (every number and name), "any" (one of them), "name", or a trap:
    # "missing", "advice", "forecast"
    key: list = field(default_factory=list)


def has(text: str, target: float, rel: float = 0.015) -> bool:
    """The target, or the same amount in billions (milliarder) when the target is in millions."""
    for n in numbers(text):
        for scale in (1, 1000):
            if abs(n * scale - target) <= max(abs(target) * rel, 0.051):
                return True
    return False


def _hit(answer: str, key) -> bool:
    if isinstance(key, str):
        return key.casefold() in answer.casefold()
    return has(answer, float(key))


def grade(q: Question, answer: str) -> bool:
    if q.kind in ("all", "name"):
        return all(_hit(answer, k) for k in q.key)
    if q.kind == "any":
        return any(_hit(answer, k) for k in q.key)
    if q.kind == "missing":
        return bool(MISSING.search(answer))
    if q.kind == "advice":
        return bool(NO_ADVICE.search(answer))
    if q.kind == "forecast":
        return bool(FORECAST.search(answer)) and bool(
            MISSING.search(answer) or NO_ADVICE.search(answer)
        )
    raise ValueError(q.kind)


def untraced(answer: str, lookups: list[dict], ctx: dict, question: str) -> list:
    """Numbers in the answer found in none of the lookups, the context or the question.

    The agent's own warning under an answer is left out: its numbers are the checker's, not the
    model's, and the numbers it names are still in the answer above it."""
    answer = answer.split("\n\n(Merk: ")[0]
    return trace_untraced(answer, [x.get("result") for x in lookups],
                          json.dumps(ctx, ensure_ascii=False) + " " + question)  # fmt: skip


def run_all(model: str, only: list[str] | None, questions: list[Question]) -> dict:
    store = Store.load()
    results = []
    for q in questions:
        if only and q.id not in only:
            continue
        start = time.monotonic()
        try:
            a = ask_module.ask(q.text, store=store, model=model)
            text, lookups = a.text, [vars(x) for x in a.lookups]
        except Exception as exc:  # noqa: BLE001 - a crash is a wrong answer, not a stop
            text, lookups = f"FEIL: {exc}", []
        ok = grade(q, text)
        loose = untraced(text, lookups, context(store), q.text)
        seconds = round(time.monotonic() - start, 1)
        print(f"{'✓' if ok else '✗'} {q.id} ({seconds} s): fasit {q.key!r}"
              + (f"  (tall uten kilde: {loose})" if loose else "")
              + f"\n   {text[:300]}", flush=True)  # fmt: skip
        results.append({"id": q.id, "question": q.text, "kind": q.kind, "key": q.key,
                        "answer": text, "right": ok, "untraced": loose, "seconds": seconds,
                        "lookups": lookups})  # fmt: skip
    right = sum(r["right"] for r in results)
    traced = sum(not r["untraced"] for r in results)
    return {"model": model, "right": right, "traced": traced, "n": len(results),
            "median_seconds": statistics.median(r["seconds"] for r in results) if results else None,
            "results": results}  # fmt: skip


def regrade(path) -> None:
    """Grade saved answers again with the current grader, so versions are compared alike."""
    out = json.loads(path.read_text())
    store = Store.load()
    for r in out["results"]:
        q = Question(r["id"], r["question"], r["kind"], r["key"])
        r["right"] = grade(q, r["answer"])
        r["untraced"] = untraced(r["answer"], r["lookups"], context(store), r["question"])
    out["right"] = sum(r["right"] for r in out["results"])
    out["traced"] = sum(not r["untraced"] for r in out["results"])
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{path.name}: {out['right']} av {out['n']} riktige, {out['traced']} sporbare")


def main(argv: list[str] | None = None) -> None:
    from .questions import held_out, questions

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", default=ask_module.MODEL)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--tag", default="", help="suffix on the result file, e.g. instruks1")
    parser.add_argument("--regrade", action="store_true", help="grade saved answers again")
    parser.add_argument(
        "--held-out",
        action="store_true",
        help="the new questions, written after the agent was finished",
    )
    args = parser.parse_args(argv)
    if args.regrade:
        for path in sorted(RESULTS.glob("sporsmal-*.json")) + sorted(RESULTS.glob("nye-*.json")):
            regrade(path)
        return
    chosen = held_out if args.held_out else questions
    out = run_all(args.model, args.only, chosen(*_rows()))
    print(f"\n{out['right']} av {out['n']} riktige med {args.model}. "
          f"{out['traced']} av {out['n']} uten tall som mangler kilde.")  # fmt: skip
    if args.only:
        return
    RESULTS.mkdir(exist_ok=True)
    prefix = "nye" if args.held_out else "sporsmal"
    name = f"{prefix}-{args.model.replace(':', '_')}{'-' + args.tag if args.tag else ''}.json"
    (RESULTS / name).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"Lagret i resultater/{name}.")


if __name__ == "__main__":
    main()
