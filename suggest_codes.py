"""suggest_codes.py — deterministic keyword pre-coding for an IRB-27-2 ThemeBench project.

Author: Daniel Agbaji

For every participant turn, score the a-priori codebook with the keyword matcher in
themebench.parsers.suggest_codes. A code is suggested when

    score = keyword_count + (0.5 if the code's RQ equals the turn's question-tag RQ else 0)

is at least --min-score (default 1). The 0.5 term is a weak prior: at the default
threshold a code is suggested only when at least one signature keyword matches.
Pass --min-score 0.5 to also surface every code in the question's RQ.

Suggestions are stored under coder auto-suggest, never under Daniel. The segment note
for that coder is a machine string of code ids and hit counts only, for example
"A3:2 B1:1". Transcript text is never printed, logged or written.

Usage:
    python suggest_codes.py --project paper3.tbdb [--participants P01 P03]
        [--coder-name auto-suggest] [--min-score 1] [--replace] [--selftest]
"""
import argparse
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from themebench.parsers import suggest_codes  # noqa: E402
from themebench.protocol import CODEBOOK, QUESTION_RQ, RQS  # noqa: E402
from themebench.store import Store  # noqa: E402

SUGGESTER = "auto-suggest"
ADJUDICATOR = "Daniel"
REVIEWED_NONE = "reviewed:none"
PRIOR_WEIGHT = 0.5
RQ_KEYS = list(RQS)
_CODE_ID = re.compile(r"^([A-Z]+)(\d+)\b")
_MACHINE_NOTE = re.compile(r"(?:[A-Z]+\d+:\d+)(?: [A-Z]+\d+:\d+)*")


def short_id(code):
    """Leading code id such as A3 or B10. Empty when the name has no id prefix."""
    m = _CODE_ID.match(code or "")
    return f"{m.group(1)}{m.group(2)}" if m else ""


def id_key(code):
    m = _CODE_ID.match(code or "")
    if m:
        return (m.group(1), int(m.group(2)), code)
    return ("ZZZ", 0, code or "")


def is_machine_note(note):
    return bool(note) and bool(_MACHINE_NOTE.fullmatch(note))


def parse_hit_note(note):
    """Map short code id to keyword-hit count. Ignores anything that is not ID:count."""
    out = {}
    for m in re.finditer(r"([A-Z]+\d+):(\d+)", note or ""):
        out[m.group(1)] = int(m.group(2))
    return out


def format_note(pairs):
    """pairs: (code, keyword_count). Code ids and counts only."""
    tokens = []
    for code, count in sorted(pairs, key=lambda item: id_key(item[0])):
        sid = short_id(code)
        if not sid:
            continue
        tokens.append(f"{sid}:{int(count)}")
    return " ".join(tokens)


def keyword_counts(text, codebook):
    """Return {code: hit count}. Matched keyword strings are discarded here."""
    found = suggest_codes(text or "", codebook)
    return {code: len(hits) for code, hits in found}


def candidate_codes(text, question, codebook, min_score=1.0):
    """Return [(code, keyword_count), ...] whose score meets min_score.

    score = keyword_count + PRIOR_WEIGHT when the code RQ matches the question tag's RQ.
    The returned pairs contain code ids and integer counts only.
    """
    counts = keyword_counts(text, codebook)
    q_rq = QUESTION_RQ.get(question or "", "")
    out = []
    for code, rq, _definition, _keywords in codebook:
        hits = int(counts.get(code, 0))
        score = hits + (PRIOR_WEIGHT if q_rq and rq == q_rq else 0.0)
        if score >= min_score:
            out.append((code, hits))
    out.sort(key=lambda item: id_key(item[0]))
    return out


def project_codebook(store):
    """Protocol codebook, plus any inductive codes stored in the project."""
    rows = list(CODEBOOK)
    known = {row[0] for row in rows}
    for code, rq, definition, keywords in store.codebook_tuples():
        if code not in known:
            rows.append((code, rq, definition, keywords))
    return rows


def uncoded_participant_codes(path, coder=ADJUDICATOR):
    """Participant codes that have participant turns and no codings by `coder`."""
    store = Store(path)
    try:
        rows = store.con.execute(
            """SELECT t.participant_code
               FROM transcripts t
               JOIN segments s ON s.transcript_id = t.id AND s.role = 'P'
               LEFT JOIN codings c ON c.segment_id = s.id AND c.coder = ?
               GROUP BY t.participant_code
               HAVING COUNT(c.id) = 0
               ORDER BY t.participant_code""",
            (coder,),
        )
        return [r[0] for r in rows]
    finally:
        store.close()


