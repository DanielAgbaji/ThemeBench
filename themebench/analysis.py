"""Matrices, reliability, saturation, coverage heuristics and Excel export.

Author: Daniel Agbaji
"""
from collections import defaultdict
import re
import pandas as pd
from .protocol import RQS, GROUPS, PLAN, QUESTIONS, QUESTION_RQ

_CODE_ID = re.compile(r"^([A-Z]+)(\d+)\b")


def _code_sort_key(code):
    m = _CODE_ID.match(code or "")
    if m:
        return (m.group(1), int(m.group(2)), code)
    return ("ZZZ", 0, code)


def _coding_frame(store, coder):
    rows = [r for r in store.all_codings() if r["coder"] == coder]
    cols = ["id", "segment_id", "code", "coder", "transcript_id", "idx", "text", "question", "role", "participant_code", "grp", "interview_order", "rq", "kind", "theme"]
    return pd.DataFrame(rows, columns=cols)


def code_by_participant(store, coder):
    df = _coding_frame(store, coder)
    if df.empty:
        return pd.DataFrame()
    m = df.groupby(["rq", "code", "participant_code"])["segment_id"].nunique().unstack(fill_value=0)
    m["Participants (n)"] = (m > 0).sum(axis=1)
    m["Segments (n)"] = m.drop(columns=["Participants (n)"]).sum(axis=1)
    return m.reset_index()


def code_by_group(store, coder):
    df = _coding_frame(store, coder)
    if df.empty:
        return pd.DataFrame()
    m = df.groupby(["rq", "code", "grp"])["participant_code"].nunique().unstack(fill_value=0)
    for g in GROUPS:
        if g not in m.columns:
            m[g] = 0
    return m[list(GROUPS)].reset_index()


def theme_summary(store, coder):
    df = _coding_frame(store, coder)
    if df.empty:
        return pd.DataFrame()
    df["theme"] = df["theme"].replace("", "(no theme)")
    m = df.groupby(["rq", "theme"]).agg(codes=("code", "nunique"), participants=("participant_code", "nunique"), segments=("segment_id", "nunique")).reset_index()
    return m


def quotes(store, coder, code=None, max_words=120):
    df = _coding_frame(store, coder)
    if df.empty:
        return pd.DataFrame()
    if code:
        df = df[df["code"] == code]
    df = df.sort_values(["code", "interview_order", "idx"])
    df["excerpt"] = df["text"].apply(lambda t: " ".join(str(t).split()[:max_words]) + (" …" if len(str(t).split()) > max_words else ""))
    df["ref"] = df["participant_code"].astype(str) + " · turn " + df["idx"].astype(str) + " · " + df["question"].fillna("").astype(str)
    return df[["rq", "code", "participant_code", "grp", "question", "idx", "ref", "excerpt"]]


def question_log(store, min_words_substantive=40):
    """Per participant × protocol question: A (≥min words of participant speech), B (1..min-1), S (none)."""
    segs = store.all_segments()
    words = defaultdict(int)
    parts = {}
    for s in segs:
        parts[s["participant_code"]] = s.get("interview_order") or 0
        if s["role"] == "P" and s["question"]:
            words[(s["participant_code"], s["question"])] += len(str(s["text"]).split())
    plist = sorted(parts, key=lambda p: (parts[p], p))
    rows = []
    for qid, block, rq, short, _ in QUESTIONS:
        row = {"Q#": qid, "Block": block, "RQ": rq, "Question": short}
        for p in plist:
            w = words.get((p, qid), 0)
            row[p] = "A" if w >= min_words_substantive else ("B" if w > 0 else "S")
        rows.append(row)
    return pd.DataFrame(rows)


def rq_coverage(store, coder):
    """Suggested Direct/Partial/None per participant × RQ from the number of distinct RQ codes applied.
    Heuristic only: Direct ≥3 distinct codes, Partial 1–2, None 0. The coder's judgment overrides."""
    df = _coding_frame(store, coder)
    parts = [p["code"] for p in store.participants()]
    rows = []
    for rq in ["RQ3a", "RQ3b", "RQ3c", "RQ3d"]:
        for p in parts:
            n = df[(df["rq"] == rq) & (df["participant_code"] == p)]["code"].nunique() if not df.empty else 0
            rows.append({"RQ": rq, "Participant": p, "Distinct codes": n, "Suggested coverage": "Direct" if n >= 3 else ("Partial" if n > 0 else "None")})
    return pd.DataFrame(rows)


