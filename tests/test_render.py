"""Smoke-level tests for the renderers.

We don't parse the resulting files — the libraries do that and have
their own test suites. What we care about is: given a DocSpec, the
output file exists, is non-trivial in size, and doesn't raise.
"""

from __future__ import annotations

from docgen import render_docx, render_pptx, render_xlsx, templates
from docgen.spec import DocSpec, Section, Table


def _sample_doc() -> DocSpec:
    return DocSpec(
        title="Smoke test",
        subtitle="covers every renderer",
        author="tests/",
        sections=[
            Section(
                heading="Intro",
                body=["This is a paragraph.", "And a second one."],
                bullets=["bullet a", "bullet b"],
            ),
            Section(
                heading="Numbers",
                tables=[
                    Table(
                        headers=["Metric", "Value"],
                        rows=[["speed", "fast"], ["cost", "low"]],
                    )
                ],
            ),
        ],
    )


def test_docx_render(tmp_path):
    out = tmp_path / "doc.docx"
    render_docx.render(_sample_doc(), out)
    assert out.exists() and out.stat().st_size > 1000


def test_xlsx_render(tmp_path):
    out = tmp_path / "doc.xlsx"
    render_xlsx.render(_sample_doc(), out)
    assert out.exists() and out.stat().st_size > 1000


def test_pptx_render(tmp_path):
    out = tmp_path / "doc.pptx"
    render_pptx.render(_sample_doc(), out)
    assert out.exists() and out.stat().st_size > 1000


def test_end_to_end_via_template(tmp_path):
    # Resume template → .docx. Anchors the whole pipeline.
    spec = templates.build("resume", {"name": "Ada", "summary": "Hi", "skills": ["Py"]})
    out = tmp_path / "resume.docx"
    render_docx.render(spec, out)
    assert out.exists()


def test_xlsx_sanitises_sheet_name(tmp_path):
    # Characters Excel refuses in sheet names must not crash the renderer.
    spec = DocSpec(
        title="T",
        sections=[Section(heading="Q1 / Q2 : forecast")],
    )
    out = tmp_path / "sheet.xlsx"
    render_xlsx.render(spec, out)
    assert out.exists()


def test_xlsx_neutralises_formula_injection(tmp_path):
    # Cells whose content starts with =, +, -, @ would otherwise
    # execute as formulas on open. The renderer must prefix them with
    # Excel's text-escape apostrophe so the content is treated as text.
    from openpyxl import load_workbook

    injected = [
        '=HYPERLINK("https://evil","click")',
        "+SUM(A1:A10)",
        "@cmd",
        "-2+2",
    ]
    spec = DocSpec(
        title="Payable To",
        sections=[Section(
            heading="Row",
            tables=[Table(
                headers=["Name", "Note"],
                rows=[[val, "normal"] for val in injected],
            )],
        )],
    )
    out = tmp_path / "formula.xlsx"
    render_xlsx.render(spec, out)
    wb = load_workbook(out)
    ws = wb["Row"]
    stored_values = [cell.value for row in ws.iter_rows() for cell in row if cell.value]
    for payload in injected:
        # Each value must be present and prefixed with an apostrophe —
        # the raw dangerous form must not exist anywhere in the sheet.
        assert ("'" + payload) in stored_values
        assert payload not in stored_values
