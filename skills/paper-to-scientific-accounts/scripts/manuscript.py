"""Read a manuscript PDF into JATS XML, so prepare_paper.py splits it exactly as it splits a PubMed Central article.

A manuscript is a paper that is not in PubMed Central: a working draft, a submitted version, a preprint. It is
encoded from its PDF, because the PDF is also what the records are placed on (tools/locate_in_pdf.py): the
paragraphs this module reads are the words drawn on those pages, so every paragraph and value locator lands on the
page it came from. A Word file is exported to PDF first (prepare_paper.py does it with LibreOffice when it can).

What is read, from the words, fonts and positions on the pages (pdfplumber, the library locate_in_pdf.py reads with):

  * the title (the largest text on the first page, unless given), and the abstract: the paragraphs under an
    "Abstract" or "Summary" heading, or a paragraph that starts "Abstract:";
  * headings: a short line in bold, in a larger size or in capitals, or a known section name ("Results",
    "Materials and methods"); numbered headings ("2.1 Cell culture") nest under their parent;
  * paragraphs: a new one starts after a gap larger than the line spacing, at an indented line, or after a short
    line that ends a sentence; a paragraph continues across a page break;
  * figure and table legends: a paragraph that starts "Figure 2.", "Fig. 2 |", "Table 1:", "Supplementary Figure
    S3." or "Extended Data Fig. 1", wherever it sits, with the paragraphs after it under a legends heading;
  * the reference list, numbered ("1.", "[1]") or author–year, with the DOI and PMID each entry prints;
  * in-text pointers: numbered citations in brackets or superscript, author–year citations ("Smith et al., 2020"),
    and figure, table and supplementary pointers ("Fig. 2b", "Supplementary Table S1").

What is left out: the text before the abstract (authors, affiliations, correspondence, keywords), line numbers,
running headers and footers, page numbers, and fragments that are not prose (axis labels, table cells). The front
matter is not read for authors: give them with --authors.
"""
from __future__ import annotations

import re
import statistics
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
NUMBERING = re.compile(r"^(?:(?:\d+(?:\.\d+)*|[IVXivx]+|[A-Z])[.)]?\s+)(?=\S)")
SECTION_NAME = re.compile(
    r"^(abstract|summary|introduction|background|results?|results and discussion|discussion|conclusions?|"
    r"methods?|materials? and methods|methods and materials|online methods|experimental procedures|"
    r"experimental section|star\s*\W?\s*methods|references?|bibliography|literature cited|works cited|"
    r"references and notes|acknowledge?ments?|author contributions?|contributions|funding|"
    r"competing interests?|conflicts? of interests?|declarations? of interests?|declarations|"
    r"data availability.*|code availability.*|data and code availability.*|ethics.*|abbreviations|"
    r"supplementary (information|materials?|data|figures?|tables?)|supporting information|"
    r"figure legends?|figure captions?|legends?( to figures)?|tables?|figures?|figures and tables|"
    r"tables and figures|keywords?|key words)$", re.I)
ABSTRACT = re.compile(r"^(abstract|summary)$", re.I)
ABSTRACT_LABEL = re.compile(r"^(abstract|summary)\s*[:.—–-]\s+", re.I)
REFERENCES = re.compile(r"^(references?|bibliography|literature cited|works cited|references and notes)$", re.I)
LEGENDS = re.compile(r"^(figure legends?|figure captions?|legends?( to figures)?|figures?|tables?|"
                     r"figures and tables|tables and figures|supplementary (figures?|tables?)( legends?)?)$", re.I)
METHODS = re.compile(r"^(online )?methods?$|^materials? and methods$|^methods and materials$|"
                     r"^experimental (procedures|section)$|^star\s*\W?\s*methods$", re.I)
BACK = re.compile(r"^(acknowledge?ments?|author contributions?|contributions|funding|competing interests?|"
                  r"conflicts? of interests?|declarations? of interests?|declarations|data availability.*|"
                  r"code availability.*|data and code availability.*|ethics.*|abbreviations|"
                  r"supplementary (information|materials?|data)|supporting information)$", re.I)
KEYWORDS = re.compile(r"^(keywords?|key words)\s*[:.]", re.I)
LEGEND_START = re.compile(
    r"^(?P<label>(?:(?P<pre>Supplementary|Suppl\.?|Extended\s+Data)\s+)?(?P<what>Fig(?:ure)?\.?|Table)\s*"
    r"(?P<num>S?\d+))(?P<sub>[A-Za-z]?)\s*(?:[.:|—–]\s*|\s+-\s+|\s+(?=[A-Z(]))", re.I)
POINTER = re.compile(
    r"\b(?P<pre>(?:Supplementary|Suppl\.?|Extended\s+Data)\s+)?(?P<what>Figs?\.|Figures?|Fig|Tables?)\s*"
    r"(?P<nums>S?\d+[A-Za-z]?(?:(?:\s*[,–-]\s*|\s+(?:and|&)\s+)S?\d+[A-Za-z]?)*)")
