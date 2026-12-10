"""The app on your own machine: the same pages as on GitHub Pages, plus the live agent.

    python -m borsagent.app            # opens http://127.0.0.1:8765 in the browser
    python -m borsagent.app --port 9000 --no-browser

Listens on 127.0.0.1 only. The agent runs on Ollama on this machine; nothing leaves it.
"""

import argparse
import json
import mimetypes
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import ask as agent
from .bundle import build
from .tools import ROOT, Store
from .trace import spans

WEB = ROOT / "web"
MODELS = ("qwen3:14b", "gpt-oss:20b")
MAX_QUESTION = 500
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/javascript", ".js")


class App:
    def __init__(self) -> None:
        self.store = Store.load()
        self.data = build(self.store)
        self.system = agent.system_prompt(self.store)
        self.busy = threading.Lock()  # one question at a time: the model uses the whole GPU

    def models(self) -> list[str]:
        try:
            with urllib.request.urlopen(agent.OLLAMA + "/api/tags", timeout=2) as r:
                have = {m["name"] for m in json.load(r).get("models", [])}
        except (OSError, ValueError):
            return []
        return [m for m in MODELS if m in have]


def handler(app: App, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "borsagent"

        def log_message(self, fmt, *args):  # quiet: one line per question is enough
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def _local(self) -> bool:
            # Another site's page in the same browser could otherwise reach this server, also
            # through a DNS name that points to 127.0.0.1.
            return self.headers.get("Host", "") in hosts

        def do_GET(self) -> None:
            if not self._local():
                return self._send(403, b"", "text/plain")
            path = urlsplit(self.path).path
            if path == "/api/status":
                return self._json(200, {"levende": True, "modeller": app.models()})
            if path.startswith("/data/") and path[6:] in app.data:
                return self._send(200, app.data[path[6:]], "application/json")
            file = (WEB / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_relative_to(WEB.resolve()) or not file.is_file():
                return self._send(404, b"Finnes ikke", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            self._send(200, file.read_bytes(), ctype)

        def do_POST(self) -> None:
            # A JSON body cannot be sent cross-site without a preflight, which this server
            # never answers; together with the Host check that keeps other pages out.
            if not self._local() or self.headers.get("Content-Type") != "application/json":
                return self._send(403, b"", "text/plain")
            if urlsplit(self.path).path != "/api/spor":
                return self._send(404, b"", "text/plain")
            try:
                length = min(int(self.headers.get("Content-Length", "0")), 10_000)
                body = json.loads(self.rfile.read(length) or b"{}")
                question = str(body.get("sporsmal", "")).strip()[:MAX_QUESTION]
                model = str(body.get("modell", agent.MODEL))
            except (ValueError, TypeError):
                return self._json(400, {"feil": "Ugyldig forespørsel."})
            if not question:
                return self._json(400, {"feil": "Skriv et spørsmål."})
            if model not in MODELS:
                return self._json(400, {"feil": f"Modellen må være en av {', '.join(MODELS)}."})
            if not app.busy.acquire(blocking=False):
                return self._json(409, {"feil": "Agenten svarer på et annet spørsmål. Vent litt."})
            try:
                self._stream(question, model)
            finally:
                app.busy.release()

        def _stream(self, question: str, model: str) -> None:
            """One JSON object per line as the agent works, then the answer."""
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()

            def say(event: dict) -> None:
                self.wfile.write(json.dumps(event, ensure_ascii=False).encode() + b"\n")
                self.wfile.flush()

            start = time.monotonic()
            print(f"[{model}] {question}")
            try:
                answer = agent.ask(question, app.store, model=model, on_event=say)
            except OSError as exc:
                say({"type": "feil", "tekst": f"Fikk ikke kontakt med Ollama: {exc}"})
                return
            body = answer.text.split("\n\n(Merk: ")[0]
            results = [x.result for x in answer.lookups]
            say({"type": "svar", "tekst": answer.text, "modell": model,
                 "sekunder": round(time.monotonic() - start, 1),
                 "spor": spans(body, results, app.system + " " + question)})  # fmt: skip
            self.close_connection = True

    return Handler


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Start borsagent-appen lokalt.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    app = App()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(app, args.port))
    url = f"http://127.0.0.1:{args.port}/"
    found = app.models()
    print(f"borsagent kjører på {url}  (Ctrl+C stopper)")
    print("Modeller i Ollama: " + (", ".join(found) if found else
                                   "ingen funnet; agenten virker ikke før Ollama kjører"))  # fmt: skip
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStoppet.")


if __name__ == "__main__":
    main()
