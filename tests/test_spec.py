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


def test_table_post_init_caps_direct_construction():
    # Caps must fire on direct Table(...) too — not just via from_dict.
    # Otherwise a template builder bypassing from_dict could land
    # oversized data straight into the IR.
    from docgen.spec import MAX_COLS, MAX_ROWS_PER_TABLE
    t = Table(
        headers=[str(i) for i in range(5_000)],
        rows=[["a"] * 10 for _ in range(100_000)],
    )
    assert len(t.headers) == MAX_COLS
    assert len(t.rows) == MAX_ROWS_PER_TABLE


def test_docspec_rejects_aggregate_cell_overflow():
    # One table under the per-table cap, but two together push past
    # the whole-document budget. The DocSpec init must refuse rather
    # than silently truncate — truncation is hard to notice.
    import pytest
    from docgen.spec import MAX_COLS, MAX_ROWS_PER_TABLE

    big_table = Table(
        headers=[str(i) for i in range(MAX_COLS)],
        rows=[["x"] * MAX_COLS for _ in range(MAX_ROWS_PER_TABLE)],
    )
    with pytest.raises(ValueError):
        DocSpec(
            title="t",
            sections=[
                Section(heading="a", tables=[big_table]),
                Section(heading="b", tables=[big_table]),
            ],
        )


def test_from_dict_caps_table_dimensions():
    # Headers claiming 50k columns and rows claiming 200k rows must be
    # sliced down to the hard caps during parse — before any padding
    # runs in normalised_rows. That's the real amplification defence.
    from docgen.spec import MAX_COLS, MAX_ROWS_PER_TABLE
    spec = from_dict({
        "title": "t",
        "sections": [{
            "heading": "x",
            "tables": [{
                "headers": [str(i) for i in range(50_000)],
                "rows": [["a"] for _ in range(200_000)],
            }],
        }],
    })
    table = spec.sections[0].tables[0]
    assert len(table.headers) == MAX_COLS
    assert len(table.rows) == MAX_ROWS_PER_TABLE


def test_normalised_rows_caps_pad_width():
    # If headers somehow claim more cols than MAX_COLS, the padded row
    # cannot be longer than MAX_COLS — even if construction skips caps.
    from docgen.spec import MAX_COLS
    t = Table(headers=[str(i) for i in range(MAX_COLS + 50)], rows=[["x"]])
    rows = t.normalised_rows()
    assert len(rows[0]) == MAX_COLS
