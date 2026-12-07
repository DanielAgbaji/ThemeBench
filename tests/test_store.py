"""Store-level tests: migration, speaker relabel, redaction, create-and-apply. Author: Daniel Agbaji"""
import sqlite3

from themebench.store import Store, SCHEMA_VERSION
from conftest import table_counts


def test_old_project_opens_and_migrates(old_version_db):
    before = table_counts(old_version_db)
    db = Store(old_version_db)
    assert db.schema_version() == SCHEMA_VERSION
    tables = {r[0] for r in db.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "redactions" in tables
    # existing rows untouched
    assert db.codings_for_segment(2, "Daniel") == ["A1 Faster detection"]
    assert db.note_for_segment(2, "Daniel") == "memo text"
    assert db.codes()[0]["code"] == "A1 Faster detection"
    db.close()
    after = table_counts(old_version_db)
    assert before == after
    # reopening is idempotent
    Store(old_version_db).close()
    assert table_counts(old_version_db) == before


def test_rename_speaker_changes_only_labels(project):
    path, tid = project
    db = Store(path)
    db.set_codings(db.segments(tid)[1]["id"], "Daniel", ["A1 Faster detection"])
    db.set_note(db.segments(tid)[1]["id"], "Daniel", "keep me")
    db.close()
    before = table_counts(path)
    db = Store(path)
    labels = {r["speaker"] for r in db.speaker_labels(tid) if r["role"] == "P"}
    assert labels == {"Riverbend Water"}
    n = db.rename_speaker(tid, "P09", role="P")
    assert n == 12
    assert {r["speaker"] for r in db.speaker_labels(tid) if r["role"] == "P"} == {"P09"}
    assert {r["speaker"] for r in db.speaker_labels(tid) if r["role"] == "I"} == {"Daniel"}
    # text untouched (the org name inside the text is a separate redaction step)
    assert "Riverbend Water" in db.segments(tid)[1]["text"]
    assert db.codings_for_segment(db.segments(tid)[1]["id"], "Daniel") == ["A1 Faster detection"]
    assert db.note_for_segment(db.segments(tid)[1]["id"], "Daniel") == "keep me"
    log = db.redaction_log(tid)
    assert len(log) == 12 and all(r["field"] == "speaker" for r in log)
    # second run is a no-op
    assert db.rename_speaker(tid, "P09", role="P") == 0
    db.close()
    after = table_counts(path)
    assert before == after


def test_redact_text_logs_and_keeps_ids(project):
    path, tid = project
    db = Store(path)
    seg = db.segments(tid)[1]
    db.set_codings(seg["id"], "Daniel", ["A1 Faster detection"])
    before = table_counts(path)
    turns, occ = db.count_text_matches(tid, "Turn")
    assert turns == 12 and occ == 12
    t, o = db.redact_text(tid, "turn", "[REDACTED]")   # case-insensitive whole word
    assert (t, o) == (12, 12)
    texts = [s["text"] for s in db.segments(tid) if s["role"] == "P"]
    assert all("[REDACTED]" in x and "Turn " not in x for x in texts)
    assert db.codings_for_segment(seg["id"], "Daniel") == ["A1 Faster detection"]
    assert table_counts(path) == before
    log = db.redaction_log(tid)
    assert len(log) == 12 and all(r["field"] == "text" and len(r["old_hash"]) == 64 for r in log)
    # single-turn scope and no partial-word matches
    t2, o2 = db.redact_text(tid, "REDACT", "[X]", segment_id=seg["id"])  # 'REDACT' is inside '[REDACTED]' -> no whole-word match
    assert (t2, o2) == (0, 0)
    db.close()


def test_add_code_and_apply_is_atomic(project):
    path, tid = project
    db = Store(path)
    seg = db.segments(tid)[1]
    name = db.add_code_and_apply(seg["id"], "Daniel", "D13 Union constraints", "RQ3d")
    assert name == "D13 Union constraints"
    assert "D13 Union constraints" in {c["code"] for c in db.codes()}
    assert db.codings_for_segment(seg["id"], "Daniel") == ["D13 Union constraints"]
    # applying the same code to another turn does not duplicate the code row
    seg2 = db.segments(tid)[3]
    db.add_code_and_apply(seg2["id"], "Daniel", "D13 Union constraints", "RQ3d")
    assert sum(1 for c in db.codes() if c["code"] == "D13 Union constraints") == 1
    db.close()


def test_backup_creates_copy(project):
    path, _ = project
    db = Store(path)
    bak = db.backup("t")
    db.close()
    assert bak.endswith(".bak_t")
    con = sqlite3.connect(bak)
    assert con.execute("SELECT COUNT(*) FROM segments").fetchone()[0] == 24
    con.close()
