"""The offline demo: a page in the browser that this computer serves only for
itself. It has the same page as the online demo, but the Python program does
the work, so a text can have any length.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import signal
import socket
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import islice
from urllib.parse import parse_qs, quote, urlsplit

from . import files
from .masker import TYPES, Masker

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "page")
KINDS = {".html": "text/html", ".css": "text/css", ".js": "text/javascript",
         ".svg": "image/svg+xml"}
CONFIG = """// Written by `yanma demo`.
export const MODE = "local";
export const VERSION = %s;
"""
WORDS = 2000                # a text up to this length also shows its words
SHOWN = 200                 # lines of a file that the page shows


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"   # Windows: two programs, one port

    def __init__(self, port, workers, options):
        super().__init__(("127.0.0.1", port), Handler)
        self.masker = Masker(**options)
        self.options, self.workers = options, workers
        self.lock = threading.Lock()        # MeCab reads one text at a time
        self.folder = tempfile.TemporaryDirectory(prefix="yanma-")
        self.results = {}                   # id: (path, name for the user)
        self.address = "http://127.0.0.1:%d/" % self.server_port
        self.names = {"127.0.0.1:%d" % self.server_port,
                      "localhost:%d" % self.server_port}

    def server_close(self):
        super().server_close()
        self.folder.cleanup()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "yanma", ""

    def log_message(self, *_):
        pass

    def allowed(self):
        """Other pages in the browser must not reach this server."""
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in self.server.names and (
                origin is None or urlsplit(origin).netloc
                in self.server.names):
            return True
        self.close_connection = True
        self.answer(403, b"forbidden", "text/plain")
        return False

    def answer(self, code, data, kind, more=()):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in more:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return
        path = urlsplit(self.path).path
        if path.startswith("/api/result/"):
            self.send_result(path.rsplit("/", 1)[1])
            return
        name = path.lstrip("/") or "index.html"
        if name == "config.js":
            from . import __version__
            self.answer(200, (CONFIG % json.dumps(__version__)).encode(),
                        KINDS[".js"])
            return
        kind = KINDS.get(os.path.splitext(name)[1])
        full = os.path.join(PAGE, name)
        if kind and re.fullmatch(r"[a-z]+\.[a-z]+", name) and \
                os.path.isfile(full):
            with open(full, "rb") as f:
                self.answer(200, f.read(), kind)
        else:
            self.answer(404, b"not found", "text/plain")

    def do_POST(self):
        if not self.allowed():
            return
        url = urlsplit(self.path)
        size = int(self.headers.get("Content-Length") or 0)
        try:
            if url.path == "/api/text":
                text = json.loads(self.rfile.read(size))["text"]
                self.answer(200, json.dumps(self.text(text)).encode(),
                            "application/json")
            elif url.path == "/api/file":
                self.file(size, parse_qs(url.query))
            else:
                self.close_connection = True
                self.answer(404, b"not found", "text/plain")
        except (BrokenPipeError, ConnectionError):
            self.close_connection = True

    def text(self, text):
        masker = self.server.masker
        with self.server.lock:
            spans = masker.spans(text)
            words = masker.words(text) if len(text) <= WORDS else None
        return {"spans": spans, "words": words}

    # ---------------------------------------------------------------------
    # A file: the answer has one line of JSON for each step of the work, and
    # the last line describes the result
    # ---------------------------------------------------------------------

    def line(self, value):
        data = json.dumps(value).encode() + b"\n"
        self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
        self.wfile.flush()

    def file(self, size, query):
        name = os.path.basename((query.get("name") or ["text.txt"])[0]
                                .replace("\\", "/"))
        keep = [x for x in (query.get("keep") or [""])[0].split(",")
                if x in TYPES]
        end = next((x for x in (".gz", ".bz2", ".xz") if name.endswith(x)),
                   "")
        number = secrets.token_urlsafe(16)
        path = os.path.join(self.server.folder.name, number)
        with open(path + ".in" + end, "wb") as f:
            left = size
            while left:
                buf = self.rfile.read(min(left, 1 << 20))
                if not buf:
                    raise ConnectionError("the file is not complete")
                f.write(buf)
                left -= len(buf)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        options = dict(self.server.options)
        options["keep"] = sorted({*options.get("keep", ()), *keep})
        try:
            with self.server.lock:
                report = files.mask_file(
                    path + ".in" + end, path + ".out" + end,
                    passages=path + ".tsv", workers=self.server.workers,
                    progress=lambda read, c: self.line(
                        {"read": read, "size": None if end else size,
                         "lines": c["lines"]}), **options)
            self.server.results[number] = path + ".out" + end, _masked(name)
            self.line({"id": number, "name": _masked(name),
                       "counts": report["counts"],
                       "seconds": report["seconds"],
                       "lines": _first_lines(path + ".in" + end,
                                             path + ".tsv")})
        except (OSError, ValueError, RuntimeError, EOFError) as e:
            self.line({"error": str(e)})
        finally:
            for x in (path + ".in" + end, path + ".tsv"):
                if os.path.exists(x):
                    os.remove(x)
        self.wfile.write(b"0\r\n\r\n")

    def send_result(self, number):
        path, name = self.server.results.get(number, (None, None))
        if path is None:
            self.answer(404, b"not found", "text/plain")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(os.path.getsize(path)))
        self.send_header("Content-Disposition",
                         "attachment; filename*=UTF-8''" + quote(name))
        self.end_headers()
        with open(path, "rb") as f:
            for buf in iter(lambda: f.read(1 << 20), b""):
                self.wfile.write(buf)


def _masked(name):
    """blog.txt.gz becomes blog.masked.txt.gz."""
    base, dot, end = name.partition(".")
    return (base or "text") + ".masked" + dot + end


def _first_lines(path, table):
    """The first lines of a file, each with its passages."""
    with files.open_input(path) as f:
        lines = [{"text": files.decode(x.rstrip(b"\r\n"))[0].encode(
            "utf-8", "replace").decode(), "spans": []}
            for x in islice(f, SHOWN)]
    with open(table, "rb") as f:
        next(f)
        for row in f:
            n, s, e, what, reason, _ = row.decode("utf-8",
                                                  "replace").split("\t", 5)
            if int(n) > len(lines):
                break
            lines[int(n) - 1]["spans"].append([int(s), int(e), what, reason])
    return lines


def _stop(*_):
    raise KeyboardInterrupt


def run(port=8017, browser=True, workers=None, options=None):
    """Starts the server and opens the page. It stops with Ctrl+C."""
    try:
        with socket.create_connection(("127.0.0.1", port), 0.2):
            port = 0                        # in use: take any free port
    except OSError:
        pass
    print("Loading the dictionary ...", file=sys.stderr)
    with Server(port, workers, options or {}) as server:
        print("The demo runs at %s\nThe text stays on this computer. Stop the "
              "demo with Ctrl+C." % server.address, file=sys.stderr)
        # a closed terminal ends the program in the same way as Ctrl+C, so that
        # the temporary files are deleted
        for name in ("SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), _stop)
        if browser:
            threading.Timer(0.3, webbrowser.open, (server.address,)).start()
        server.serve_forever()
