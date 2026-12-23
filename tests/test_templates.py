"""Tests for the template builders.

Every builder should produce a DocSpec from a typical data dict, and
degrade to an empty-but-valid DocSpec when given an empty dict rather
than raising.
"""

from __future__ import annotations

import pytest

from docgen import templates
from docgen.spec import DocSpec


@pytest.mark.parametrize("name", list(templates.REGISTRY))
def test_builder_accepts_empty_dict(name):
    spec = templates.build(name, {})
    assert isinstance(spec, DocSpec)
    assert spec.title  # a template with no data still produces some title


def test_resume_shape():
    spec = templates.build("resume", {
        "name": "Ada",
        "email": "a@b",
        "summary": "Hi",
        "experience": [{"title": "Role", "company": "Co", "dates": "2020", "highlights": ["X"]}],
        "skills": ["Py"],
    })
    assert spec.title == "Ada"
    assert any(s.heading == "Summary" for s in spec.sections)
    assert any(s.heading == "Experience" for s in spec.sections)
    assert any(s.heading == "Skills" for s in spec.sections)


def test_invoice_totals_line():
    spec = templates.build("invoice", {
        "number": "001", "from": "A", "to": "B", "currency": "USD",
        "items": [
            {"description": "One", "qty": 2, "price": 10},
            {"description": "Two", "qty": 1, "price": 5.5},
        ],
    })
    items_section = [s for s in spec.sections if s.heading == "Items"][0]
    rows = items_section.tables[0].rows
    # Last row is the totals line.
    assert rows[-1][-1].startswith("25.50")
    assert rows[-1][-1].endswith("USD")


def test_unknown_template_raises():
    with pytest.raises(KeyError):
        templates.build("does-not-exist", {})
