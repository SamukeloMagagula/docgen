"""Render a DocSpec to a .xlsx file via openpyxl.

Each `Section` becomes one worksheet. Within the sheet we lay out
body paragraphs, bullets, then any tables. The first worksheet
("Summary") carries the document title, subtitle and author so the
file opens to something that looks intentional.

Sheet names in Excel can be at most 31 chars and can't contain
`:\\/?*[]` — the renderer sanitises them before using.
"""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .spec import DocSpec, Section

_INVALID_SHEET_CHARS = re.compile(r"[:\\/?*\[\]]")
_TITLE_FILL = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
_HEADER_FILL = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")

# Excel treats a cell whose text starts with one of these as a formula
# on open. A resume with `name = "=HYPERLINK(...)"` would otherwise
# execute on the recipient's machine. Every user-supplied string goes
# through _text() so leading formula triggers are neutralised with
# openpyxl's `quotePrefix` + explicit string type.
_FORMULA_LEADERS = ("=", "+", "-", "@", "\t", "\r")


def _write_text(cell, value) -> None:
    """Write `value` to `cell` as literal text, never as a formula.

    Excel evaluates a cell whose string starts with `=`, `+`, `-` or
    `@` on open — a stored "=HYPERLINK(...)" is remote-code-execution-
    adjacent on the recipient's machine (CSV / XLSX injection, OWASP).
    Defence is Excel's own text-escape convention: prepend a single
    apostrophe so the cell is parsed as literal text. We also force
    `data_type = "s"` so openpyxl can't reinterpret the string as a
    formula during save.
    """
    if isinstance(value, str):
        if value and value[0] in _FORMULA_LEADERS:
            value = "'" + value
        cell.value = value
        cell.data_type = "s"
    else:
        cell.value = value


def _safe_sheet_name(name: str, used: set) -> str:
    cleaned = _INVALID_SHEET_CHARS.sub(" ", name).strip() or "Sheet"
    cleaned = cleaned[:31]
    base = cleaned
    i = 2
    while cleaned.casefold() in used:
        suffix = f" ({i})"
        cleaned = (base[: 31 - len(suffix)] + suffix)
        i += 1
    used.add(cleaned.casefold())
    return cleaned


def _write_section(ws, section: Section) -> None:
    row = 1
    if section.heading:
        cell = ws.cell(row=row, column=1)
        _write_text(cell, section.heading)
        cell.font = Font(size=14, bold=True)
        row += 2
    for para in section.body:
        c = ws.cell(row=row, column=1)
        _write_text(c, para)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        row += 1
    if section.body:
        row += 1
    for bullet in section.bullets:
        _write_text(ws.cell(row=row, column=1), f"\u2022 {bullet}")
        row += 1
    if section.bullets:
        row += 1

    for table in section.tables:
        if table.caption:
            cell = ws.cell(row=row, column=1)
            _write_text(cell, table.caption)
            cell.font = Font(italic=True)
            row += 1
        headers = table.normalised_headers()
        if headers:
            for i, h in enumerate(headers, start=1):
                cell = ws.cell(row=row, column=i)
                _write_text(cell, h)
                cell.font = Font(bold=True)
                cell.fill = _HEADER_FILL
            row += 1
        for data_row in table.normalised_rows():
            for i, val in enumerate(data_row, start=1):
                _write_text(ws.cell(row=row, column=i), val)
            row += 1
        row += 1

    # Give every used column a sensible width so the sheet opens
    # readable instead of flashing a wall of `#####`.
    for col in range(1, ws.max_column + 1):
        letter = get_column_letter(col)
        longest = 0
        for cell in ws[letter]:
            val = str(cell.value) if cell.value is not None else ""
            # cap per-cell contribution so one giant paragraph doesn't
            # force a 400-char column.
            longest = max(longest, min(len(val), 60))
        ws.column_dimensions[letter].width = max(12, min(longest + 2, 60))


def render(spec: DocSpec, out: Path) -> Path:
    wb = Workbook()
    used: set = set()

    summary = wb.active
    summary.title = _safe_sheet_name("Summary", used)
    title_cell = summary.cell(row=1, column=1)
    _write_text(title_cell, spec.title)
    title_cell.font = Font(size=18, bold=True, color="FFFFFF")
    title_cell.fill = _TITLE_FILL
    summary.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6)
    row = 2
    if spec.subtitle:
        c = summary.cell(row=row, column=1)
        _write_text(c, spec.subtitle)
        c.font = Font(italic=True)
        row += 1
    if spec.author:
        _write_text(summary.cell(row=row, column=1), spec.author)
        row += 1
    summary.column_dimensions["A"].width = 60

    for section in spec.sections:
        name = _safe_sheet_name(section.heading or "Section", used)
        ws = wb.create_sheet(title=name)
        _write_section(ws, section)

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
