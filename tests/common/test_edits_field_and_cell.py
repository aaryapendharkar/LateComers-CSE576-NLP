"""apply_edit: a field edit and a cell edit in the same edit (Dec 8, Person 2's request)."""
import copy

import pytest

from src.common.edits import EditError, apply_edit

TABLE = {"title": "Selected data", "unit_note": "in millions", "header": ["", "2019", "2018"],
         "rows": [["Revenue", "1,204", "1,100"], ["Total", "1,716", "1,500"]]}


def test_title_and_cell_in_one_edit():
    edit = {"field": "title", "field_old": "Selected data", "field_new": "Selected data (as restated)",
            "row": 1, "col": 1, "old": "1,204", "new": "1,312", "also_changed": [[2, 1, "1,716", "1,824"]]}
    out = apply_edit(TABLE, edit)
    assert out["title"] == "Selected data (as restated)"
    assert out["rows"][0][1] == "1,312" and out["rows"][1][1] == "1,824"
    assert TABLE["title"] == "Selected data" and TABLE["rows"][0][1] == "1,204"   # input untouched


def test_field_old_is_checked():
    edit = {"field": "title", "field_old": "Something else", "field_new": "x", "row": 1, "col": 1, "old": "1,204", "new": "9"}
    with pytest.raises(EditError, match="title is"):
        apply_edit(TABLE, edit)
    assert apply_edit(TABLE, edit, check_old=False)["title"] == "x"


def test_cell_old_is_still_checked_in_combined_edit():
    edit = {"field": "title", "field_old": "Selected data", "field_new": "x", "row": 1, "col": 1, "old": "WRONG", "new": "9"}
    with pytest.raises(EditError, match="cell"):
        apply_edit(TABLE, edit)


def test_combined_edit_without_field_keys_still_fails_as_before():
    # old/new are the cell's, so the field check sees the cell value: the error Person 2 hit
    edit = {"field": "title", "row": 1, "col": 1, "old": "1,204", "new": "1,312"}
    with pytest.raises(EditError):
        apply_edit(TABLE, edit)


def test_existing_edit_shapes_unchanged():
    unit = {"field": "unit_note", "old": "in millions", "new": "in thousands"}
    assert apply_edit(TABLE, unit)["unit_note"] == "in thousands"
    hdr = {"field": "header", "old": ["", "2019", "2018"], "new": ["", "2018", "2019"]}
    assert apply_edit(TABLE, hdr)["header"] == ["", "2018", "2019"]
    cell = {"row": 1, "col": 1, "old": "1,204", "new": "1,312", "also_changed": []}
    out = apply_edit(TABLE, cell)
    assert out["rows"][0][1] == "1,312" and out["title"] == TABLE["title"]
    with pytest.raises(EditError):
        apply_edit(TABLE, {"field": "unit_note", "old": "in thousands", "new": "x"})
    with pytest.raises(EditError):
        apply_edit(TABLE, {"field": "caption", "old": "", "new": "x"})


def test_doc_with_pre_post_text_and_combined_edit():
    doc = {"doc_id": "d", "table": copy.deepcopy(TABLE), "pre_text": "a", "post_text": "b"}
    out = apply_edit(doc, {"field": "title", "field_old": "Selected data", "field_new": "T2", "row": 1, "col": 2,
                           "old": "1,100", "new": "1,111", "post_text": "restated"})
    assert out["table"]["title"] == "T2" and out["table"]["rows"][0][2] == "1,111" and out["post_text"] == "restated"
