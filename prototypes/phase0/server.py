"""Serve the reader, a paper's PDF and report, and map selections to source; notes go to <paper dir>/notes.json.

Usage: python3 server.py PORT name=DIR:STEM [name=DIR:STEM ...] (after `npm ci` here and compile.py on each paper), then open http://localhost:PORT/?paper=NAME, optionally with &scale=1.4&pages=5,28.
"""

import json
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import align

HERE = Path(__file__).resolve().parent
PAPERS: dict[str, tuple[Path, str]] = {}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(HERE), **k)

    def log_message(self, *a): ...

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = self.path.split("?")[0].strip("/").split("/")
        if parts[0] == "papers":
            return self.send_json(sorted(PAPERS))
        if parts[0] == "paper" and len(parts) == 3 and parts[1] in PAPERS:
            d, stem = PAPERS[parts[1]]
            f = {"doc.pdf": d / f"{stem}.pdf", "report.json": d / f"{stem}.report.json", "notes.json": d / "notes.json"}.get(parts[2])
            if f and f.exists():
                data = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf" if f.suffix == ".pdf" else "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
            return self.send_json({"error": "not found"}, 404)
        return super().do_GET()

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        d, stem = PAPERS[req["paper"]]
        if self.path == "/resolve":
            report = json.loads((d / f"{stem}.report.json").read_text())
            t = time.perf_counter()
            out = align.resolve(d, report, int(req["page"]), float(req["x"]), float(req["y"]), req["text"], d / f"{stem}.pdf")
            out["ms"] = round((time.perf_counter() - t) * 1000, 1)
            return self.send_json(out)
        if self.path == "/note":
            r = req["resolved"]
            note = {"statement": {"label": r["statement"]["label"], "env": r["statement"]["env"], "fingerprint": r["statement"]["fingerprint"]} if r.get("statement") else None, "file": r["file"], "quote": r["quote"], "comment": req.get("comment", "")}
            p = d / "notes.json"
            notes = json.loads(p.read_text()) if p.exists() else []
            notes.append(note)
            p.write_text(json.dumps(notes, indent=1))
            return self.send_json(note)
        return self.send_json({"error": "no such route"}, 404)


if __name__ == "__main__":
    for arg in sys.argv[2:]:
        name, spec = arg.split("=", 1)
        d, stem = spec.rsplit(":", 1)
        PAPERS[name] = (Path(d).resolve(), stem)
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
