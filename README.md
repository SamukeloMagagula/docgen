# docgen

Generate real `.docx`, `.xlsx`, and `.pptx` files from the command line
or a local web page. No OpenAI, no Grok, no key — nothing is sent to
a third party.

## Install

```bash
python -m venv .venv
. .venv/bin/activate              # .\.venv\Scripts\Activate.ps1 on Windows
pip install -e .
```

## Use it

Two ways:

### 1. Ask for it in plain English

```bash
docgen ask "modern slides on quantum computing"
docgen ask "professional report on renewable energy" -o report.docx
```

docgen reads the doc type, format and topic from your sentence, then
drafts the document from a built-in snippet library. Same prompt →
same document, every time.

If you have [Ollama](https://ollama.com) running locally, docgen will
use your own local model for better-quality prose. Nothing leaves
the machine either way.

### 2. Give it structured data

When you have the actual content (a resume, an invoice, meeting
minutes), skip the drafting step and hand docgen the data directly:

```bash
docgen render -t resume  -d examples/resume.json  -o ada.docx
docgen render -t invoice -d examples/invoice.json -o invoice.xlsx
docgen render -t slides  -d examples/slides.json  -o deck.pptx
```

The output extension picks the file type.

### Web UI

```bash
docgen serve
```

Opens `http://127.0.0.1:8000`. One page: a prompt box up top, a
template + JSON editor below, and a download button. 127.0.0.1 only.

## Templates

| Name              | What it produces                                      |
|-------------------|-------------------------------------------------------|
| `resume`          | Summary, experience, education, skills.               |
| `cover-letter`    | Opening, paragraphs, closing.                         |
| `report`          | Title, author, free-form sections.                    |
| `meeting-minutes` | Attendees, agenda, decisions, action items.           |
| `invoice`         | Parties, line items, totals.                          |
| `slides`          | One slide per section.                                |

`docgen list` prints the template names with their required fields.

## Tests

```bash
pip install -e ".[test]"
pytest -q
```

## License

MIT. See [`LICENSE`](LICENSE).
