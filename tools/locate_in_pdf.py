#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "pdfplumber"]
# ///
"""Tie a DAPPER document's paragraphs, and the spans inside them, to places on the pages of a PDF.

    uv run tools/locate_in_pdf.py DOC.yaml PAPER.pdf --out LOCATED.yaml [--url URL] [--min-located 0.8]
    uv run tools/locate_in_pdf.py --verify LOCATED.yaml PAPER.pdf

A PDF's bytes are compressed, so a byte range of the file cannot be read as text. What can be recorded and
checked is: which file (its sha256), which words (the quote), and where those words are drawn (page and
rectangles). This tool adds exactly that to a document that already holds Paragraphs:

  * a File for the PDF (name, sha256, size, media type, and the URL it can be fetched from when --url is given),
    linked to the Publication with a `has_file` edge. When the PDF is not on disk and --url is given, this tool
    downloads it and records that as an Activity; it records no fetch it did not perform;
  * an Activity for this location run (the extractor and its version), which `used` the PDF;
  * for every Paragraph a ValueLocator (added to `Paragraph.value_locators`, which is not part of the paragraph's
    id, so locating changes no existing id) whose `value_text` is the paragraph's text,
    with the regions the paragraph covers and one `spans` entry per citation and pointer of the paragraph,
    so a Claim, a framing or a step can be highlighted at its own words. A paragraph or span that is not
    found is recorded with `not_located`, never dropped.

Text is matched ignoring whitespace, hyphens, dashes and quotation marks, because a page breaks lines and
hyphenates. A paragraph is located sentence by sentence, in order, so a sentence that occurs twice in the
paper resolves to the occurrence beside its neighbours; a sentence that is not found whole is tried in halves.

Coordinates are the PDF's default user space: points, origin at the page's lower-left, y upward, pages from 1.
Pages with a rotation or a crop box that differs from the media box have not been tested and are refused.

The run stops, writing nothing, when fewer than --min-located of the sentences are found: that is what a PDF
of a different rendition of the paper looks like (a typeset article against an author manuscript).

--verify re-extracts the PDF and checks every located paragraph and span: the words drawn inside the recorded
regions must contain the recorded text. Exit 1 when any does not, or when the PDF's sha256 is not the File's.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
DROP = re.compile(r"[\s­‐-―−\-‘’“”'\"`\x00-\x1f\ufffd\ufffe\uffff]")  # also glyphs a PDF has no character for
SENTENCE_END = re.compile(r"(?<=[.?!])[)\]”’\"']*\s+")
MIN_PIECE = 25   # normalised characters; below this a fragment is too short to search for on its own
LINE_TOLERANCE = 2.5


def norm_map(text: str) -> tuple[str, list[int]]:
    """The text as it is compared, and for each compared character the index it came from."""
    out, where = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch):
            if not DROP.match(c):
                out.append(c)
                where.append(i)
    return "".join(out), where


def norm(text: str) -> str:
    return norm_map(text)[0]


def without_line_numbers(words: list[dict]) -> list[dict]:
    """The page's words without the line numbers a manuscript prints in its margins. They are drawn in the text
    flow, between one line's last word and the next line's first, so a sentence that runs over a line would not
    match. A line number is a word of digits alone, outside the edges most lines start and end at."""
    text = [w for w in words if not re.fullmatch(r"\d{1,4}", w["text"])]
    if len(text) < 20:
        return words
    lefts, rights = sorted(w["x0"] for w in text), sorted(w["x1"] for w in text)
    left, right = lefts[len(lefts) // 20], rights[-1 - len(rights) // 20]
    return [w for w in words if not (re.fullmatch(r"\d{1,4}", w["text"]) and (w["x1"] < left - 2 or w["x0"] > right + 2))]


def page_furniture(pages: list[tuple[float, list[dict]]]) -> set[tuple[int, int]]:
    """(page, word index) of the page numbers, running headers and footers: lines in the top or bottom 7% of a page
    that are a page number or repeat (digits aside) on two pages of a short paper, or three of a long one. They are drawn in the text flow,
    so a paragraph that runs over a page would not match."""
    def lines_in_band(height: float, words: list[dict]) -> dict[float, list[int]]:
        lines: dict[float, list[int]] = {}
        for i, w in enumerate(words):
            if w["top"] < 0.07 * height or w["bottom"] > 0.93 * height:
                lines.setdefault(round(w["top"]), []).append(i)
        return lines

    def shape(words: list[dict], indices: list[int]) -> str:
        # digits made alike and a page number at either end dropped: "448 | Nature" and "Nature | 449" are one
        return re.sub(r"^[#|•·\s]+|[#|•·\s]+$", "", re.sub(r"\d+", "#", " ".join(words[i]["text"] for i in indices).lower()))

    banded = [lines_in_band(height, words) for height, words in pages]
    counts: dict[str, int] = {}
    for (height, words), lines in zip(pages, banded):
        for s in {shape(words, idx) for idx in lines.values()}:
            counts[s] = counts.get(s, 0) + 1
    out = set()
    for number, ((height, words), lines) in enumerate(zip(pages, banded), 1):
        for indices in lines.values():
            text = " ".join(words[i]["text"] for i in indices)
            repeated = len(pages) >= 2 and counts[shape(words, indices)] >= min(3, max(2, 0.4 * len(pages)))
            if repeated or re.fullmatch(r"(page\s*)?\d{1,4}(\s*(of|/)\s*\d+)?", text, re.I):
                out.update((number, i) for i in indices)
    return out


class Layer:
    """The PDF's words in reading order, as one compared string with the word each character belongs to."""

    def __init__(self, pdf_path: Path):
        import pdfplumber

        self.words: list[dict] = []
        chars, owner = [], []
        with pdfplumber.open(pdf_path) as pdf:
            self.pages = len(pdf.pages)
            extracted = [(page.height, without_line_numbers(page.extract_words(use_text_flow=True,
                                                                               keep_blank_chars=False)))
                         for page in pdf.pages]
            furniture = page_furniture(extracted)
            for number, page in enumerate(pdf.pages, 1):
                media, crop = [round(v, 2) for v in page.mediabox], [round(v, 2) for v in page.cropbox]
                if page.rotation or media != crop or media[0] or media[1]:
                    raise SystemExit(f"page {number}: rotation {page.rotation}, media box {media}, crop box {crop}. "
                                     "Rotated pages and pages whose crop box differs from the media box are untested; "
                                     "no regions were written.")
                for k, w in enumerate(extracted[number - 1][1]):
                    if (number, k) in furniture:
                        continue
                    index = len(self.words)
                    self.words.append({"page": number, "x0": w["x0"], "x1": w["x1"], "y0": page.height - w["bottom"],
                                       "y1": page.height - w["top"], "text": w["text"]})
                    for c in norm(w["text"]):
                        chars.append(c)
                        owner.append(index)
        self.text, self.owner = "".join(chars), owner

    def occurrences(self, query: str) -> list[int]:
        found, i = [], self.text.find(query)
        while i >= 0:
            found.append(i)
            i = self.text.find(query, i + 1)
        return found

    def regions(self, word_indices: list[int]) -> list[dict]:
        """Rectangles covering the words, one per run of words on a line, in reading order."""
        out: list[dict] = []
        previous = None
        for index in word_indices:
            w = self.words[index]
            same_line = (previous is not None and index == previous + 1 and out and out[-1]["page"] == w["page"]
                         and abs(out[-1]["y0"] - w["y0"]) < LINE_TOLERANCE and w["x0"] >= out[-1]["x1"] - 1)
            if same_line:
                r = out[-1]
                r["x1"], r["y0"], r["y1"] = max(r["x1"], w["x1"]), min(r["y0"], w["y0"]), max(r["y1"], w["y1"])
            else:
                out.append({"page": w["page"], "x0": w["x0"], "y0": w["y0"], "x1": w["x1"], "y1": w["y1"]})
            previous = index
        return [{k: (v if k == "page" else round(v, 2)) for k, v in r.items()} for r in out]

    def words_inside(self, regions: list[dict]) -> str:
        """The compared text of every word whose centre lies inside one of the regions, in reading order."""
        hit = []
        for w in self.words:
            cx, cy = (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2
            if any(r["page"] == w["page"] and r["x0"] - 1 <= cx <= r["x1"] + 1 and r["y0"] - 1 <= cy <= r["y1"] + 1
                   for r in regions):
                hit.append(norm(w["text"]))
        return "".join(hit)


def pieces(text: str) -> list[tuple[int, int]]:
    """The paragraph as sentence spans (start, end), by character offset."""
    spans, start = [], 0
    for m in SENTENCE_END.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    spans = [(a, b) for a, b in spans if b > a]
    # "Fig." and "et al." end no sentence: a piece too short to search for joins the piece after it
    merged: list[tuple[int, int]] = []
    carry = None
    for a, b in spans:
        a = carry if carry is not None else a
        if len(norm(text[a:b])) < MIN_PIECE and (a, b) != spans[-1]:
            carry = a
            continue
        merged.append((a, b))
        carry = None
    if carry is not None:
        merged.append((carry, len(text)))
    if len(merged) > 1 and len(norm(text[merged[-1][0]:merged[-1][1]])) < MIN_PIECE:
        last = merged.pop()
        merged[-1] = (merged[-1][0], last[1])
    return merged


def locate_paragraph(layer: Layer, text: str) -> tuple[list[int], int, int]:
    """For each character of the paragraph the word it was found in (or -1), and sentences found and tried."""
    placed = [-1] * len(text)
    cursor = None
    sentences = pieces(text)
    found = 0

    def place(a: int, b: int, hint_next: str | None) -> bool:
        nonlocal cursor
        compared, where = norm_map(text[a:b])
        if len(compared) < 8:
            return False
        hits = layer.occurrences(compared)
        if not hits:
            return False
        if cursor is not None:
            after = [h for h in hits if h >= cursor - 5]
            at = min(after, key=lambda h: h - cursor) if after else min(hits, key=lambda h: abs(h - cursor))
        elif len(hits) > 1 and hint_next:
            near = [h for h in hits if 0 <= layer.text.find(hint_next, h + len(compared)) - (h + len(compared)) < 400]
            at = (near or hits)[0]
        else:
            at = hits[0]
        for k, source in enumerate(where):
            placed[a + source] = layer.owner[at + k]
        cursor = at + len(compared)
        return True

    def place_or_split(a: int, b: int, hint_next: str | None) -> bool:
        if place(a, b, hint_next):
            return True
        if len(norm(text[a:b])) < 2 * MIN_PIECE:
            return False
        middle = text.rfind(" ", a, (a + b) // 2 + 1)
        middle = middle if middle > a else text.find(" ", (a + b) // 2, b)
        if middle <= a or middle >= b:
            return False
        left = place_or_split(a, middle, None)
        right = place_or_split(middle + 1, b, None)
        return left and right

    for i, (a, b) in enumerate(sentences):
        following = norm(text[sentences[i + 1][0]:sentences[i + 1][1]])[:60] if i + 1 < len(sentences) else None
        found += place_or_split(a, b, following)
    return placed, found, len(sentences)


def words_of(placed: list[int], a: int, b: int) -> list[int]:
    seen, out = set(), []
    for index in placed[a:b]:
        if index >= 0 and index not in seen:
            seen.add(index)
            out.append(index)
    return out


def located_share(text: str, placed: list[int], a: int, b: int) -> float:
    compared = [i for i in norm_map(text[a:b])[1]]
    return sum(placed[a + i] >= 0 for i in compared) / len(compared) if compared else 0.0


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, path: Path) -> str:
    """Fetch the PDF, sending nothing but a generic client name. Returns the time, for the Activity."""
    import datetime
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "locate-in-pdf"})
    with urllib.request.urlopen(request, timeout=300) as response, path.open("wb") as out:
        while block := response.read(1 << 20):
            out.write(block)
    if path.read_bytes()[:5] != b"%PDF-":
        path.unlink()
        raise SystemExit(f"{url} did not return a PDF")
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def locate(args) -> int:
    doc = yaml.safe_load(args.document.read_text())
    paragraphs = doc.get("paragraphs") or []
    if not paragraphs:
        print("the document has no paragraphs to locate")
        return 1
    fetched_at = None
    if not args.pdf.exists():
        if not args.url:
            print(f"{args.pdf} does not exist and no --url was given to fetch it from")
            return 1
        fetched_at = download(args.url, args.pdf)
        print(f"fetched {args.url} -> {args.pdf}")
    layer = Layer(args.pdf)
    digest = sha256_of(args.pdf)
    # Locating again in the same file replaces what was measured before and keeps the File's id.
    known = next((f for f in doc.get("files") or [] if f.get("sha256") == digest), None)
    file_id, fetch_id, run_id = known["id"] if known else "urn:locate:pdf", "urn:locate:fetch", "urn:locate:run"
    if known:
        stale = {v["id"] for v in doc.get("value_locators") or [] if v.get("file") == file_id}
        doc["value_locators"] = [v for v in doc.get("value_locators") or [] if v["id"] not in stale]
        doc["was_generated_by_edges"] = [e for e in doc.get("was_generated_by_edges") or [] if e.get("subject") not in stale]
        for paragraph in paragraphs:
            paragraph["value_locators"] = [v for v in paragraph.get("value_locators") or [] if v not in stale]
    locators, sentences_found, sentences_tried, spans_total, spans_missing, unlocated = [], 0, 0, 0, 0, []
    # A locator is identified by its file and its text, so two Paragraphs with the same text (two accounts that
    # quote one unit of a paper) share one locator. It holds the spans of both: written as two records they
    # would mint to one id, and the spans of all but one Paragraph would be lost.
    by_text: dict[str, tuple[dict, list[int]]] = {}
    for n, paragraph in enumerate(paragraphs, 1):
        text = paragraph["text"]
        if text in by_text:
            locator, placed = by_text[text]
        else:
            placed, found, tried = locate_paragraph(layer, text)
            sentences_found += found
            sentences_tried += tried
            locator = {"id": f"urn:locate:locator-{n:04d}", "file": file_id, "value_text": text,
                       "media_type": "application/pdf"}
            all_words = words_of(placed, 0, len(text))
            if all_words:
                locator["regions"] = layer.regions(all_words)
            else:
                locator["not_located"] = True
                unlocated.append(paragraph.get("location") or paragraph.get("id"))
            by_text[text] = (locator, placed)
            locators.append(locator)
        spans = locator.setdefault("spans", [])
        seen = {(x["start"], x["end"]) for x in spans}
        for kind in ("citations", "pointers"):
            for span in paragraph.get(kind) or []:
                a, b = span.get("start"), span.get("end")
                if type(a) is not int or type(b) is not int or (a, b) in seen:
                    continue
                seen.add((a, b))
                spans_total += 1
                # A span counts as located only when nearly all of it was found: half a clause highlighted would
                # read as the whole. A short pointer (a reference number, a panel letter) must be found entire.
                enough = located_share(text, placed, a, b) >= (0.9 if b - a > 12 else 1.0)
                words = words_of(placed, a, b) if enough else []
                if words:
                    spans.append({"start": a, "end": b, "regions": layer.regions(words)})
                else:
                    spans.append({"start": a, "end": b, "not_located": True})
                    spans_missing += 1
                    print(f"  not located: {paragraph.get('location')} [{a}:{b}] {text[a:b][:70]!r}")
        if not spans:
            del locator["spans"]
        if locator["id"] not in paragraph.setdefault("value_locators", []):
            paragraph["value_locators"].append(locator["id"])
    share = sentences_found / max(1, sentences_tried)
    print(f"{args.pdf.name}: {layer.pages} pages. Sentences located: {sentences_found} of {sentences_tried} ({share:.0%}). "
          f"Spans located: {spans_total - spans_missing} of {spans_total}. Paragraphs not located at all: {len(unlocated)}.")
    if share < args.min_located:
        print(f"Under the threshold of {args.min_located:.0%}: this PDF is probably another rendition of the text than the "
              "one the document was made from. Nothing written.")
        return 2

    publications = sorted({p.get("publication") for p in paragraphs if p.get("publication")})
    activities = doc.setdefault("activities", [])
    if not known:
        doc.setdefault("files", []).append({
            "id": file_id, "filename": args.pdf.name, "sha256": digest, "size_in_bytes": args.pdf.stat().st_size,
            "mime_type": "application/pdf", **({"location": args.url} if args.url else {}),
            "description": "The PDF the paragraphs of this document are located in."})
        for publication in publications:
            doc.setdefault("has_file_edges", []).append({"subject": publication, "predicate": "dapper:hasFile", "object": file_id})
    if fetched_at:  # only a download this run performed is recorded as one
        activities.append({"id": fetch_id, "name": f"Fetch {args.pdf.name}", "activity_type": "file_retrieval",
                           "software_name": "tools/locate_in_pdf.py", "generated_at_time": fetched_at,
                           "description": f"Downloaded {args.url} to {args.pdf.name}."})
        doc.setdefault("was_generated_by_edges", []).append({"subject": file_id, "predicate": "prov:wasGeneratedBy", "object": fetch_id})
    versions = "pdfplumber " + importlib.metadata.version("pdfplumber") + "; pdfminer.six " + importlib.metadata.version("pdfminer.six")
    activities.append({"id": run_id, "name": f"Locate paragraphs and spans in {args.pdf.name}", "activity_type": "text_location",
                       "software_name": "tools/locate_in_pdf.py", "software_version": versions,
                       "description": "Paragraph text matched to the PDF's words, ignoring whitespace, hyphens, dashes and "
                                      "quotation marks; regions are in PDF default user space."})
    doc.setdefault("used_edges", []).append({"subject": run_id, "predicate": "prov:used", "object": file_id})
    for locator in locators:
        doc.setdefault("was_generated_by_edges", []).append({"subject": locator["id"], "predicate": "prov:wasGeneratedBy", "object": run_id})
    doc.setdefault("value_locators", []).extend(locators)
    args.out.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=200))
    r = subprocess.run(["uv", "run", str(REPO / "identity" / "dapper_identity.py"), "assign", str(args.out)], capture_output=True, text=True)
    if r.returncode:
        print("minting failed: " + (r.stderr or r.stdout).strip().splitlines()[-1])
        return 1
    report = {"pdf": args.pdf.name, "pages": layer.pages, "sentences_located": sentences_found, "sentences": sentences_tried,
              "spans": spans_total, "spans_not_located": spans_missing, "paragraphs": len(paragraphs),
              "paragraphs_not_located": unlocated, "extractor": versions}
    args.out.with_suffix(".located.json").write_text(json.dumps(report, indent=1))
    print(f"wrote {args.out}")
    return 0


