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

docgen list
docgen render -t resume -d examples/resume.json -o ada.docx
docgen render -t invoice -d examples/invoice.json -o invoice.xlsx
docgen render -t slides -d examples/slides.json -o roadmap.pptx
docgen serve                       # local web UI on http://127.0.0.1:8000
```

The output extension picks the format: `.docx`, `.xlsx`, `.pptx`.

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

## Why no AI?

Two reasons:

1. **Reproducibility.** The same input produces the same output. A
   template-driven generator is a tool; a model-driven generator is a
   gamble.
2. **Privacy.** Nothing in your input ever leaves the machine. Useful
   for anything with sensitive data (resumes, invoices, meeting
   minutes, internal reports).

If you want AI-written paragraphs, generate them elsewhere and paste
them into the `"body"` field. The generator doesn't care where the
words came from.

## License

See `LICENSE`.
