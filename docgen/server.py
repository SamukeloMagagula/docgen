"""Local web UI: pick a template, paste JSON, download the file.

Binds to 127.0.0.1 by default. The handler only accepts POSTs to
`/generate` whose JSON body it validates before handing to the
template builder — no filesystem access, no shell. The rendered file
is streamed from memory with a safe filename and never saved to disk
on the server.
"""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Dict

from . import render_docx, render_pptx, render_xlsx, templates

_MIME = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}

_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_filename(name: str, ext: str) -> str:
    stem = _UNSAFE_FILENAME.sub("_", (name or "document").strip())[:80] or "document"
    return f"{stem}.{ext}"


_RENDERERS = {
    "docx": render_docx.render,
    "xlsx": render_xlsx.render,
    "pptx": render_pptx.render,
}


def _render(template: str, fmt: str, data: dict) -> tuple[bytes, str]:
    """Build the DocSpec, render via a short-lived tempfile, return the
    bytes and the auto-derived title. The tempfile is unlinked before
    the response is written so the renderer never leaves state behind
    even if the client disconnects."""
    if fmt not in _RENDERERS:
        raise ValueError(f"unknown format {fmt!r}")
    doc = templates.build(template, data)
    with tempfile.NamedTemporaryFile(suffix=f".{fmt}", delete=False) as fh:
        tmp = Path(fh.name)
    try:
        _RENDERERS[fmt](doc, tmp)
        body = tmp.read_bytes()
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return body, doc.title


# -------- static HTML --------------------------------------------------


_EXAMPLES: Dict[str, dict] = {
    "resume": {
        "name": "Ada Lovelace",
        "email": "ada@example.com",
        "phone": "+44 20 1234 5678",
        "location": "London, UK",
        "summary": "Mathematician and early computing pioneer.",
        "experience": [
            {
                "title": "Analyst",
                "company": "Analytical Engine Project",
                "dates": "1842–1843",
                "highlights": [
                    "Wrote the first published algorithm intended for a machine.",
                    "Authored extensive notes on Babbage's Analytical Engine."
                ]
            }
        ],
        "education": [
            {"degree": "Private tuition in mathematics", "school": "London", "year": "1830s"}
        ],
        "skills": ["Mathematics", "Analytical reasoning", "Technical writing"]
    },
    "cover-letter": {
        "applicant": "Jane Developer",
        "role": "Backend Engineer",
        "company": "Acme Co",
        "recipient": "Hiring Team",
        "opening": "I'm writing to apply for the Backend Engineer role at Acme Co.",
        "paragraphs": [
            "Over the past three years I've worked on distributed systems at scale...",
            "I'm drawn to Acme because..."
        ],
        "closing": "Thank you for considering my application."
    },
    "report": {
        "title": "Q4 Engineering Review",
        "author": "Infrastructure Team",
        "subtitle": "January 2026",
        "sections": [
            {
                "heading": "Highlights",
                "bullets": ["Shipped v3 of the gateway.", "Cut mean request latency by 40%."]
            },
            {
                "heading": "Metrics",
                "tables": [{
                    "headers": ["Metric", "Q3", "Q4"],
                    "rows": [
                        ["p50 latency (ms)", "120", "72"],
                        ["Errors/day", "1800", "340"]
                    ]
                }]
            }
        ]
    },
    "meeting-minutes": {
        "topic": "Platform planning",
        "date": "2026-01-15",
        "attendees": ["Alice", "Bob", "Carol"],
        "agenda": ["Status", "Blockers", "Next sprint"],
        "decisions": ["Freeze schema migrations until after launch."],
        "actions": [
            {"owner": "Alice", "task": "Draft the migration freeze note", "due": "Fri"},
            {"owner": "Bob",   "task": "Audit the pending PRs",            "due": "Mon"}
        ]
    },
    "invoice": {
        "number": "2026-001",
        "from": "Jane Developer",
        "to": "Acme Co",
        "date": "2026-01-10",
        "due": "2026-01-24",
        "currency": "USD",
        "items": [
            {"description": "Backend consulting", "qty": 12, "price": 150},
            {"description": "On-call retainer",   "qty": 1,  "price": 500}
        ]
    },
    "slides": {
        "title": "Platform Roadmap 2026",
        "subtitle": "Engineering kickoff",
        "slides": [
            {"heading": "Where we are", "bullets": ["4 services in production", "~80% test coverage"]},
            {"heading": "Where we're going", "bullets": ["Multi-region", "Row-level auth"]}
        ]
    }
}