def _wanted_participants(store, selected):
    order = {}
    for p in store.participants():
        order[p["code"]] = (p.get("interview_order") or 0, p["code"])
    for r in store.con.execute("SELECT DISTINCT participant_code FROM transcripts"):
        if r[0] not in order:
            order[r[0]] = (10 ** 9, r[0])
    if selected:
        missing = [c for c in selected if c not in order]
        for c in missing:
            order[c] = (10 ** 9, c)
        wanted = list(selected)
    else:
        wanted = list(order)
        missing = []
    return sorted(wanted, key=lambda c: order[c]), missing


def _blank_stats():
    return {"turns": 0, "with_suggestion": 0, "suggestions": 0, "rq": {rq: 0 for rq in RQ_KEYS}}


def run_suggestions(path, participants=None, coder=SUGGESTER, min_score=1.0, replace=False):
    """Match participant turns and write suggester codings. Returns the summary rows."""
    if coder.strip().lower() == ADJUDICATOR.lower():
        raise ValueError("Refusing to write suggestions under coder Daniel.")
    store = Store(path)
    try:
        codebook = project_codebook(store)
        code_rq = {row[0]: row[1] for row in codebook}
        wanted, missing = _wanted_participants(store, participants)
        for code in missing:
            print(f"WARNING {code} is not in this project", file=sys.stderr)
        stats = {pc: _blank_stats() for pc in wanted}
        existing = set() if replace else store.coder_segment_ids(coder)
        rows_out = []
        replace_ids = []
        skipped = 0
        cur = store.con.execute(
            """SELECT s.id, s.question, s.text, t.participant_code
               FROM segments s
               JOIN transcripts t ON t.id = s.transcript_id
               WHERE s.role = 'P'"""
        )
        for rec in cur:
            pc = rec["participant_code"]
            if pc not in stats:
                continue
            sid = rec["id"]
            if replace:
                replace_ids.append(sid)
            try:
                cands = candidate_codes(rec["text"] or "", rec["question"] or "", codebook, min_score)
            except Exception as exc:
                print(f"ERROR segment {sid} {type(exc).__name__}", file=sys.stderr)
                raise
            bucket = stats[pc]
            bucket["turns"] += 1
            if cands:
                bucket["with_suggestion"] += 1
            bucket["suggestions"] += len(cands)
            for code, _count in cands:
                rq = code_rq.get(code, "")
                if rq in bucket["rq"]:
                    bucket["rq"][rq] += 1
            if not replace and sid in existing:
                skipped += 1
                continue
            if cands:
                note = format_note(cands)
                if note and not is_machine_note(note):
                    raise RuntimeError(f"refusing non-machine note for segment {sid}")
                rows_out.append((sid, [code for code, _count in cands], note))
        store.write_suggestions(coder, rows_out, replace_ids if replace else ())
        print(f"coder={coder} min_score={min_score:g} prior={PRIOR_WEIGHT:g} replace={int(bool(replace))} wrote_turns={len(rows_out)} skipped_existing={skipped}")
        return stats
    finally:
        store.close()


def format_summary(stats):
    header = f"{'participant':<12} {'turns':>6} {'with_sugg':>10} {'mean':>6} " + " ".join(f"{rq:>8}" for rq in RQ_KEYS)
    lines = [header]
    totals = _blank_stats()
    for pc in stats:
        bucket = stats[pc]
        totals["turns"] += bucket["turns"]
        totals["with_suggestion"] += bucket["with_suggestion"]
        totals["suggestions"] += bucket["suggestions"]
        for rq in RQ_KEYS:
            totals["rq"][rq] += bucket["rq"][rq]
        mean = (bucket["suggestions"] / bucket["turns"]) if bucket["turns"] else 0.0
        lines.append(
            f"{pc:<12} {bucket['turns']:6d} {bucket['with_suggestion']:10d} {mean:6.2f} "
            + " ".join(f"{bucket['rq'][rq]:8d}" for rq in RQ_KEYS)
        )
    mean = (totals["suggestions"] / totals["turns"]) if totals["turns"] else 0.0
    lines.append(
        f"{'TOTAL':<12} {totals['turns']:6d} {totals['with_suggestion']:10d} {mean:6.2f} "
        + " ".join(f"{totals['rq'][rq]:8d}" for rq in RQ_KEYS)
    )
    return "\n".join(lines)


