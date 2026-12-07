"""deid_new.py - de-identify ONLY the raw transcripts that map to the given participant codes,
then run a residual check on the output and write a log that contains no transcript text.

Author: Daniel Agbaji (University of North Texas)

Usage (from the themebench folder):
    python deid_new.py --mapping <key.csv> --in <raw folder> --out <De-IdentifyTranscript> --codes P07 P08 P09 --log <log file>

Everything runs locally. The log lists file names, replacement counts and residual-check results only.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deidentify import load_mapping, build_patterns, scrub_docx, scrub_plain, EMAIL_RE, PHONE_RE  # noqa: E402


def docx_text(path):
    import docx
    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                parts.extend(p.text for p in cell.paragraphs)
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--in", dest="indir", required=True)
    ap.add_argument("--out", dest="outdir", required=True)
    ap.add_argument("--codes", nargs="+", required=True)
    ap.add_argument("--log", required=True)
    a = ap.parse_args()

    mapping = load_mapping(a.mapping)
    pats = build_patterns(mapping)
    indir, outdir = Path(a.indir), Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    want = {c.upper() for c in a.codes}
    lines = []

    def log(s):
        print(s)
        lines.append(s)

    # which raw file belongs to which code (by file name, longest mapped string first)
    todo = {}
    for src in sorted(indir.iterdir()):
        if src.suffix.lower() not in (".docx", ".vtt", ".txt"):
            continue
        for real, code in mapping:
            if real.lower() in src.name.lower() and code.upper() in want:
                todo.setdefault(code.upper(), src)
                break
    missing = sorted(want - set(todo))
    if missing:
        log(f"WARNING: no raw transcript found for {', '.join(missing)} (file name must contain a mapped name)")

    for code in sorted(todo):
        src = todo[code]
        dst = outdir / (code + src.suffix.lower())
        if dst.exists():
            dst.unlink()
        counts = scrub_docx(src, dst, pats) if src.suffix.lower() == ".docx" else scrub_plain(src, dst, pats)
        hits = {k: v for k, v in counts.items() if v}
        log(f"{code}: written {dst.name} from a {src.suffix} file; replacements: " + (", ".join(f"{k}x{v}" for k, v in hits.items()) or "NONE - check the mapping"))

    # residual check: any mapped real string, e-mail or phone still present?
    log("\nResidual check (de-identified files):")
    reals = [re.compile(r"\b" + re.escape(r) + r"\b", re.I) for r, c in mapping if not c.startswith("[") and c != "Interviewer"]
    ok_all = True
    for code in sorted(todo):
        dst = outdir / (code + todo[code].suffix.lower())
        text = docx_text(dst) if dst.suffix == ".docx" else dst.read_text(encoding="utf-8", errors="replace")
        n_names = sum(len(p.findall(text)) for p in reals)
        n_email = len(EMAIL_RE.findall(text))
        n_phone = len(PHONE_RE.findall(text))
        n_words = len(text.split())
        status = "CLEAN" if (n_names + n_email + n_phone) == 0 else "CHECK"
        ok_all &= status == "CLEAN"
        log(f"  {code}: {status}  (names={n_names}, emails={n_email}, phones={n_phone}, words={n_words})")
    log("\nRESULT: " + ("all files clean" if ok_all else "manual check needed on files marked CHECK"))
    Path(a.log).parent.mkdir(parents=True, exist_ok=True)
    Path(a.log).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