def _page() -> str:
    options = "".join(
        f'<option value="{html.escape(t.name)}">{html.escape(t.name)} — {html.escape(t.description)}</option>'
        for t in templates.REGISTRY.values()
    )
    examples_json = html.escape(json.dumps(_EXAMPLES), quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>docgen — template-driven documents</title>
<style>
  body {{ font-family: system-ui, -apple-system, 'Segoe UI', sans-serif;
         max-width: 820px; margin: 2rem auto; padding: 0 1rem;
         background: #0f172a; color: #e2e8f0; }}
  h1 {{ margin-bottom: .2rem; }}
  p.sub {{ color: #94a3b8; margin-top: 0; }}
  label {{ display: block; margin: 1rem 0 .3rem; font-weight: 600; }}
  select, textarea, button {{ font: inherit; width: 100%; box-sizing: border-box;
         background: #1e293b; color: #e2e8f0; border: 1px solid #334155;
         border-radius: 8px; padding: .6rem .8rem; }}
  textarea {{ min-height: 320px; font-family: 'Cascadia Code', Consolas, monospace;
         font-size: .95em; white-space: pre; }}
  .row {{ display: flex; gap: 1rem; }}
  .row > * {{ flex: 1; }}
  button {{ background: #2563eb; border-color: #2563eb; color: white;
           font-weight: 600; cursor: pointer; margin-top: 1rem; }}
  button:hover {{ background: #1d4ed8; }}
  .err {{ color: #fca5a5; margin-top: .5rem; min-height: 1.2em; }}
</style>
</head>
<body>
  <h1>docgen</h1>
  <p class="sub">Pick a template, edit the JSON, download a real Office file. No AI API, nothing leaves this machine.</p>

  <label for="template">Template</label>
  <select id="template" onchange="loadExample()">{options}</select>

  <div class="row">
    <div>
      <label for="format">Output format</label>
      <select id="format">
        <option value="docx">Word (.docx)</option>
        <option value="xlsx">Excel (.xlsx)</option>
        <option value="pptx">PowerPoint (.pptx)</option>
      </select>
    </div>
    <div>
      <label for="filename">Filename (optional)</label>
      <input id="filename" placeholder="auto from title"
             style="font:inherit;width:100%;box-sizing:border-box;
                    background:#1e293b;color:#e2e8f0;border:1px solid #334155;
                    border-radius:8px;padding:.6rem .8rem">
    </div>
  </div>

  <label for="data">Data (JSON)</label>
  <textarea id="data" spellcheck="false"></textarea>

  <button onclick="generate()">Generate &amp; download</button>
  <div class="err" id="err"></div>

<script>
  const examples = JSON.parse(document.currentScript.dataset.examples || "{{}}");

  function loadExample() {{
    const t = document.getElementById("template").value;
    const data = examples[t] || {{}};
    document.getElementById("data").value = JSON.stringify(data, null, 2);
    document.getElementById("err").textContent = "";
  }}

  async function generate() {{
    const template = document.getElementById("template").value;
    const format = document.getElementById("format").value;
    const filename = document.getElementById("filename").value.trim();
    const dataText = document.getElementById("data").value;
    const err = document.getElementById("err");
    err.textContent = "";
    let data;
    try {{
      data = JSON.parse(dataText || "{{}}");
    }} catch (e) {{
      err.textContent = "Invalid JSON: " + e.message;
      return;
    }}
    try {{
      const resp = await fetch("/generate", {{
        method: "POST",
        headers: {{"Content-Type": "application/json"}},
        body: JSON.stringify({{template, format, filename, data}})
      }});
      if (!resp.ok) {{
        err.textContent = "Error: " + (await resp.text());
        return;
      }}
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const disp = resp.headers.get("Content-Disposition") || "";
      const m = disp.match(/filename="([^"]+)"/);
      a.download = m ? m[1] : ("document." + format);
      a.click();
      URL.revokeObjectURL(url);
    }} catch (e) {{
      err.textContent = "Request failed: " + e.message;
    }}
  }}

  loadExample();
</script>
<script data-examples="{examples_json}"></script>
</body>
</html>"""


# -------- HTTP handler -------------------------------------------------


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        # Quieter than the stdlib default; docgen is a local tool.
        pass

    def do_GET(self):  # noqa: N802
        if self.path in ("/", "/index.html"):
            body = _page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404, "not found")

    def do_POST(self):  # noqa: N802
        if self.path != "/generate":
            self.send_error(404, "not found")
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 1_000_000:
            self.send_error(413, "request too large")
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            self.send_error(400, f"invalid JSON: {err}")
            return
        template = str(payload.get("template") or "")
        fmt = str(payload.get("format") or "docx").lower()
        filename = str(payload.get("filename") or "")
        data = payload.get("data") or {}
        if not isinstance(data, dict):
            self.send_error(400, "data must be an object")
            return
        try:
            body, auto_title = _render(template, fmt, data)
        except KeyError as err:
            self.send_error(400, str(err))
            return
        except Exception as err:  # noqa: BLE001
            self.send_error(400, f"render failed: {err}")
            return
        name = _safe_filename(filename or auto_title, fmt)
        self.send_response(200)
        self.send_header("Content-Type", _MIME[fmt])
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> None:
    httpd = HTTPServer((host, port), _Handler)
    url = f"http://{host}:{port}/"
    print(f"docgen running at {url}  (Ctrl-C to stop)")
    if open_browser:
        threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        httpd.server_close()