def _matcher_selfcheck():
    """Score a synthetic sentence. This string is not a transcript."""
    none = candidate_codes("qqqq qqqq", "Q5", CODEBOOK, min_score=1)
    if none:
        print("SELFTEST matcher expected no hits at min_score 1")
        return False
    weak = candidate_codes("qqqq qqqq", "Q5", CODEBOOK, min_score=PRIOR_WEIGHT)
    rq3a = [row[0] for row in CODEBOOK if row[1] == "RQ3a"]
    if sorted(code for code, _n in weak) != sorted(rq3a) or any(n != 0 for _c, n in weak):
        print("SELFTEST weak prior did not return every RQ3a code at count 0")
        return False
    text = "the anomaly flag is the most useful and staff time would drop"
    got = dict(candidate_codes(text, "Q9", CODEBOOK, min_score=1))
    if got.get("A5 Flag most useful", 0) < 2 or got.get("A2 Staff-time saving", 0) < 1:
        print("SELFTEST keyword counts were not the expected ids")
        return False
    b_codes = [row[0] for row in CODEBOOK if row[1] == "RQ3b"]
    if any(code in got for code in b_codes):
        print("SELFTEST RQ prior promoted a code with no keyword hit")
        return False
    note = format_note([("A5 Flag most useful", 2), ("A2 Staff-time saving", 1)])
    if note != "A2:1 A5:2" or not is_machine_note(note):
        print("SELFTEST note format failed")
        return False
    if len({short_id(row[0]) for row in CODEBOOK}) != 46:
        print("SELFTEST code ids are not unique")
        return False
    return True


def _daniel_pairs(store):
    return [(r[0], r[1]) for r in store.con.execute(
        "SELECT segment_id, code FROM codings WHERE coder=? ORDER BY 1, 2", (ADJUDICATOR,))]


def _note_fingerprint(store, coder):
    import hashlib
    out = []
    for sid, note in store.con.execute(
            "SELECT segment_id, note FROM segment_notes WHERE coder=? ORDER BY segment_id", (coder,)):
        digest = hashlib.sha256((note or "").encode("utf-8")).hexdigest()
        out.append((sid, digest))
    return out


def _exc_line(at):
    """One short line per AppTest exception, truncated so turn text is not printed."""
    bits = []
    for item in at.exception:
        msg = str(getattr(item, "value", item)).strip().splitlines()
        last = msg[-1] if msg else ""
        if len(last) > 160:
            last = last[:160]
        bits.append(last)
    return " | ".join(bits)


