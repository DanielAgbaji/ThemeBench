"""Transcript parsers: .docx, .vtt, .txt -> list of speaker turns, plus protocol-question tagging.

Each turn: {"idx": int, "speaker": str, "role": "I"|"P"|"?", "start": str|None, "text": str}

Author: Daniel Agbaji
"""
import re
from pathlib import Path
from .protocol import QUESTIONS, QUESTION_IDS

SPEAKER_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 _\-\.]{0,40}?)\s*[:\]]\s+(.*)$")
VTT_TIME_RE = re.compile(r"^(\d{2}:)?\d{2}:\d{2}[\.,]\d{3}\s*-->\s*(\d{2}:)?\d{2}:\d{2}[\.,]\d{3}")
VTT_SPEAKER_RE = re.compile(r"^<v\s+([^>]+)>(.*)$")
INTERVIEWER_HINTS = ("interviewer", "daniel", "researcher", "moderator", "student investigator", "int")


def _role(speaker: str, interviewer_names) -> str:
    s = speaker.strip().lower()
    if any(h in s for h in interviewer_names):
        return "I"
    return "P"


def _merge_consecutive(turns):
    out = []
    for t in turns:
        if out and out[-1]["speaker"] == t["speaker"] and out[-1]["start"] is not None and t["start"] is not None:
            out[-1]["text"] = (out[-1]["text"] + " " + t["text"]).strip()
        else:
            out.append(dict(t))
    for i, t in enumerate(out):
        t["idx"] = i
    return out


def parse_txt(text: str, interviewer_names=INTERVIEWER_HINTS):
    turns, cur_speaker, buf = [], "?", []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = SPEAKER_RE.match(line)
        if m and len(m.group(1).split()) <= 4:
            if buf:
                turns.append({"speaker": cur_speaker, "start": None, "text": " ".join(buf).strip()})
            cur_speaker, buf = m.group(1).strip(), [m.group(2)]
        else:
            buf.append(line.strip())
    if buf:
        turns.append({"speaker": cur_speaker, "start": None, "text": " ".join(buf).strip()})
    for t in turns:
        t["role"] = _role(t["speaker"], interviewer_names)
    return _merge_consecutive(turns)


def parse_vtt(text: str, interviewer_names=INTERVIEWER_HINTS):
    turns, start, speaker, buf = [], None, "?", []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if VTT_TIME_RE.match(line):
            if buf:
                turns.append({"speaker": speaker, "start": start, "text": " ".join(buf).strip()}); buf = []
            start = line.split("-->")[0].strip()
            speaker = "?"
        elif line and not line.startswith("WEBVTT") and not line.startswith("NOTE") and not re.fullmatch(r"[0-9a-f\-]+|\d+", line):
            m = VTT_SPEAKER_RE.match(line)
            if m:
                speaker, line = m.group(1).strip(), m.group(2).strip()
            else:
                m2 = SPEAKER_RE.match(line)
                if m2 and len(m2.group(1).split()) <= 4:
                    speaker, line = m2.group(1).strip(), m2.group(2)
            if line:
                buf.append(line)
        i += 1
    if buf:
        turns.append({"speaker": speaker, "start": start, "text": " ".join(buf).strip()})
    # merge consecutive cues from the same speaker
    merged = []
    for t in turns:
        if merged and merged[-1]["speaker"] == t["speaker"]:
            merged[-1]["text"] += " " + t["text"]
        else:
            merged.append(t)
    for t in merged:
        t["role"] = _role(t["speaker"], interviewer_names)
    return _merge_consecutive(merged)


def parse_docx(path, interviewer_names=INTERVIEWER_HINTS):
    import docx  # python-docx
    d = docx.Document(str(path))
    text = "\n".join(p.text for p in d.paragraphs)
    # Teams/Zoom docx exports often put "Speaker  0:12" on one line and text on the next
    text = re.sub(r"^([A-Za-z][A-Za-z0-9 _\-\.]{0,40})\s+\d{1,2}:\d{2}(?::\d{2})?\s*$\n", r"\1: ", text, flags=re.M)
    return parse_txt(text, interviewer_names)


def parse_file(path, interviewer_names=INTERVIEWER_HINTS):
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".docx":
        return parse_docx(p, interviewer_names)
    raw = p.read_text(encoding="utf-8", errors="replace")
    if ext == ".vtt" or raw.lstrip().startswith("WEBVTT"):
        return parse_vtt(raw, interviewer_names)
    return parse_txt(raw, interviewer_names)


def tag_questions(turns):
    """Assign a protocol question id to each turn, carried forward from the last interviewer
    turn whose text matches a question signature. Returns list of question ids (or "")."""
    current = ""
    tags = []
    for t in turns:
        if t["role"] == "I":
            low = t["text"].lower()
            best, best_hits = None, 0
            for qid, _, _, _, sig in QUESTIONS:
                hits = sum(1 for s in sig if s in low)
                if hits > best_hits:
                    best, best_hits = qid, hits
            if best and best_hits >= 1:
                # prefer forward movement in the guide when ties are plausible
                current = best
        tags.append(current)
    return tags


def suggest_codes(text: str, codebook):
    """Keyword-based suggestions. codebook rows: (code, rq, definition, keywords). Returns list of (code, matched_keywords)."""
    low = text.lower()
    out = []
    for code, _rq, _d, kws in codebook:
        hits = [k for k in kws if k and k.lower() in low]
        if hits:
            out.append((code, hits))
    out.sort(key=lambda x: -len(x[1]))
    return out
