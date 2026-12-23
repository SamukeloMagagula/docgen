"""Render a DocSpec to a .docx file via python-docx.

Headings nest by `Section.level`. Bullets go into the "List Bullet"
style that Word ships with. Tables use the "Light Grid Accent 1"
built-in style so they look like a document table, not a code dump.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from .spec import DocSpec


def render(spec: DocSpec, out: Path) -> Path:
    doc = Document()

    doc.add_heading(spec.title, level=0)
    if spec.subtitle:
        p = doc.add_paragraph(spec.subtitle)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.italic = True
    if spec.author:
        p = doc.add_paragraph(spec.author)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    for section in spec.sections:
        if section.heading:
            # Word's heading hierarchy goes 1–9; clamp defensively.
            lvl = max(1, min(section.level, 9))
            doc.add_heading(section.heading, level=lvl)
        for paragraph in section.body:
            doc.add_paragraph(paragraph)
        for bullet in section.bullets:
            doc.add_paragraph(bullet, style="List Bullet")
        for table in section.tables:
            if table.caption:
                p = doc.add_paragraph(table.caption)
                for run in p.runs:
                    run.italic = True
            headers = table.normalised_headers() or (
                [""] * (max((len(r) for r in table.rows[:1]), default=0))
            )
            rows = table.normalised_rows()
            width = len(headers)
            if width == 0:
                continue
            tbl = doc.add_table(rows=1 + len(rows), cols=width)
            try:
                tbl.style = "Light Grid Accent 1"
            except KeyError:
                # Older python-docx or a stripped template may not have
                # this style — leave the default rather than crash.
                pass
            for i, h in enumerate(headers):
                cell = tbl.rows[0].cells[i]
                cell.text = h
                for run in cell.paragraphs[0].runs:
                    run.bold = True
            for r, row in enumerate(rows, start=1):
                for c, cell_text in enumerate(row):
                    tbl.rows[r].cells[c].text = cell_text

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out