def _exercise_code_page(db_path, participant_code):
    """Headless Code-page check. Prints counts and labels only, never turn text."""
    import os
    os.environ["THEMEBENCH_PROJECT"] = str(db_path)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
    at.run()
    if at.exception:
        print("SELFTEST apptest_exceptions", len(at.exception), _exc_line(at))
        return False
    at.sidebar.radio[0].set_value("3 · Code").run()
    if at.exception:
        print("SELFTEST code page raised", len(at.exception), _exc_line(at))
        return False
    toggles = [t for t in at.sidebar.toggle if t.label == "Show auto-suggest"]
    if len(toggles) != 1 or not toggles[0].value:
        print("SELFTEST toggle missing", len(toggles))
        return False
    progress = 0
    for block in at.markdown:
        value = block.value or ""
        if "reviewed" in value and "participant turns" in value and "next uncoded turn" in value:
            progress += 1
            if participant_code not in value:
                print("SELFTEST progress line missing participant code")
                return False
    if progress != 1:
        print("SELFTEST progress lines", progress)
        return False
    rq_boxes = [box for box in at.selectbox if (box.label or "").startswith("Only turns with suggestions")]
    if len(rq_boxes) != 1:
        print("SELFTEST RQ filter missing", len(rq_boxes))
        return False
    code_boxes = [box for box in at.multiselect if (box.key or "").startswith("ms_")]
    accept = [button for button in at.button if button.label == "Accept suggestions for this turn"]
    clear = [button for button in at.button if button.label == "Clear"]
    if not code_boxes or len(accept) != 1 or len(clear) != 1:
        print("SELFTEST review widgets", len(code_boxes), len(accept), len(clear))
        return False

    store = Store(db_path)
    try:
        turns = [r for r in store.participant_turns()]
        first = turns[0]
        expected = sorted(store.codings_by_segment(SUGGESTER).get(first["segment_id"], ()))
        selected = sorted(code_boxes[0].value)
        if selected != expected:
            print("SELFTEST preselect mismatch", len(selected), len(expected))
            return False
        before = _daniel_pairs(store)
    finally:
        store.close()
    if before:
        print("SELFTEST sample project already had Daniel codings", len(before))
        return False

    accept[0].click().run()
    if at.exception:
        print("SELFTEST accept raised", len(at.exception), _exc_line(at))
        return False
    store = Store(db_path)
    try:
        daniel = store.codings_by_segment(ADJUDICATOR)
        saved = sorted(daniel.get(first["segment_id"], ()))
        if expected:
            if saved != expected:
                print("SELFTEST accept did not copy suggestions", len(saved), len(expected))
                return False
        else:
            none_ids = store.segment_ids_with_exact_note(ADJUDICATOR, REVIEWED_NONE)
            if first["segment_id"] not in none_ids:
                print("SELFTEST empty accept did not record reviewed:none")
                return False
        second = turns[1]
        second_before = sorted(store.codings_by_segment(SUGGESTER).get(second["segment_id"], ()))
    finally:
        store.close()

    clear = [button for button in at.button if button.label == "Clear"]
    if len(clear) != 1:
        print("SELFTEST clear button after accept", len(clear))
        return False
    clear[0].click().run()
    if at.exception:
        print("SELFTEST clear raised", len(at.exception), _exc_line(at))
        return False
    store = Store(db_path)
    try:
        none_ids = store.segment_ids_with_exact_note(ADJUDICATOR, REVIEWED_NONE)
        daniel = store.codings_by_segment(ADJUDICATOR)
        if second["segment_id"] not in none_ids or second["segment_id"] in daniel:
            print("SELFTEST clear did not record an empty review")
            return False
        if expected and sorted(daniel.get(first["segment_id"], ())) != expected:
            print("SELFTEST clear changed the accepted turn")
            return False
        print("SELFTEST code page ok", "preselected", len(expected), "next_had", len(second_before))
    finally:
        store.close()
    return True


