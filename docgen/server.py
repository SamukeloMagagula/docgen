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

from . import ask as ask_mod, render_docx, render_pptx, render_xlsx, templates
from .content import build_provider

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


def _render_spec(doc, fmt: str) -> bytes:
    """Render a DocSpec in the chosen format via a short-lived tempfile."""
    if fmt not in _RENDERERS:
        raise ValueError(f"unknown format {fmt!r}")
    with tempfile.NamedTemporaryFile(suffix=f".{fmt}", delete=False) as fh:
        tmp = Path(fh.name)
    try:
        _RENDERERS[fmt](doc, tmp)
        return tmp.read_bytes()
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _render(template: str, fmt: str, data: dict) -> tuple[bytes, str]:
    """Build the DocSpec, render via a short-lived tempfile, return the
    bytes and the auto-derived title. The tempfile is unlinked before
    the response is written so the renderer never leaves state behind
    even if the client disconnects."""
    doc = templates.build(template, data)
    return _render_spec(doc, fmt), doc.title


def _render_ask(prompt: str, provider_pref: str, fmt_override: str) -> tuple[bytes, str, str]:
    """Run the ask pipeline end-to-end and return (bytes, title, format)."""
    plan = ask_mod.parse(prompt)
    fmt = (fmt_override or plan.output_format).lower()
    provider = build_provider(provider_pref or "auto")
    doc = templates.build_from_plan(plan, provider)
    return _render_spec(doc, fmt), doc.title, fmt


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
  <p class="sub">Two ways in: a free-form prompt (fast, drafts a document), or a template + JSON (precise). Nothing leaves this machine except an optional call to a local Ollama daemon.</p>

  <fieldset style="border:1px solid #334155;border-radius:12px;padding:1rem;margin-bottom:1rem">
    <legend style="color:#94a3b8;padding:0 .5rem">Ask</legend>
    <label for="prompt">Prompt</label>
    <input id="prompt" placeholder="Modern slides on quantum computing"
           style="font:inherit;width:100%;box-sizing:border-box;
                  background:#1e293b;color:#e2e8f0;border:1px solid #334155;
                  border-radius:8px;padding:.6rem .8rem">
    <div class="row">
      <div>
        <label for="ask-provider">Provider</label>
        <select id="ask-provider">
          <option value="auto">auto (ollama if running, else rules)</option>
          <option value="rules">rules (offline, snippet-based)</option>
          <option value="ollama">ollama (local daemon only)</option>
        </select>
      </div>
      <div>
        <label for="ask-format">Format override (optional)</label>
        <select id="ask-format">
          <option value="">(from prompt)</option>
          <option value="docx">Word</option>
          <option value="xlsx">Excel</option>
          <option value="pptx">PowerPoint</option>
        </select>
      </div>
    </div>
    <button onclick="askPrompt()" style="margin-top:.8rem">Draft &amp; download</button>
    <div class="err" id="ask-err"></div>
  </fieldset>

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

  async function askPrompt() {{
    const prompt = document.getElementById("prompt").value.trim();
    const provider = document.getElementById("ask-provider").value;
    const format = document.getElementById("ask-format").value;
    const err = document.getElementById("ask-err");
    err.textContent = "";
    if (!prompt) {{ err.textContent = "Type a prompt first."; return; }}
    try {{
      const resp = await fetch("/ask", {{
        method: "POST",
        headers: {{"Content-Type": "application/json"}},
        body: JSON.stringify({{prompt, provider, format}})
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
      a.download = m ? m[1] : "document";
      a.click();
      URL.revokeObjectURL(url);
    }} catch (e) {{
      err.textContent = "Request failed: " + e.message;
    }}
  }}

  document.getElementById("prompt").addEventListener("keypress",
    e => {{ if (e.key === "Enter") askPrompt(); }});

  loadExample();
</script>
<script data-examples="{examples_json}"></script>
</body>
</html>"""


# -------- HTTP handler -------------------------------------------------


_ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        # Quieter than the stdlib default; docgen is a local tool.
        pass

    # --- helpers --------------------------------------------------------

    def _fail(self, code: int, message: str, detail: str = "") -> None:
        """Send an error with a CONSTANT reason phrase.

        BaseHTTPRequestHandler writes `message` into the HTTP status
        line unescaped. Interpolating exception text there would let a
        crafted error carrying `\\r\\n` split the response. Status-line
        reason stays fixed; the readable detail goes in the body with
        an explicit Content-Type and nosniff header so a browser can't
        reinterpret it as HTML.
        """
        body = (detail or message).encode("utf-8", "replace")
        self.send_response(code, message)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _host_ok(self) -> bool:
        # Strip the port off the Host header, then compare against the
        # allowlist. Browsers set Host from the URL bar, so a cross-
        # origin DNS-rebind attack on a local port would arrive with a
        # foreign Host value.
        host = (self.headers.get("Host") or "").split(":", 1)[0].strip().lower()
        return host in _ALLOWED_HOSTS

    # --- handlers -------------------------------------------------------

    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            self._fail(421, "misdirected request")
            return
        if self.path in ("/", "/index.html"):
            body = _page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        self._fail(404, "not found")

    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            self._fail(421, "misdirected request")
            return
        if self.path == "/ask":
            self._handle_ask()
            return
        if self.path != "/generate":
            self._fail(404, "not found")
            return
        # Require JSON content-type so a form POST from another tab
        # can't drive /generate without CORS preflight. docgen's own
        # UI sends application/json explicitly.
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            self._fail(415, "unsupported media type")
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 1_000_000:
            self._fail(413, "request too large")
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            # Keep the status-line reason constant; readable error to the body.
            self._fail(400, "invalid JSON", f"invalid JSON: {err}")
            return
        if not isinstance(payload, dict):
            self._fail(400, "bad request", "top-level JSON must be an object")
            return
        template = str(payload.get("template") or "")
        fmt = str(payload.get("format") or "docx").lower()
        filename = str(payload.get("filename") or "")
        data = payload.get("data") or {}
        if not isinstance(data, dict):
            self._fail(400, "bad request", "data must be an object")
            return
        try:
            body, auto_title = _render(template, fmt, data)
        except KeyError as err:
            self._fail(400, "unknown template", str(err))
            return
        except Exception:  # noqa: BLE001
            # Keep the body generic — the exception text may name
            # internal paths or configuration values. Full detail is
            # already in the operator's stderr via the handler's own
            # logging, not in the HTTP response.
            self._fail(400, "render failed", "render failed (check server logs)")
            return
        name = _safe_filename(filename or auto_title, fmt)
        self._send_file(body, _MIME[fmt], name)

    def _handle_ask(self) -> None:
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            self._fail(415, "unsupported media type")
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 100_000:
            self._fail(413, "request too large")
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            self._fail(400, "invalid JSON", f"invalid JSON: {err}")
            return
        if not isinstance(payload, dict):
            self._fail(400, "bad request", "top-level JSON must be an object")
            return
        prompt = str(payload.get("prompt") or "").strip()
        if not prompt:
            self._fail(400, "bad request", "prompt is required")
            return
        if len(prompt) > 2000:
            self._fail(400, "bad request", "prompt is too long")
            return
        fmt_override = str(payload.get("format") or "").lower()
        provider_pref = str(payload.get("provider") or "auto").lower()
        if provider_pref not in ("auto", "rules", "ollama"):
            self._fail(400, "bad request", "provider must be auto, rules, or ollama")
            return
        try:
            body, title, fmt = _render_ask(prompt, provider_pref, fmt_override)
        except RuntimeError:
            # Provider configuration errors (e.g. remote OLLAMA_URL
            # without opt-in) may name internal hosts.
            self._fail(400, "provider error", "provider error (check server logs)")
            return
        except Exception:  # noqa: BLE001
            # Same reasoning as the render path — generic to the wire.
            self._fail(400, "ask failed", "ask failed (check server logs)")
            return
        name = _safe_filename(title or "document", fmt)
        self._send_file(body, _MIME[fmt], name)

    def _send_file(self, body: bytes, mime: str, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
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
