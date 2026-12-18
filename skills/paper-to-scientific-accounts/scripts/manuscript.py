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
# The start of a numbered reference: "12. Smith, J. A. et al.", "[3] A. Smith and B. Jones,", "4. Smith J, Doe A."
NUMBERED_REF = re.compile(r"^\[?\d{1,3}[\].]?\s+(?:(?:(?:de|van|von|der|den|la|le|di|da|del|du|dos|ten|ter|el)\s)*"
                          r"[A-Z][\w'’\-]+(?:\s[a-z]{1,3})?,?\s(?:[A-Z]{1,3}\b|[A-Z]\.)|"
                          r"[A-Z]\.(?:\s?[A-Z]\.)*\s[A-Z][\w'’\-]+|"
                          r"[\w&\- ]{2,60}\b(?:Consortium|Collaborat\w+|Group|Project|Network|Initiative)\b)")
# A heading set in bold at the start of its paragraph, as some journals set their closing sections.
RUN_IN = re.compile(r"^(acknowledge?ments?|author contributions?|competing interests?|data availability|"
                    r"code availability|funding|additional information)[:.]?\s+(?=[A-Z])", re.I)
# The reporting form some journals append to the article's PDF: a checklist, not the article.
FORM = re.compile(r"^(nature (research|portfolio) wishes to improve the reproducibility|"
                  r"life sciences reporting summary|corresponding author\(s\):|last updated by author\(s\):)", re.I)
# An author's address, as journals list them after the article: "2Department of …, University of …".
AFFILIATION = re.compile(r"^\d*\s*(department|dept\.|division|center|centre|institute|laborator(y|ies)|school|"
                         r"faculty|university|college|hospital|unit|program(me)?|graduate)\b.*\b(of|for|in)\b", re.I)
# A journal's own notices at the end of an article: not the authors' text.
BOILERPLATE = re.compile(r"^(publisher['’]?s note|reprints and permissions|peer review information|open access\b|"
                         r"correspondence and requests|supplementary information the online version|online content\b|"
                         r"rights and permissions|additional information\b|© the author|copyright ©|"
                         r"further information on research design|this article is licensed under|"
                         r"this is an open access article|any methods, additional references|"
                         r"extended data is available for this paper)", re.I)
# Notices a journal prints beside or below the first page's text: dates, licence, correspondence.
NOTICE = re.compile(r"^(received|accepted|published( online)?|revised|check for updates|cite this article|"
                    r"correspondence|e-?mail|a full list of affiliations|these authors contributed|edited by|"
                    r"reviewed by|handling editor)\b", re.I)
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


def font_family(fontname: str) -> tuple[str, bool]:
    """The font without its subset prefix ("ANIKPG+") or variant suffix ("+fb"), and whether it is italic."""
    name = re.sub(r"^[A-Z]{6}\+", "", fontname or "")
    name = re.sub(r"\+\w+$", "", name)
    italic = bool(re.search(r"italic|oblique|[,.\-]i\b|[,.\-]it\b|[,.\-]bi\b|cmti|cmmi", name, re.I))
    return name, italic


def is_bold(fontname: str) -> bool:
    # "Arial-BoldMT", "Times,Bold", "AdvOT3d287b35.B" (a typesetter's subset font), "CMBX10" (TeX)
    return bool(re.search(r"bold|black|heavy|semibold|demi|[,.\-]b\b|[,.\-]bi\b|[,.\-]bd\b|bx\d", fontname, re.I))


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
            page_lines: list[dict] = []
            for w in words:
                w = {"text": clean(w["text"]), "x0": w["x0"], "x1": w["x1"], "top": w["top"], "bottom": w["bottom"],
                     "size": float(w["size"]), "bold": is_bold(w["fontname"]), "sup": False,
                     "font": font_family(w["fontname"])}
                if current is not None:
                    size = current["size"]
                    same = (abs(w["bottom"] - current["bottom"]) <= max(1.5, 0.35 * size)
                            and current["x1"] - 1 <= w["x0"] <= current["x1"] + 2.5 * size)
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
                page_lines.append(current)
            for line in page_lines:
                measure(line)
            figures = figure_regions(page)
            sizes = Counter(round(c["size"], 1) for c in page.chars)
            page_size = sizes.most_common(1)[0][0] if sizes else 0
            kept = [l for l in page_lines if not in_figure(l, figures, page_lines, page_size)
                    and l["size"] >= 4.5]  # nobody sets prose below 4.5 points: that is a figure's lettering
            pages[-1]["figure_lines"] = len(page_lines) - len(kept)
            page_lines = kept
            pages[-1]["gutter"] = gutter(page_lines, float(page.width))
            lines.extend(in_columns(page_lines, pages[-1]))
    return lines, {"pages": pages}


