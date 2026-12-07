"""SQLite project store. One .tbdb file per study, kept on UNT-approved storage.

Author: Daniel Agbaji
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from .protocol import CODEBOOK

SCHEMA = """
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
CREATE TABLE IF NOT EXISTS redactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, transcript_id INTEGER, segment_id INTEGER, field TEXT,
  old_hash TEXT, new_text TEXT, created_at TEXT);
"""
SCHEMA_VERSION = 2  # 1 = original tables; 2 = + redactions log (additive, backwards compatible)


class Store:
    def __init__(self, path):
        self.path = str(path)
        self.con = sqlite3.connect(self.path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        self._migrate()
        if self.con.execute("SELECT COUNT(*) FROM codes").fetchone()[0] == 0:
            self.seed_codebook()

    def _migrate(self):
        """Additive migrations only. Existing rows (segments, codings, notes) are never rewritten here."""
        cur = int(self.get("schema_version", "1") or 1)
        if cur < 2:
            # redactions table is created by SCHEMA (CREATE TABLE IF NOT EXISTS); just record the version.
            self.con.execute("INSERT INTO settings(key, value) VALUES ('schema_version', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(SCHEMA_VERSION),))
            self.con.commit()

    def schema_version(self):
        return int(self.get("schema_version", "1") or 1)

    # ---- codebook
    def seed_codebook(self):
        self.con.executemany(
            "INSERT OR IGNORE INTO codes(code, rq, definition, keywords, kind, theme) VALUES (?,?,?,?,?,?)",
            [(c, rq, d, json.dumps(k), "a priori", "") for c, rq, d, k in CODEBOOK])
        self.con.commit()

    def codes(self):
        rows = self.con.execute("SELECT * FROM codes ORDER BY kind, code").fetchall()
        return [dict(r, keywords=json.loads(r["keywords"] or "[]")) for r in rows]

    def codebook_tuples(self):
        return [(c["code"], c["rq"], c["definition"], c["keywords"]) for c in self.codes()]

    def upsert_code(self, code, rq, definition, keywords, kind="inductive", theme=""):
        self.con.execute(
            "INSERT INTO codes(code, rq, definition, keywords, kind, theme) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(code) DO UPDATE SET rq=excluded.rq, definition=excluded.definition, keywords=excluded.keywords, kind=excluded.kind, theme=excluded.theme",
            (code.strip(), rq, definition, json.dumps([k.strip() for k in keywords if k.strip()]), kind, theme))
        self.con.commit()

    def delete_code(self, code):
        self.con.execute("DELETE FROM codes WHERE code=?", (code,))
        self.con.execute("DELETE FROM codings WHERE code=?", (code,))
        self.con.commit()

    def rename_code(self, old, new):
        self.con.execute("UPDATE codes SET code=? WHERE code=?", (new, old))
        self.con.execute("UPDATE codings SET code=? WHERE code=?", (new, old))
        self.con.commit()

    # ---- themes
    def themes(self):
        return [dict(r) for r in self.con.execute("SELECT * FROM themes ORDER BY rq, name")]

    def upsert_theme(self, name, rq, description):
        self.con.execute("INSERT INTO themes(name, rq, description) VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET rq=excluded.rq, description=excluded.description", (name.strip(), rq, description))
        self.con.commit()

    def assign_theme(self, code, theme):
        self.con.execute("UPDATE codes SET theme=? WHERE code=?", (theme, code))
        self.con.commit()

    # ---- participants / transcripts
    def participants(self):
        return [dict(r) for r in self.con.execute("SELECT * FROM participants ORDER BY interview_order, code")]

    def upsert_participant(self, code, grp, order, date="", recorded="", notes=""):
        self.con.execute(
            "INSERT INTO participants(code, grp, interview_order, session_date, recorded, notes) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(code) DO UPDATE SET grp=excluded.grp, interview_order=excluded.interview_order, session_date=excluded.session_date, recorded=excluded.recorded, notes=excluded.notes",
            (code.strip(), grp, order, date, recorded, notes))
        self.con.commit()

    def add_transcript(self, participant_code, filename, turns, questions):
        cur = self.con.execute("INSERT INTO transcripts(participant_code, filename, imported_at) VALUES (?,?,?)",
                               (participant_code, filename, datetime.now().isoformat(timespec="seconds")))
        tid = cur.lastrowid
        self.con.executemany(
            "INSERT INTO segments(transcript_id, idx, speaker, role, start, text, question) VALUES (?,?,?,?,?,?,?)",
            [(tid, t["idx"], t["speaker"], t["role"], t.get("start"), t["text"], q) for t, q in zip(turns, questions)])
        self.con.commit()
        return tid

    def transcripts(self):
        return [dict(r) for r in self.con.execute(
            "SELECT t.*, p.grp, p.interview_order, (SELECT COUNT(*) FROM segments s WHERE s.transcript_id=t.id) AS n_segments "
            "FROM transcripts t LEFT JOIN participants p ON p.code=t.participant_code ORDER BY p.interview_order, t.id")]

    def delete_transcript(self, tid):
        self.con.execute("DELETE FROM codings WHERE segment_id IN (SELECT id FROM segments WHERE transcript_id=?)", (tid,))
        self.con.execute("DELETE FROM segment_notes WHERE segment_id IN (SELECT id FROM segments WHERE transcript_id=?)", (tid,))
        self.con.execute("DELETE FROM segments WHERE transcript_id=?", (tid,))
        self.con.execute("DELETE FROM transcripts WHERE id=?", (tid,))
        self.con.commit()

    def segments(self, tid):
        return [dict(r) for r in self.con.execute("SELECT * FROM segments WHERE transcript_id=? ORDER BY idx", (tid,))]

    def set_segment_question(self, seg_id, q):
        self.con.execute("UPDATE segments SET question=? WHERE id=?", (q, seg_id)); self.con.commit()

    def set_segment_role(self, seg_id, role):
        self.con.execute("UPDATE segments SET role=? WHERE id=?", (role, seg_id)); self.con.commit()

    # ---- de-identification maintenance (segment ids, codings and notes are never touched)
    @staticmethod
    def _h(text):
        import hashlib
        return hashlib.sha256((text or "").encode("utf-8")).hexdigest()

    def speaker_labels(self, tid):
        """Distinct speaker labels in one transcript with role and turn count (no transcript text)."""
        return [dict(r) for r in self.con.execute(
            "SELECT speaker, role, COUNT(*) AS n FROM segments WHERE transcript_id=? GROUP BY speaker, role ORDER BY role, n DESC", (tid,))]

    def rename_speaker(self, tid, new_label, role="P", old_label=None):
        """Replace the speaker label on the turns of one transcript (default: all participant turns).

        Only segments.speaker changes; ids, text, question tags, codings and notes stay as they are.
        Each changed turn is logged in `redactions` with field='speaker'. Returns the number of turns changed.
        """
        new_label = (new_label or "").strip()
        if not new_label:
            raise ValueError("new_label is empty")
        q = "SELECT id, speaker FROM segments WHERE transcript_id=? AND role=?"
        args = [tid, role]
        if old_label is not None:
            q += " AND speaker=?"
            args.append(old_label)
        rows = self.con.execute(q, args).fetchall()
        now = datetime.now().isoformat(timespec="seconds")
        n = 0
        for r in rows:
            if (r["speaker"] or "") == new_label:
                continue
            self.con.execute("UPDATE segments SET speaker=? WHERE id=?", (new_label, r["id"]))
            self.con.execute("INSERT INTO redactions(transcript_id, segment_id, field, old_hash, new_text, created_at) VALUES (?,?,?,?,?,?)",
                             (tid, r["id"], "speaker", self._h(r["speaker"]), new_label, now))
            n += 1
        self.con.commit()
        return n

    def redact_text(self, tid, find, replacement, segment_id=None, case_sensitive=False):
        """Replace `find` with `replacement` in the stored text of one turn or of every turn of a transcript.

        Whole-word, case-insensitive by default. Only segments.text changes; the change is logged per turn in
        `redactions` (old text hash, new text). Returns (turns_changed, occurrences_replaced).
        """
        import re
        find = (find or "").strip()
        if not find:
            raise ValueError("find is empty")
        pat = re.compile(r"(?<!\w)" + re.escape(find) + r"(?!\w)", 0 if case_sensitive else re.I)
        q = "SELECT id, text FROM segments WHERE transcript_id=?"
        args = [tid]
        if segment_id is not None:
            q += " AND id=?"
            args.append(segment_id)
        rows = self.con.execute(q, args).fetchall()
        now = datetime.now().isoformat(timespec="seconds")
        n_turns = n_occ = 0
        for r in rows:
            new, k = pat.subn(replacement, r["text"] or "")
            if k:
                self.con.execute("UPDATE segments SET text=? WHERE id=?", (new, r["id"]))
                self.con.execute("INSERT INTO redactions(transcript_id, segment_id, field, old_hash, new_text, created_at) VALUES (?,?,?,?,?,?)",
                                 (tid, r["id"], "text", self._h(r["text"]), new, now))
                n_turns += 1
                n_occ += k
        self.con.commit()
        return n_turns, n_occ

    def count_text_matches(self, tid, find, case_sensitive=False):
        """How many turns / occurrences would redact_text touch. Returns (turns, occurrences); no text is returned."""
        import re
        find = (find or "").strip()
        if not find:
            return 0, 0
        pat = re.compile(r"(?<!\w)" + re.escape(find) + r"(?!\w)", 0 if case_sensitive else re.I)
        t = o = 0
        for r in self.con.execute("SELECT text FROM segments WHERE transcript_id=?", (tid,)):
            k = len(pat.findall(r["text"] or ""))
            if k:
                t += 1
                o += k
        return t, o

    def redaction_log(self, tid=None):
        """Redaction/rename log without the new text column (ids, field, hash, timestamp only)."""
        q = "SELECT id, transcript_id, segment_id, field, old_hash, created_at FROM redactions"
        args = ()
        if tid is not None:
            q += " WHERE transcript_id=?"
            args = (tid,)
        return [dict(r) for r in self.con.execute(q + " ORDER BY id", args)]

    def backup(self, suffix=None):
        """Copy the project file next to itself (path + '.bak_<timestamp>'). Returns the backup path."""
        import shutil
        suffix = suffix or datetime.now().strftime("%Y%m%d_%H%M%S")
        dst = f"{self.path}.bak_{suffix}"
        self.con.commit()
        shutil.copy2(self.path, dst)
        return dst

    # ---- codings
    def codings_for_segment(self, seg_id, coder):
        return [r["code"] for r in self.con.execute("SELECT code FROM codings WHERE segment_id=? AND coder=? ORDER BY code", (seg_id, coder))]

    def set_codings(self, seg_id, coder, codes):
        existing = set(self.codings_for_segment(seg_id, coder))
        want = set(codes)
        for c in existing - want:
            self.con.execute("DELETE FROM codings WHERE segment_id=? AND coder=? AND code=?", (seg_id, coder, c))
        now = datetime.now().isoformat(timespec="seconds")
        for c in want - existing:
            self.con.execute("INSERT OR IGNORE INTO codings(segment_id, code, coder, memo, created_at) VALUES (?,?,?,?,?)", (seg_id, c, coder, "", now))
        self.con.commit()

    def add_code_and_apply(self, seg_id, coder, code, rq, definition="", keywords=(), kind="inductive"):
        """Create (or keep) a code and apply it to one turn in a single transaction. Returns the code name."""
        code = (code or "").strip()
        if not code:
            raise ValueError("code name is empty")
        now = datetime.now().isoformat(timespec="seconds")
        with self.con:  # one transaction
            self.con.execute(
                "INSERT INTO codes(code, rq, definition, keywords, kind, theme) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(code) DO NOTHING",
                (code, rq, definition, json.dumps([k.strip() for k in keywords if k.strip()]), kind, ""))
            self.con.execute("INSERT OR IGNORE INTO codings(segment_id, code, coder, memo, created_at) VALUES (?,?,?,?,?)",
                             (seg_id, code, coder, "", now))
        return code

    def note_for_segment(self, seg_id, coder):
        r = self.con.execute("SELECT note FROM segment_notes WHERE segment_id=? AND coder=?", (seg_id, coder)).fetchone()
        return r["note"] if r else ""

    def set_note(self, seg_id, coder, note):
        self.con.execute("INSERT INTO segment_notes(segment_id, coder, note) VALUES (?,?,?) ON CONFLICT(segment_id, coder) DO UPDATE SET note=excluded.note", (seg_id, coder, note))
        self.con.commit()

    def coders(self):
        return [r[0] for r in self.con.execute("SELECT DISTINCT coder FROM codings ORDER BY coder")]

    def all_codings(self):
        """Flat rows for analysis: one per (segment, code, coder) with participant and question context."""
        q = """SELECT c.id, c.segment_id, c.code, c.coder, s.transcript_id, s.idx, s.text, s.question, s.role,
                      t.participant_code, p.grp, p.interview_order, k.rq, k.kind, k.theme
               FROM codings c JOIN segments s ON s.id=c.segment_id JOIN transcripts t ON t.id=s.transcript_id
               LEFT JOIN participants p ON p.code=t.participant_code LEFT JOIN codes k ON k.code=c.code"""
        return [dict(r) for r in self.con.execute(q)]

    def all_segments(self):
        q = """SELECT s.*, t.participant_code, p.grp, p.interview_order FROM segments s JOIN transcripts t ON t.id=s.transcript_id
               LEFT JOIN participants p ON p.code=t.participant_code ORDER BY p.interview_order, s.transcript_id, s.idx"""
        return [dict(r) for r in self.con.execute(q)]

    def coded_segment_ids(self, coder):
        return {r[0] for r in self.con.execute("SELECT DISTINCT segment_id FROM codings WHERE coder=?", (coder,))}

    def coder_segment_ids(self, coder):
        """Segment ids that have a coding or a note for this coder. No note text is returned."""
        ids = {r[0] for r in self.con.execute("SELECT DISTINCT segment_id FROM codings WHERE coder=?", (coder,))}
        ids.update(r[0] for r in self.con.execute("SELECT segment_id FROM segment_notes WHERE coder=?", (coder,)))
        return ids

    def segment_ids_with_exact_note(self, coder, note):
        """Segment ids whose note for this coder equals `note`. The note text is not returned."""
        return {r[0] for r in self.con.execute(
            "SELECT segment_id FROM segment_notes WHERE coder=? AND note=?", (coder, note))}

    def codings_by_segment(self, coder):
        """{segment_id: set of codes} for one coder."""
        out = {}
        for r in self.con.execute("SELECT segment_id, code FROM codings WHERE coder=?", (coder,)):
            out.setdefault(r["segment_id"], set()).add(r["code"])
        return out

    def notes_by_segment(self, coder):
        """{segment_id: note} for one coder. Callers must not log note text."""
        return {r["segment_id"]: r["note"] for r in self.con.execute(
            "SELECT segment_id, note FROM segment_notes WHERE coder=?", (coder,))}

    def participant_turns(self):
        """Participant turns without transcript text: id, index, question tag, participant, group."""
        q = """SELECT s.id AS segment_id, s.idx, s.question, t.participant_code, p.interview_order, p.grp
               FROM segments s
               JOIN transcripts t ON t.id = s.transcript_id
               LEFT JOIN participants p ON p.code = t.participant_code
               WHERE s.role = 'P'
               ORDER BY p.interview_order, t.participant_code, s.idx"""
        return [dict(r) for r in self.con.execute(q)]

    def write_suggestions(self, coder, rows, replace_segment_ids=()):
        """Write suggestion codings and machine notes for `coder`.

        rows: (segment_id, [code, ...], note). replace_segment_ids are cleared for this coder
        first (codings and notes only). Refuses coder Daniel so adjudication is never overwritten.
        """
        if coder.strip().lower() == "daniel":
            raise ValueError("Refusing to write suggestions under coder Daniel.")
        ids = list(replace_segment_ids)
        for i in range(0, len(ids), 400):
            chunk = ids[i:i + 400]
            ph = ",".join("?" * len(chunk))
            self.con.execute(f"DELETE FROM codings WHERE coder=? AND segment_id IN ({ph})", (coder, *chunk))
            self.con.execute(f"DELETE FROM segment_notes WHERE coder=? AND segment_id IN ({ph})", (coder, *chunk))
        now = datetime.now().isoformat(timespec="seconds")
        coding_rows, note_rows = [], []
        for seg_id, codes, note in rows:
            for code in codes:
                coding_rows.append((seg_id, code, coder, "", now))
            if note:
                note_rows.append((seg_id, coder, note))
        if coding_rows:
            self.con.executemany(
                "INSERT OR IGNORE INTO codings(segment_id, code, coder, memo, created_at) VALUES (?,?,?,?,?)",
                coding_rows)
        if note_rows:
            self.con.executemany(
                "INSERT INTO segment_notes(segment_id, coder, note) VALUES (?,?,?) "
                "ON CONFLICT(segment_id, coder) DO UPDATE SET note=excluded.note",
                note_rows)
        self.con.commit()

    def close(self):
        self.con.close()

    # ---- settings
    def get(self, key, default=""):
        r = self.con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set(self, key, value):
        self.con.execute("INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        self.con.commit()
