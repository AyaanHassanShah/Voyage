"""The web server of the browser interface:  python voy.py --ui [--host H] [--port N]

PDF phase: all (a front end for Phases 2 to 7 and the Phase 3 toolkit).
Concept: none from the textbook; a small HTTP server from Python's standard library.

By default the server listens on 127.0.0.1, so nothing outside this computer can reach
it; `--host 0.0.0.0` makes it reachable from other machines (a deployed server), and the
port defaults to the PORT environment variable when that is set. Request bodies are
limited in size and programs run with a step limit either way. It
handles one request at a time (the compiler keeps one shared PLY parser). It
serves the page from `voyage/ui/static/` and three JSON endpoints:
  POST /compile  {source, input, regs, optimize, run} -> the object of export.py
  GET  /examples -> examples/*.voy and tests/programs/ok/*.voy with their .in files
  POST /grammar  {name or text, method, sentence} -> grammar_data.analyze_grammar
Programs run with a step limit, so a program that loops forever is stopped with a clear
message instead of hanging the server. Bad requests get a 400 answer with a reason.
"""

import io
import json
import socketserver
import sys
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Mapping

from voyage.diagnostics import EXIT_USAGE
from voyage.ui.export import ExportOptions, export_compilation
from voyage.ui.grammar_data import analyze_grammar

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_HOST = "127.0.0.1"   # --host: only this computer can reach the server
DEFAULT_PORT = 8000
UI_STEP_LIMIT = 2_000_000       # VM instructions; a few seconds of Python at most
MAX_BODY_BYTES = 1_000_000
DRAIN_LIMIT = 4 * MAX_BODY_BYTES   # at most this much of a too-large body is discarded
MIN_REGISTERS = 2
MAX_REGISTERS = 8
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "text/javascript; charset=utf-8"}