def run_selftest():
    """De-identify the synthetic walkthrough, suggest codes, and exercise the Code page."""
    if not _matcher_selfcheck():
        return 1
    import deidentify
    from themebench.parsers import parse_file, tag_questions

    raw_dir = ROOT / "samples" / "walkthrough" / "raw"
    key = ROOT / "samples" / "walkthrough" / "key" / "mapping.csv"
    sources = [p for p in sorted(raw_dir.iterdir()) if p.suffix.lower() == ".docx"]
    if len(sources) != 1 or not key.is_file():
        print("SELFTEST walkthrough sample is not in place", len(sources), int(key.is_file()))
        return 1
    tmp = Path(tempfile.mkdtemp(prefix="tb_selftest_"))
    try:
        try:
            mapping = deidentify.load_mapping(key)
            pats = deidentify.build_patterns(mapping)
            src = sources[0]
            name = src.name
            for real, code in mapping:
                if real.lower() in name.lower() and code != "Interviewer" and not str(code).startswith("["):
                    name = code + src.suffix.lower()
                    break
            dst = tmp / name
            counts = deidentify.scrub_docx(src, dst, pats)
        except Exception as exc:
            print("SELFTEST deidentify failed", type(exc).__name__)
            return 1
        renamed = re.fullmatch(r"([A-Z]+-\d+)\.docx", dst.name)
        if not renamed:
            print("SELFTEST deidentified rename failed")
            return 1
        participant_code = renamed.group(1)
        group = participant_code.split("-")[0]
        from themebench.protocol import GROUPS
        if group not in GROUPS:
            print("SELFTEST renamed code has no stakeholder group")
            return 1
        print("SELFTEST deidentify replacements", sum(counts.values()), "participant", participant_code)
        db_path = tmp / "walkthrough.tbdb"
        store = Store(db_path)
        try:
            turns = parse_file(dst, ("interviewer",))
            tags = tag_questions(turns)
            store.upsert_participant(participant_code, group, 1, "", "Y", "")
            store.add_transcript(participant_code, dst.name, turns, tags)
            n_turns = len(turns)
            n_tagged = sum(1 for tag in tags if tag)
        finally:
            store.close()
        print("SELFTEST imported turns", n_turns, "tagged", n_tagged)
        if n_turns < 2 or n_tagged < 1:
            print("SELFTEST import did not produce turns")
            return 1
        stats = run_suggestions(db_path, coder=SUGGESTER, min_score=1, replace=True)
        print(format_summary(stats))
        if stats.get(participant_code, {}).get("with_suggestion", 0) < 1:
            print("SELFTEST no suggestions on the walkthrough")
            return 1
        store = Store(db_path)
        try:
            bad = 0
            notes = store.notes_by_segment(SUGGESTER)
            for note in notes.values():
                if not is_machine_note(note) or note != note.upper():
                    bad += 1
            daniel_before = _daniel_pairs(store)
            sugg_codes = store.codings_by_segment(SUGGESTER)
            if bad or daniel_before or not sugg_codes:
                print("SELFTEST note check failed", bad, len(daniel_before), len(sugg_codes))
                return 1
            sample_id = None
            extra = None
            code_names = [row[0] for row in CODEBOOK]
            for sid, codes in sugg_codes.items():
                for code in code_names:
                    if code not in codes:
                        sample_id, extra = sid, code
                        break
                if extra:
                    break
            if not extra:
                print("SELFTEST could not find a code the suggester missed")
                return 1
            store.set_codings(sample_id, ADJUDICATOR, [extra])
            pairs = _daniel_pairs(store)
            fingerprints = _note_fingerprint(store, ADJUDICATOR)
        finally:
            store.close()
        run_suggestions(db_path, coder=SUGGESTER, min_score=1, replace=True)
        store = Store(db_path)
        try:
            if _daniel_pairs(store) != pairs or _note_fingerprint(store, ADJUDICATOR) != fingerprints:
                print("SELFTEST replace touched Daniel")
                return 1
            from themebench.analysis import suggestion_agreement
            frame = suggestion_agreement(store)
            row = frame[frame["code"] == extra]
            if row.empty or int(row["added-by-Daniel"].iloc[0]) < 1:
                print("SELFTEST agreement row missing")
                return 1
        finally:
            store.close()
        # Code-page exercise uses a fresh suggested project so Accept starts from an uncoded turn.
        fresh = tmp / "walkthrough_ui.tbdb"
        store = Store(db_path)
        try:
            # copy via backup API without loading text into this process's prints
            store.con.close()
        except Exception:
            pass
        import shutil
        shutil.copyfile(db_path, fresh)
        store = Store(fresh)
        try:
            store.con.execute("DELETE FROM codings WHERE coder=?", (ADJUDICATOR,))
            store.con.execute("DELETE FROM segment_notes WHERE coder=?", (ADJUDICATOR,))
            store.con.commit()
        finally:
            store.close()
        if not _exercise_code_page(fresh, participant_code):
            return 1
        print("SELFTEST PASS")
        return 0
    finally:
        import gc
        import shutil
        gc.collect()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write deterministic keyword suggestions for participant turns.")
    parser.add_argument("--project", help="Path to the .tbdb project")
    parser.add_argument("--participants", nargs="*", default=None, help="Participant codes to score (default: all)")
    parser.add_argument("--coder-name", default=SUGGESTER, help="Coder name for suggestions (default: auto-suggest)")
    parser.add_argument("--min-score", type=float, default=1.0, help="Minimum score (keyword hits, plus 0.5 when the RQ matches)")
    parser.add_argument("--replace", action="store_true", help="Replace this coder's suggestions for the selected participants")
    parser.add_argument("--selftest", action="store_true", help="Run the synthetic walkthrough self-test and exit")
    parser.add_argument("--list-uncoded", action="store_true", help="Print participant codes that have no Daniel codings")
    args = parser.parse_args(argv)
    if args.selftest:
        return run_selftest()
    if not args.project:
        parser.error("--project is required")
    path = Path(args.project)
    if not path.is_file():
        print(f"Project file not found: {path}", file=sys.stderr)
        return 2
    if args.list_uncoded:
        print(" ".join(uncoded_participant_codes(path)))
        return 0
    if args.coder_name.strip().lower() == ADJUDICATOR.lower():
        print("Refusing to write suggestions under coder Daniel.", file=sys.stderr)
        return 2
    selected = args.participants or None
    stats = run_suggestions(path, participants=selected, coder=args.coder_name.strip(), min_score=args.min_score, replace=args.replace)
    print(format_summary(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
