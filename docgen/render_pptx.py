"""Render a DocSpec to a .pptx file via python-pptx.

One title slide plus one content slide per section. Body paragraphs
and bullets go into the content placeholder; tables land as a native
PowerPoint table below the text.

Slide-layout indices come from python-pptx's default template:
  0 = Title Slide
  1 = Title and Content
  5 = Title Only
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

from .spec import DocSpec, Section


def _add_content_slide(prs: Presentation, section: Section) -> None:
    layout = prs.slide_layouts[1 if (section.body or section.bullets) else 5]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = section.heading or "Section"

    # The content placeholder isn't always index 1 — iterate instead.
    body_tf = None
    for shape in slide.placeholders:
        if shape.placeholder_format.idx == 1:
            body_tf = shape.text_frame
            break

    if body_tf is not None:
        first = True
        for para in section.body:
            p = body_tf.paragraphs[0] if first else body_tf.add_paragraph()
            p.text = para
            p.level = 0
            first = False
        for bullet in section.bullets:
            p = body_tf.paragraphs[0] if first else body_tf.add_paragraph()
            p.text = bullet
            p.level = 1 if section.body else 0
            first = False

    for table in section.tables:
        headers = table.normalised_headers()
        rows = table.normalised_rows()
        width = len(headers) if headers else (len(rows[0]) if rows else 0)
        if width == 0:
            continue
        row_count = (1 if headers else 0) + len(rows)
        left = Inches(0.5)
        top = Inches(4.0)
        w = Inches(9.0)
        h = Inches(0.4 * row_count + 0.2)
        shape = slide.shapes.add_table(row_count, width, left, top, w, h)
        tbl = shape.table
        start_row = 0
        if headers:
            for c, h_text in enumerate(headers):
                cell = tbl.cell(0, c)
                cell.text = h_text
                for paragraph in cell.text_frame.paragraphs:
                    for run in paragraph.runs:
                        run.font.bold = True
                        run.font.size = Pt(14)
            start_row = 1
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                tbl.cell(start_row + r, c).text = val


def render(spec: DocSpec, out: Path) -> Path:
    prs = Presentation()

    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = spec.title
    if title_slide.placeholders[1]:
        parts = [p for p in (spec.subtitle, spec.author) if p]
        title_slide.placeholders[1].text = " \u2022 ".join(parts) if parts else ""

    for section in spec.sections:
        _add_content_slide(prs, section)

    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return out