NUMBER_IN = re.compile(r"S?\d+")
BRACKETS = re.compile(r"\[(\s*\d+(?:\s*[,–\-−;]\s*\d+)*\s*)\]")
PARENS_NUMERIC = re.compile(r"\((\s*\d+(?:\s*[,–\-−;]\s*\d+)*\s*)\)")
PARENS = re.compile(r"\(([^()]*?\b(?:19|20)\d{2}[a-z]?[^()]*)\)")
NAME_YEAR = re.compile(r"(?P<name>[A-Z][\w'’\-]+(?:\s+(?:van|von|de|der|den|da|di|le|la)\s+[A-Z][\w'’\-]+)*)"
                       r"(?:\s+(?:et\s+al\.?|and\s+[A-Z][\w'’\-]+|&\s+[A-Z][\w'’\-]+))?,?\s+(?P<year>(?:19|20)\d{2})[a-z]?")
NARRATIVE = re.compile(r"(?P<name>[A-Z][\w'’\-]+)(?:\s+(?:et\s+al\.?|and\s+[A-Z][\w'’\-]+|&\s+[A-Z][\w'’\-]+))?"
                       r"\s+\((?P<year>(?:19|20)\d{2})[a-z]?\)")
DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)")
PMID = re.compile(r"\bPMID:?\s*(\d{5,9})\b")
UNITS = {"m", "cm", "mm", "km", "nm", "μm", "µm", "s", "g", "kg", "mg", "l", "ml", "μl", "µl", "cm-", "m-"}
SENTENCE_END = re.compile(r"[.!?:][)\]\"”’]*$")


# --- reading the pages ------------------------------------------------------------------------------------------

XML_INVALID = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean(text: str) -> str:
    for a, b in LIGATURES.items():
        text = text.replace(a, b)
    return XML_INVALID.sub("", unicodedata.normalize("NFC", text))


def is_bold(fontname: str) -> bool:
    return bool(re.search(r"bold|black|heavy|semibold|demi|,b\b|-b\b", fontname, re.I))


def read_lines(pdf_path: Path) -> tuple[list[dict], dict]:
    """Every line of text, in reading order, with its words (and which are superscript), size, weight and place."""
    import pdfplumber

    lines: list[dict] = []
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            pages.append({"number": number, "width": float(page.width), "height": float(page.height)})
            # A word ends at a gap wider than 0.15 of the type size: a justified line's narrowest space is about
            # 0.2 em, which the default 3-point tolerance would close up at small sizes.
            words = page.extract_words(use_text_flow=True, keep_blank_chars=False, x_tolerance_ratio=0.15,
                                       extra_attrs=["size", "fontname"])
            current: dict | None = None
            for w in words:
                w = {"text": clean(w["text"]), "x0": w["x0"], "x1": w["x1"], "top": w["top"], "bottom": w["bottom"],
                     "size": float(w["size"]), "bold": is_bold(w["fontname"]), "sup": False}
                if current is not None:
                    size = current["size"]
                    same = abs(w["bottom"] - current["bottom"]) <= max(1.5, 0.35 * size) and w["x0"] >= current["x1"] - 1
                    raised = (w["size"] < 0.85 * size and w["bottom"] < current["bottom"] - 0.15 * size
                              and w["top"] >= current["top"] - 0.7 * size and w["x0"] >= current["x1"] - 1
                              and w["x0"] - current["x1"] < 2 * size)
                    lowered = (w["size"] < 0.85 * size and w["top"] > current["top"] and
                               w["bottom"] <= current["bottom"] + 0.5 * size and w["x0"] >= current["x1"] - 1
                               and w["x0"] - current["x1"] < 2 * size)
                    if same or raised or lowered:
                        w["sup"] = raised
                        current["words"].append(w)
                        current["x1"] = max(current["x1"], w["x1"])
                        continue
                current = {"page": number, "words": [w], "x0": w["x0"], "x1": w["x1"], "top": w["top"],
                           "bottom": w["bottom"], "size": w["size"]}
                lines.append(current)
            for line in (l for l in lines if l["page"] == number):
                body = [x for x in line["words"] if not x["sup"]] or line["words"]
                line["size"] = statistics.median(x["size"] for x in body)
                line["top"] = min(x["top"] for x in body)
                line["bottom"] = statistics.median(x["bottom"] for x in body)
                chars = sum(len(x["text"]) for x in body)
                line["bold"] = chars > 0 and sum(len(x["text"]) for x in body if x["bold"]) >= 0.9 * chars
    return lines, {"pages": pages}


def line_text(line: dict) -> str:
    out = ""
    previous = None
    for w in line["words"]:
        if previous is not None and w["x0"] - previous["x1"] > 0.1 * line["size"]:
            out += " "
        out += w["text"]
        previous = w
    return out


