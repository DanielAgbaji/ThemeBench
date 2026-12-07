"""ThemeBench: local thematic-analysis workbench for IRB-27-2 (Paper 3).

Runs entirely on this computer. No network calls, no AI services. Data stay in the .tbdb project
file you choose (keep it on UNT-approved storage).

Author: Daniel Agbaji
Run:    streamlit run app.py
"""
import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from themebench.store import Store
from themebench.parsers import parse_file, tag_questions, suggest_codes, INTERVIEWER_HINTS
from themebench.protocol import RQS, GROUPS, QUESTIONS, QUESTION_IDS
from themebench import analysis as an
from suggest_codes import ADJUDICATOR, REVIEWED_NONE, SUGGESTER, is_machine_note, parse_hit_note, short_id

st.set_page_config(page_title="ThemeBench · IRB-27-2", layout="wide", page_icon="🗂️")


# ---------------------------------------------------------------- Code-page callbacks
# Every write to the project file happens inside one of these callbacks, i.e. only as the direct result of a
# user interaction on a specific widget. The page body itself never writes codings on a rerun, so toggling
# filters, auto-suggest or pagination can never add or remove a coding (Bugs 1, 2, 5, 6).

def _remember_error(msg):
    st.session_state.setdefault("save_errors", []).append(msg)


def show_save_errors():
    errs = st.session_state.pop("save_errors", [])
    for e in errs:
        st.error(e)


def _with_store(path, fn, what):
    db = Store(path)
    try:
        return fn(db)
    except Exception as exc:  # noqa: BLE001 - surfaced to the user, never silent
        _remember_error(f"{what} failed: {type(exc).__name__}: {exc}")
        return None
    finally:
        db.con.close()


def _canon(values, path):
    """Keep only canonical code names (defensive: strips anything that is not a code in this project)."""
    db = Store(path)
    try:
        names = {c["code"] for c in db.codes()}
    finally:
        db.con.close()
    return [v for v in values if isinstance(v, str) and v in names]


def on_codes_change(seg_id, ms_key, path, coder):
    """User edited the Applied-codes widget: persist exactly what is selected (canonical names only)."""
    chosen = _canon(st.session_state.get(ms_key, []), path)
    st.session_state[ms_key] = chosen
    st.session_state[f"dirty_{seg_id}"] = True
    st.session_state.pop(f"presel_{seg_id}", None)

    def do(db):
        db.set_codings(seg_id, coder, chosen)
        if chosen and db.note_for_segment(seg_id, coder) == REVIEWED_NONE:
            db.set_note(seg_id, coder, "")
            st.session_state[f"memo_{coder}_{seg_id}"] = ""
    _with_store(path, do, "Saving codes")


def on_add_code(seg_id, ms_key, add_key, path, coder):
    """Add exactly one code chosen in the 'Add a code' selectbox (Bug 4 workaround)."""
    code = st.session_state.get(add_key) or ""
    st.session_state[add_key] = ""
    if not code:
        return
    cur = list(st.session_state.get(ms_key, []))
    if code not in cur:
        cur.append(code)
    st.session_state[ms_key] = cur
    on_codes_change(seg_id, ms_key, path, coder)


def accept_suggestions(seg_id, ms_key, memo_key, path, coder):
    """Copy the current selection (pre-selected suggestions or an edited list) onto the coder."""
    chosen = _canon(st.session_state.get(ms_key, []), path)
    st.session_state[ms_key] = chosen
    st.session_state[f"dirty_{seg_id}"] = True
    st.session_state.pop(f"presel_{seg_id}", None)

    def do(db):
        if chosen:
            db.set_codings(seg_id, coder, chosen)
            if db.note_for_segment(seg_id, coder) == REVIEWED_NONE:
                db.set_note(seg_id, coder, "")
                st.session_state[memo_key] = ""
        else:
            db.set_codings(seg_id, coder, [])
            db.set_note(seg_id, coder, REVIEWED_NONE)
            st.session_state[memo_key] = REVIEWED_NONE
    _with_store(path, do, "Accepting suggestions")


