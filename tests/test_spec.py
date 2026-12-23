"""Tests for the IR: DocSpec / Section / Table and loose-dict parsing."""

from __future__ import annotations

import pytest

from docgen.spec import DocSpec, Section, Table, from_dict


def test_from_dict_minimal():
    spec = from_dict({"title": "Hello"})
    assert isinstance(spec, DocSpec)
    assert spec.title == "Hello"
    assert spec.sections == []


def test_from_dict_full_shape():
    spec = from_dict({
        "title": "A",
        "subtitle": "B",
        "author": "C",
        "sections": [
            {
                "heading": "H",
                "level": 2,
                "body": ["p1", "p2"],
                "bullets": ["b1"],
                "tables": [{"headers": ["x", "y"], "rows": [["1", "2"]]}],
            }
        ],
    })
    assert spec.subtitle == "B"
    assert spec.author == "C"
    assert len(spec.sections) == 1
    s = spec.sections[0]
    assert s.level == 2
    assert s.body == ["p1", "p2"]
    assert s.bullets == ["b1"]
    assert s.tables[0].headers == ["x", "y"]
    assert s.tables[0].rows == [["1", "2"]]


def test_from_dict_ignores_unknown_keys():
    # So users can keep comments in their JSON without breaking parsing.
    spec = from_dict({"title": "T", "_comment": "ignore me", "notes": "!"})
    assert spec.title == "T"


def test_from_dict_rejects_non_object():
    with pytest.raises(TypeError):
        from_dict([])  # type: ignore[arg-type]


def test_from_dict_rejects_non_list_sections():
    with pytest.raises(TypeError):
        from_dict({"title": "T", "sections": "nope"})


def test_table_normalisation_pads_short_rows():
    t = Table(headers=["a", "b", "c"], rows=[["1", "2"], ["x", "y", "z", "extra"]])
    rows = t.normalised_rows()
    assert rows == [["1", "2", ""], ["x", "y", "z"]]


def test_table_normalisation_with_no_headers_uses_widest_row():
    t = Table(headers=[], rows=[["1", "2"], ["x"]])
    rows = t.normalised_rows()
    assert rows == [["1", "2"], ["x", ""]]
