"""Persistent local engine service for the site (Queue / Project / Cost). Localhost only.

Loads the artifacts in engine.api.MODELS (pjm_beta_v1, pjm_beta_v2 and, by default, pjm_beta_v2dp) once at startup and keeps it in memory, then serves the same
handlers as engine.api synchronously, one request at a time (standard-library HTTP server, no framework):

    GET  /health     liveness + model version + uptime
    GET  /meta       engine.api meta()
    POST /forecast   {"profile": {...}}
    POST /compare    {"profiles": [...]}
    POST /simulate   {"profiles": [...], "scenario", "seed", "n_paths", "horizon_quarters"}
    POST /outcomes   {"profiles": [...], "seed", "n_paths", "horizon_quarters", "path_detail"}   (pjm_beta_v2)

Every response is the engine.api envelope {ok, result} / {ok, error, index}; the X-Engine-Ms header carries the
server-side handling time.

    py -m engine.service                       # from research/pjm_quarterly
    py research/pjm_quarterly/engine/service.py   # from the repo root (same thing)
    env: PJM_ENGINE_PORT (default 8765)
"""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

if __package__ in (None, ""):                       # allow `py path/to/engine/service.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import api                              # noqa: E402
from engine.artifact import load_artifact   # noqa: E402

MODEL_VERSION = api.MODEL_VERSION                  # default artifact (pjm_beta_v2dp unless PJM_ENGINE_MODEL is set)

HOST = "127.0.0.1"
PORT = int(os.environ.get("PJM_ENGINE_PORT", "8765"))
MAX_BODY = 1 << 20
ROUTES = {("GET", "/meta"): "meta", ("POST", "/forecast"): "forecast", ("POST", "/compare"): "compare",
          ("POST", "/simulate"): "simulate", ("POST", "/outcomes"): "outcomes"}
STARTED = time.time()


class Handler(BaseHTTPRequestHandler):
    server_version = "pjm-engine/1"
    protocol_version = "HTTP/1.1"

    def _send(self, status, payload, ms=None):
        body = payload.encode() if isinstance(payload, str) else payload
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        # single-threaded server: an idle keep-alive connection would block every other client, so close after each reply
        self.send_header("Connection", "close")
        self.close_connection = True
        if ms is not None:
            self.send_header("X-Engine-Ms", f"{ms:.1f}")
        self.end_headers()
        self.wfile.write(body)

    def _route(self, method):
        t0 = time.perf_counter()
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if method == "GET" and path == "/health":
            return self._send(200, api.encode({"ok": True, "result": {"model_version": MODEL_VERSION,
                                                                      "uptime_s": round(time.time() - STARTED, 1)}}))
        action = ROUTES.get((method, path))
        if action is None:
            return self._send(404, api.encode({"ok": False, "error": f"No route {method} {path}", "index": None}))
        req = {}
        if method == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self._send(413, api.encode({"ok": False, "error": "Request too large.", "index": None}))
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(req, dict):
                    raise ValueError("body must be a JSON object")
            except ValueError as e:
                return self._send(400, api.encode({"ok": False, "error": f"Invalid JSON body: {e}", "index": None}))
        req["action"] = action
        try:
            resp = api.handle(req)
            status = 200 if resp["ok"] else 422
        except Exception as e:                      # keep the service alive; report the failure to the caller
            resp, status = {"ok": False, "error": f"Engine error: {type(e).__name__}: {e}", "index": None}, 500
        ms = (time.perf_counter() - t0) * 1e3
        self._send(status, api.encode(resp), ms)
        sys.stderr.write(f"{method} {path} {status} {ms:.0f} ms\n")

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def log_message(self, fmt, *args):             # one concise line per request is written in _route
        pass


def warm():
    """Load the artifact (with hash verification) and the records snapshot once, and touch each code path."""
    t0 = time.perf_counter()
    for mv in api.MODELS:                          # both artifacts stay loaded; requests choose with "model_version"
        load_artifact(mv)
    api.meta()
    form = dict(technology="Solar", mw=100, service_type="NRIS", current_stage="studies", queue_entry_quarter="2019Q3")
    items = [{"label": "warm A", "source": "user", "form": form}, {"label": "warm B", "source": "user", "form": {**form, "mw": 200}}]
    for req in ({"action": "compare", "profiles": items},
                {"action": "simulate", "profiles": items[:1], "n_paths": 1000, "horizon_quarters": 12}):
        r = api.handle(req)
        if not r["ok"]:
            raise RuntimeError(f"warm-up {req['action']} failed: {r['error']}")
    return (time.perf_counter() - t0) * 1e3


def main():
    ms = warm()
    srv = HTTPServer((HOST, PORT), Handler)
    sys.stderr.write(f"pjm engine service: {MODEL_VERSION} loaded in {ms:.0f} ms; listening on http://{HOST}:{PORT}\n")
    sys.stderr.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