def verify(args) -> int:
    if not args.document.exists():
        print(f"{args.document} does not exist: nothing was located, so there is nothing to verify")
        return 1
    doc = yaml.safe_load(args.document.read_text())
    files = {f["id"]: f for f in doc.get("files") or []}
    locators = [v for v in doc.get("value_locators") or [] if v.get("regions") or v.get("spans") or v.get("not_located")]
    if not locators:
        print("no page-region locators to verify")
        return 1
    problems = []
    digest = sha256_of(args.pdf)
    for file_id in sorted({v["file"] for v in locators}):
        expected = files.get(file_id, {}).get("sha256")
        if expected != digest:
            problems.append(f"{args.pdf.name} has sha256 {digest[:16]}…, but {file_id} records {str(expected)[:16]}…: "
                            "the regions were measured on other bytes")
    layer = Layer(args.pdf)
    checked = 0
    for v in locators:
        text = v["value_text"]
        for label, a, b, regions in [("paragraph", 0, len(text), v.get("regions"))] + \
                [("span", s["start"], s["end"], s.get("regions")) for s in v.get("spans") or []]:
            if not regions:
                continue
            checked += 1
            inside = layer.words_inside(regions)
            want = norm(text[a:b])
            if label == "span":
                ok = want in inside or (len(want) > 12 and _mostly(want, inside))
            else:
                ok = _mostly(want, inside)
            if not ok:
                problems.append(f"{v['id']} {label} [{a}:{b}]: the words inside its regions do not read as "
                                f"{text[a:b][:60]!r} (they read {inside[:60]!r})")
    print(f"{checked} located paragraph(s) and span(s) checked against {args.pdf.name}; {len(problems)} problem(s)")
    for p in problems[:20]:
        print("  - " + p)
    return 1 if problems else 0


def _mostly(want: str, inside: str) -> bool:
    """At least 60% of the wanted text, in 20-character pieces, is among the words inside the regions. A
    paragraph's regions cover only the sentences that were found, and a span's line boxes take in whole words."""
    chunks = [want[i:i + 20] for i in range(0, max(1, len(want) - 19), 20)]
    return sum(c in inside for c in chunks) >= 0.6 * len(chunks)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("document", type=Path)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--url", help="where the PDF can be fetched from; recorded on the File and in a fetch Activity")
    ap.add_argument("--min-located", type=float, default=0.8)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        return verify(args)
    if not args.out:
        ap.error("--out is required")
    return locate(args)


if __name__ == "__main__":
    sys.exit(main())
