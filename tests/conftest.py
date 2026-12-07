"""Synthetic fixtures for ThemeBench tests. No real study data are used or needed.

Author: Daniel Agbaji
"""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from themebench.store import Store  # noqa: E402
from themebench.parsers import parse_txt, tag_questions  # noqa: E402
from suggest_codes import run_suggestions  # noqa: E402

# Schema exactly as shipped before the redactions log existed (schema version 1).
OLD_SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (
  code TEXT PRIMARY KEY, grp TEXT, interview_order INTEGER, session_date TEXT, recorded TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS transcripts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, participant_code TEXT, filename TEXT, imported_at TEXT);
CREATE TABLE IF NOT EXISTS segments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, transcript_id INTEGER, idx INTEGER, speaker TEXT, role TEXT, start TEXT, text TEXT, question TEXT);
CREATE TABLE IF NOT EXISTS codes (
  code TEXT PRIMARY KEY, rq TEXT, definition TEXT, keywords TEXT, kind TEXT, theme TEXT);
CREATE TABLE IF NOT EXISTS codings (
  id INTEGER PRIMARY KEY, segment_id INTEGER, code TEXT, coder TEXT, memo TEXT, created_at TEXT,
  UNIQUE(segment_id, code, coder));
CREATE TABLE IF NOT EXISTS segment_notes (
  segment_id INTEGER, coder TEXT, note TEXT, PRIMARY KEY(segment_id, coder));
CREATE TABLE IF NOT EXISTS themes (name TEXT PRIMARY KEY, rq TEXT, description TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""

PARTICIPANT_LINES = [
    "It would be faster than what we do today, we would see it days sooner.",
    "The cost is what worries me, who would pay for the subscription and the maintenance.",
    "We would need to monitor it and audit the results, some kind of monitoring routine.",
    "Privacy and retention rules matter before any customer data goes to a vendor.",
    "Honestly I am not sure, it depends.",
    "Yes.",
    "Pool filling in summer would trigger it, irrigation season too.",
    "I would want to see the source readings and the baseline before I trust the flag.",
]
QUESTION_LINES = [
    "Compared with how leaks are detected and communicated today, what value, if any, would this prototype add?",
    "What would it cost in money, staff time and ongoing maintenance to sustain this prototype after a pilot?",
    "Before you would accept this prototype for an internal pilot, what testing or evidence would you expect?",
    "What data-governance and privacy controls are essential before meter and customer data are used with a generative AI service?",
]


def synthetic_transcript(n_pairs, org="Riverbend Water"):
    lines = []
    for i in range(n_pairs):
        lines.append(f"Daniel: {QUESTION_LINES[i % len(QUESTION_LINES)]}")
        mention = f" Here at {org} we see that." if i == 0 else ""
        lines.append(f"{org}: {PARTICIPANT_LINES[i % len(PARTICIPANT_LINES)]} Turn {i}.{mention}")
    return "\n".join(lines)


def build_project(path, n_pairs=12, org="Riverbend Water", with_suggestions=True):
    db = Store(path)
    db.upsert_participant("P09", "OPS", 9, "2026-10-22", "Y", "")
    turns = parse_txt(synthetic_transcript(n_pairs, org), ("interviewer", "daniel", "agbaji"))
    qs = tag_questions(turns)
    tid = db.add_transcript("P09", "P09.txt", turns, qs)
    db.close()
    if with_suggestions:
        run_suggestions(path, participants=["P09"], replace=True)
    return tid


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "test.tbdb"
    tid = build_project(str(p))
    return str(p), tid


@pytest.fixture
def big_project(tmp_path):
    p = tmp_path / "big.tbdb"
    tid = build_project(str(p), n_pairs=200)  # 400 speaker turns, 200 participant turns
    return str(p), tid


@pytest.fixture
def old_version_db(tmp_path):
    """A project file written by the previous version (no redactions table, no schema_version)."""
    p = tmp_path / "old.tbdb"
    con = sqlite3.connect(str(p))
    con.executescript(OLD_SCHEMA)
    con.execute("INSERT INTO participants VALUES ('P01','DATA',1,'2026-10-14','Y','')")
    con.execute("INSERT INTO transcripts(participant_code, filename, imported_at) VALUES ('P01','P01.docx','2026-10-18')")
    con.executemany("INSERT INTO segments(transcript_id, idx, speaker, role, start, text, question) VALUES (1,?,?,?,NULL,?,?)",
                    [(0, "Interviewer", "I", "What value would it add?", "Q5"), (1, "Old Org Name", "P", "It would be faster. Old Org Name is small.", "Q5")])
    con.execute("INSERT INTO codes VALUES ('A1 Faster detection','RQ3a','','[\"faster\"]','a priori','')")
    con.execute("INSERT INTO codings(segment_id, code, coder, memo, created_at) VALUES (2,'A1 Faster detection','Daniel','','2026-10-18')")
    con.execute("INSERT INTO segment_notes VALUES (2,'Daniel','memo text')")
    con.commit()
    con.close()
    return str(p)


def coding_rows(path, coder="Daniel"):
    con = sqlite3.connect(path)
    rows = con.execute("SELECT segment_id, code FROM codings WHERE coder=? ORDER BY 1,2", (coder,)).fetchall()
    con.close()
    return rows


def table_counts(path):
    con = sqlite3.connect(path)
    out = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("segments", "codings", "segment_notes", "codes")}
    out["segment_ids"] = [r[0] for r in con.execute("SELECT id FROM segments ORDER BY id")]
    con.close()
    return out
