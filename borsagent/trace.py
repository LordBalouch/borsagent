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
        if 1990 <= n <= 2030 and n == int(n):
            continue
        if abs(n) <= 10 and n == int(n):
            continue
        if any(abs(n - k) <= max(abs(k) * 0.006, 0.051) or abs(n * 1000 - k) <= abs(k) * 0.006
               for k in known):  # fmt: skip
            continue
        loose.append(n)
    return loose
