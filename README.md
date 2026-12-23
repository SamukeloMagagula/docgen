# docgen

Template-driven Word / Excel / PowerPoint generator — **no AI API, no
network call, nothing leaves your machine.** You give it a template
name and a JSON blob of data; it gives you a real `.docx`, `.xlsx` or
`.pptx` file.

The previous version of this repo advertised AI content generation
powered by OpenAI or Grok, with a "template fallback" that produced a
six-section stub. That's been replaced with an honest template engine:
the structure comes from the template, the content comes from you, and
the output is formatted properly for the chosen file type.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate              # .\.venv\Scripts\Activate.ps1 on Windows
pip install -e .

docgen list                                         # see templates
docgen ask "modern slides on quantum computing"     # prompt mode
docgen render -t resume -d examples/resume.json -o ada.docx   # structured mode
docgen serve                                        # local web UI on 127.0.0.1:8000
```

The output extension picks the format: `.docx`, `.xlsx`, `.pptx`.

## Two ways in

**1. `ask` — free-form prompt.** Type what you want in a sentence,
get a drafted document back:

```bash
docgen ask "Create a modern PowerPoint about quantum computing"
docgen ask "Professional Word report on renewable energy" -o report.docx
docgen ask "Excel report about widget manufacturing" --provider rules
```

How `ask` works, end-to-end:

1. **Parse** the prompt: keyword-based detection of doc type
   (`slides`/`report`/…), output format (`.docx`/`.xlsx`/`.pptx`),
   style (`modern`/`professional`/`technical`/…), and topic. Zero
   model calls. Deterministic.
2. **Draft** the sections via a content provider:
   - `rules` (default offline): a built-in snippet library per topic
     (AI, quantum computing, renewables, plus a generic fallback) is
     composed into section bodies. Fully offline, fast, deterministic.
   - `ollama` (optional): if you have Ollama running at
     `127.0.0.1:11434`, the provider asks a local model to draft the
     body text in JSON. Still no third-party API; set `OLLAMA_URL` or
     `OLLAMA_MODEL` to override the defaults.
   - `auto` (default): tries Ollama once; falls back to `rules` on
     any error so the CLI never hangs waiting for a daemon that isn't
     there.
3. **Render** the drafted sections into a real `.docx` / `.xlsx` /
   `.pptx` using the same template and renderer chain as the
   structured path.

Quality ceiling honestly: `rules` produces plausible first-draft
boilerplate for known topics and a topic-substituted generic skeleton
for everything else. `ollama` produces real prose at whatever quality
your local model gives you. Templates for data-driven documents
(resume, invoice, cover-letter, meeting-minutes) ignore the ask path
and go through the structured path below — making up someone's phone
number is worse than asking for it.

**2. `render` — structured JSON.** When you know exactly what goes
in the document:

```bash
docgen render -t invoice -d examples/invoice.json -o invoice.xlsx
docgen render -t resume -d examples/resume.json -o ada.docx
```

Each template documents its required fields via `docgen list`.

## Templates

| Name              | What it produces                                                           |
|-------------------|----------------------------------------------------------------------------|
| `resume`          | One-page resume: summary, experience, education, skills.                   |
| `cover-letter`    | Cover letter: opening, body paragraphs, closing.                           |
| `report`          | General report: title, author, arbitrary sections with body/bullets/tables.|
| `meeting-minutes` | Attendees, agenda, decisions, action-item table.                           |
| `invoice`         | Parties, line items, totals. Pairs well with the `.xlsx` renderer.         |
| `slides`          | Deck: one slide per section, with heading / body / bullets.                |

Every template works with every output format. An invoice as a .pptx
is weird but not forbidden — same `DocSpec` goes through each renderer.

## Writing a data file

Each template documents its required fields via `docgen list`. The
web UI preloads a worked example per template; copy that as a
starting point, or crib from `examples/`. The JSON is a plain object
— no code, no API calls.

## Architecture

The design is small:

- **`docgen/spec.py`** — the IR. `DocSpec` = title + sections; each
  `Section` = heading + paragraphs + bullets + tables. Every template
  compiles to this; every renderer reads from this.
- **`docgen/templates.py`** — builders. One function per template
  turning a user-supplied dict into a `DocSpec`.
- **`docgen/render_docx.py` / `render_xlsx.py` / `render_pptx.py`** —
  renderers. Each takes a `DocSpec` and writes the appropriate file.
- **`docgen/cli.py`** — argparse CLI (`list`, `render`, `serve`).
- **`docgen/server.py`** — local web UI; a single HTML page with a
  template picker, a JSON editor, and a format dropdown.

Add a new template: write a `build_<name>(data) -> DocSpec` function
and register it in `REGISTRY`. No renderer changes needed.

## Web UI

`docgen serve` binds to `127.0.0.1:8000` and opens your browser. The
page lets you pick a template, edit the JSON (prepopulated with a
worked example), pick an output format, and download the file. The
server accepts only `POST /generate` with a bounded JSON body, never
executes shell, never touches the filesystem outside a short-lived
tempfile that is unlinked before the response is sent.

## Testing

```bash
pip install -e ".[test]"
pytest -q
```

The suite covers IR round-tripping, every template builder, and all
three renderers.

## Why no third-party API?

Two reasons:

1. **Privacy.** Nothing leaves your machine. The optional Ollama
   provider calls `127.0.0.1` — your own daemon, your own model, your
   own GPU/CPU. No OpenAI, no Grok, no key to lose.
2. **Reproducibility.** The `rules` provider produces the same
   document for the same prompt every time. Useful for drafting, for
   anything audited, and for CI.

If you want higher-quality prose than `rules` produces, install
Ollama locally and pick a model (`llama3`, `mistral`, whatever fits).
The generator's behaviour is unchanged otherwise.

## License

See `LICENSE`.
