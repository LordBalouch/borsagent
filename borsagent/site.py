"""The app for GitHub Pages: web/ and the data, written to docs/.

    python -m borsagent.site

On Pages there is no model, so the "Spør agenten" page plays back real recorded answers from
the test runs instead, and says so.
"""

import shutil

from .bundle import build
from .tools import ROOT

DOCS = ROOT / "docs"
WEB = ROOT / "web"


def main() -> None:
    if DOCS.exists():
        shutil.rmtree(DOCS)
    shutil.copytree(WEB, DOCS)
    (DOCS / "data").mkdir()
    for name, body in build().items():
        (DOCS / "data" / name).write_bytes(body)
    (DOCS / ".nojekyll").write_text("")
    print(f"Skrev {DOCS}")


if __name__ == "__main__":
    main()