def clear_turn(seg_id, ms_key, memo_key, path, coder):
    """Record the turn as reviewed with no codes."""
    st.session_state[ms_key] = []
    st.session_state[memo_key] = REVIEWED_NONE
    st.session_state[f"dirty_{seg_id}"] = True
    st.session_state.pop(f"presel_{seg_id}", None)

    def do(db):
        db.set_codings(seg_id, coder, [])
        db.set_note(seg_id, coder, REVIEWED_NONE)
    _with_store(path, do, "Clearing turn")


def on_memo_change(seg_id, memo_key, path, coder):
    note = st.session_state.get(memo_key, "")
    _with_store(path, lambda db: db.set_note(seg_id, coder, note), "Saving memo")


def create_and_apply(seg_id, ms_key, name_key, rq_key, path, coder):
    """Create an inductive code and apply it to this turn in one transaction; widget reflects it immediately."""
    name = (st.session_state.get(name_key) or "").strip()
    rq = st.session_state.get(rq_key)
    if not name:
        _remember_error("Create and apply: enter a code name first.")
        return
    created = _with_store(path, lambda db: db.add_code_and_apply(seg_id, coder, name, rq), "Create and apply")
    if created:
        cur = list(st.session_state.get(ms_key, []))
        if created not in cur:
            cur.append(created)
        st.session_state[ms_key] = cur
        st.session_state[f"dirty_{seg_id}"] = True
        st.session_state.pop(f"presel_{seg_id}", None)
        st.session_state[name_key] = ""


def on_question_change(seg_id, key, path):
    q = st.session_state.get(key) or ""
    _with_store(path, lambda db: db.set_segment_question(seg_id, q), "Saving question tag")


def on_role_change(seg_id, key, path):
    r = st.session_state.get(key) or "P"
    _with_store(path, lambda db: db.set_segment_role(seg_id, r), "Saving role")


def redact_one_turn(tid, seg_id, find_key, repl_key, path):
    find = (st.session_state.get(find_key) or "").strip()
    repl = st.session_state.get(repl_key) or "[REDACTED]"
    if not find:
        _remember_error("Redact: enter the text to find first.")
        return

    def do(db):
        db.backup()
        return db.redact_text(tid, find, repl, segment_id=seg_id)
    res = _with_store(path, do, "Redaction")
    if res is not None:
        st.session_state[find_key] = ""
        keyword_suggestions.clear()
        if res[1] == 0:
            _remember_error("Redact: no whole-word match in this turn (nothing changed).")


def _codebook_signature(codes):
    return hash(tuple((c["code"], tuple(c["keywords"])) for c in codes))


def _db_stamp(path):
    try:
        return int(os.path.getmtime(path))
    except OSError:
        return 0


@st.cache_data(show_spinner=False, max_entries=16)
def keyword_suggestions(path, tid, codebook_sig, stamp):
    """Keyword suggestions for every turn of one transcript, computed once and cached (Bug 3c).
    Cache key = project path, transcript id, codebook signature, file mtime. Returns {segment_id: [(code, [kw...])]}."""
    db = Store(path)
    try:
        cb = db.codebook_tuples()
        return {s["id"]: suggest_codes(s["text"], cb) for s in db.segments(tid) if s["role"] == "P"}
    finally:
        db.con.close()


# ---------------------------------------------------------------- project
st.sidebar.title("ThemeBench")
st.sidebar.caption("Local thematic analysis · IRB-27-2 · no data leave this computer")
# THEMEBENCH_PROJECT overrides the default for the local self-test only.
default_path = os.environ.get("THEMEBENCH_PROJECT") or str(Path.home() / "Downloads" / "paper3.tbdb")
proj = st.sidebar.text_input("Project file (.tbdb)", value=st.session_state.get("proj", default_path))
st.session_state["proj"] = proj
Path(proj).parent.mkdir(parents=True, exist_ok=True)
store = Store(proj)

