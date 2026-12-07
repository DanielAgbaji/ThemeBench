"""deidentify.py: replace names in interview transcripts with pseudonymous codes (IRB-27-2).

Author: Daniel Agbaji

Usage
-----
1. Make a mapping file  mapping.csv  (keep it OUTSIDE the transcript folder, on the restricted key file
   the protocol describes; never share it):

       real,code
       Jane Doe,OPS-01
       Doe,OPS-01
       Jane,OPS-01
       Acme Water Utility,[ORG]
       Daniel Agbaji,Interviewer
       Daniel,Interviewer

   One line per string to replace. Add first name, last name and full name as separate lines, plus any
   employer, city or product names the participant let slip. Longer strings are replaced first.

2. Run on a folder of raw transcripts (.docx, .vtt, .txt):

       python deidentify.py --mapping C:\\path\\to\\mapping.csv --in C:\\raw --out C:\\deidentified

   Output files have the same names. The raw folder is left untouched; delete it (and the recordings)
   once you have checked the output, as the protocol requires within 14 days.

3. Check the console report: it lists how many replacements were made per file and any e-mail
   addresses, phone numbers or URLs that were masked. Then open each output file and search for
   anything the mapping missed (nicknames, street names, utility size that identifies a town).

The script also masks e-mails, phone numbers and web addresses automatically and replaces
"Speaker 1"-style labels only if you put them in the mapping.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
URL_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.I)


def load_mapping(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            real = (r.get("real") or "").strip()
            code = (r.get("code") or "").strip()
            if real and code:
                rows.append((real, code))
    # longest first so "Jane Doe" is replaced before "Jane"
    rows.sort(key=lambda x: -len(x[0]))
    return rows


def build_patterns(mapping):
    pats = []
    for real, code in mapping:
        # whole-word, case-insensitive, tolerant of possessive 's
        pats.append((re.compile(r"\b" + re.escape(real) + r"('s|’s)?\b", re.I), code + r"\1", real))
    return pats


def scrub_text(text, pats):
    counts = {}
    for pat, code, real in pats:
        text, n = pat.subn(code, text)
        if n:
            counts[real] = counts.get(real, 0) + n
    text, n = EMAIL_RE.subn("[EMAIL]", text); counts["<email>"] = n
    text, n = PHONE_RE.subn("[PHONE]", text); counts["<phone>"] = n
    text, n = URL_RE.subn("[URL]", text); counts["<url>"] = n
    return text, counts


def scrub_docx(src, dst, pats):
    import docx
    d = docx.Document(str(src))
    total = {}

    def merge(c):
        for k, v in c.items():
            total[k] = total.get(k, 0) + v

    def scrub_paragraph(p):
        # Join runs so a name split across runs is still caught; formatting of the paragraph collapses to the first run.
        if not p.runs:
            return
        full = "".join(r.text for r in p.runs)
        new, c = scrub_text(full, pats)
        merge(c)
        if new != full:
            p.runs[0].text = new
            for r in p.runs[1:]:
                r.text = ""

    for p in d.paragraphs:
        scrub_paragraph(p)
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    scrub_paragraph(p)
    for s in d.sections:
        for part in (s.header, s.footer):
            for p in part.paragraphs:
                scrub_paragraph(p)
    d.core_properties.author = "Daniel Agbaji"
    d.core_properties.last_modified_by = "Daniel Agbaji"
    d.core_properties.title = ""
    d.core_properties.comments = ""
    d.save(str(dst))
    return total


def scrub_plain(src, dst, pats):
    text = Path(src).read_text(encoding="utf-8", errors="replace")
    new, counts = scrub_text(text, pats)
    Path(dst).write_text(new, encoding="utf-8")
    return counts


def main():
    ap = argparse.ArgumentParser(description="De-identify interview transcripts using a name-to-code mapping.")
    ap.add_argument("--mapping", required=True, help="CSV with columns real,code")
    ap.add_argument("--in", dest="indir", required=True, help="folder of raw transcripts")
    ap.add_argument("--out", dest="outdir", required=True, help="folder for de-identified copies")
    ap.add_argument("--rename", action="store_true", help="also rename output files to the participant code when the filename contains a mapped name")
    a = ap.parse_args()

    mapping = load_mapping(a.mapping)
    if not mapping:
        sys.exit("Mapping file has no rows (expected columns: real,code).")
    pats = build_patterns(mapping)
    indir, outdir = Path(a.indir), Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    if outdir.resolve() == indir.resolve():
        sys.exit("Output folder must differ from input folder.")

    files = [p for p in sorted(indir.iterdir()) if p.suffix.lower() in (".docx", ".vtt", ".txt")]
    if not files:
        sys.exit(f"No .docx/.vtt/.txt files in {indir}")
    for src in files:
        name = src.name
        if a.rename:
            for real, code in mapping:
                if real.lower() in name.lower() and code != "Interviewer" and not code.startswith("["):
                    name = code + src.suffix.lower()
                    break
        dst = outdir / name
        counts = scrub_docx(src, dst, pats) if src.suffix.lower() == ".docx" else scrub_plain(src, dst, pats)
        hits = {k: v for k, v in counts.items() if v}
        print(f"{src.name} -> {dst.name}: " + (", ".join(f"{k}×{v}" for k, v in hits.items()) if hits else "no replacements (check the mapping!)"))
    print(f"\nDone. {len(files)} file(s) written to {outdir}. Now open each one and search for anything the mapping missed.")


if __name__ == "__main__":
    main()
