"""The app: the data it is given, where each number in an answer comes from, and that the local
server only answers this machine."""

import http.client
import json
import threading
from http.server import ThreadingHTTPServer

import pytest

from borsagent import bundle
from borsagent.app import App, handler
from borsagent.tools import Store
from borsagent.trace import spans, untraced


def test_spans_say_where_each_number_is_from():
    answer = "Inntektene var 5 566,4 millioner i 2024, per 2026-12-07, og 12,3 % av 2 selskaper."
    results = [{"tall": {"mill_nok": 5566.4}}, {"dato": "2026-12-07"}]
    got = {answer[s["start"] : s["end"]]: s for s in spans(answer, results, "spørsmålet")}
    assert got["5 566,4"]["status"] == "kilde"
    assert got["5 566,4"]["treff"] == [[0, "tall.mill_nok"]]
    assert got["2026-12-07"]["treff"] == [[1, "dato"]]
    assert got["2024"]["status"] == "fri" and got["2"]["status"] == "fri"
    assert got["12,3"]["status"] == "ukjent"


def test_spans_and_untraced_agree():
    answer = "Driftsmarginen var 64 % (gjeldsgrad 0,64) og 1,85 kroner per aksje."
    results = [{"gjeldsgrad": 0.64}]
    loose = untraced(answer, results, "Hva var gjeldsgraden?")
    marked = [s for s in spans(answer, results, "Hva var gjeldsgraden?") if s["status"] == "ukjent"]
    assert len(loose) == len(marked) == 2


@pytest.fixture(scope="module")
def built():
    store = Store.load()
    return store, {k: json.loads(v) for k, v in bundle.build(store).items()}


def test_bundle_uses_the_tools_numbers(built):
    store, data = built
    assert set(data) == {"meta.json", "selskaper.json", "bransjer.json", "short.json", "ki.json"}
    row = store.rows[0]
    company = next(c for c in data["selskaper.json"] if c["id"] == row["lei"])
    year = company["år"][str(row["aar"])]
    for key in ("egenkapitalandel", "driftsmargin"):
        expected = store.ratio(row, key)
        assert year["nokkeltall"][key] == (None if expected is None else round(expected, 4))
    # Every recorded answer comes with its number sources.
    assert all("spor" in s for r in data["ki.json"]["kjoringer"] for s in r["svar"])


def test_derived_debt_is_not_counted_as_tagged(built):
    store, data = built
    read = data["meta.json"]["lesbarhet"]
    assert read["items"]["gjeld"] == pytest.approx(
        1 - read["derived_debt"] / read["rows"], abs=1e-3
    )


def test_trends_agree_with_the_rest(built):
    store, data = built
    m = data["meta.json"]
    tr = m["trender"]
    # The weekly short count ends on the same number as "shorted now".
    assert tr["shortet"][-1] == [m["short_oppdatert"], m["shortet_naa"]]
    assert sum(y["rapporter"] for y in tr["år"].values()) == m["rapporter"]
    assert 0 < tr["stjerner"]["n"] <= m["selskaper"]


@pytest.fixture(scope="module")
def server():
    app = App()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), None)
    srv.RequestHandlerClass = handler(app, srv.server_port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_port
    srv.shutdown()


def _req(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(method, path, body=body, headers={"Host": f"127.0.0.1:{port}", **(headers or {})})
    r = conn.getresponse()
    return r.status, r.read()


def test_server_serves_page_and_data(server):
    assert _req(server, "GET", "/")[0] == 200
    status, body = _req(server, "GET", "/data/meta.json")
    assert status == 200 and json.loads(body)["selskaper"] > 0


def test_server_keeps_to_its_folder(server):
    assert _req(server, "GET", "/../pyproject.toml")[0] == 404
    assert _req(server, "GET", "/%2e%2e/pyproject.toml")[0] == 404


def test_server_answers_only_this_machine(server):
    assert _req(server, "GET", "/", headers={"Host": "evil.example"})[0] == 403
    ask = json.dumps({"sporsmal": "Hei", "modell": "qwen3:14b"})
    # A plain form post (what another site could send without asking) is refused.
    assert _req(server, "POST", "/api/spor", ask, {"Content-Type": "text/plain"})[0] == 403
    bad = json.dumps({"sporsmal": "Hei", "modell": "noe-annet"})
    assert _req(server, "POST", "/api/spor", bad, {"Content-Type": "application/json"})[0] == 400