coder = st.sidebar.text_input("Coder name", value=store.get("last_coder", "Daniel")).strip() or "Daniel"
store.set("last_coder", coder)
show_auto = st.sidebar.toggle(
    "Show auto-suggest",
    value=True,
    key="show_auto",
    help="On the Code page, pre-select auto-suggest codes for the current uncoded turn. They are saved under Daniel only when you accept them.",
)
page = st.sidebar.radio("Page", ["1 · Participants & transcripts", "2 · Codebook & themes", "3 · Code", "4 · Matrices & quotes", "5 · Reliability (second coder)", "6 · Coverage & saturation", "7 · Export"])
st.sidebar.markdown("---")
st.sidebar.caption(f"Transcripts: {len(store.transcripts())} · Codes: {len(store.codes())} · Coders: {', '.join(store.coders()) or '—'}")


def df_or_msg(df, msg="Nothing to show yet."):
    if df is None or len(df) == 0:
        st.info(msg)
    else:
        st.dataframe(df, width="stretch", hide_index=True)


# ---------------------------------------------------------------- 1
if page.startswith("1"):
    st.header("Participants and transcripts")
    c1, c2 = st.columns([1, 1])
    with c1:
        st.subheader("Add or edit a participant")
        with st.form("part"):
            code = st.text_input("Pseudonymous code (e.g., OPS-01)")
            grp = st.selectbox("Stakeholder group", list(GROUPS), format_func=lambda g: f"{g} · {GROUPS[g]}")
            order = st.number_input("Interview order", 1, 50, value=len(store.participants()) + 1)
            date = st.text_input("Session date (YYYY-MM-DD)")
            rec = st.selectbox("Recorded?", ["Y", "N"])
            notes = st.text_input("Notes (no identifying detail)")
            if st.form_submit_button("Save participant") and code.strip():
                store.upsert_participant(code, grp, int(order), date, rec, notes)
                st.success(f"Saved {code}")
                st.rerun()
        df_or_msg(pd.DataFrame(store.participants()), "No participants yet.")
    with c2:
        st.subheader("Import a de-identified transcript")
        st.caption("Accepted: .docx, .vtt, .txt. Speaker labels are detected from 'Name:' prefixes or VTT <v> tags. Interviewer turns are recognised by name.")
        parts = [p["code"] for p in store.participants()]
        if not parts:
            st.warning("Add a participant first.")
        else:
            pc = st.selectbox("Participant", parts)
            inames = st.text_input("Interviewer name(s), comma-separated", value=store.get("interviewer_names", "Interviewer, Daniel"))
            store.set("interviewer_names", inames)
            up = st.file_uploader("Transcript file", type=["docx", "vtt", "txt"])
            if up is not None and st.button("Parse and import"):
                tmpd = tempfile.mkdtemp()
                tmp = Path(tmpd) / up.name
                tmp.write_bytes(up.getbuffer())
                hints = tuple(h.strip().lower() for h in inames.split(",") if h.strip()) or INTERVIEWER_HINTS
                turns = parse_file(tmp, hints)
                qs = tag_questions(turns)
                tid = store.add_transcript(pc, up.name, turns, qs)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                st.success(f"Imported {len(turns)} turns for {pc} (transcript #{tid}). {sum(1 for q in qs if q)} turns tagged to a protocol question; check tags on the Code page.")
                st.rerun()
        st.subheader("Transcripts in this project")
        ts = store.transcripts()
        df_or_msg(pd.DataFrame(ts)[["id", "participant_code", "grp", "interview_order", "filename", "n_segments", "imported_at"]] if ts else None, "No transcripts yet.")
        if ts:
            st.subheader("Participant speaker label (de-identification)")
            st.caption("Transcripts imported from .docx keep the speaker label from the file. If it shows a real name or organisation, replace it here with the participant code. Only the label changes; turn ids, text, question tags, codings and memos are untouched, and the change is logged.")
            sl_tid = st.selectbox("Transcript", [t["id"] for t in ts], format_func=lambda i: f"#{i} · {next(t['participant_code'] for t in ts if t['id']==i)}", key="sl_tid")
            sl_part = next(t["participant_code"] for t in ts if t["id"] == sl_tid)
            lab = store.speaker_labels(sl_tid)
            df_or_msg(pd.DataFrame(lab), "No turns.")
            sl_c1, sl_c2 = st.columns([2, 1])
            sl_new = sl_c1.text_input("New participant speaker label", value=sl_part, key=f"sl_new_{sl_tid}")
            if sl_c2.button("Apply to all participant turns", key=f"sl_btn_{sl_tid}"):
                try:
                    bak = store.backup()
                    n = store.rename_speaker(sl_tid, sl_new, role="P")
                    st.success(f"Relabelled {n} participant turn(s) in transcript #{sl_tid}. Backup: {Path(bak).name}")
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Relabel failed: {type(exc).__name__}: {exc}")
            log = store.redaction_log(sl_tid)
            if log:
                st.caption(f"{len(log)} logged change(s) for this transcript (speaker relabels and text redactions).")
            st.markdown("---")
            did = st.selectbox("Delete transcript #", [t["id"] for t in ts])
            if st.button("Delete (cannot be undone)"):
                store.delete_transcript(did); st.rerun()

