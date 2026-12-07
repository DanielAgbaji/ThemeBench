# ThemeBench

An offline workbench for thematic analysis of interview transcripts.

Author: Daniel Agbaji · Department of Information Science, University of North Texas

ThemeBench runs on your own computer, makes no network calls and uses no AI service. It was built for a
doctoral study whose protocol required that de-identified transcripts be analysed locally and never uploaded
to generative-AI or third-party analysis sites (*Expert Review of a Generative AI Leak-Detection Prototype for
a Utility-Service Small and Medium-Sized Enterprise*, UNT IRB-27-2). The research questions, interview
questions and a-priori codebook of that study ship in `themebench/protocol.py`; edit that file to use the
workbench for a different interview study.

This repository contains source code and synthetic sample data only. It contains no participant data.

## What it does

1. Imports de-identified transcripts (.docx, .vtt from Teams or Zoom, or .txt) and splits them into speaker turns.
2. Tags each turn with the protocol question being answered, carried forward from the interviewer's wording; tags can be corrected by hand.
3. Ships an a-priori codebook mapped to the research questions, and lets you add inductive codes and group codes into themes.
4. Coding page: per participant turn, pick codes from the codebook; keyword matches are shown as suggestions only; write analytic memos; create an inductive code in place.
5. Second-coder mode: change the coder name, code the same transcripts, and the Reliability page gives per-code and pooled Cohen's kappa.
6. Matrices: code by participant, code by stakeholder group, theme summary, and quotes by code attributed to pseudonymous codes.
7. Coverage and saturation: a question log per participant, suggested coverage per research question, and a new-codes-per-interview curve.
8. Export: one Excel workbook with all of the above, and an audit trail from a claim back to the transcript turn.

Command-line helpers: `deidentify.py` and `deid_new.py` (replace names with pseudonymous codes from a key file),
`bulk_import.py`, `suggest_codes.py` (deterministic keyword pre-coding), `status_report.py` (text-free status
files) and `maintenance.py` (backup, speaker relabel, redaction with a log).

## Install

Python 3.10 or newer.

```
python -m venv .venv
.venv\Scripts\activate            (Windows)     |   source .venv/bin/activate   (macOS/Linux)
pip install -r requirements.txt
```

## Run

```
python -m streamlit run app.py
```

or double-click `run.bat` (Windows) / run `./run.sh` (macOS/Linux). A browser tab opens at
http://localhost:8501. This is a local page served by your own machine, not a website.

In the sidebar, set the project file path and your coder name. The project is a single SQLite file with the
extension `.tbdb`; keep it on storage your protocol approves.

## Try it with synthetic data

`samples/` holds three short synthetic transcripts, and `samples/walkthrough/WALKTHROUGH.md` walks through
de-identification, import, coding and export with an invented participant and employer.

## Transcript formats

- **.docx**: lines like `OPS-01: …`, or a speaker line `OPS-01  0:12` followed by the text on the next line.
- **.vtt**: raw WebVTT export; `<v Speaker>` tags are used for speakers.
- **.txt**: one turn per paragraph, `Speaker: text`.

Name speakers with a pseudonymous code (for example `OPS-01`) and the interviewer as `Interviewer` before import.

## Tests

```
pip install pytest
python -m pytest -q
```

## Files

```
app.py                  Streamlit user interface
themebench/protocol.py  research questions, stakeholder groups, protocol questions, a-priori codebook
themebench/parsers.py   docx / vtt / txt parsing, question tagging, keyword suggestions
themebench/store.py     SQLite project store (.tbdb)
themebench/analysis.py  matrices, Cohen's kappa, saturation, coverage, Excel export
samples/                synthetic transcripts and a walkthrough (not real data)
tests/                  store and coding-page tests on a synthetic project
```

## Notes on method

The unit of coding is the participant turn. If a turn covers two ideas, apply both codes and note the split in
the memo; this keeps kappa computable without span alignment. Keyword suggestions never apply a code by
themselves. Report the a-priori codebook as defined in advance and inductive codes as emerging from the data,
with the date they were added (stored in the project file).
