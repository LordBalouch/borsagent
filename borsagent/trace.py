"""Reading numbers in Norwegian text, and finding the ones no lookup can account for.

Used twice: by the agent before it answers (a number without a source is sent back), and by
the test, which counts answers that still carry one.
"""

import json
import re

# Thousands may be separated by a space, a no-break space, a narrow no-break space (gpt-oss
# writes "5\u202f566,4") or a dot. Missing the narrow one once split 5 566,4 into 5 and 566,4.
_SEP = " \u00a0\u202f\u2009."
_NUM = re.compile(rf"-?\d{{1,3}}(?:[{_SEP}]\d{{3}})+(?:,\d+)?|-?\d+(?:[.,]\d+)?")


def numbers(text: str) -> list[float]:
    """Numbers as a Norwegian writes them: 1 234,5 or 1.234,5 or 12,3 or 12.3."""
    out = []
    for raw in _NUM.findall(text.replace("−", "-")):
        s = re.sub(r"[ \u00a0\u202f\u2009]", "", raw)
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1 or re.fullmatch(r"-?\d{1,3}\.\d{3}", s):
            s = s.replace(".", "")
        try:
            out.append(float(s))
        except ValueError:
            continue
    return out


_DATE = re.compile(r"(\d{4})[-\u2010\u2011\u2013](\d{2})[-\u2010\u2011\u2013](\d{2})")


def untraced(answer: str, results: list, extra: str = "") -> list:
    """Numbers and dates in the answer found in none of the results (or the extra text: the
    question and what the model was told). Years and small whole numbers ("to selskaper") pass.
    A number may be rounded, or given in billions where the lookup has millions.

    Dates are checked whole: gpt-oss once wrote 2026-12-04 for a short position dated
    2026-12-07. Read as numbers, a date is three small numbers that always pass.
    """
    source = json.dumps(results, ensure_ascii=False) + " " + extra
    loose: list = [d for d in ("-".join(m) for m in _DATE.findall(answer)) if d not in source]
    known = numbers(_DATE.sub(" ", source))
    for n in numbers(_DATE.sub(" ", answer)):
        if _free(n) or any(_close(n, k) for k in known):
            continue
        loose.append(n)
    return loose


def _free(n: float) -> bool:
    """A year, or a small whole number ("to selskaper"): needs no source."""
    return n == int(n) and (1990 <= n <= 2030 or abs(n) <= 10)


def _close(n: float, k: float) -> bool:
    """The same number, rounded, or in billions where the lookup has millions."""
    return abs(n - k) <= max(abs(k) * 0.006, 0.051) or abs(n * 1000 - k) <= abs(k) * 0.006


def _leaves(obj, path: str = ""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _leaves(v, f"{path}[{i}]")
    elif obj is not None and not isinstance(obj, bool):
        yield path, obj


def spans(answer: str, results: list, extra: str = "") -> list[dict]:
    """Where each number and date in the answer comes from, for the page.

    One entry per number: its place in the answer (start, end), a status and the values in the
    lookups it matches, as (lookup number, path). Status: "kilde" (found in a lookup), "fri"
    (a year or a small whole number), "spørsmål" (only in the question or the instructions) or
    "ukjent". The rules are those of `untraced`: a number is "ukjent" exactly when untraced
    lists it.
    """
    leaves = []  # (lookup, path, numbers, text)
    for i, result in enumerate(results):
        for path, value in _leaves(result):
            if isinstance(value, (int, float)):
                leaves.append((i, path, [float(value)], ""))
            else:
                text = str(value)
                leaves.append((i, path, numbers(_DATE.sub(" ", text)), text))
    extra_known = numbers(_DATE.sub(" ", extra))
    out = []
    for m in _DATE.finditer(answer):
        date = "-".join(m.groups())
        hits = [[i, path] for i, path, _, text in leaves if date in text]
        status = "kilde" if hits else ("spørsmål" if date in extra else "ukjent")
        out.append({"start": m.start(), "end": m.end(), "status": status, "treff": hits})
    # Blank the dates out but keep every other character where it is.
    masked = _DATE.sub(lambda m: " " * len(m.group()), answer.replace("−", "-"))
    for m in _NUM.finditer(masked):
        found = numbers(m.group())
        if not found:
            continue
        n = found[0]
        hits = [[i, path] for i, path, nums, _ in leaves if any(_close(n, k) for k in nums)]
        if _free(n):
            status = "fri"
        elif hits:
            status = "kilde"
        elif any(_close(n, k) for k in extra_known):
            status = "spørsmål"
        else:
            status = "ukjent"
        out.append({"start": m.start(), "end": m.end(), "status": status, "treff": hits})
    return sorted(out, key=lambda s: s["start"])
