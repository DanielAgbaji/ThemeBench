"""Code-page acceptance tests with Streamlit AppTest (synthetic project only). Author: Daniel Agbaji"""
import os
import time

import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT, coding_rows, table_counts

APP = str(ROOT / "app.py")


def open_code_page(path, timeout=30):
    os.environ["THEMEBENCH_PROJECT"] = path
    at = AppTest.from_file(APP, default_timeout=timeout)
    at.run()
    at.sidebar.radio[0].set_value("3 · Code").run()
    assert not at.exception, [str(e) for e in at.exception]
    return at


def focus_multiselect(at):
    """The first multiselect on the page belongs to the 'Current uncoded turn' card."""
    return at.multiselect[0]


def test_select_suggested_code_persists_with_autosuggest_on(project):
    path, tid = project
    at = open_code_page(path)
    ms = focus_multiselect(at)
    seg_id = int(ms.key.split("_")[-1])
    presel = list(ms.value)
    assert presel, "focus card should be pre-selected with auto-suggest codes"
    # pre-selection alone must not be saved
    assert coding_rows(path) == []
    # user edits the widget: keep the suggestions and add D11 (itself a keyword-suggested code in this project)
    wanted = sorted(set(presel) | {"D11 Cost/sustainment"})
    ms.set_value(wanted).run()
    assert not at.exception
    assert sorted(c for s, c in coding_rows(path) if s == seg_id) == wanted
    # survives a full reload
    at2 = open_code_page(path)
    assert sorted(c for s, c in coding_rows(path) if s == seg_id) == wanted
    assert not at2.exception


def test_toggle_autosuggest_changes_zero_rows(project):
    path, tid = project
    at = open_code_page(path)
    ms = focus_multiselect(at)
    seg_id = int(ms.key.split("_")[-1])
    at.button(key=f"acc_{seg_id}").click().run()   # store the pre-selected suggestions (D6-style overlap with suggester)
    rows_before = coding_rows(path)
    counts_before = table_counts(path)
    assert rows_before, "need at least one stored coding for this test"
    # re-fetch the toggle from the current element tree each time: AppTest replays a stale tree's
    # button-click state, which a browser never does, and that would corrupt this check.
    at.sidebar.toggle[0].set_value(False).run()
    assert not at.exception
    at.sidebar.toggle[0].set_value(True).run()
    assert not at.exception
    at.sidebar.toggle[0].set_value(False).run()
    assert coding_rows(path) == rows_before
    assert table_counts(path) == counts_before


def test_accept_and_clear_buttons(project):
    path, tid = project
    at = open_code_page(path)
    ms = focus_multiselect(at)
    seg_id = int(ms.key.split("_")[-1])
    presel = sorted(ms.value)
    at.button(key=f"acc_{seg_id}").click().run()
    assert sorted(c for s, c in coding_rows(path) if s == seg_id) == presel
    # the focus moves on; the counter is correct immediately (Bug 6)
    md = " ".join(m.value for m in at.markdown)
    assert "reviewed 1 /" in md
    ms2 = focus_multiselect(at)
    seg2 = int(ms2.key.split("_")[-1])
    assert seg2 != seg_id
    at.button(key=f"clr_{seg2}").click().run()
    assert [c for s, c in coding_rows(path) if s == seg2] == []
    md = " ".join(m.value for m in at.markdown)
    assert "reviewed 2 /" in md


def test_add_code_selectbox_adds_exactly_one(project):
    path, tid = project
    at = open_code_page(path)
    ms = focus_multiselect(at)
    seg_id = int(ms.key.split("_")[-1])
    add = next(s for s in at.selectbox if s.key == f"add_Daniel_{seg_id}")
    assert "B1 Conditional trust in flag" in add.options
    add.set_value("B1 Conditional trust in flag").run()
    assert not at.exception
    saved = [c for s, c in coding_rows(path) if s == seg_id]
    assert "B1 Conditional trust in flag" in saved
    assert not any(c.startswith("B10") or c.startswith("B11") for c in saved)


def test_create_and_apply_attaches_new_code(project):
    path, tid = project
    at = open_code_page(path)
    ms = focus_multiselect(at)
    seg_id = int(ms.key.split("_")[-1])
    at.text_input(key=f"nc_{seg_id}").set_value("D13 Union constraints")
    at.selectbox(key=f"nrq_{seg_id}").set_value("RQ3d")
    at.button(key=f"nb_{seg_id}").click().run()
    assert not at.exception
    assert "D13 Union constraints" in [c for s, c in coding_rows(path) if s == seg_id]
    # reload: still attached and the widget shows it
    at2 = open_code_page(path)
    vals = [v for m in at2.multiselect for v in m.value]
    assert "D13 Union constraints" in vals


def test_large_transcript_is_paginated_and_responsive(big_project):
    path, tid = big_project
    t0 = time.time()
    at = open_code_page(path, timeout=60)
    first = time.time() - t0
    # participant-only default + 25 per page + focus card => at most 26 code widgets rendered
    assert len(at.multiselect) <= 26
    md = " ".join(m.value for m in at.markdown)
    assert "200 participant turns" in md
    # ten interactions in a row stay alive and each one saves
    for i in range(10):
        ms = focus_multiselect(at)
        seg_id = int(ms.key.split("_")[-1])
        at.button(key=f"acc_{seg_id}").click().run()
        assert not at.exception
        assert f"reviewed {i + 1} /" in " ".join(m.value for m in at.markdown)
    assert first < 60


def test_redaction_from_code_page(project):
    path, tid = project
    at = open_code_page(path)
    before = table_counts(path)
    at.expander  # the find/replace lives in an expander; widgets are reachable by key regardless
    at.text_input(key=f"rfind_{tid}").set_value("Riverbend Water").run()
    at.selectbox(key=f"rrepl_{tid}").set_value("[ORG]").run()
    assert any(b.key == f"rapply_{tid}" for b in at.button), [b.key for b in at.button][:5]
    at.button(key=f"rapply_{tid}").click().run()
    assert not at.exception
    from themebench.store import Store
    db = Store(path)
    assert db.count_text_matches(tid, "Riverbend Water") == (0, 0)
    assert len(db.redaction_log(tid)) >= 1
    db.close()
    assert table_counts(path) == before