# ---------------------------------------------------------------- 2
elif page.startswith("2"):
    st.header("Codebook and themes")
    st.caption("The a-priori codes come from the approved interview guide (RQ3a–RQ3d). Add inductive codes as they emerge; keep definitions short and mutually exclusive where possible. Keywords only drive suggestions on the Code page.")
    codes = store.codes()
    df = pd.DataFrame(codes)
    if not df.empty:
        df["keywords"] = df["keywords"].apply(lambda k: "; ".join(k))
        st.dataframe(df[["kind", "rq", "code", "definition", "theme", "keywords"]], width="stretch", hide_index=True)
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Add or edit a code")
        existing = [""] + [c["code"] for c in codes]
        pick = st.selectbox("Edit existing (leave blank to add new)", existing)
        cur = next((c for c in codes if c["code"] == pick), None)
        with st.form("code"):
            name = st.text_input("Code name", value=cur["code"] if cur else "")
            rq = st.selectbox("Research question", list(RQS), index=list(RQS).index(cur["rq"]) if cur and cur["rq"] in RQS else 0)
            definition = st.text_area("Definition (when to apply)", value=cur["definition"] if cur else "", height=80)
            kws = st.text_input("Keywords for suggestions (semicolon-separated)", value="; ".join(cur["keywords"]) if cur else "")
            kind = st.selectbox("Kind", ["a priori", "inductive"], index=0 if cur and cur["kind"] == "a priori" else 1)
            themes = [""] + [t["name"] for t in store.themes()]
            theme = st.selectbox("Theme", themes, index=themes.index(cur["theme"]) if cur and cur["theme"] in themes else 0)
            if st.form_submit_button("Save code") and name.strip():
                if cur and cur["code"] != name.strip():
                    store.rename_code(cur["code"], name.strip())
                store.upsert_code(name, rq, definition, kws.split(";"), kind, theme)
                st.success("Saved"); st.rerun()
        if cur and st.button(f"Delete code '{cur['code']}' and its codings"):
            store.delete_code(cur["code"]); st.rerun()
    with c2:
        st.subheader("Themes")
        st.caption("Themes group codes for reporting. Assign codes to themes here or in the code editor.")
        df_or_msg(pd.DataFrame(store.themes()), "No themes yet.")
        with st.form("theme"):
            tn = st.text_input("Theme name")
            trq = st.selectbox("RQ", list(RQS))
            td = st.text_input("Description")
            if st.form_submit_button("Save theme") and tn.strip():
                store.upsert_theme(tn, trq, td); st.rerun()
        if store.themes() and codes:
            st.markdown("**Quick assign**")
            qa_code = st.selectbox("Code", [c["code"] for c in codes], key="qa_code")
            qa_theme = st.selectbox("Theme", [t["name"] for t in store.themes()], key="qa_theme")
            if st.button("Assign"):
                store.assign_theme(qa_code, qa_theme); st.rerun()