class RequestError(Exception):
    """A request the server refuses, with the HTTP status and a reason for the page."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def static_files() -> dict[str, Path]:
    """Only these files are served; nothing else on disk can be requested."""
    return {path.name: path for path in sorted(STATIC_DIR.iterdir())
            if path.suffix in CONTENT_TYPES}


def list_examples(root: Path = ROOT) -> list[dict]:
    """Every example program with its input file (empty when there is none)."""
    paths = sorted((root / "examples").glob("*.voy"))
    paths += sorted((root / "tests" / "programs" / "ok").glob("*.voy"))
    examples = []
    for path in paths:
        input_path = path.with_suffix(".in")
        input_text = input_path.read_text(encoding="utf-8") if input_path.exists() else ""
        examples.append({"name": path.relative_to(root).as_posix(),
                         "source": path.read_text(encoding="utf-8"), "input": input_text})
    return examples


def _string(body: dict, key: str, default: str | None) -> str | None:
    value = body.get(key, default)
    if value is not None and not isinstance(value, str):
        raise RequestError(400, f"'{key}' must be a string")
    return value


def _boolean(body: dict, key: str, default: bool) -> bool:
    value = body.get(key, default)
    if not isinstance(value, bool):
        raise RequestError(400, f"'{key}' must be true or false")
    return value


def handle_compile(body: dict) -> dict:
    source = _string(body, "source", "") or ""
    input_text = _string(body, "input", "") or ""
    registers = body.get("regs", 4)
    # bool is a subclass of int in Python, so rule it out explicitly.
    if not isinstance(registers, int) or isinstance(registers, bool) or \
            not MIN_REGISTERS <= registers <= MAX_REGISTERS:
        raise RequestError(400, f"'regs' must be a whole number from {MIN_REGISTERS} "
                                f"to {MAX_REGISTERS}")
    options = ExportOptions("prog.voy", registers, _boolean(body, "optimize", True),
                            _boolean(body, "run", True), UI_STEP_LIMIT)
    return export_compilation(source, io.StringIO(input_text), options)


def handle_grammar(body: dict) -> dict:
    name = _string(body, "name", None)
    text = _string(body, "text", None)
    method = _string(body, "method", "lalr") or "lalr"
    sentence = _string(body, "sentence", None)
    return analyze_grammar(name or None, text, method, sentence)


POST_ROUTES = {"/compile": handle_compile, "/grammar": handle_grammar}


class VoyageHandler(BaseHTTPRequestHandler):
    server_version = "VoyageUI/1.0"

    def log_message(self, format: str, *args: object) -> None:
        """Keep the terminal quiet; errors are printed by `do_POST` itself."""

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html")
        elif path.startswith("/static/") and path[len("/static/"):] in static_files():
            self._send_file(static_files()[path[len("/static/"):]])
        elif path == "/examples":
            self._send_json(200, {"examples": list_examples()})
        else:
            self._send_json(404, {"error": f"no page {path}"})

    def do_POST(self) -> None:
        try:
            # Read the body before any reply, even a refusal: Windows resets a
            # connection whose unread request data is still waiting when we answer.
            raw = self._read_body()
            handler = POST_ROUTES.get(self.path.split("?")[0])
            if handler is None:
                raise RequestError(404, f"no endpoint {self.path}")
            self._check_origin()
            self._send_json(200, handler(self._parse_json(raw)))
        except RequestError as error:
            self._send_json(error.status, {"error": error.message})
        except Exception:   # a compiler bug must not stop the server; show it instead
            traceback.print_exc()
            self._send_json(500, {"error": "internal error in the compiler; the traceback "
                                           "is printed in the terminal running --ui"})

    def _check_origin(self) -> None:
        """Another web site open in the browser must not use this server."""
        origin = self.headers.get("Origin")
        port = self.server.server_address[1]
        allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
        if origin is not None and origin not in allowed:
            raise RequestError(403, "requests are only accepted from the Voyage page")

    def _read_body(self) -> bytes:
        """The request body (Content-Length bytes). A body that is too large is still
        read and thrown away, up to DRAIN_LIMIT bytes, before the 413 answer."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise RequestError(400, "bad Content-Length") from None
        if length < 0:
            raise RequestError(400, "bad Content-Length")
        if length > MAX_BODY_BYTES:
            remaining = min(length, DRAIN_LIMIT)
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
            raise RequestError(413, f"the request is larger than {MAX_BODY_BYTES} bytes")
        return self.rfile.read(length)

    def _parse_json(self, raw: bytes) -> dict:
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RequestError(400, "the request body is not JSON") from None
        if not isinstance(body, dict):
            raise RequestError(400, "the request body must be a JSON object")
        return body

    def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        # One request per connection: the browser never waits on a half-read stream.
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, data: dict) -> None:
        text = json.dumps(data, ensure_ascii=False)
        self._send_bytes(status, "application/json; charset=utf-8", text.encode("utf-8"))

    def _send_file(self, path: Path) -> None:
        self._send_bytes(200, CONTENT_TYPES[path.suffix], path.read_bytes())


class LocalServer(HTTPServer):
    def server_bind(self) -> None:
        """HTTPServer looks up the host's full DNS name here, which can take seconds on
        Windows; the address itself serves as the name."""
        socketserver.TCPServer.server_bind(self)
        self.server_name = self.server_address[0]
        self.server_port = self.server_address[1]


def default_port(environ: Mapping[str, str]) -> int:
    """The port when --port is not given: the PORT environment variable (hosting
    platforms set it), else DEFAULT_PORT. A PORT that is not a whole number raises
    ValueError; voy.py reports it as a usage error."""
    value = environ.get("PORT", "").strip()
    return int(value) if value else DEFAULT_PORT


def make_server(port: int, host: str = DEFAULT_HOST) -> HTTPServer:
    """A server on `host` (port 0 picks a free port, as the tests do)."""
    return LocalServer((host, port), VoyageHandler)


def serve(port: int = DEFAULT_PORT, open_browser: bool = True, host: str = DEFAULT_HOST) -> int:
    """Run until Ctrl+C. Returns the exit code for voy.py. A browser is opened only for
    the local address: on any other host (a deployed server) there is no one to see it."""
    try:
        server = make_server(port, host)
    except OSError as error:
        print(f"voy: error: cannot listen on {host}:{port} ({error.strerror}); "
              f"try another port with --port", file=sys.stderr)
        return EXIT_USAGE
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"Voyage interface running at {url}  (press Ctrl+C to stop)", flush=True)
    if open_browser and host == DEFAULT_HOST:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
    finally:
        server.server_close()
    return 0
