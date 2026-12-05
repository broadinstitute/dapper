#!/usr/bin/env python3
"""Deconstruct the three papers into paragraphs and sentences: one JSON line per paragraph.

    python3 experiments/paper-encoding/taxonomy/build_corpus.py

Reads runs/<run>/paper/units.json (written by the skill's prepare_paper.py: every unit of the paper, in
reading order, text exactly as in the Europe PMC XML with whitespace collapsed) and writes
taxonomy/paragraphs.jsonl. Nothing is fetched and no text is changed.

A sentence is a span of the paragraph's text, given by Unicode code-point offsets. The spans of a
paragraph are contiguous and cover it exactly (asserted), so `text[start:end]` is the sentence and
every pointer of the paragraph falls in exactly one sentence. The trailing space between two
sentences belongs to the first.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "runs"
PAPERS = [("ets2", "r2-ets2"), ("alphafold", "r2-alphafold"), ("opensafely", "r2-opensafely")]

# A full stop after one of these never ends a sentence.
NEVER = {"fig", "figs", "ref", "refs", "e.g", "i.e", "vs", "approx", "cf", "no", "nos", "eq", "eqs", "ext",
         "supp", "suppl", "dr", "prof", "inc", "ltd", "co", "st", "ca", "resp", "incl", "sec", "min", "max",
         "tab", "vol", "pp", "ed", "eds", "al"}
# After one of these it ends a sentence only when a capitalised word (not a number) follows.
SOMETIMES = {"s.e.m", "s.d", "s.e", "r.m.s.d", "r.m.s", "a.u", "i.p", "i.v", "etc", "d.f", "c.i", "u.k", "u.s"}
PANEL = re.compile(r"[a-z](?:(?:[–,-]| and )[a-z])*[.,]\s")  # a legend's "b, ", "c–e, ", "a. " or "a and b. "
BOUNDARY = re.compile(r"([.?!])([)\]”’\"']*)(\d+(?:[,–-]\d+)*)?(\s+)")  # group 3: reference numbers set after the stop
# Sentences that begin in lower case (a symbol or a name written that way).
LOWER_START = re.compile(r"(?:[a-z]{1,3}[A-Z]|t-SNE|α|β|γ|δ|κ|λ|μ)")  # pLDDT, mRNA, fGSEA, eQTL


def last_token(text: str) -> str:
    return re.split(r"[\s(\[–—/]", text)[-1].lower().strip("([")


def split(text: str, legend: bool, reference_starts: frozenset[int] = frozenset()) -> list[tuple[int, int]]:
    spans, start = [], 0
    for m in BOUNDARY.finditer(text):
        end = m.end()
        if m.group(3) and m.start(3) not in reference_starts:
            continue  # digits after a stop are a decimal or a name ("PU.1"), unless the markup says reference
        if end >= len(text):
            break
        before, after = text[start:m.start()], text[end:]
        token = last_token(before)
        nxt = after[0]
        if m.group(1) == ".":
            if token in NEVER:
                continue
            panel = bool(legend and PANEL.match(after))
            if re.fullmatch(r"[a-z]", token) and before[-2:-1] in (" ", "(", "") and not panel:
                continue  # a lone lower-case letter: an initial or a panel label
            starts = (nxt.isupper() or nxt in "([“‘\"'" or (legend and PANEL.match(after))
                      or LOWER_START.match(after)
                      or (nxt.isdigit() and token not in SOMETIMES))
            if not starts:
                continue
            if token in SOMETIMES and not (nxt.isupper() or (legend and PANEL.match(after))):
                continue
            if re.fullmatch(r"[A-Z]", before[-1:]) and before[-2:-1] in (" ", ".", "") and re.match(r"[A-Z][a-z]*\.?\s", after) \
                    and re.search(r"(?:^|\s)[A-Z]\.\s[A-Z]$|et$", before[:-0] or ""):
                continue  # initials in a name: "J. A. Smith"
        elif not (nxt.isupper() or nxt.isdigit() or nxt in "([“‘\"'" or LOWER_START.match(after)):
            continue
        if legend and re.fullmatch(r"[a-z](?:(?:[–,-]| and )[a-z])*\.\s*", text[start:end]):
            continue  # a panel label alone ("a-c. ") stays with the sentence it labels
        spans.append((start, end))
        start = end
    spans.append((start, len(text)))
    return spans


def back_matter(xml_path: Path, known: str) -> list[dict]:
    """Paragraphs of the XML's back matter and footnotes that the prepared units leave out: acknowledgements,
    contributions, data and code availability, interests, ethics. A footnote's bare heading ("Ethical
    approval") names the paragraph after it. The reference list, the editor's summary, subject terms and the
    list of supplementary files stay out."""
    import xml.etree.ElementTree as ET

    root = ET.parse(xml_path).getroot()
    parent = {child: node for node in root.iter() for child in node}

    def ancestors(node):
        while node in parent:
            node = parent[node]
            yield node
    out, heading = [], None
    for p in root.iter("p"):
        up = list(ancestors(p))
        tags = [e.tag for e in up]
        titles = [e.findtext("title") or "" for e in reversed(up) if e.tag in ("sec", "ack", "notes")]
        in_back = "back" in tags and "ref-list" not in tags
        footnote = "body" in tags and "Footnotes" in titles
        if not (in_back or footnote) or "caption" in tags or "table-wrap" in tags:
            continue
        text = " ".join("".join(p.itertext()).split())
        if not text or text[:60] in known or text.startswith("Supplementary Information"):
            continue
        if "fn" in tags and len(text) < 40 and text[-1] not in ".?!":
            heading = text
            continue
        if text == "BG/LS." and heading:  # the guarantors' initials: one fragment under its heading
            text = f"{heading}: {text}"
        section = " > ".join(t for t in titles if t and t != "Footnotes") or heading or "Footnotes"
        out.append({"section": section, "text": text})
        heading = heading if "fn" in tags else None
    return out


def main() -> None:
    out = HERE / "paragraphs.jsonl"
    totals = {}
    with out.open("w") as fh:
        for paper, run in PAPERS:
            meta = json.loads((RUNS / run / "paper" / "meta.json").read_text())
            units = json.loads((RUNS / run / "paper" / "units.json").read_text())
            encoded = set(json.loads((RUNS / run / "paper" / "scope.json").read_text()))
            n_sent = 0
            for unit in units:
                text = unit["text"]
                spans = split(text, unit["kind"].endswith("legend"),
                              frozenset(p["start"] for p in unit["pointers"] if p["pointer_kind"] == "REFERENCE"))
                assert "".join(text[a:b] for a, b in spans) == text and all(b > a for a, b in spans), unit["id"]
                sentences = []
                for i, (a, b) in enumerate(spans, 1):
                    sentences.append({
                        "sid": f"{paper}/{unit['id']}/s{i:02d}", "n": i, "start": a, "end": b, "text": text[a:b].strip(),
                        "pointers": [{"kind": p["pointer_kind"], "target": p.get("target"), "locator": p.get("locator"),
                                      "exact_text": p["exact_text"]}
                                     for p in unit["pointers"] if a <= p["start"] < b]})
                n_sent += len(sentences)
                fh.write(json.dumps({
                    "pid": f"{paper}/{unit['id']}", "paper": paper, "pmcid": meta["pmcid"], "doi": meta["doi"],
                    "title": meta["title"], "journal": meta["journal"], "year": meta["year"], "licence": meta["licence"],
                    "unit": unit["id"], "order": unit["order"], "kind": unit["kind"], "section": unit["section"],
                    "encoded_in_round_2": unit["id"] in encoded,
                    "label": unit.get("label"), "item": unit.get("item"),  # a legend's figure or table
                    "text": text, "n_sentences": len(sentences), "sentences": sentences}, ensure_ascii=False) + "\n")
            extra = back_matter(RUNS / run / "sources" / f"{meta['pmcid']}.xml", " ".join(u["text"] for u in units))
            for k, item in enumerate(extra, 1):
                text = item["text"]
                spans = split(text, False)
                assert "".join(text[a:b] for a, b in spans) == text
                uid = f"backx-{k:02d}"
                fh.write(json.dumps({
                    "pid": f"{paper}/{uid}", "paper": paper, "pmcid": meta["pmcid"], "doi": meta["doi"],
                    "title": meta["title"], "journal": meta["journal"], "year": meta["year"], "licence": meta["licence"],
                    "unit": uid, "order": len(units) + k, "kind": "back-matter", "section": item["section"],
                    "encoded_in_round_2": False, "label": None, "item": None,
                    "added_from_xml": True,  # not a unit of the prepared paper, so it has no pointers
                    "text": text, "n_sentences": len(spans),
                    "sentences": [{"sid": f"{paper}/{uid}/s{i:02d}", "n": i, "start": a, "end": b,
                                   "text": text[a:b].strip(), "pointers": []} for i, (a, b) in enumerate(spans, 1)]},
                    ensure_ascii=False) + "\n")
                n_sent += len(spans)
            totals[paper] = (len(units) + len(extra), n_sent)
    for paper, (u, s) in totals.items():
        print(f"{paper}: {u} paragraphs, {s} sentences", file=sys.stderr)
    print(f"wrote {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