def figure_regions(page) -> list[tuple[float, float, float, float]]:
    """Where the page draws figures: images, and clusters of vector shapes (curves, rectangles, lines), merged when
    they touch. A region smaller than 2% of the page, or a thin rule, is not a figure."""
    boxes = [(o["x0"], o["top"], o["x1"], o["bottom"]) for o in
             list(page.images) + list(page.curves) + list(page.rects) + list(page.lines)]
    boxes = [b for b in boxes if b[2] - b[0] < 0.98 * float(page.width)]  # not a page-wide background or rule
    merged: list[list[float]] = []
    for box in sorted(boxes):
        pad = 4
        for m in merged:
            if box[0] <= m[2] + pad and box[2] >= m[0] - pad and box[1] <= m[3] + pad and box[3] >= m[1] - pad:
                m[0], m[1], m[2], m[3] = min(m[0], box[0]), min(m[1], box[1]), max(m[2], box[2]), max(m[3], box[3])
                break
        else:
            merged.append(list(box))
    changed = True
    while changed:  # merge regions that grew into each other
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                a, b = merged[i], merged[j]
                if a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]:
                    merged[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del merged[j]
                    changed = True
                    break
            if changed:
                break
    area = float(page.width) * float(page.height)
    return [tuple(m) for m in merged if (m[2] - m[0]) * (m[3] - m[1]) > 0.02 * area
            and m[2] - m[0] > 20 and m[3] - m[1] > 20]


def in_figure(line: dict, figures: list[tuple], lines: list[dict], page_size: float = 0) -> bool:
    """The line is text drawn inside a figure (an axis label, a panel letter, a key), not prose. Text in a region
    whose lines are mostly long (a shaded box behind a paragraph) is kept. A label just outside a figure's drawn
    shapes counts too: a line of a few words, in another size than the page's text, within 20 points of one."""
    cx, cy = (line["x0"] + line["x1"]) / 2, (line["top"] + line["bottom"]) / 2
    if len(line["words"]) < 5 and abs(line["size"] - page_size) > 0.3 and any(
            f[0] - 20 <= cx <= f[2] + 20 and f[1] - 20 <= cy <= f[3] + 20 for f in figures):
        return True
    for f in figures:
        if f[0] <= cx <= f[2] and f[1] <= cy <= f[3]:
            inside = [l for l in lines if f[0] <= (l["x0"] + l["x1"]) / 2 <= f[2] and f[1] <= (l["top"] + l["bottom"]) / 2 <= f[3]]
            long = sum(1 for l in inside if len(l["words"]) >= 8)
            return long < 0.5 * len(inside)
    return False


def measure(line: dict) -> None:
    body = [x for x in line["words"] if not x["sup"]] or line["words"]
    line["x0"], line["x1"] = min(x["x0"] for x in line["words"]), max(x["x1"] for x in line["words"])
    line["size"] = statistics.median(x["size"] for x in body)
    line["top"] = min(x["top"] for x in body)
    line["bottom"] = statistics.median(x["bottom"] for x in body)
    chars = sum(len(x["text"]) for x in body)
    line["bold"] = chars > 0 and sum(len(x["text"]) for x in body if x["bold"]) >= 0.9 * chars
    # The line's typeface: the one (not italic) that sets 90% of its upright letters, if one does.
    upright = Counter()
    for x in body:
        if not x["font"][1]:
            upright[x["font"][0]] += len(x["text"])
    family, n = upright.most_common(1)[0] if upright else ("", 0)
    line["font"] = family if n >= 0.9 * sum(upright.values()) else ""


def gutter(lines: list[dict], width: float) -> float | None:
    """The x of the gap between two columns of text, when the page sets text in two. Two columns show as many lines
    that end at one shared right edge left of the page's middle and many that start at one shared left edge right
    of it, with a gap between those edges. A full-width title, abstract or figure above or between them does not
    matter: it is read as a band of its own."""
    full = [l for l in lines if len(l["words"]) >= 3]
    if len(full) < 10:
        return None
    best = None
    for x in (width * k / 100 for k in range(35, 66)):
        left = [l for l in full if l["x1"] <= x + 2 or split_at(l, x)]
        right = [l for l in full if l["x0"] >= x - 2 or split_at(l, x)]
        if min(len(left), len(right)) < 5:
            continue
        ends = Counter(round(min(l["x1"], x)) for l in left)
        starts = Counter(round(max(l["x0"], x)) for l in right if not split_at(l, x))
        starts.update(round(min(w["x0"] for w in l["words"] if w["x0"] >= x - 2)) for l in right if split_at(l, x))
        edge_l = max(ends, key=lambda e: sum(n for k, n in ends.items() if abs(k - e) <= 3))
        edge_r = max(starts, key=lambda e: sum(n for k, n in starts.items() if abs(k - e) <= 3))
        at_l = sum(n for k, n in ends.items() if abs(k - edge_l) <= 3)
        at_r = sum(n for k, n in starts.items() if abs(k - edge_r) <= 3)
        if at_l < 0.5 * len(left) or at_r < 0.5 * len(right) or not edge_l + 4 <= edge_r <= edge_l + 0.1 * width:
            continue
        score = min(at_l, at_r)
        if best is None or score > best[0]:
            best = (score, (edge_l + edge_r) / 2)
    return best[1] if best else None


def split_at(line: dict, x: float) -> bool:
    """The line has a gap wide enough to be a gutter at x: words end before it and start after it."""
    words = line["words"]
    for a, b in zip(words, words[1:]):
        if a["x1"] <= x + 2 and b["x0"] >= x - 2 and b["x0"] - a["x1"] > 0.8 * line["size"]:
            return True
    return False


def in_columns(lines: list[dict], page: dict) -> list[dict]:
    """The page's lines in reading order. On a page of two columns, a line is cut at the gutter, and the page is
    read band by band: lines that cross the gutter (a title, a wide figure or table) stand where they are, and
    between them the left column is read before the right one."""
    g = page["gutter"]
    if g is None:
        for line in lines:
            line["column"] = "full"
        return lines
    cut: list[dict] = []
    for line in lines:
        words = line["words"]
        if split_at(line, g):
            left = [w for w in words if w["x1"] <= g + 2]
            right = [w for w in words if w["x0"] >= g - 2 and w not in left]
            parts = [p for p in (left, right) if p]
        else:
            parts = [words]
        for part in parts:
            piece = dict(line, words=part)
            measure(piece)
            piece["column"] = ("left" if piece["x1"] <= g + 2 else "right" if piece["x0"] >= g - 2 else "full")
            cut.append(piece)
    cut.sort(key=lambda l: (round(l["top"]), l["x0"]))
    ordered: list[dict] = []
    band: list[dict] = []
    for line in cut + [None]:
        if line is None or line["column"] == "full":
            ordered += [l for l in band if l["column"] == "left"] + [l for l in band if l["column"] == "right"]
            band = []
            if line is not None:
                ordered.append(line)
        else:
            band.append(line)
    return ordered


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
    fonts = Counter()
    for line in lines:
        if abs(line["size"] - body_size) < 0.6 and line["font"]:
            fonts[line["font"]] += sum(len(w["text"]) for w in line["words"])
    info["body_font"] = fonts.most_common(1)[0][0] if fonts else ""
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
    # Each column's left and right edges, for indents and short lines.
    for number, page in enumerate(info["pages"], 1):
        page["edges"] = {}
        for column in ("left", "right", "full"):
            these = [l for l in lines if l["page"] == number and l["column"] == column and len(l["words"]) >= 4]
            if len(these) >= 3:
                lefts, rights = sorted(l["x0"] for l in these), sorted(l["x1"] for l in these)
                page["edges"][column] = (lefts[len(lefts) // 10], rights[int(len(rights) * 0.9)])
    # Running headers and footers: text in the top or bottom band that repeats on other pages, and page numbers.
    n_pages = len(info["pages"])

    def band(line: dict) -> bool:
        height = info["pages"][line["page"] - 1]["height"]
        return line["top"] < 0.08 * height or line["bottom"] > 0.92 * height

    def shape(line: dict) -> str:
        # digits made alike, and a page number at either end dropped, so "448 | Nature | Vol 630" on a left page
        # and "Nature | Vol 630 | 449" on a right page are one footer
        return re.sub(r"^[#|•·\s]+|[#|•·\s]+$", "", re.sub(r"\d+", "#", line_text(line).lower()))

    repeats = Counter(shape(l) for l in lines if band(l))
    kept = []
    for line in lines:
        text = line_text(line)
        if line["page"] <= 2 and NOTICE.match(text.strip()) and len(text.split()) <= 15:
            dropped["first-page notices (dates, correspondence)"] += 1
            continue
        if band(line) and (re.fullmatch(r"(page\s*)?\d+(\s*(of|/)\s*\d+)?", text.strip(), re.I)
                           or (n_pages >= 2 and repeats[shape(line)] >= min(3, max(2, n_pages * 0.4)))):
            dropped["headers, footers and page numbers"] += 1
            continue
        kept.append(line)
    return kept, dropped


# --- blocks: headings and paragraphs ----------------------------------------------------------------------------

def edges(line: dict, info: dict) -> tuple[float, float]:
    """The left and right edges of the column the line is in."""
    page = info["pages"][line["page"] - 1]
    return page.get("edges", {}).get(line.get("column", "full"), (page["left"], page["right"]))


def styled(line: dict, info: dict) -> bool:
    """Set apart from body text: bold, larger, or in capitals."""
    text = NUMBERING.sub("", line_text(line).strip())
    other_face = (bool(line.get("font")) and bool(info.get("body_font")) and line["font"] != info["body_font"]
                  and line["size"] >= info["body_size"] - 0.3)
    return line["bold"] or other_face or line["size"] >= info["body_size"] + 1 or (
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
    if block["lines"][0].get("column") == "full" and info["pages"][block["page"] - 1].get("gutter"):
        return False  # on a page of two columns, headings sit in a column; a full-width line is a title or a label
    if block["size"] < info["body_size"] - 0.3 or text.startswith(("(", "[")):
        return False  # set smaller than the text, or "(hs741)": a label in a figure, not a heading
    if all(len(w) <= 2 for w in words):
        return False  # "b c": a figure's panel letters
    if len(words) == 1 and not block["bold"] and block["size"] < info["body_size"] + 1:
        return False  # one word set apart only by its typeface: a label ("U-dom"), not a heading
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
        left, right = edges(line, info)
        text = line_text(line)
        line_styled = styled(line, info)
        new = True
        if previous is not None and blocks:
            last = blocks[-1]
            style_change = (abs(line["size"] - previous["size"]) > 0.6 or line["bold"] != previous["bold"]
                            or line_styled != last["styled"])
            indented = line["x0"] > left + 1.2 * line["size"]
            was_short = previous["x1"] < edges(previous, info)[1] - 3 * line["size"]
            gap = line["top"] - previous["top"]
            # On to the next column or page; not the short last line of a full-width paragraph, which sits on one
            # side of the gutter right under it.
            moved = line["page"] != previous["page"] or (
                line.get("column") != previous.get("column")
                and not (previous.get("column") == "full" and 0 < gap < 1.6 * max(pitch, line["size"] * 1.15)))
            # A sentence ended, and the next line does not carry on in lower case.
            ended = bool(SENTENCE_END.search(line_text(previous).strip())) and not text[:1].islower()
            gap = line["top"] - previous["top"]
            if named_section(text) or named_section(line_text(previous)):
                new = True
            elif line_styled and last["styled"]:  # a heading or title running onto a second line
                new = style_change or moved or not 0 < gap < 1.6 * pitch
            elif moved:  # on to the next column or page
                stopped_early = previous["bottom"] < usual_end - pitch
                new = (was_short and ended) or indented or style_change or (spaced and ended and stopped_early)
            else:
                first_line_indent = indented and previous["x0"] <= left + line["size"]
                new = (gap > 1.45 * pitch or gap < 0 or style_change or first_line_indent or (was_short and ended)
                       or (bool(LEGEND_START.match(text)) and ended))
        if new:
            blocks.append({"lines": [line], "page": line["page"], "size": line["size"], "bold": line["bold"],
                           "styled": line_styled, "x0": line["x0"],
                           "indented": line["x0"] > left + 1.2 * line["size"]})
        else:
            blocks[-1]["lines"].append(line)
        previous = line
    for b in blocks:
        b["heading"] = is_heading(b, info)
    return rejoined(blocks, info, spaced)


def rejoined(blocks: list[dict], info: dict, spaced: bool = False) -> list[dict]:
    """Join the two parts of a paragraph that print of another size came between (a figure legend running over
    from the page before, or body text between the two halves of a legend): the later block is in the same size
    and style as an earlier one, at most two pages before (a page of figures can come between), with no heading
    between them, and carries it on: the earlier part did not end a sentence, or (where paragraphs open with an
    indent) the earlier part ran to its column's edge and the later one opens without an indent."""
    out: list[dict] = []
    for b in blocks:
        if not b["heading"] and out:
            j = len(out) - 1  # step back over print of another size (a legend, body text), never over a heading
            while j >= 0 and not out[j]["heading"] and abs(out[j]["size"] - b["size"]) > 0.3 \
                    and b["page"] - out[j]["page"] <= 2:
                j -= 1
            if 0 <= j < len(out) - 1 and not out[j]["heading"] and out[j]["bold"] == b["bold"]:
                before = line_text(out[j]["lines"][-1]).rstrip()
                after = line_text(b["lines"][0]).lstrip()
                full_line = out[j]["lines"][-1]["x1"] >= edges(out[j]["lines"][-1], info)[1] - 2 * b["size"]
                carried = not spaced and full_line and not b["indented"] and len(out[j]["lines"]) > 1
                if not SENTENCE_END.search(before) or after[:1].islower() or carried:
                    out[j]["lines"].extend(b["lines"])
                    continue
        out.append(b)
    return out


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
    # The left edge an entry starts at. A list set in two columns has one in each column of each page: measured
    # against the leftmost of them all, every entry of a right-hand column would read as the tail of the entry
    # before it.
    edges: dict[tuple, float] = {}
    for l in lines:
        column = (l.get("page"), l.get("column"))
        edges[column] = min(edges.get(column, l["x0"]), l["x0"])

    def left(l: dict) -> float:
        return edges[(l.get("page"), l.get("column"))]

    # A numbered entry starts with its number at the list's left edge: "12.", "[12]", "12 ". Where the page's
    # columns were not told apart, the edges are read from the numbered lines themselves: the positions many of
    # them start at (a turned line that happens to begin with a number starts at one few do).
    numbered = [l for l in lines if re.match(r"^\[?\d{1,3}[\].)]?\s+\S", line_text(l))]
    at = Counter(round(l["x0"]) for l in numbered)
    common = [x for x, n in at.items() if n >= max(2, 0.15 * max(at.values()))]
    starts = [i for i, l in enumerate(lines) if any(l is n for n in numbered)
              and (l["x0"] <= left(l) + 3 or any(abs(l["x0"] - x) <= 2 for x in common))]
    entries: list[list[dict]] = []
    if len(starts) >= 2 and len(starts) >= 0.3 * len(blocks):
        for a, b in zip(starts, starts[1:] + [len(lines)]):
            entries.append(lines[a:b])
    else:
        hanging = [l for l in lines if l["x0"] > left(l) + 4]
        if hanging and len(hanging) < len(lines):
            for l in lines:
                if l["x0"] <= left(l) + 4 or not entries:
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
    printed = published(lines)
    lines, dropped = strip_margins(lines, info)
    info["columns"] = 2 if any(p["gutter"] for p in info["pages"]) else 1
    blocks = blocks_of(lines, info)
    vocab = vocabulary(lines)
    breaks = breaks_words(lines, vocab)
    for b in blocks:
        b["segments"] = segments_of(b, vocab, breaks)
        b["text"] = plain(b["segments"])
        b["name"] = NUMBERING.sub("", b["text"]).rstrip(":. ") if b["heading"] else ""
    # The form a journal appends after the article, and everything after it.
    form = next((i for i, b in enumerate(blocks) if i > len(blocks) // 2 and FORM.match(b["text"])), None)
    if form is not None:
        dropped["blocks of the journal's reporting form"] += len(blocks) - form
        blocks = blocks[:form]
    # Run-in headings ("Acknowledgements We thank ..."), when their words are bold: a heading, then the paragraph.
    split_blocks = []
    for b in blocks:
        m = RUN_IN.match(b["text"]) if not b["heading"] else None
        if m and b["lines"][0]["words"][0]["bold"]:
            name = m.group(1)
            split_blocks.append({**b, "heading": True, "run_in": True, "name": name, "text": name, "segments": [],
                                 "bold": True, "lines": b["lines"][:1]})
            b = {**b, "segments": strip_prefix(b["segments"], m.end())}
            b["text"] = plain(b["segments"])
        split_blocks.append(b)
    blocks = split_blocks

    # The title: the largest text before the abstract on the first page.
    first_page = [i for i, b in enumerate(blocks) if b["page"] == 1]
    title_index = max(first_page, key=lambda i: (blocks[i]["size"], -i), default=None)
    detected_title = blocks[title_index]["text"] if title_index is not None else ""
    heading_levels(blocks, title_index)
    for b in blocks:
        if b.get("run_in"):
            b["level"] = 1  # a closing section of the article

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
        # A journal's abstract has no heading: the first long paragraph on the first pages, set apart from the
        # body text (larger or bold), and the paragraphs in its style right after it.
        size = info["body_size"]
        for i, b in enumerate(blocks):
            if b["page"] > 2:
                break
            words = b["text"].split()
            sentences = sum(1 for w in words if w[:1].islower()) >= 0.4 * len(words)  # not a list of names
            if (i != title_index and not b["heading"] and len(words) >= 40 and prose(b["text"]) and sentences
                    and (b["size"] >= size + 0.5 or b["bold"])):
                abstract.append(b)
                j = i + 1
                while j < len(blocks) and not blocks[j]["heading"] and abs(blocks[j]["size"] - b["size"]) < 0.3 \
                        and blocks[j]["bold"] == b["bold"] and prose(blocks[j]["text"]):
                    abstract.append(blocks[j])
                    j += 1
                start = j
                break
    if start is None:
        start = next((i for i, b in enumerate(blocks) if b["heading"] and i != title_index), len(blocks))
        if start == len(blocks):
            start = (title_index or 0) + 1

    # The reference lists.
    ref_blocks: list[dict] = []
    in_refs: set[int] = set()
    ref_headings = [i for i in range(start, len(blocks)) if blocks[i]["heading"] and REFERENCES.match(blocks[i]["name"])]
    for at in ref_headings:  # a journal can print two lists: the main text's, and the Methods' own
        in_refs.add(at)
        j = at + 1
        while j < len(blocks) and not (blocks[j]["heading"] and SECTION_NAME.match(blocks[j]["name"])) \
                and not LEGEND_START.match(blocks[j]["text"]):
            in_refs.add(j)
            j += 1
    # Lists a journal prints without a heading (Nature: one after the main text, one after the Methods): runs of
    # blocks that start like numbered references, with at most one other block (an entry a page broke) between.
    j = start
    while j < len(blocks):
        if j in in_refs or blocks[j]["heading"] or not NUMBERED_REF.match(blocks[j]["text"]):
            j += 1
            continue
        run, k, numbered_starts = [], j, 0
        while k < len(blocks) and not blocks[k]["heading"] and not LEGEND_START.match(blocks[k]["text"]):
            if NUMBERED_REF.match(blocks[k]["text"]):
                numbered_starts += 1
            elif not (k + 1 < len(blocks) and NUMBERED_REF.match(blocks[k + 1]["text"])) \
                    and not (run and not SENTENCE_END.search(blocks[k - 1]["text"].rstrip())):
                break
            run.append(k)
            k += 1
        if numbered_starts >= 3:
            in_refs.update(run)
        j = max(k, j + 1)
    ref_blocks = [blocks[i] for i in sorted(in_refs) if i not in ref_headings]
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
    legend_size = 0.0
    last_legend: ET.Element | None = None
    left_out = Counter(dropped)
    notice_size, notice_section = None, False
    for i in range(start, len(blocks)):
        b = blocks[i]
        if i in in_refs:
            continue
        if BOILERPLATE.match(b["text"]):
            notice_size = b["size"]
            notice_section = b["heading"]  # a notice with a heading of its own ("Online content"): all of it
            left_out["journal notices (publisher's note, permissions, peer review)"] += 1
            continue
        if notice_size is not None and not b["heading"] and not LEGEND_START.match(b["text"]) \
                and (notice_section or abs(b["size"] - notice_size) < 0.3):
            continue  # the rest of a notice
        notice_size, notice_section = None, False
        places = len(re.findall(r"\b(universit\w*|institut\w*|hospital|department|cent(er|re)|school|college|"
                                r"laborator\w*|faculty)\b", b["text"], re.I))
        if b["size"] < info["body_size"] - 0.3 and not re.search(r"\b(we|was|were|is|are)\b", b["text"]) \
                and (AFFILIATION.match(b["text"]) or places >= 3):
            left_out["author affiliations"] += 1
            continue
        if b["heading"]:
            last_legend = legend or last_legend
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
            legend_size = b["size"]
            continue
        # A legend's further paragraphs: under a legends heading, or in the legend's own smaller print.
        if legend is None and last_legend is not None and abs(b["size"] - legend_size) < 0.3 \
                and b["size"] < info["body_size"] - 0.3 and b["text"][:1].islower():
            legend = last_legend  # a legend running on after body text, on the next page
        small = legend is not None and abs(b["size"] - legend_size) < 0.3 and b["size"] < info["body_size"] - 0.3
        if legend is not None and (in_legends or small) and prose(b["text"]):
            fill(ET.SubElement(legend.find("caption"), "p"), b["segments"], pointers)
            continue
        if in_legends:
            left_out["text under a legends heading that is not a legend"] += 1
            continue
        last_legend = legend or last_legend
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
              "left_out": dict(left_out), "columns": info["columns"], "lines": len(lines), **printed}
    return article, report


LICENCE = re.compile(r"creative\s*commons\s*(attribution[\w\s\-]*?)\s*(\d\.\d)?\s*(international)?\s*licen[cs]e|"
                     r"\bCC[\s\-]?(BY(?:[\s\-](?:NC|ND|SA))*)(?:[\s\-](\d\.\d))?", re.I)


def published(lines: list[dict]) -> dict:
    """What the PDF says of its own publication: the DOI printed on its first page (a DOI further on belongs to a
    reference), and the Creative Commons licence it states, if any. A journal prints both; a draft usually neither."""
    first = " ".join(line_text(l) for l in lines if l["page"] == 1)
    every = " ".join(line_text(l) for l in lines)
    found = {"doi": "", "licence": ""}
    m = DOI.search(first.replace("doi.org/ ", "doi.org/"))
    if m:
        found["doi"] = m.group(1).rstrip(".,;)")
    # only a statement about the article itself: "This article is licensed under ...", "Open Access ... distributed
    # under ..."; a data set's or a figure's licence elsewhere is not the paper's
    statement = re.search(r"(this|the) (article|paper|work) is (licensed|distributed|published|available) under"
                          r"|open access\b.{0,200}?(licensed|distributed) under|is an open access article", every, re.I)
    m = LICENCE.search(every, statement.start(), statement.end() + 250) if statement else None
    if m:
        if m.group(1):  # "Creative Commons Attribution-NonCommercial 4.0 International License"
            words = m.group(1).lower()
            kind = "CC BY" + "".join(f"-{code}" for name, code in (("noncommercial", "NC"), ("noderiv", "ND"),
                                                                     ("sharealike", "SA")) if name in words.replace(" ", ""))
            found["licence"] = f"{kind} {m.group(2) or ''}".strip()
        else:
            found["licence"] = f"CC {m.group(4).upper().replace(' ', '-')} {m.group(5) or ''}".strip()
    return found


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
    wordlike = [w for w in words if sum(c.isalpha() for c in w) >= 3]
    return (len(words) >= 6 and letters >= 2 * digits and letters >= 0.5 * len(text.replace(" ", ""))
            and len(wordlike) >= 0.5 * len(words) and len(wordlike) >= 4)