def saturation(store, coder):
    df = _coding_frame(store, coder)
    if df.empty:
        return pd.DataFrame(), pd.DataFrame()
    order = {p["code"]: p["interview_order"] for p in store.participants()}
    df["order"] = df["participant_code"].map(order).fillna(0).astype(int)
    first = df.groupby("code")["order"].min().rename("First appears in interview #")
    kinds = df.groupby("code")["kind"].first()
    per_code = pd.concat([first, kinds], axis=1).reset_index().sort_values(["First appears in interview #", "code"])
    max_order = max(order.values()) if order else 0
    new_per = pd.DataFrame({"Interview #": list(range(1, max_order + 1))})
    new_per["New codes first appearing"] = new_per["Interview #"].apply(lambda i: int((first == i).sum()))
    new_per["Cumulative codes"] = new_per["New codes first appearing"].cumsum()
    return per_code, new_per


def group_coverage(store):
    counts = defaultdict(int)
    for p in store.participants():
        counts[p["grp"]] += 1
    rows = []
    for g, (lo, hi) in PLAN.items():
        rows.append({"Group": g, "Meaning": GROUPS[g], "Planned": f"{lo}–{hi}", "Interviewed": counts.get(g, 0), "Still needed (min)": max(0, lo - counts.get(g, 0))})
    return pd.DataFrame(rows)


def cohen_kappa(a, b):
    """Binary kappa over aligned lists of 0/1."""
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pa1 = sum(a) / n; pb1 = sum(b) / n
    pe = pa1 * pb1 + (1 - pa1) * (1 - pb1)
    if pe == 1:
        return 1.0
    return (po - pe) / (1 - pe)


def reliability(store, coder_a, coder_b):
    """Per-code and pooled Cohen's kappa on participant segments in transcripts both coders have coded."""
    rows = store.all_codings()
    seg_by_t = defaultdict(set)
    for s in store.all_segments():
        if s["role"] == "P":
            seg_by_t[s["transcript_id"]].add(s["id"])
    touched = defaultdict(set)
    for r in rows:
        touched[r["coder"]].add(r["transcript_id"])
    shared_t = touched.get(coder_a, set()) & touched.get(coder_b, set())
    segs = sorted(set().union(*[seg_by_t[t] for t in shared_t])) if shared_t else []
    if not segs:
        return pd.DataFrame(), float("nan"), 0, 0
    applied = defaultdict(set)  # (coder, code) -> segment ids
    for r in rows:
        if r["transcript_id"] in shared_t:
            applied[(r["coder"], r["code"])].add(r["segment_id"])
    codes = sorted({c for (_, c) in applied})
    out, A, B = [], [], []
    for c in codes:
        a = [1 if s in applied[(coder_a, c)] else 0 for s in segs]
        b = [1 if s in applied[(coder_b, c)] else 0 for s in segs]
        agree = sum(1 for x, y in zip(a, b) if x == y)
        out.append({"Code": c, f"{coder_a} (n)": sum(a), f"{coder_b} (n)": sum(b), "Agreement %": round(100 * agree / len(segs), 1), "Cohen's κ": round(cohen_kappa(a, b), 3)})
        A += a; B += b
    pooled = cohen_kappa(A, B)
    # segment-level agreement: identical code sets
    same = 0
    for s in segs:
        sa = {c for c in codes if s in applied[(coder_a, c)]}
        sb = {c for c in codes if s in applied[(coder_b, c)]}
        same += sa == sb
    return pd.DataFrame(out), pooled, len(segs), same


