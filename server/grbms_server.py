#!/usr/bin/env python3
"""
GRBMS backend — Ganga River Basin Monitoring System
===================================================
A small, dependency-free HTTP backend for the GRBMS dashboard. It serves the
static front end AND a JSON API, and it enforces the study reporting window
(1 August 2025 – 31 July 2026) on the server side: every time series, table and
summary returned to the browser is clamped to that window.

Why a backend at all (the front end can read JSON off disk)?
  - One public URL for a research paper, with no Cloudflare login wall.
  - The date window is applied once, server-side, so no client can widen it.
  - Payloads are trimmed to the window, so the browser downloads far less
    (the water-level block alone shrinks from ~27k points to ~1 year).

Run it:
    python3 server/grbms_server.py            # serves on http://0.0.0.0:8000
    python3 server/grbms_server.py --port 8080
    PORT=8080 python3 server/grbms_server.py

Then open http://localhost:8000/ . No build step, no pip install: Python 3.8+
standard library only.

API (all JSON, CORS-enabled, GET):
    /data/index.json                     station index, range clamped to window
    /data/stations/<id>.json             observed blocks, clamped to window
    /data/stations/<id>.imp.json         imputed sidecar, clamped to window
    /data/wris/index.json                WRIS variable catalogue (passthrough)
    /data/wris/<slug>.json               WRIS monthly series, clamped to window
    /data/ganga_basin.geojson            basin outline (passthrough)
    /api/health                          liveness probe
    /api/window                          the active reporting window
Optional query params on station / wris endpoints:
    ?param=DO        keep only that parameter
    ?start=YYYY-MM-DD&end=YYYY-MM-DD   narrow further inside the window
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "site", "data")

# ── Study reporting window (local wall-clock, to match the browser) ──────────
WINDOW_START_DT = datetime(2025, 8, 1, 0, 0, 0)          # 1 Aug 2025 00:00
WINDOW_END_DT   = datetime(2026, 8, 1, 0, 0, 0)          # 1 Aug 2026 00:00 (exclusive)
WINDOW_START_MS = WINDOW_START_DT.timestamp() * 1000.0
WINDOW_END_MS   = WINDOW_END_DT.timestamp() * 1000.0
WINDOW_LABEL    = {"start": "2025-08-01", "end": "2026-07-31",
                   "label": "1 August 2025 – 31 July 2026"}

STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".geojson": "application/json; charset=utf-8",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml", ".ico": "image/x-icon",
    ".map": "application/json; charset=utf-8",
}

BACKEND_FLAG = "<script>window.__GRBMS_BACKEND__=true;</script>\n"
STATION_RE = re.compile(r"^/data/stations/(\d+)(\.imp)?\.json$")
WRIS_RE    = re.compile(r"^/data/wris/([a-z0-9_]+)\.json$")


def _bounds_ms(qs):
    """Window bounds for this request, optionally narrowed by ?start/?end."""
    lo, hi = WINDOW_START_MS, WINDOW_END_MS
    try:
        if qs.get("start"):
            d = datetime.strptime(qs["start"][0], "%Y-%m-%d").timestamp() * 1000.0
            lo = max(lo, d)
        if qs.get("end"):
            # inclusive day -> exclusive next-day midnight
            d = datetime.strptime(qs["end"][0], "%Y-%m-%d")
            d = datetime(d.year, d.month, d.day).timestamp() * 1000.0 + 86400000.0
            hi = min(hi, d)
    except ValueError:
        pass
    return lo, hi


def _block_base_ms(t0):
    """ISO 'YYYY-MM-DDTHH:MM' -> epoch ms (local)."""
    return datetime.strptime(t0, "%Y-%m-%dT%H:%M").timestamp() * 1000.0


def clamp_block(block, lo, hi, only_param=None):
    """Keep only samples whose timestamp is inside [lo, hi)."""
    base = _block_base_ms(block["t0"])
    t = block["t"]
    keep = [i for i, m in enumerate(t) if lo <= base + m * 60000.0 < hi]
    out = {"t0": block["t0"], "t": [t[i] for i in keep], "v": {}}
    for param, vals in block["v"].items():
        if only_param and param != only_param:
            continue
        out["v"][param] = [vals[i] for i in keep]
    return out


def clamp_station(payload, lo, hi, only_param=None):
    blocks = {}
    for name, blk in payload.get("blocks", {}).items():
        cb = clamp_block(blk, lo, hi, only_param)
        if cb["t"]:
            blocks[name] = cb
    out = dict(payload)
    out["blocks"] = blocks
    out["window"] = WINDOW_LABEL
    return out


def _ym_mid_ms(t0, off):
    y, m = int(t0[:4]), int(t0[5:7])
    total = y * 12 + (m - 1) + off
    yy, mm = total // 12, total % 12
    return datetime(yy, mm + 1, 15).timestamp() * 1000.0


def clamp_wris(payload, lo, hi):
    stations = []
    for st in payload.get("stations", []):
        t = st.get("t", [])
        keep = [i for i, off in enumerate(t) if lo <= _ym_mid_ms(st["t0"], off) < hi]
        if not keep:
            continue
        ns = dict(st)
        for key in ("t", "v", "min", "max", "n"):
            if key in st and isinstance(st[key], list):
                ns[key] = [st[key][i] for i in keep]
        stations.append(ns)
    out = dict(payload)
    out["stations"] = stations
    out["window"] = WINDOW_LABEL
    return out


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Handler(BaseHTTPRequestHandler):
    server_version = "GRBMS/1.0"

    # ── helpers ──────────────────────────────────────────────────────────
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Cache-Control", "public, max-age=300")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, code, msg):
        self._send(code, {"error": msg})

    def _send_file(self, path, inject=False):
        if not os.path.isfile(path):
            return self._error(404, "Not found")
        ext = os.path.splitext(path)[1].lower()
        ctype = STATIC_TYPES.get(ext, "application/octet-stream")
        if inject and ext == ".html":
            with open(path, encoding="utf-8") as f:
                html = f.read()
            if "__GRBMS_BACKEND__" not in html:
                html = html.replace('<script src="config.js',
                                    BACKEND_FLAG + '<script src="config.js', 1)
            return self._send(200, html, ctype)
        with open(path, "rb") as f:
            data = f.read()
        self._send(200, data, ctype)

    # ── routing ──────────────────────────────────────────────────────────
    def do_HEAD(self):
        self.do_GET()

    def do_OPTIONS(self):
        self._send(204, b"", "text/plain")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        try:
            self.route(path, qs)
        except BrokenPipeError:
            pass
        except Exception as e:  # never crash the server on one bad request
            self._error(500, "%s" % e)

    def route(self, path, qs):
        if path in ("/", "/index.html"):
            return self._send_file(os.path.join(ROOT, "index.html"), inject=True)
        if path == "/wris.html":
            return self._send_file(os.path.join(ROOT, "wris.html"), inject=True)

        if path == "/api/health":
            return self._send(200, {"status": "ok", "window": WINDOW_LABEL,
                                    "data_dir": os.path.isdir(DATA)})
        if path == "/api/window":
            return self._send(200, WINDOW_LABEL)

        if path == "/data/index.json":
            idx = load_json(os.path.join(DATA, "index.json"))
            idx["range"] = [WINDOW_LABEL["start"], WINDOW_LABEL["end"]]
            idx["window"] = WINDOW_LABEL
            return self._send(200, idx)

        m = STATION_RE.match(path)
        if m:
            sid, imp = m.group(1), m.group(2)
            fname = "%s%s.json" % (sid, imp or "")
            fpath = os.path.join(DATA, "stations", fname)
            if not os.path.isfile(fpath):
                return self._error(404, "No such station payload")
            lo, hi = _bounds_ms(qs)
            only = qs.get("param", [None])[0]
            return self._send(200, clamp_station(load_json(fpath), lo, hi, only))

        if path == "/data/wris/index.json":
            return self._send_file(os.path.join(DATA, "wris", "index.json"))
        m = WRIS_RE.match(path)
        if m:
            slug = m.group(1)
            fpath = os.path.join(DATA, "wris", "%s.json" % slug)
            if not os.path.isfile(fpath):
                return self._error(404, "No such WRIS variable")
            lo, hi = _bounds_ms(qs)
            return self._send(200, clamp_wris(load_json(fpath), lo, hi))

        if path == "/data/ganga_basin.geojson":
            return self._send_file(os.path.join(DATA, "ganga_basin.geojson"))

        # ── static files (css, js, vendor, images) ───────────────────────
        rel = path.lstrip("/")
        safe = os.path.normpath(os.path.join(ROOT, rel))
        if not safe.startswith(ROOT + os.sep):
            return self._error(403, "Forbidden")
        # never expose the raw database, pipeline, archive or logs
        blocked = ("ganga.db", "archive" + os.sep, "pipeline" + os.sep,
                   "logs" + os.sep, ".git" + os.sep, "server" + os.sep)
        if any(b in rel for b in blocked) or rel.endswith(".db"):
            return self._error(403, "Forbidden")
        return self._send_file(safe)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    ap = argparse.ArgumentParser(description="GRBMS dependency-free backend")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    args = ap.parse_args()
    if not os.path.isdir(DATA):
        sys.exit("Data directory not found: %s" % DATA)
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print("GRBMS backend  →  http://localhost:%d/" % args.port)
    print("Window         →  %s" % WINDOW_LABEL["label"])
    print("Serving from   →  %s" % ROOT)
    print("Ctrl-C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        httpd.server_close()


if __name__ == "__main__":
    main()