def strip_margins(lines: list[dict], info: dict) -> tuple[list[dict], Counter]:
    """Drop line numbers, page numbers, and running headers and footers."""
    dropped: Counter = Counter()
    sizes = Counter()
    for line in lines:
        for w in line["words"]:
            if not w["sup"]:
                sizes[round(w["size"] * 2) / 2] += len(w["text"])
    body_size = sizes.most_common(1)[0][0] if sizes else 10.0
    info["body_size"] = body_size
    by_page: dict[int, list[dict]] = {}
    for line in lines:
        by_page.setdefault(line["page"], []).append(line)
    # The text block's left and right edges on each page, from lines of several words.
    for number, page_lines in by_page.items():
        full = [l for l in page_lines if len(l["words"]) >= 4]
        lefts = sorted(min(w["x0"] for w in l["words"] if not re.fullmatch(r"\d{1,4}", w["text"])) if any(
            not re.fullmatch(r"\d{1,4}", w["text"]) for w in l["words"]) else l["x0"] for l in full) or [0]
        rights = sorted(l["x1"] for l in full) or [info["pages"][number - 1]["width"]]
        info["pages"][number - 1]["left"] = lefts[len(lefts) // 10]
        info["pages"][number - 1]["right"] = rights[int(len(rights) * 0.9)] if rights else 0
    # Line numbers: a number standing in the margin, alone or at the start or end of a line.
    for line in lines:
        page = info["pages"][line["page"] - 1]
        words = line["words"]
        while words and re.fullmatch(r"\d{1,4}", words[0]["text"]) and words[0]["x1"] < page["left"] - 2 and (
                len(words) == 1 or words[1]["x0"] - words[0]["x1"] > 1.5 * line["size"]):
            words.pop(0)
            dropped["line numbers"] += 1
        while words and re.fullmatch(r"\d{1,4}", words[-1]["text"]) and words[-1]["x0"] > page["right"] + 2 and (
                len(words) == 1 or words[-1]["x0"] - words[-2]["x1"] > 1.5 * line["size"]):
            words.pop()
            dropped["line numbers"] += 1
        if words:
            line["x0"], line["x1"] = words[0]["x0"], max(w["x1"] for w in words)
    lines = [l for l in lines if l["words"]]
    # Running headers and footers: text in the top or bottom band that repeats on other pages, and page numbers.
    n_pages = len(info["pages"])

    def band(line: dict) -> bool:
        height = info["pages"][line["page"] - 1]["height"]
        return line["top"] < 0.08 * height or line["bottom"] > 0.92 * height

    def shape(line: dict) -> str:
        return re.sub(r"\d+", "#", line_text(line).lower()).strip()

    repeats = Counter(shape(l) for l in lines if band(l))
    kept = []
    for line in lines:
        text = line_text(line)
        if band(line) and (re.fullmatch(r"(page\s*)?\d+(\s*(of|/)\s*\d+)?", text.strip(), re.I)
                           or (n_pages >= 3 and repeats[shape(line)] >= max(2, n_pages * 0.4))):
            dropped["headers, footers and page numbers"] += 1
            continue
        kept.append(line)
    return kept, dropped


class NotAManuscript(Exception):
    """The PDF is laid out in a way this reader does not read correctly."""


def columns(lines: list[dict], info: dict) -> int:
    """How many columns the body text is set in: 2 when most full lines of body text are less than 60% of the page
    wide and start at two places a column apart."""
    body = [l for l in lines if abs(l["size"] - info["body_size"]) < 0.6 and len(l["words"]) >= 4]
    if len(body) < 40:
        return 1
    narrow = [l for l in body if l["x1"] - l["x0"] < 0.6 * info["pages"][l["page"] - 1]["width"]]
    if len(narrow) < 0.6 * len(body):
        return 1
    middle = lambda l: info["pages"][l["page"] - 1]["width"] / 2  # noqa: E731
    left = sum(1 for l in narrow if l["x1"] <= middle(l) + 5)
    right = sum(1 for l in narrow if l["x0"] >= middle(l) - 5)
    return 2 if min(left, right) >= 0.25 * len(narrow) else 1


# --- blocks: headings and paragraphs ----------------------------------------------------------------------------

def styled(line: dict, info: dict) -> bool:
    """Set apart from body text: bold, larger, or in capitals."""
    text = NUMBERING.sub("", line_text(line).strip())
    return line["bold"] or line["size"] >= info["body_size"] + 1 or (
        text.isupper() and sum(c.isalpha() for c in text) > 3)


def named_section(text: str) -> bool:
    """A line that is only a usual section name ("Results", "2. Materials and methods")."""
    return len(text.split()) <= 6 and bool(SECTION_NAME.match(NUMBERING.sub("", text.strip()).rstrip(":. ")))


def is_heading(block: dict, info: dict) -> bool:
    text = " ".join(line_text(l) for l in block["lines"]).strip()
    words = text.split()
    if not words or len(text) < 3 or LEGEND_START.match(text):
        return False
    if len(block["lines"]) == 1 and named_section(text):
        return True
    numbered = bool(re.match(r"^\d+(\.\d+)*\.?\s+[A-Z]", text))
    if text.endswith((".", ",", ";")) and not numbered:
        return False
    return block["styled"] and len(words) <= 25 and len(block["lines"]) <= 3


def blocks_of(lines: list[dict], info: dict, spaced: bool | None = None) -> list[dict]:
    """Group lines into blocks (paragraphs, headings), then say which blocks are headings.

    `spaced`: the document separates paragraphs by space rather than by indenting their first line (most Word
    documents). There the next page's first line does not say whether a paragraph ended, but the page's foot does:
    a page whose text stops well above where pages usually stop ended its paragraph. Measured from a first grouping
    when not given: most paragraphs that follow another paragraph on the same page are set off by a gap."""
    body = [l for l in lines if abs(l["size"] - info["body_size"]) < 0.6]
    pitches = [b["top"] - a["top"] for a, b in zip(body, body[1:])
               if a["page"] == b["page"] and 0 < b["top"] - a["top"] < 4 * info["body_size"]]
    pitch = statistics.median(pitches) if pitches else 1.4 * info["body_size"]
    if spaced is None:
        first = blocks_of(lines, info, spaced=False)
        gaps = [b["lines"][0]["top"] - a["lines"][-1]["top"] for a, b in zip(first, first[1:])
                if not a["heading"] and not b["heading"] and a["page"] == b["page"]]
        spaced = bool(gaps) and sum(g > 1.45 * pitch for g in gaps) >= 0.5 * len(gaps)
    page_ends = sorted(max(l["bottom"] for l in lines if l["page"] == n)
                       for n in {l["page"] for l in lines})
    usual_end = page_ends[int(len(page_ends) * 0.9)] if page_ends else 0
    blocks: list[dict] = []
    previous = None
    for line in lines:
        page = info["pages"][line["page"] - 1]
        text = line_text(line)
        line_styled = styled(line, info)
        new = True
        if previous is not None and blocks:
            last = blocks[-1]
            style_change = (abs(line["size"] - previous["size"]) > 0.6 or line["bold"] != previous["bold"]
                            or line_styled != last["styled"])
            indented = line["x0"] > page["left"] + 1.2 * line["size"]
            was_short = previous["x1"] < info["pages"][previous["page"] - 1]["right"] - 3 * line["size"]
            # A sentence ended, and the next line does not carry on in lower case.
            ended = bool(SENTENCE_END.search(line_text(previous).strip())) and not text[:1].islower()
            gap = line["top"] - previous["top"]
            if named_section(text) or named_section(line_text(previous)):
                new = True
            elif line_styled and last["styled"]:  # a heading or title running onto a second line
                new = style_change or line["page"] != previous["page"] or not 0 < gap < 1.6 * pitch
            elif line["page"] != previous["page"]:
                stopped_early = previous["bottom"] < usual_end - pitch
                new = (was_short and ended) or indented or style_change or (spaced and ended and stopped_early)
            else:
                first_line_indent = indented and previous["x0"] <= page["left"] + line["size"]
                new = (gap > 1.45 * pitch or gap < 0 or style_change or first_line_indent or (was_short and ended)
                       or (bool(LEGEND_START.match(text)) and ended))
        if new:
            blocks.append({"lines": [line], "page": line["page"], "size": line["size"], "bold": line["bold"],
                           "styled": line_styled, "x0": line["x0"]})
        else:
            blocks[-1]["lines"].append(line)
        previous = line
    for b in blocks:
        b["heading"] = is_heading(b, info)
    return blocks


def heading_levels(blocks: list[dict], skip: int | None) -> None:
    """Each heading's level, from how it looks: the largest, boldest style is level 1. A numbered heading
    ("2.3 Mice") takes its level from its number."""
    def style(b: dict) -> tuple:
        text = NUMBERING.sub("", b["text"])
        return (round(b["size"] * 2) / 2, b["bold"], text.isupper())
    styles = sorted({style(b) for i, b in enumerate(blocks) if b["heading"] and i != skip}, reverse=True)
    for i, b in enumerate(blocks):
        if not b["heading"]:
            continue
        m = re.match(r"^(\d+(?:\.\d+)*)\.?\s", b["text"])
        b["level"] = m.group(1).count(".") + 1 if m else (styles.index(style(b)) + 1 if style(b) in styles else 1)


PREFIXES = {"anti", "auto", "bi", "co", "counter", "cross", "de", "extra", "fore", "hyper", "hypo", "inter", "intra",
            "macro", "micro", "mid", "multi", "non", "over", "post", "pre", "pro", "pseudo", "re", "self", "semi",
            "sub", "super", "trans", "tri", "ultra", "un", "under", "well", "long", "short", "high", "low"}
CARRY_ON = {"and", "or", "to", "nor"}


def vocabulary(lines: list[dict]) -> set[str]:
    """The words of the document that stand inside a line, never broken by a line end, lower-cased; hyphenated
    words both whole and as their parts."""
    vocab = set()
    for line in lines:
        words = line_text(line).split()[1:-1]
        for w in words:
            for token in re.findall(r"[A-Za-z][A-Za-z\-]*[A-Za-z]|[A-Za-z]", w):
                vocab.add(token.lower())
                vocab.update(part.lower() for part in token.split("-") if part)
    return vocab


def breaks_words(lines: list[dict], vocab: set[str]) -> bool:
    """Whether the document hyphenates words at line ends (LaTeX does; Word and browsers do not by default): most
    of its line-end hyphens split something that is not two words."""
    made = real = 0
    for a, b in zip(lines, lines[1:]):
        tail, head = line_text(a).rstrip(), line_text(b).lstrip()
        m, n = re.search(r"([A-Za-z]{2,})-$", tail), re.match(r"([a-z]+)", head)
        if not (m and n):
            continue
        first, second = m.group(1).lower(), n.group(1)
        if first + second in vocab or (first not in vocab and second not in vocab):
            made += 1
        elif f"{first}-{second}" in vocab or (first in vocab and second in vocab):
            real += 1
    return made > real


def line_end_hyphen(left: str, right: str, vocab: set[str], breaks: bool = True) -> bool:
    """Whether the hyphen ending a line belongs to the word (a compound: "re-configuration", "SHOX2-associated")
    rather than being one the line break made ("archipela-gos"). `breaks`: the document hyphenates words."""
    if not re.search(r"[A-Za-z]{2}$", left) or not re.match(r"[a-z]", right):
        return True  # "SHOX2-", "D-", or "-TAD": hyphens of names
    first = re.search(r"[A-Za-z]+$", left).group(0).lower()
    second = re.match(r"[a-z]+", right).group(0)
    if second in CARRY_ON:
        return True  # "fore- and hindlimb"
    if first + second in vocab:
        return False
    if f"{first}-{second}" in vocab or (first in PREFIXES and second in vocab):
        return True
    return (first in vocab and second in vocab) if breaks else True


def segments_of(block: dict, vocab: set[str], breaks: bool = True) -> list[tuple[str, bool]]:
    """The block's text as (text, superscript) pieces, its lines joined and line-end hyphens resolved."""
    pieces: list[list] = []
    for i, line in enumerate(block["lines"]):
        previous = None
        for w in line["words"]:
            sep = ""
            if previous is not None and w["x0"] - previous["x1"] > 0.1 * line["size"]:
                sep = " "
            elif previous is None and pieces:
                sep = " "
                tail = pieces[-1][0]
                if tail.endswith(("-", "‐")) and not pieces[-1][1] and len(tail) > 1 and not tail[-2].isspace():
                    sep = ""
                    if w["text"].lower() in CARRY_ON:
                        sep = " "
                    elif not line_end_hyphen(tail[:-1], w["text"], vocab, breaks):
                        pieces[-1][0] = tail[:-1]  # a hyphen the line break made
            if pieces and pieces[-1][1] == w["sup"]:
                pieces[-1][0] += sep + w["text"]
            else:
                if sep and pieces:
                    pieces[-1][0] += sep
                pieces.append([w["text"], w["sup"]])
            previous = w
    return [(t, s) for t, s in pieces]


def plain(segments) -> str:
    return " ".join("".join(t for t, _ in segments).split())


# --- references -------------------------------------------------------------------------------------------------

AUTHOR_START = re.compile(r"^(?:(?:van|von|de|der|den|del|da|di|du|dos|le|la|ter|ten)\s+)*"
                          r"[A-Z][\w'’\-]+(?:\s+(?:van|von|de|der|den|da|di|le|la)\s+[A-Z][\w'’\-]+)*,?\s+"
                          r"(?:[A-Z]\.|[A-Z]{1,3}\b|[A-Z][a-z]+)")


def references_from(blocks: list[dict], vocab: set[str], breaks: bool = True) -> list[dict]:
    lines = [l for b in blocks for l in b["lines"]]
    left = min((l["x0"] for l in lines), default=0)
    # A numbered entry starts with its number at the list's left edge: "12.", "[12]", "12 ".
    starts = [i for i, l in enumerate(lines)
              if re.match(r"^\[?\d{1,3}[\].)]?\s+\S", line_text(l)) and l["x0"] <= left + 3]
    entries: list[list[dict]] = []
    if len(starts) >= 2 and len(starts) >= 0.3 * len(blocks):
        for a, b in zip(starts, starts[1:] + [len(lines)]):
            entries.append(lines[a:b])
    else:
        left = min((l["x0"] for l in lines), default=0)
        hanging = [l for l in lines if l["x0"] > left + 4]
        if hanging and len(hanging) < len(lines):
            for l in lines:
                if l["x0"] <= left + 4 or not entries:
                    entries.append([l])
                else:
                    entries[-1].append(l)
        else:
            # Author-year entries, one per block; a block that does not start like an author name ("Science 361,
            # 1341") is the end of the entry before it, broken by a short line.
            for b in blocks:
                if entries and not AUTHOR_START.match(line_text(b["lines"][0])):
                    entries[-1].extend(b["lines"])
                else:
                    entries.append(list(b["lines"]))
            # Entries a page break ran together: a line that starts like an author after a line that ends one.
            split: list[list[dict]] = []
            for entry in entries:
                split.append([entry[0]])
                for before, line in zip(entry, entry[1:]):
                    if AUTHOR_START.match(line_text(line)) and re.search(r"[.)]$", line_text(before).strip()) \
                            and line["page"] != before["page"]:
                        split.append([line])
                    else:
                        split[-1].append(line)
            entries = split
    refs = []
    for n, entry in enumerate(entries, 1):
        text = plain(segments_of({"lines": entry}, vocab, breaks))
        m = re.match(r"^\[?(\d{1,4})[\].)]?\s+", text)
        label = m.group(1) if m else str(n)
        citation = text[m.end():] if m else text
        if not citation:
            continue
        doi = DOI.search(citation)
        pmid = PMID.search(citation)
        refs.append({"id": f"r{label}", "label": label, "citation": citation,
                     "doi": doi.group(1).rstrip(".,;)") if doi else "", "pmid": pmid.group(1) if pmid else ""})
    return refs


# --- in-text pointers -------------------------------------------------------------------------------------------

def surname_key(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


class Pointers:
    """Finds citations and figure, table and supplementary pointers in a paragraph's text."""

    def __init__(self, refs: list[dict], numbered: bool):
        self.labels = {r["label"] for r in refs}
        self.numbered = numbered
        self.by_name_year: dict[tuple[str, str], str] = {}
        for r in refs:
            first = re.match(r"\s*([^\s,.;]+(?:\s+(?:van|von|de|der|den|da|di|le|la)\s+[^\s,.;]+)*)", r["citation"])
            year = re.search(r"\b((?:19|20)\d{2})[a-z]?\b", r["citation"])
            if first and year:
                self.by_name_year.setdefault((surname_key(first.group(1)), year.group(1)), r["id"])

    def numbers(self, text: str, offset: int, out: list) -> None:
        for m in re.finditer(r"\d+", text):
            if m.group(0) in self.labels:
                out.append((offset + m.start(), offset + m.end(), "bibr", f"r{m.group(0)}"))

    def find(self, text: str, superscripts: list[tuple[int, int]]) -> list[tuple[int, int, str, str]]:
        found: list[tuple[int, int, str, str]] = []
        if self.numbered:
            for a, b in superscripts:
                before = text[:a].split()[-1] if text[:a].split() else ""
                if re.fullmatch(r"[\d,\s–\-−]+", text[a:b]) and not re.search(r"\d$", text[:a]) \
                        and before.lower().rstrip(".,") not in UNITS:
                    self.numbers(text[a:b], a, found)
            for m in BRACKETS.finditer(text):
                self.numbers(m.group(1), m.start(1), found)
            if not found:
                for m in PARENS_NUMERIC.finditer(text):
                    if all(n in self.labels for n in re.findall(r"\d+", m.group(1))):
                        self.numbers(m.group(1), m.start(1), found)
        else:
            for m in PARENS.finditer(text):
                start = m.start(1)
                for piece in re.finditer(r"[^;]+", m.group(1)):
                    for c in NAME_YEAR.finditer(piece.group(0)):
                        rid = self.by_name_year.get((surname_key(c.group("name")), c.group("year")))
                        if rid:
                            a = start + piece.start() + c.start()
                            found.append((a, a + len(c.group(0)), "bibr", rid))
            for m in NARRATIVE.finditer(text):
                rid = self.by_name_year.get((surname_key(m.group("name")), m.group("year")))
                if rid and not any(a <= m.start() < b for a, b, *_ in found):
                    found.append((m.start(), m.end(), "bibr", rid))
        for m in POINTER.finditer(text):
            if any(a < m.end() and m.start() < b for a, b, *_ in found):
                continue
            pre = (m.group("pre") or "").lower()
            table = m.group("what").lower().startswith("tab")
            for n in NUMBER_IN.finditer(m.group("nums")):
                number = n.group(0)
                supplementary = pre.startswith("supp") or number.startswith("S")
                extended = pre.startswith("extended")
                digits = number.lstrip("S")
                prefix = "s" if supplementary else "e" if extended else ""
                rid = f"{prefix}{'t' if table else 'f'}{digits}"
                kind = "supplementary-material" if supplementary else "table" if table else "fig"
                a = m.start("nums") + n.start()
                found.append((a, a + len(number), kind, rid))
        found.sort()
        clean_found, last_end = [], -1
        for item in found:
            if item[0] >= last_end:
                clean_found.append(item)
                last_end = item[1]
        return clean_found


def fill(parent: ET.Element, segments: list[tuple[str, bool]], pointers: Pointers) -> None:
    """Write the paragraph's text into `parent`, with an <xref> around each pointer."""
    text, superscripts = "", []
    for t, sup in segments:
        if sup:
            superscripts.append((len(text), len(text) + len(t)))
        text += t
    # collapse whitespace while keeping superscript offsets
    out, index = [], []
    for i, ch in enumerate(text):
        if ch.isspace() and (not out or out[-1] == " "):
            index.append(len(out))
            continue
        index.append(len(out))
        out.append(" " if ch.isspace() else ch)
    index.append(len(out))
    collapsed = "".join(out).strip()
    lead = len("".join(out)) - len("".join(out).lstrip())
    superscripts = [(index[a] - lead, index[b] - lead) for a, b in superscripts]
    last, element = 0, None
    for a, b, kind, rid in pointers.find(collapsed, superscripts):
        piece = collapsed[last:a]
        if element is None:
            parent.text = (parent.text or "") + piece
        else:
            element.tail = (element.tail or "") + piece
        element = ET.SubElement(parent, "xref", {"ref-type": kind, "rid": rid})
        element.text = collapsed[a:b]
        last = b
    if element is None:
        parent.text = (parent.text or "") + collapsed[last:]
    else:
        element.tail = (element.tail or "") + collapsed[last:]


# --- the article ------------------------------------------------------------------------------------------------

def legend_id(m: re.Match) -> tuple[str, str, str]:
    pre = (m.group("pre") or "").lower()
    number = m.group("num")
    table = m.group("what").lower().startswith("tab")
    supplementary = pre.startswith("supp") or number.upper().startswith("S")
    extended = pre.startswith("extended")
    digits = number.lstrip("Ss")
    prefix = "s" if supplementary else "e" if extended else ""
    rid = f"{prefix}{'t' if table else 'f'}{digits}"
    what = "Table" if table else "Figure"
    if supplementary:
        label = f"Supplementary {what} {number}"
    elif extended:
        label = f"Extended Data {'Table' if table else 'Fig.'} {digits}"
    else:
        label = f"{what} {digits}"
    return rid, label, "table-wrap" if table else "fig"


def to_jats(pdf_path: Path, title: str | None = None, authors: list[dict] | None = None,
            year: str = "") -> tuple[ET.Element, dict]:
    """The manuscript as a JATS <article>, and a report of what was read and what was left out."""
    lines, info = read_lines(pdf_path)
    lines, dropped = strip_margins(lines, info)
    if columns(lines, info) > 1:
        raise NotAManuscript(
            f"{pdf_path.name} is typeset in two columns, as a journal sets a paper. This reader "
            "reads a manuscript as its authors write it, in one column; on a typeset page it would mix the columns, "
            "the figures and their legends. If the paper is in PubMed Central, prepare it by its PMCID. Otherwise "
            "export the authors' own manuscript (from Word, Google Docs or LaTeX) to PDF and give that.")
    blocks = blocks_of(lines, info)
    vocab = vocabulary(lines)
    breaks = breaks_words(lines, vocab)
    for b in blocks:
        b["segments"] = segments_of(b, vocab, breaks)
        b["text"] = plain(b["segments"])
        b["name"] = NUMBERING.sub("", b["text"]).rstrip(":. ") if b["heading"] else ""

    # The title: the largest text before the abstract on the first page.
    first_page = [i for i, b in enumerate(blocks) if b["page"] == 1]
    title_index = max(first_page, key=lambda i: (blocks[i]["size"], -i), default=None)
    detected_title = blocks[title_index]["text"] if title_index is not None else ""
    heading_levels(blocks, title_index)

    # The abstract, and where the body starts.
    abstract: list[dict] = []
    start = None
    for i, b in enumerate(blocks):
        if b["heading"] and ABSTRACT.match(b["name"]):
            j = i + 1
            while j < len(blocks) and not blocks[j]["heading"]:
                if KEYWORDS.match(blocks[j]["text"]):
                    j += 1
                    break
                abstract.append(blocks[j])
                j += 1
            start = j
            break
        if not b["heading"] and ABSTRACT_LABEL.match(b["text"]):
            label = ABSTRACT_LABEL.match(b["text"]).end()
            b["segments"] = strip_prefix(b["segments"], label)
            abstract.append(b)
            start = i + 1
            break
    if start is None:
        start = next((i for i, b in enumerate(blocks) if b["heading"] and i != title_index), len(blocks))
        if start == len(blocks):
            start = (title_index or 0) + 1

    # The reference list.
    ref_at = next((i for i in range(start, len(blocks)) if blocks[i]["heading"] and REFERENCES.match(blocks[i]["name"])),
                  None)
    ref_blocks: list[dict] = []
    if ref_at is not None:
        j = ref_at + 1
        while j < len(blocks) and not (blocks[j]["heading"] and SECTION_NAME.match(blocks[j]["name"])) \
                and not LEGEND_START.match(blocks[j]["text"]):
            ref_blocks.append(blocks[j])
            j += 1
        ref_end = j
    refs = references_from(ref_blocks, vocab, breaks) if ref_blocks else []
    numbered = bool(refs) and all(r["label"].isdigit() for r in refs) and bool(
        ref_blocks and re.match(r"^\[?\d", ref_blocks[0]["text"]))
    pointers = Pointers(refs, numbered)

    article = ET.Element("article", {"article-type": "research-article"})
    front = ET.SubElement(article, "front")
    meta = ET.SubElement(front, "article-meta")
    ET.SubElement(ET.SubElement(meta, "title-group"), "article-title").text = title or detected_title
    group = ET.SubElement(meta, "contrib-group")
    for a in authors or []:
        contrib = ET.SubElement(group, "contrib", {"contrib-type": "author"})
        name = ET.SubElement(contrib, "name")
        ET.SubElement(name, "surname").text = a.get("family_name", "")
        ET.SubElement(name, "given-names").text = a.get("given_name", "")
    if year:
        ET.SubElement(ET.SubElement(meta, "pub-date"), "year").text = year
    if abstract:
        element = ET.SubElement(meta, "abstract")
        for b in abstract:
            fill(ET.SubElement(element, "p"), b["segments"], pointers)

    body = ET.SubElement(article, "body")
    floats = ET.Element("floats-group")
    stack: list[tuple[int, ET.Element]] = [(0, body)]
    in_legends = False
    legend: ET.Element | None = None
    left_out = Counter(dropped)
    for i in range(start, len(blocks)):
        b = blocks[i]
        if ref_at is not None and ref_at <= i < ref_end:
            continue
        if b["heading"]:
            legend = None
            name = b["name"]
            in_legends = bool(LEGENDS.match(name))
            if in_legends:
                continue
            depth = b["level"]
            while len(stack) > 1 and stack[-1][0] >= depth:
                stack.pop()
            attributes = {}
            if len(stack) == 1 and METHODS.match(name):
                attributes["sec-type"] = "methods"
            elif len(stack) == 1 and BACK.match(name):
                attributes["sec-type"] = "ack"
            section = ET.SubElement(stack[-1][1], "sec", attributes)
            ET.SubElement(section, "title").text = name
            stack.append((depth, section))
            continue
        m = LEGEND_START.match(b["text"])
        if m:
            rid, label, element_name = legend_id(m)
            legend = ET.SubElement(floats, element_name, {"id": rid})
            ET.SubElement(legend, "label").text = label
            caption = ET.SubElement(legend, "caption")
            fill(ET.SubElement(caption, "p"), strip_prefix(b["segments"], m.end()), pointers)
            continue
        if in_legends and legend is not None and prose(b["text"]):  # a legend's further paragraphs
            fill(ET.SubElement(legend.find("caption"), "p"), b["segments"], pointers)
            continue
        if in_legends:
            left_out["text under a legends heading that is not a legend"] += 1
            continue
        legend = None
        if not prose(b["text"]):
            left_out["fragments that are not prose (axis labels, table cells)"] += 1
            continue
        fill(ET.SubElement(stack[-1][1], "p"), b["segments"], pointers)
    if refs:
        back = ET.SubElement(article, "back")
        ref_list = ET.SubElement(back, "ref-list")
        for r in refs:
            ref = ET.SubElement(ref_list, "ref", {"id": r["id"]})
            ET.SubElement(ref, "label").text = r["label"]
            ET.SubElement(ref, "mixed-citation").text = r["citation"]
            if r["doi"]:
                ET.SubElement(ref, "pub-id", {"pub-id-type": "doi"}).text = r["doi"]
            if r["pmid"]:
                ET.SubElement(ref, "pub-id", {"pub-id-type": "pmid"}).text = r["pmid"]
    if len(floats):
        article.append(floats)
    report = {"pages": len(info["pages"]), "title": title or detected_title, "abstract_paragraphs": len(abstract),
              "references": len(refs), "citation_style": "numbered" if numbered else "author-year" if refs else "none",
              "left_out": dict(left_out)}
    return article, report


def strip_prefix(segments: list[tuple[str, bool]], n: int) -> list[tuple[str, bool]]:
    """The segments without the first n characters of their collapsed text (a label such as "Figure 2.")."""
    out = []
    text = " ".join("".join(t for t, _ in segments).split())
    target = text[n:].lstrip()
    joined = ""
    for t, sup in segments:
        joined += t
    # find where `target` starts in the raw joined text, comparing without whitespace
    squeezed = re.sub(r"\s+", "", target)
    raw_index, count = 0, 0
    wanted = len(re.sub(r"\s+", "", text)) - len(squeezed)
    for raw_index, ch in enumerate(joined):
        if count == wanted:
            break
        if not ch.isspace():
            count += 1
    else:
        raw_index = len(joined)
    position = 0
    for t, sup in segments:
        end = position + len(t)
        if end <= raw_index:
            position = end
            continue
        piece = t[max(0, raw_index - position):]
        if piece:
            out.append((piece if out else piece.lstrip(), sup))
        position = end
    return out


def prose(text: str) -> bool:
    """A paragraph, not a fragment of a figure or a table: words, mostly letters, and long enough to say something."""
    words = text.split()
    letters = sum(c.isalpha() for c in text)
    digits = sum(c.isdigit() for c in text)
    return len(words) >= 6 and letters >= 2 * digits and letters >= 0.5 * len(text.replace(" ", ""))
