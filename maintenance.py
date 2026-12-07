"""maintenance.py - one-off maintenance commands for a ThemeBench project file.

Author: Daniel Agbaji

Every command makes a timestamped backup copy of the project file first (<project>.bak_<timestamp>)
and prints counts only; no transcript text is printed.

    python maintenance.py backup          --project paper3.tbdb
    python maintenance.py labels          --project paper3.tbdb --transcript 9
    python maintenance.py rename-speaker  --project paper3.tbdb --transcript 9 --to P09 [--role P] [--from "Old label"]
    python maintenance.py count           --project paper3.tbdb --transcript 9 --find "Some String"
    python maintenance.py redact          --project paper3.tbdb --transcript 9 --find "Some String" --to "[ORG]"
    python maintenance.py log             --project paper3.tbdb [--transcript 9]
    python maintenance.py check           --project paper3.tbdb      (row counts per table + schema version)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from themebench.store import Store  # noqa: E402


def counts(db):
    out = {}
    for t in ("participants", "transcripts", "segments", "codes", "codings", "segment_notes", "themes", "redactions"):
        out[t] = db.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    out["schema_version"] = db.schema_version()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["backup", "labels", "rename-speaker", "count", "redact", "log", "check"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--transcript", type=int)
    ap.add_argument("--to")
    ap.add_argument("--from", dest="old")
    ap.add_argument("--role", default="P")
    ap.add_argument("--find")
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    if not Path(a.project).is_file():
        sys.exit(f"Project not found: {a.project}")
    db = Store(a.project)
    try:
        if a.command == "check":
            for k, v in counts(db).items():
                print(f"{k:16} {v}")
            return
        if a.command == "backup":
            print("backup:", db.backup())
            return
        if a.command == "labels":
            if a.transcript is None:
                sys.exit("--transcript required")
            for r in db.speaker_labels(a.transcript):
                print(f"{r['role']}  {r['n']:4}  {r['speaker']}")
            return
        if a.command == "log":
            for r in db.redaction_log(a.transcript):
                print(r)
            return
        if a.command == "count":
            if a.transcript is None or not a.find:
                sys.exit("--transcript and --find required")
            t, o = db.count_text_matches(a.transcript, a.find)
            print(f"{o} occurrence(s) in {t} turn(s)")
            return
        before = counts(db)
        if not a.no_backup:
            print("backup:", db.backup())
        if a.command == "rename-speaker":
            if a.transcript is None or not a.to:
                sys.exit("--transcript and --to required")
            n = db.rename_speaker(a.transcript, a.to, role=a.role, old_label=a.old)
            print(f"relabelled {n} turn(s) in transcript {a.transcript} to '{a.to}'")
        elif a.command == "redact":
            if a.transcript is None or not a.find or not a.to:
                sys.exit("--transcript, --find and --to required")
            t, o = db.redact_text(a.transcript, a.find, a.to)
            print(f"replaced {o} occurrence(s) in {t} turn(s)")
        after = counts(db)
        for k in ("segments", "codings", "segment_notes", "codes"):
            assert before[k] == after[k], f"{k} row count changed ({before[k]} -> {after[k]})"
        print("row counts unchanged for segments, codings, segment_notes, codes; redactions logged:", after["redactions"] - before["redactions"])
    finally:
        db.close()


if __name__ == "__main__":
    main()
