"""The intermediate representation every template compiles to.

Why an IR instead of each template emitting .docx bytes directly: the
same document should be renderable as .docx, .xlsx or .pptx without
each template knowing all three libraries. A template builds a
`DocSpec`; a renderer turns it into a file.

Shapes are intentionally small — a document is a title plus a list of
sections; a section is a heading plus some paragraphs, bullets and
tables. Everything the renderers support fits in these fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


# Document-shape caps. Chosen large enough that no honest document
# approaches them, small enough that a crafted "1 cell × 10M columns"
# payload can't make normalisation walk off the memory cliff. The
# dimension caps are the real defence — they are applied via slicing
# before any padding runs, so a claimed width of 10M never allocates
# a single padded cell.
MAX_COLS = 256          # Excel supports 16384; 256 is more than any real table.
MAX_ROWS_PER_TABLE = 10_000
MAX_SECTIONS = 200


@dataclass
class Table:
    """A tabular block. Headers go in the first row; rows match headers'
    length (shorter rows are padded, longer rows are truncated — the
    renderer never raises on a ragged table, so a user editing JSON by
    hand doesn't get a stack trace for a missing cell)."""

    headers: List[str] = field(default_factory=list)
    rows: List[List[str]] = field(default_factory=list)
    caption: str = ""

    def normalised_rows(self) -> List[List[str]]:
        raw_width = (
            len(self.headers) if self.headers
            else max((len(r) for r in self.rows), default=0)
        )
        # Cap width BEFORE padding — otherwise a row of [""] padded to
        # claimed_width=10_000_000 blows out memory from one cell.
        width = min(raw_width, MAX_COLS)
        rows = self.rows[:MAX_ROWS_PER_TABLE]
        out: List[List[str]] = []
        for row in rows:
            if len(row) < width:
                out.append(list(row[:width]) + [""] * (width - len(row)))
            else:
                out.append(list(row[:width]))
        return out


@dataclass
class Section:
    """One block of the document.

    `level` only matters for .docx and .pptx (heading hierarchy /
    slide title). For .xlsx, each section becomes its own sheet, so
    `level` is ignored and sheet names come from `heading`.
    """

    heading: str = ""
    level: int = 1
    body: List[str] = field(default_factory=list)       # paragraphs
    bullets: List[str] = field(default_factory=list)    # bullet list
    tables: List[Table] = field(default_factory=list)


@dataclass
class DocSpec:
    """A whole document, independent of output format."""

    title: str
    subtitle: str = ""
    author: str = ""
    sections: List[Section] = field(default_factory=list)


# --- construction from loose dicts -----------------------------------------


def from_dict(data: dict) -> DocSpec:
    """Build a DocSpec from a dict loaded from JSON.

    Accepts the minimum shape — just `title` plus `sections`. Everything
    else is optional. Unknown keys are ignored so a user adding comments
    to their JSON ("notes": "...") doesn't break parsing.
    """
    if not isinstance(data, dict):
        raise TypeError("spec must be a JSON object")
    title = str(data.get("title") or "Untitled")
    sections_raw = data.get("sections") or []
    if not isinstance(sections_raw, list):
        raise TypeError("spec.sections must be a list")

    sections: List[Section] = []
    for raw in sections_raw[:MAX_SECTIONS]:
        if not isinstance(raw, dict):
            continue
        tables: List[Table] = []
        for t in (raw.get("tables") or [])[:MAX_SECTIONS]:
            if not isinstance(t, dict):
                continue
            headers_raw = t.get("headers") or []
            rows_raw = t.get("rows") or []
            # Hard caps per table: columns, rows, and cell count. The
            # cell-count cap stops a row × col product that squeaks
            # past the individual caps from allocating gigabytes.
            headers = [str(h) for h in headers_raw[:MAX_COLS]]
            rows = [
                [str(c) for c in (r or [])[:MAX_COLS]]
                for r in rows_raw[:MAX_ROWS_PER_TABLE]
            ]
            tables.append(Table(headers=headers, rows=rows, caption=str(t.get("caption") or "")))
        sections.append(
            Section(
                heading=str(raw.get("heading") or ""),
                level=int(raw.get("level") or 1),
                body=[str(p) for p in (raw.get("body") or [])],
                bullets=[str(b) for b in (raw.get("bullets") or [])],
                tables=tables,
            )
        )

    return DocSpec(
        title=title,
        subtitle=str(data.get("subtitle") or ""),
        author=str(data.get("author") or ""),
        sections=sections,
    )
