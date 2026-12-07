"""bulk_import.py - create/open a ThemeBench project and import all de-identified transcripts at once.

Author: Daniel Agbaji (University of North Texas)

Usage (from the themebench folder, with the .venv active):

    python bulk_import.py --project "<path>/paper3.tbdb" --participants "<path>/participants_IRB-27-2.csv" --folder "<path>/De-IdentifyTranscript"

participants CSV columns:  code,group,order,date,recorded,notes
    code      participant code that is also the transcript file name (P01 -> P01.docx)
    group     OPS | CUS | DATA | GOV | ACAD  (the five protocol strata); OTHER is accepted but flagged
    order     interview order, 1 = first interview
    date      session date (YYYY-MM-DD)
    recorded  Y or N
    notes     free text WITHOUT identifiers (e.g. "vendor-side; eligibility to confirm with PI")

A transcript that is already in the project is replaced only if you pass --replace.
Nothing is sent anywhere: this is a local SQLite write.
"""
import argparse
import csv
import sys
from pathlib import Path

from themebench.store import Store
from themebench.parsers import parse_file, tag_questions, INTERVIEWER_HINTS
from themebench.protocol import GROUPS, PLAN

EXTS = (".docx", ".vtt", ".txt")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--participants", required=True)
    ap.add_argument("--folder", required=True)
    ap.add_argument("--interviewer", default="Interviewer, Daniel", help="comma-separated names used for interviewer turns")
    ap.add_argument("--replace", action="store_true", help="replace transcripts already imported for a code")
    a = ap.parse_args()

    folder = Path(a.folder)
    if not folder.is_dir():
        sys.exit(f"Transcript folder not found: {folder}")
    Path(a.project).parent.mkdir(parents=True, exist_ok=True)
    store = Store(a.project)
    hints = tuple(h.strip().lower() for h in a.interviewer.split(",") if h.strip()) or INTERVIEWER_HINTS
    store.set("interviewer_names", a.interviewer)

    rows = list(csv.DictReader(open(a.participants, newline="", encoding="utf-8-sig")))
    if not rows:
        sys.exit("participants CSV is empty")
    existing = {t["participant_code"]: t for t in store.transcripts()}
    summary = []
    for r in rows:
        code = (r.get("code") or "").strip()
        grp = (r.get("group") or "").strip().upper()
        if not code:
            continue
        if grp not in GROUPS:
            print(f"  ! {code}: group '{grp}' is not one of {', '.join(GROUPS)} - stored as given; it will not count toward a stratum target.")
        order = int(r.get("order") or 0)
        store.upsert_participant(code, grp, order, (r.get("date") or "").strip(), (r.get("recorded") or "Y").strip(), (r.get("notes") or "").strip())
        files = [p for p in folder.iterdir() if p.stem.upper() == code.upper() and p.suffix.lower() in EXTS]
        if not files:
            summary.append((code, grp, "participant saved; no transcript file named %s.docx/.vtt/.txt" % code))
            continue
        f = sorted(files)[0]
        if code in existing:
            if a.replace:
                store.delete_transcript(existing[code]["id"])
            else:
                summary.append((code, grp, f"already imported (transcript #{existing[code]['id']}); use --replace to redo"))
                continue
        turns = parse_file(f, hints)
        qs = tag_questions(turns)
        tid = store.add_transcript(code, f.name, turns, qs)
        n_p = sum(1 for t in turns if t["role"] == "P")
        n_i = sum(1 for t in turns if t["role"] == "I")
        n_q = sum(1 for q in qs if q)
        distinct_q = sorted({q for q in qs if q}, key=lambda x: (len(x), x))
        summary.append((code, grp, f"imported #{tid}: {len(turns)} turns ({n_i} interviewer, {n_p} participant), "
                                   f"{n_q} tagged, questions reached: {', '.join(distinct_q)}"))

    print("\nProject:", a.project)
    for code, grp, msg in summary:
        print(f"  {code} [{grp}] - {msg}")

    counts = {}
    for p in store.participants():
        counts[p["grp"]] = counts.get(p["grp"], 0) + 1
    print("\nStakeholder groups vs protocol plan:")
    for g, (lo, hi) in PLAN.items():
        n = counts.get(g, 0)
        flag = "below plan" if n < lo else ("above plan" if n > hi else "ok")
        print(f"  {g:5} {GROUPS[g]:<32} {n} of {lo}-{hi}  {flag}")
    for g, n in counts.items():
        if g not in PLAN:
            print(f"  {g:5} (not a protocol stratum)         {n}")
    print("\nNext: open ThemeBench, pick this project file in the sidebar, and check the question tags on the Code page before coding.")


if __name__ == "__main__":
    main()