# ---------------------------------------------------------------- 3
elif page.startswith("3"):
    st.header(f"Code transcripts · coder: {coder}")
    st.caption("A speaker turn is one block of speech in the transcript (the interviewer asks, the participant answers). Turns are numbered in the order they occur in this one transcript; the participant code identifies the interviewee.")
    show_save_errors()
    ts = store.transcripts()
    if not ts:
        st.info("Import a transcript first.")
    else:
        labels = {t["id"]: f"#{t['id']} · {t['participant_code']} ({t['grp']}) · {t['filename']}" for t in ts}
        tid = st.selectbox("Transcript", list(labels), format_func=lambda i: labels[i], key="code_tid")
        segs = store.segments(tid)
        codes = store.codes()
        code_names = [c["code"] for c in codes]
        code_name_set = set(code_names)
        code_rq = {c["code"]: c["rq"] for c in codes}
        auto_codes = store.codings_by_segment(SUGGESTER)
        auto_notes = store.notes_by_segment(SUGGESTER)
        my_codes = store.codings_by_segment(coder)
        none_ids = store.segment_ids_with_exact_note(coder, REVIEWED_NONE)
        kw_sugg = keyword_suggestions(proj, tid, _codebook_signature(codes), _db_stamp(proj))

        colA, colB, colC, colD = st.columns([1, 1, 1.4, 1.4])
        with colA:
            only_p = st.checkbox("Show participant turns only", value=True, key="only_p")
        with colB:
            show_sugg = st.checkbox("Show keyword suggestions", value=True, key="show_kw")
        with colC:
            qfilter = st.selectbox("Filter by protocol question", [""] + QUESTION_IDS, format_func=lambda q: "All questions" if not q else q, key="qfilter")
        with colD:
            rq_filter = st.selectbox("Only turns with suggestions in RQ…", [""] + list(RQS), format_func=lambda rq: "All research questions" if not rq else rq, key="rq_sugg_filter")

        def turn_visible(seg):
            if only_p and seg["role"] != "P":
                return False
            if qfilter and seg["question"] != qfilter:
                return False
            if rq_filter:
                if seg["role"] != "P":
                    return False
                return any(code_rq.get(code) == rq_filter for code in auto_codes.get(seg["id"], ()))
            return True

        def turn_reviewed(seg):
            return bool(my_codes.get(seg["id"])) or seg["id"] in none_ids

        p_turns = [s for s in segs if s["role"] == "P"]
        n_reviewed = sum(1 for s in p_turns if turn_reviewed(s))
        n_with_codes = sum(1 for s in p_turns if my_codes.get(s["id"]))
        focus = next((s for s in p_turns if turn_visible(s) and not turn_reviewed(s)), None) if show_auto else None
        part_code = next(t["participant_code"] for t in ts if t["id"] == tid)
        nxt = str(focus["idx"] + 1) if focus is not None else "—"
        st.markdown(f"**{part_code}** · reviewed {n_reviewed} / {len(p_turns)} participant turns · next uncoded turn {nxt}")
        st.progress(min(1.0, n_with_codes / max(1, len(p_turns))), text=f"{n_with_codes} of {len(p_turns)} participant turns carry at least one code")

        visible = [s for s in segs if turn_visible(s) and not (focus is not None and s["id"] == focus["id"])]
        PAGE = 25
        n_pages = max(1, (len(visible) + PAGE - 1) // PAGE)
        pc1, pc2, pc3 = st.columns([1, 1, 2])
        with pc1:
            pg = st.number_input("Page", 1, n_pages, value=min(st.session_state.get(f"pg_{tid}", 1), n_pages), key=f"pgw_{tid}")
        with pc2:
            jump = st.number_input("Jump to speaker turn #", 0, len(segs), value=0, key=f"jump_{tid}", help="0 = no jump. Turn numbers as shown on the cards.")
        if jump:
            pos = next((i for i, s in enumerate(visible) if s["idx"] + 1 >= jump), None)
            if pos is not None:
                pg = pos // PAGE + 1
        st.session_state[f"pg_{tid}"] = pg
        with pc3:
            st.caption(f"{len(visible)} turns in this view · page {pg} of {n_pages} · {PAGE} per page")
        page_segs = visible[(pg - 1) * PAGE: pg * PAGE]

        with st.expander("Redact across this transcript (find and replace in stored turn text)", expanded=False):
            st.caption("Whole-word, case-insensitive. Replaces the string in every turn of this transcript with a placeholder; turn ids, codings and memos are unchanged and every change is logged.")
            rc1, rc2, rc3 = st.columns([2, 1, 1])
            r_find = rc1.text_input("Find", key=f"rfind_{tid}")
            r_repl = rc2.selectbox("Replace with", ["[NAME]", "[ORG]", "[PLACE]", "[PRODUCT]", "[EMAIL]", "[PHONE]", "[REDACTED]"], key=f"rrepl_{tid}")
            if r_find.strip():
                t_n, o_n = store.count_text_matches(tid, r_find)
                rc3.metric("Matches", f"{o_n} in {t_n} turns")
                if o_n and st.button("Apply redaction to this transcript", key=f"rapply_{tid}", type="primary"):
                    try:
                        store.backup()
                        tn, on = store.redact_text(tid, r_find, r_repl)
                        st.success(f"Replaced {on} occurrence(s) in {tn} turn(s). Backup written next to the project file.")
                        keyword_suggestions.clear()
                        st.rerun()
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Redaction failed: {type(exc).__name__}: {exc}")

        def render_turn(s, review_card):
            is_p = s["role"] == "P"
            sid = s["id"]
            with st.container(border=True):
                h1, h2, h3 = st.columns([3, 1, 1])
                h1.markdown(f"**{'Participant' if is_p else 'Interviewer'} · {s['speaker']}** · speaker turn {s['idx'] + 1} of {len(segs)}" + (f" · {s['start']}" if s["start"] else ""))
                qopts = [""] + QUESTION_IDS
                h2.selectbox("Question", qopts, index=qopts.index(s["question"]) if s["question"] in qopts else 0, key=f"q_{sid}", label_visibility="collapsed",
                             on_change=on_question_change, args=(sid, f"q_{sid}", proj))
                role_opts = ["P", "I"]
                h3.selectbox("Role", role_opts, index=role_opts.index(s["role"]) if s["role"] in role_opts else 0, key=f"r_{sid}", label_visibility="collapsed",
                             format_func=lambda r: "Participant" if r == "P" else "Interviewer", on_change=on_role_change, args=(sid, f"r_{sid}", proj))
                st.write(s["text"])
                if is_p:
                    current = sorted(c for c in my_codes.get(sid, ()) if c in code_name_set)
                    suggestions = sorted(c for c in auto_codes.get(sid, ()) if c in code_name_set)
                    untouched = not my_codes.get(sid) and sid not in none_ids
                    if show_sugg and kw_sugg.get(sid):
                        st.caption("Suggestions (keyword matches, not judgments): " + " · ".join(f"{c} [{', '.join(k[:3])}]" for c, k in kw_sugg[sid][:6]))
                    hits = parse_hit_note(auto_notes.get(sid, "")) if show_auto else {}

                    def fmt(code, hits=hits):
                        n = hits.get(short_id(code))
                        return code if n is None else f"{code} ({n})"

                    ms_key = f"ms_{coder}_{sid}"
                    # Widget state holds canonical code names only; the hint is display-only via format_func.
                    if ms_key not in st.session_state:
                        if review_card and show_auto and untouched and suggestions:
                            st.session_state[ms_key] = list(suggestions)   # pre-selected, NOT saved until Accept or an edit
                            st.session_state[f"presel_{sid}"] = True
                        else:
                            st.session_state[ms_key] = list(current)
                    else:
                        presel = st.session_state.get(f"presel_{sid}")
                        if presel and not (review_card and show_auto):
                            # the turn is no longer the focus card (filter/toggle changed): drop the unsaved pre-selection
                            st.session_state[ms_key] = list(current)
                            st.session_state.pop(f"presel_{sid}", None)
                        elif not presel and not st.session_state.get(f"dirty_{sid}") and set(st.session_state[ms_key]) != set(current):
                            # keep the widget in step with the database when it changed outside this widget
                            st.session_state[ms_key] = list(current)
                    st.multiselect("Applied codes (click × to remove)", code_names, format_func=fmt, key=ms_key, label_visibility="collapsed",
                                   placeholder="No codes applied", on_change=on_codes_change, args=(sid, ms_key, proj, coder))
                    ac1, ac2 = st.columns([3, 1])
                    add_key = f"add_{coder}_{sid}"
                    ac1.selectbox("Add a code", [""] + [c for c in code_names if c not in st.session_state.get(ms_key, [])], format_func=lambda c: "Add a code… (type to search, Enter adds exactly one)" if not c else fmt(c),
                                  key=add_key, label_visibility="collapsed", on_change=on_add_code, args=(sid, ms_key, add_key, proj, coder))
                    if review_card and show_auto:
                        machine = auto_notes.get(sid, "")
                        if is_machine_note(machine):
                            ac2.caption("Auto-suggest hits: " + machine)
                        elif not suggestions:
                            ac2.caption("No auto-suggest codes for this turn.")
                    if review_card:
                        with st.container(horizontal=True, vertical_alignment="bottom"):
                            st.button("Accept suggestions for this turn", key=f"acc_{sid}", type="primary", on_click=accept_suggestions, args=(sid, ms_key, f"memo_{coder}_{sid}", proj, coder))
                            st.button("Clear", key=f"clr_{sid}", on_click=clear_turn, args=(sid, ms_key, f"memo_{coder}_{sid}", proj, coder), help="Mark this turn reviewed with no codes.")
                    with st.expander("Memo / new inductive code / redact this turn", expanded=False):
                        memo_key = f"memo_{coder}_{sid}"
                        if memo_key not in st.session_state:
                            st.session_state[memo_key] = store.note_for_segment(sid, coder)
                        st.text_area("Analytic memo for this turn", key=memo_key, height=70, on_change=on_memo_change, args=(sid, memo_key, proj, coder))
                        nc1, nc2, nc3 = st.columns([2, 1, 1])
                        nc1.text_input("New inductive code", key=f"nc_{sid}", placeholder="e.g., D13 Union/contract constraints")
                        nc2.selectbox("RQ", list(RQS), key=f"nrq_{sid}")
                        nc3.button("Create and apply", key=f"nb_{sid}", on_click=create_and_apply, args=(sid, ms_key, f"nc_{sid}", f"nrq_{sid}", proj, coder))
                        st.markdown("**Redact this turn**")
                        rd1, rd2, rd3 = st.columns([2, 1, 1])
                        rd1.text_input("Find in this turn", key=f"rt_find_{sid}")
                        rd2.selectbox("Replace with", ["[NAME]", "[ORG]", "[PLACE]", "[PRODUCT]", "[EMAIL]", "[PHONE]", "[REDACTED]"], key=f"rt_repl_{sid}")
                        rd3.button("Redact", key=f"rt_btn_{sid}", on_click=redact_one_turn, args=(tid, sid, f"rt_find_{sid}", f"rt_repl_{sid}", proj))

        if focus is not None:
            st.markdown("**Current uncoded turn**")
            render_turn(focus, True)
        elif show_auto:
            st.caption("No uncoded participant turns in this filter.")
        for s in page_segs:
            render_turn(s, False)
        if n_pages > 1:
            st.caption(f"Page {pg} of {n_pages}. Change the page number above to continue.")

# ---------------------------------------------------------------- 4
elif page.startswith("4"):
    st.header("Matrices and quotes")
    cdr = st.selectbox("Coder", store.coders() or [coder])
    st.subheader("Code × participant (segments coded)")
    df_or_msg(an.code_by_participant(store, cdr))
    st.subheader("Code × stakeholder group (participants with the code)")
    df_or_msg(an.code_by_group(store, cdr))
    st.subheader("Themes")
    df_or_msg(an.theme_summary(store, cdr))
    st.subheader("Quotes by code")
    codes = [""] + [c["code"] for c in store.codes()]
    pick = st.selectbox("Code", codes)
    q = an.quotes(store, cdr, pick or None)
    df_or_msg(q, "No coded excerpts yet.")
    st.caption("Excerpts are attributed to pseudonymous codes only. Check each for residual identifying detail before quoting in the paper.")

# ---------------------------------------------------------------- 5
elif page.startswith("5"):
    st.header("Reliability between coders")
    st.caption("Protocol §7.3.1: a second coder independently codes a subset of transcripts. Change the coder name in the sidebar, code the same transcripts, then compare here. κ is computed per code over participant turns in transcripts both coders have coded.")
    cs = store.coders()
    if len(cs) < 2:
        st.info("Two coders are needed. Current coders: " + (", ".join(cs) or "none"))
    else:
        a = st.selectbox("Coder A", cs, index=0)
        b = st.selectbox("Coder B", cs, index=1)
        df, pooled, n, same = an.reliability(store, a, b)
        if df.empty:
            st.warning("No transcript has been coded by both coders yet.")
        else:
            m1, m2, m3 = st.columns(3)
            m1.metric("Shared participant turns", n)
            m2.metric("Turns with identical code sets", f"{same} ({100*same/n:.0f}%)")
            m3.metric("Pooled Cohen's κ", f"{pooled:.2f}")
            st.dataframe(df, width="stretch", hide_index=True)
            st.caption("Landis & Koch bands: <0.20 slight · 0.21–0.40 fair · 0.41–0.60 moderate · 0.61–0.80 substantial · >0.80 almost perfect. Discuss disagreements, refine definitions, recode.")

# ---------------------------------------------------------------- 6
elif page.startswith("6"):
    st.header("RQ coverage and saturation")
    cdr = st.selectbox("Coder", store.coders() or [coder])
    st.subheader("Stakeholder-group coverage against the approved plan")
    df_or_msg(an.group_coverage(store))
    st.subheader("Question log (automatic: A ≥ 40 participant words under the question, B 1–39, S none)")
    st.caption("Copy into the Question Log sheet of the coverage workbook after checking against your interviewer notes; the threshold is a heuristic.")
    df_or_msg(an.question_log(store))
    st.subheader("Suggested RQ coverage per participant (distinct RQ codes: ≥3 Direct, 1–2 Partial, 0 None)")
    df_or_msg(an.rq_coverage(store, cdr))
    st.subheader("Saturation")
    pc, npi = an.saturation(store, cdr)
    c1, c2 = st.columns(2)
    with c1:
        df_or_msg(npi, "No codings yet.")
        if not npi.empty:
            st.bar_chart(npi.set_index("Interview #")["New codes first appearing"])
    with c2:
        df_or_msg(pc)

# ---------------------------------------------------------------- 7
elif page.startswith("7"):
    st.header("Export")
    cdr = st.selectbox("Coder whose codings to export", store.coders() or [coder])
    out = st.text_input("Output file (.xlsx)", value=str(Path(proj).with_name(f"ThemeBench_export_{cdr}.xlsx")))
    if st.button("Write Excel workbook"):
        an.export_xlsx(store, cdr, out)
        st.success(f"Written: {out}")
        with open(out, "rb") as f:
            st.download_button("Download", f, file_name=Path(out).name)
    st.caption("Sheets: Participants, Group coverage, Codebook, Code × Participant, Code × Group, Themes, Question Log (auto), RQ coverage (suggested), Saturation, Quotes, Reliability. The project file itself (.tbdb) is the full record; back it up on UNT-approved storage.")