def suggestion_agreement(store, adjudicator="Daniel", suggester="auto-suggest", reviewed_note="reviewed:none"):
    """Per-code precision and recall of a suggester against an adjudicator.

    A participant turn is adjudicated when the adjudicator has at least one code on it,
    or a note equal to reviewed_note (reviewed with no codes). Suggested counts use
    adjudicated turns only, so unreviewed suggestions are not treated as errors.
    suggested_all counts every participant turn. No transcript text is read.
    """
    turns = [r["segment_id"] for r in store.participant_turns()]
    adj = store.codings_by_segment(adjudicator)
    sug = store.codings_by_segment(suggester)
    none_ids = store.segment_ids_with_exact_note(adjudicator, reviewed_note)
    reviewed = {sid for sid in turns if sid in adj or sid in none_ids}
    code_rq = {c["code"]: c["rq"] for c in store.codes()}
    used = set(code_rq)
    for mapping in (adj, sug):
        for codes in mapping.values():
            used.update(codes)
    rows = []
    for code in sorted(used, key=_code_sort_key):
        suggested_all = sum(1 for sid in turns if code in sug.get(sid, ()))
        suggested = sum(1 for sid in reviewed if code in sug.get(sid, ()))
        accepted = sum(1 for sid in reviewed if code in sug.get(sid, ()) and code in adj.get(sid, ()))
        added = sum(1 for sid in reviewed if code in adj.get(sid, ()) and code not in sug.get(sid, ()))
        precision = round(accepted / suggested, 3) if suggested else None
        recall = round(accepted / (accepted + added), 3) if (accepted + added) else None
        rows.append({
            "code": code,
            "rq": code_rq.get(code, ""),
            "suggested": suggested,
            "accepted": accepted,
            "added-by-Daniel": added,
            "precision": precision,
            "recall": recall,
            "suggested_all": suggested_all,
        })
    return pd.DataFrame(rows)


def export_xlsx(store, coder, path):
    from openpyxl import load_workbook
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame(store.participants()).to_excel(xw, sheet_name="Participants", index=False)
        group_coverage(store).to_excel(xw, sheet_name="Group coverage", index=False)
        cb = pd.DataFrame(store.codes())
        if not cb.empty:
            cb["keywords"] = cb["keywords"].apply(lambda k: "; ".join(k))
            cb.to_excel(xw, sheet_name="Codebook", index=False)
        m = code_by_participant(store, coder)
        if not m.empty:
            m.to_excel(xw, sheet_name="Code x Participant", index=False)
        g = code_by_group(store, coder)
        if not g.empty:
            g.to_excel(xw, sheet_name="Code x Group", index=False)
        t = theme_summary(store, coder)
        if not t.empty:
            t.to_excel(xw, sheet_name="Themes", index=False)
        question_log(store).to_excel(xw, sheet_name="Question Log (auto)", index=False)
        rq_coverage(store, coder).to_excel(xw, sheet_name="RQ coverage (suggested)", index=False)
        pc, npi = saturation(store, coder)
        if not pc.empty:
            pc.to_excel(xw, sheet_name="Saturation", index=False)
            npi.to_excel(xw, sheet_name="Saturation", index=False, startcol=5)
        q = quotes(store, coder)
        if not q.empty:
            q.to_excel(xw, sheet_name="Quotes", index=False)
        coders = store.coders()
        if len(coders) >= 2:
            df, pooled, n, same = reliability(store, coders[0], coders[1])
            if not df.empty:
                df.to_excel(xw, sheet_name="Reliability", index=False)
                pd.DataFrame([{"Coders": f"{coders[0]} vs {coders[1]}", "Shared participant segments": n, "Segments with identical code sets": same, "Pooled Cohen's κ": round(pooled, 3)}]).to_excel(xw, sheet_name="Reliability", index=False, startrow=len(df) + 3)
    wb = load_workbook(path)
    wb.properties.creator = "Daniel Agbaji"
    wb.properties.lastModifiedBy = "Daniel Agbaji"
    for ws in wb.worksheets:
        for col in ws.columns:
            width = min(60, max(10, max(len(str(c.value)) if c.value is not None else 0 for c in col) + 2))
            ws.column_dimensions[col[0].column_letter].width = width
        ws.freeze_panes = "A2"
    wb.save(path)
    return path
