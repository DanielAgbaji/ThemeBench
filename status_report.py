"""status_report.py - write the no-text status files for an IRB-27-2 ThemeBench project.

Author: Daniel Agbaji (University of North Texas)

Usage:
    python status_report.py --project <paper3.tbdb> --out <folder> [--coder Daniel]

Writes question_log.csv, rq_scoring.csv, rq_summary.csv, coding_status.csv, saturation.csv,
saturation_curve.csv, groups.csv, agreement_auto_vs_daniel.csv and status_summary.md. A turn counts
as coded when the coder has applied a code or has the note reviewed:none. Only counts, codes, tags,
dates and group labels are written; no transcript text leaves the database.
"""
import argparse
from collections import defaultdict
from datetime import date
from pathlib import Path

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from themebench.store import Store  # noqa: E402
from themebench import analysis  # noqa: E402
from themebench.protocol import PLAN, GROUPS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--coder", default="Daniel")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    store = Store(a.project)
    coder = a.coder

    parts = sorted(store.participants(), key=lambda p: (p["interview_order"], p["code"]))
    pcodes = [p["code"] for p in parts]
    md = [f"# IRB-27-2 ThemeBench status - {date.today().isoformat()}", ""]

    # participants / groups
    pd.DataFrame([{k: p.get(k, "") for k in ("code", "grp", "interview_order", "session_date", "recorded", "notes")} for p in parts]).to_csv(out / "participants.csv", index=False)
    counts = defaultdict(int)
    for p in parts:
        counts[p["grp"]] += 1
    g_rows = []
    for g, (lo, hi) in PLAN.items():
        n = counts.get(g, 0)
        g_rows.append({"group": g, "meaning": GROUPS[g], "plan_min": lo, "plan_max": hi, "interviewed": n,
                       "flag": "below plan" if n < lo else ("above plan" if n > hi else "ok")})
    pd.DataFrame(g_rows).to_csv(out / "groups.csv", index=False)
    md += ["## Participants and strata", f"{len(parts)} participants: " + ", ".join(f"{p['code']} ({p['grp']})" for p in parts), ""]
    md += ["| group | plan | interviewed | flag |", "|---|---|---|---|"]
    md += [f"| {r['group']} {r['meaning']} | {r['plan_min']}-{r['plan_max']} | {r['interviewed']} | {r['flag']} |" for r in g_rows]
    md.append("")

    # coding status — a turn is coded when it has this coder's codes or a reviewed:none note
    segs = store.all_segments()
    coded_ids = store.coded_segment_ids(coder)
    none_ids = store.segment_ids_with_exact_note(coder, "reviewed:none")
    cs = []
    for p in pcodes:
        pseg = [s for s in segs if s["participant_code"] == p and s["role"] == "P"]
        n_with_codes = sum(1 for s in pseg if s["id"] in coded_ids)
        n_none = sum(1 for s in pseg if s["id"] in none_ids and s["id"] not in coded_ids)
        n_coded = n_with_codes + n_none
        n_tagged = sum(1 for s in pseg if s["question"])
        cs.append({"participant": p, "participant_turns": len(pseg), "turns_with_question_tag": n_tagged,
                   "turns_with_codes": n_with_codes, "turns_marked_none": n_none, "turns_coded": n_coded,
                   "pct_coded": round(100 * n_coded / len(pseg), 1) if pseg else 0})
    pd.DataFrame(cs).to_csv(out / "coding_status.csv", index=False)
    md += ["## Coding status (coder: %s)" % coder,
           "Coded means at least one code, or a note reviewed:none and no codes.",
           "| participant | participant turns | tagged | with codes | marked none | coded | % coded |",
           "|---|---|---|---|---|---|---|"]
    md += [f"| {r['participant']} | {r['participant_turns']} | {r['turns_with_question_tag']} | {r['turns_with_codes']} | {r['turns_marked_none']} | {r['turns_coded']} | {r['pct_coded']} |" for r in cs]
    md.append("")

    agree = analysis.suggestion_agreement(store, adjudicator="Daniel", suggester="auto-suggest")
    agree.to_csv(out / "agreement_auto_vs_daniel.csv", index=False, na_rep="")
    daniel_turns = {s["segment_id"] for s in store.participant_turns()}
    n_reviewed = len((store.coded_segment_ids("Daniel") | store.segment_ids_with_exact_note("Daniel", "reviewed:none")) & daniel_turns)
    prec = agree["precision"].dropna() if not agree.empty else agree
    rec = agree["recall"].dropna() if not agree.empty else agree
    mp = round(float(prec.mean()), 3) if len(prec) else "n/a"
    mr = round(float(rec.mean()), 3) if len(rec) else "n/a"
    md += ["## Auto-suggest agreement (Daniel vs auto-suggest)",
           "Precision = accepted / suggested, on turns Daniel has adjudicated (a Daniel code, or the note reviewed:none).",
           "Recall = accepted / (accepted + added-by-Daniel). suggested_all includes turns not yet adjudicated.",
           f"Adjudicated participant turns: {n_reviewed}. Mean precision: {mp}. Mean recall: {mr}.",
           ""]

    # question log
    ql = analysis.question_log(store)
    ql.to_csv(out / "question_log.csv", index=False)
    md += ["## Question log (A = substantive, B = brief, S = skipped/not reached)"]
    for p in pcodes:
        if p in ql.columns:
            vals = ql[p].tolist()
            s_q = [q for q, v in zip(ql["Q#"], vals) if v == "S"]
            md.append(f"- {p}: A={vals.count('A')} B={vals.count('B')} S={vals.count('S')}" + (f"  (S: {', '.join(s_q)})" if s_q else ""))
    md.append("")

    # RQ coverage
    rq = analysis.rq_coverage(store, coder)
    rq.to_csv(out / "rq_scoring.csv", index=False)
    summ = []
    for r in ["RQ3a", "RQ3b", "RQ3c", "RQ3d"]:
        sub = rq[rq["RQ"] == r]
        n = len(sub)
        d = int((sub["Suggested coverage"] == "Direct").sum())
        pa = int((sub["Suggested coverage"] == "Partial").sum())
        idx = round(100 * (d + 0.5 * pa) / n, 1) if n else 0
        verdict = "Addressed" if idx >= 75 and d >= 3 else ("Partially addressed" if idx >= 50 else "Not yet addressed")
        summ.append({"RQ": r, "n": n, "Direct": d, "Partial": pa, "None": n - d - pa, "coverage_index": idx, "verdict": verdict})
    pd.DataFrame(summ).to_csv(out / "rq_summary.csv", index=False)
    md += ["## RQ coverage (from codes applied so far)", "| RQ | Direct | Partial | None | index | verdict |", "|---|---|---|---|---|---|"]
    md += [f"| {s['RQ']} | {s['Direct']} | {s['Partial']} | {s['None']} | {s['coverage_index']} | {s['verdict']} |" for s in summ]
    md.append("")

    # saturation
    per_code, curve = analysis.saturation(store, coder)
    per_code.to_csv(out / "saturation.csv", index=False)
    curve.to_csv(out / "saturation_curve.csv", index=False)
    if not curve.empty:
        md += ["## Saturation curve (new codes by interview)", ", ".join(f"#{int(r['Interview #'])}: +{int(r['New codes first appearing'])} (cum {int(r['Cumulative codes'])})" for _, r in curve.iterrows()), ""]

    (out / "status_summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
