#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "pdfplumber"]
# ///
"""Fetch one open-access paper, or read a manuscript's PDF, and split it into the units an encoder maps to
ScientificAccounts.

    uv run prepare_paper.py PMC11168933 --workspace runs/ets2
    uv run prepare_paper.py --manuscript draft.pdf --workspace runs/draft --authors "Ada Lovelace; Alan Turing"

Writes, under the workspace:

    sources/<PMCID>.xml      the Europe PMC full text, exactly as fetched (never edited)
    paper/meta.json          title, journal, year, DOI, PMID, licence, authors
    paper/units.json         every unit of the paper, in reading order
    paper/scope.json         the unit ids to encode
    paper/references.json    the reference list (id -> DOI, PMID, citation text)
    paper/fixed_records.yaml DAPPER records the checker supplies: the publication, its authors, the fetched
                             file, three activities, a Publication per reference and a File per figure,
                             table and supplementary item

A unit is one paragraph of the abstract or body, or one figure or table legend. Its `text` is the
XML's text content with whitespace collapsed and nothing else changed, so it can be compared byte
for byte with a saved Paragraph. `anchors` locate every in-text pointer (reference, figure, table,
supplementary item) by Unicode code-point offsets into `text`; `pointers` are the same as DAPPER
TextPointers, which the checker puts on the unit's Paragraph.

An encoding stores every paragraph verbatim, so only a paper under a CC BY licence may be released publicly. Any
other paper is still prepared and can be encoded, but meta.json marks it "sharing": "local", and the script says
so: its encoding is not for public release (a public deposit, a public repository, the web). "local" does not
limit where the user keeps the workspace or which collaborators they share it with; that is the user's to decide.

Any paper not in PubMed Central (a draft, a preprint, or a published article PMC does not hold) is read from its
PDF by manuscript.py, which writes the same JATS XML the PubMed Central path fetches, so the units come out the
same way. It reads an author's one-column draft and a journal's two-column typesetting alike.

    uv run prepare_paper.py --manuscript paper.pdf --pmid 43149787 --workspace runs/cag
    uv run prepare_paper.py --manuscript draft.docx --workspace runs/draft --relaxed

A Word file (.docx, .doc, .odt, .rtf) is exported to PDF first, with LibreOffice when it is installed; otherwise
export it to PDF yourself and pass the PDF. The PDF is the source: it is what the records are later placed on.
For a manuscript, `sources/` holds the PDF (and the Word file, if one was given) and `sources/<key>.xml`, the
JATS that was read from the PDF. With --pmid or --doi (or a DOI printed on the PDF) the title, authors, year,
journal and licence come from PubMed or Crossref; a paper with a DOI is cited as published, one without as an
unpublished manuscript. Only a published paper with a CC BY licence may be released publicly; any other encoding
is not for public release ("sharing": "local" in meta.json).

Every manuscript reading writes paper/reading.json: what was left out, and the units that look misread (starting or
stopping mid-sentence, or reading like a figure's lettering). A reading that looks unusable (no body text, or most
units in doubt) is refused with exit code 5; --relaxed encodes it anyway, and also tries LibreOffice on file types
other than PDF and Word.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import yaml

EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml&tool=dapper-paper-skill"
PUBMED_SEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={term}&retmode=json&tool=dapper-paper-skill"
CROSSREF = "https://api.crossref.org/works/{doi}"
LICENCE_URL = {"CC BY": "https://creativecommons.org/licenses/by/{v}/", "CC BY-SA": "https://creativecommons.org/licenses/by-sa/{v}/",
               "CC BY-NC": "https://creativecommons.org/licenses/by-nc/{v}/",
               "CC BY-ND": "https://creativecommons.org/licenses/by-nd/{v}/",
               "CC BY-NC-SA": "https://creativecommons.org/licenses/by-nc-sa/{v}/",
               "CC BY-NC-ND": "https://creativecommons.org/licenses/by-nc-nd/{v}/"}
XLINK = "{http://www.w3.org/1999/xlink}href"

# Top-level section titles that are not part of the scientific text.
BACK_MATTER = re.compile(
    r"^(online content|acknowledge?ments?|author contributions?|peer review.*|funding|data availability.*|"
    r"code availability.*|competing interests?|footnotes?|extended data.*|supplementary (information|materials?)|"
    r"references?|associated data|source data|reporting summary|additional information|publisher.s note)$", re.I)
METHODS = re.compile(r"^(online )?methods?$|^materials and methods$", re.I)
# Elements whose text is not part of the paragraph they sit in.
SKIP_INSIDE = {"fig", "table-wrap", "supplementary-material", "fn", "boxed-text", "media", "graphic"}
POINTER_ENUM = {"reference": "REFERENCE", "figure": "FIGURE", "table": "TABLE", "supplementary": "SUPPLEMENT",
                "section": "SECTION", "equation": "EQUATION"}
POINTER_KINDS = {"bibr": "reference", "fig": "figure", "table": "table",
                 "supplementary-material": "supplementary", "media": "supplementary", "sec": "section",
                 "disp-formula": "equation"}


# Panel letters that directly follow a figure number: "e", "a–d", "e, f" (a list only when it is closed off).
PANELS = re.compile(r"[a-zA-Z](?:[–-][a-zA-Z])?(?![a-zA-Z])(?:,\s?[a-zA-Z](?:[–-][a-zA-Z])?(?=[,;.)\s]|$)"
                    r"(?!\s[a-zA-Z]{2}))*")


def tag(e) -> str:
    return e.tag.split("}")[-1]


def flatten(element) -> tuple[str, list[dict]]:
    """Text content of `element` with whitespace collapsed, and its pointers with offsets into that text."""
    pieces: list[str] = []
    spans: list[tuple[int, int, str, str]] = []  # raw start, raw end, kind, rid

    def length() -> int:
        return sum(len(p) for p in pieces)

    def walk(e, top: bool) -> None:
        name = tag(e)
        if not top and name in SKIP_INSIDE:
            return
        if name == "alternatives":  # the same formula in several notations: keep one
            children = list(e)
            preferred = next((c for c in children if tag(c) == "tex-math"), children[0] if children else None)
            if preferred is not None:
                walk(preferred, False)
            return
        start = length()
        if e.text:
            pieces.append(e.text)
        for child in e:
            walk(child, False)
            if child.tail:
                pieces.append(child.tail)
        if not top and name in ("p", "title"):  # block children of a legend: keep them apart
            pieces.append(" ")
        if name == "xref" and e.attrib.get("ref-type") in POINTER_KINDS:
            spans.append((start, length(), POINTER_KINDS[e.attrib["ref-type"]], e.attrib.get("rid", "")))

    walk(element, True)
    raw = "".join(pieces)
    # Collapse whitespace, keeping a map from raw offsets to collapsed offsets.
    out: list[str] = []
    index = [0] * (len(raw) + 1)
    pending_space = False
    for i, ch in enumerate(raw):
        index[i] = len(out) + (1 if pending_space and out else 0)
        if ch.isspace():
            pending_space = True
            continue
        if pending_space and out:
            out.append(" ")
        pending_space = False
        index[i] = len(out)
        out.append(ch)
    index[len(raw)] = len(out)
    text = "".join(out)
    anchors = []
    for start, end, kind, rid in spans:
        s, e = index[start], index[end]
        while s < e and text[s] == " ":
            s += 1
        if kind in ("figure", "table"):  # "Fig. <xref>1</xref>e, f": the panel letters belong to the pointer
            panels = PANELS.match(text, e)
            if panels:
                e = panels.end()
        if s < e:
            for one in rid.split() or [""]:
                anchors.append({"start": s, "end": e, "text": text[s:e], "kind": kind, "target": one})
    return text, anchors


def readable(text: str, anchors: list[dict]) -> str:
    """`text` with reference markers set off as [ref N], for reading only."""
    out, last = [], 0
    for a in sorted({(a["start"], a["end"]) for a in anchors if a["kind"] == "reference"}):
        out.append(text[last:a[0]])
        out.append(f" [ref {text[a[0]:a[1]]}]")
        last = a[1]
    out.append(text[last:])
    return "".join(out)


def first_text(element, name: str) -> str:
    for child in element:
        if tag(child) == name:
            return " ".join("".join(child.itertext()).split())
    return ""


def licence_of(root) -> tuple[str, str]:
    for e in root.iter():
        if tag(e) == "license":
            href = e.attrib.get(XLINK, "")
            for sub in e.iter():
                href = href or sub.attrib.get(XLINK, "")
                if "creativecommons.org" in (sub.attrib.get(XLINK) or ""):
                    href = sub.attrib[XLINK]
            return href, " ".join("".join(e.itertext()).split())
    return "", ""


def is_cc_by(href: str, text: str) -> bool:
    if re.search(r"creativecommons\.org/licenses/by/\d", href):
        return True
    return bool(re.search(r"Creative Commons Attribution \d\.\d International", text)) and "NonCommercial" not in text \
        and "NoDerivatives" not in text


def meta_of(root, pmcid: str) -> dict:
    front = next(e for e in root.iter() if tag(e) == "front")
    ids = {e.attrib.get("pub-id-type"): (e.text or "").strip() for e in front.iter() if tag(e) == "article-id"}
    title = next((" ".join("".join(e.itertext()).split()) for e in front.iter() if tag(e) == "article-title"), "")
    journal = next((" ".join("".join(e.itertext()).split()) for e in front.iter() if tag(e) == "journal-title"), "")
    year = next((first_text(e, "year") for e in front.iter() if tag(e) == "pub-date" and first_text(e, "year")), "")
    volume = next(((e.text or "").strip() for e in front.iter() if tag(e) == "volume"), "")
    fpage = next(((e.text or "").strip() for e in front.iter() if tag(e) == "fpage"), "")
    lpage = next(((e.text or "").strip() for e in front.iter() if tag(e) == "lpage"), "")
    authors = []
    for contrib in front.iter():
        if tag(contrib) != "contrib" or contrib.attrib.get("contrib-type", "author") != "author":
            continue
        name = next((c for c in contrib if tag(c) == "name"), None)
        if name is None:
            collab = first_text(contrib, "collab")
            if collab:
                authors.append({"collab": collab})
            continue
        orcid = next((re.sub(r"^https?://orcid\.org/", "", (c.text or "").strip()) for c in contrib
                      if tag(c) == "contrib-id" and c.attrib.get("contrib-id-type") == "orcid"), "")
        authors.append({"given_name": first_text(name, "given-names"), "family_name": first_text(name, "surname"),
                        "orcid": orcid, "corresponding": contrib.attrib.get("corresp") == "yes"})
    href, text = licence_of(root)
    return {"pmcid": pmcid, "pmid": ids.get("pmid", ""), "doi": ids.get("doi", ""), "title": title,
            "journal": journal, "year": year, "volume": volume, "pages": "–".join(p for p in (fpage, lpage) if p),
            "licence": href, "licence_text": text[:300], "authors": authors}


def citation_text(ref) -> str:
    """A readable citation: the publisher's string when there is one, otherwise built from the fields."""
    mixed = next((e for e in ref.iter() if tag(e) == "mixed-citation"), None)
    if mixed is not None:
        parts: list[str] = []

        def text_of(e) -> None:  # the citation string without the trailing identifiers
            if tag(e) in ("pub-id", "ext-link"):
                return
            parts.append(e.text or "")
            for child in e:
                text_of(child)
                parts.append(child.tail or "")
        text_of(mixed)
        return " ".join("".join(parts).split())
    cite = next((e for e in ref.iter() if tag(e) in ("element-citation", "citation")), None)
    if cite is None:
        return " ".join("".join(ref.itertext()).split())
    names = [" ".join(x for x in (first_text(n, "surname"), first_text(n, "given-names")) if x)
             for n in cite.iter() if tag(n) == "name"]
    names += [" ".join("".join(c.itertext()).split()) for c in cite.iter() if tag(c) == "collab"]
    authors = ", ".join(names[:3]) + (" et al." if len(names) > 3 else "")
    field = {name: next((" ".join("".join(e.itertext()).split()) for e in cite.iter() if tag(e) == name), "")
             for name in ("article-title", "source", "year", "volume", "fpage", "lpage")}
    pages = "–".join(x for x in (field["fpage"], field["lpage"]) if x)
    where = " ".join(x for x in (field["source"], field["volume"] + ("," if field["volume"] and pages else ""),
                                 pages) if x)
    year = f"({field['year']})" if field["year"] else ""
    return " ".join(x for x in (authors + "." if authors else "", field["article-title"] + "."
                                if field["article-title"] else "", where, year) if x).strip()


def references_of(root) -> dict:
    refs = {}
    for ref in root.iter():
        if tag(ref) != "ref":
            continue
        ids = {e.attrib.get("pub-id-type"): (e.text or "").strip() for e in ref.iter() if tag(e) == "pub-id"}
        for e in ref.iter():
            if tag(e) == "ext-link" and e.attrib.get("ext-link-type") in ("doi", "pmid", "pmcid"):
                ids.setdefault(e.attrib["ext-link-type"], e.attrib.get(XLINK, "").strip())
        refs[ref.attrib.get("id", "")] = {
            "label": first_text(ref, "label").rstrip("."),
            "doi": ids.get("doi", ""), "pmid": ids.get("pmid", ""), "pmcid": ids.get("pmcid", ""),
            "citation": citation_text(ref)}
    return refs


def own_ids(references: dict, meta: dict) -> None:
    """A reference does not carry the article's own identifiers.

    Some XML tags a data deposit ("Data for 'this article'. Zenodo 10.5281/…") with the article's own DOI,
    PMID and PMCID. Those ids would make the reference the article itself; drop them, and keep a DOI the
    citation prints instead.
    """
    own = {"doi": meta.get("doi", "").lower(), "pmid": meta.get("pmid", ""), "pmcid": meta.get("pmcid", "").upper()}
    for r in references.values():
        if not any(r.get(k) and own[k] and (r[k].lower() if k == "doi" else r[k].upper() if k == "pmcid" else r[k]) == own[k]
                   for k in own):
            continue
        for k in own:
            r[k] = ""
        printed = re.findall(r"10\.\d{4,9}/[^\s,;)]+", r.get("citation", ""))
        others = [d.rstrip(".") for d in printed if d.rstrip(".").lower() != own["doi"]]
        if others:
            r["doi"] = others[0]


def units_of(root) -> list[dict]:
    units: list[dict] = []
    counters: dict[str, int] = {}

    def add(kind: str, section: str, text: str, anchors: list[dict], **extra) -> None:
        if not text:
            return
        counters[kind] = counters.get(kind, 0) + 1
        prefix = {"abstract": "abs", "main": "main", "methods": "methods", "figure-legend": "fig",
                  "extended-legend": "ext", "table-legend": "table", "back-matter": "back"}[kind]
        units.append({"id": f"{prefix}-{counters[kind]:02d}", "order": len(units) + 1, "kind": kind,
                      "section": section, "text": text, "text_readable": readable(text, anchors),
                      "anchors": anchors, **extra})

    front = next(e for e in root.iter() if tag(e) == "front")
    for abstract in front.iter():
        if tag(abstract) != "abstract" or abstract.attrib.get("abstract-type"):
            continue
        def abstract_paragraphs(node) -> None:
            for child in node:
                if tag(child) == "p":
                    add("abstract", "Abstract", *flatten(child))
                elif tag(child) == "sec" and child.attrib.get("sec-type") != "kwd-group":
                    abstract_paragraphs(child)
        abstract_paragraphs(abstract)

    def legends(container, section: str) -> None:
        for child in container:
            name = tag(child)
            if name == "fig":
                label = first_text(child, "label")
                caption = next((c for c in child if tag(c) == "caption"), None)
                if caption is None:
                    continue
                text, anchors = flatten(caption)
                kind = "extended-legend" if re.match(r"extended data", label, re.I) else "figure-legend"
                add(kind, section, text, anchors, label=label, xml_id=child.attrib.get("id", ""))
            elif name == "table-wrap":
                label = first_text(child, "label")
                caption = next((c for c in child if tag(c) == "caption"), None)
                if caption is not None:
                    text, anchors = flatten(caption)
                    kind = "extended-legend" if re.match(r"extended data", label, re.I) else "table-legend"
                    add(kind, section, text, anchors, label=label, xml_id=child.attrib.get("id", ""))

    def walk(sec, path: list[str], kind: str) -> None:
        for child in sec:
            name = tag(child)
            if name == "p":
                add(kind, " > ".join(path), *flatten(child))
                legends(child, " > ".join(path))  # floats nested in a paragraph
            elif name == "sec":
                title = first_text(child, "title")
                sub_kind = kind
                if len(path) == 0:
                    sec_type = child.attrib.get("sec-type", "")
                    if METHODS.match(title) or ("method" in sec_type and not BACK_MATTER.match(title)):
                        sub_kind = "methods"
                    elif BACK_MATTER.match(title) or not title or sec_type in (
                            "ack", "app", "fn-group", "ref-list", "associated-data", "supplementary-material"):
                        sub_kind = "back-matter"
                    else:
                        sub_kind = "main"
                walk(child, path + [title or "(untitled)"], sub_kind)
            elif name in ("fig", "table-wrap"):
                legends([child], " > ".join(path))

    body = next((e for e in root.iter() if tag(e) == "body"), None)
    if body is not None:
        walk(body, [], "main")
    for floats in root.iter():
        if tag(floats) == "floats-group":
            legends(floats, "Floats")
    return units


def items_of(root) -> dict[str, dict]:
    """Figures, tables and supplementary items, by XML id: what a legend describes and a pointer points at."""
    items = {}
    files_seen = set()
    for e in root.iter():
        name = tag(e)
        if name not in ("fig", "table-wrap", "supplementary-material") or not e.attrib.get("id"):
            continue
        href = next((sub.attrib[XLINK] for sub in e.iter() if tag(sub) in ("graphic", "media")
                     and sub.attrib.get(XLINK)), "")
        # Europe PMC repeats the supplementary files under an "Associated Data" section with new ids; the
        # body points at the first. One File per file.
        if name == "supplementary-material" and href:
            if href in files_seen:
                continue
            files_seen.add(href)
        label = first_text(e, "label") or next((first_text(sub, "label") for sub in e if tag(sub) == "media"), "")
        caption = next((c for c in e.iter() if tag(c) == "caption"), None)
        title = ""
        if caption is not None:
            title = first_text(caption, "title") or " ".join("".join(caption.itertext()).split())
        items[e.attrib["id"]] = {"label": label, "href": href, "title": title[:200],
                                 "kind": {"fig": "figure", "table-wrap": "table"}.get(name, "supplementary")}
    return items


RANGE_DASH = ("–", "-", "‒", "—", "−")
SUPPLEMENT_LABEL = re.compile(
    r"(Supplementary|Extended Data)\s+(Figs?\.?|Figures?|Tables?|Videos?|Methods|Notes?|Data|Algorithms?|Information)"
    # what may sit between the label and the number: other numbers, panel letters ("1a", "1A, B"), "and"
    r"(?:[\s\d,.a-z–-]|(?<=[\d\s,–-])[A-Z](?![A-Za-z]))*$")


def expand_ranges(unit: dict, references: dict) -> None:
    """Markup tags only the two ends of "1–4". Add an anchor for each reference in between,
    spanning the whole range, so every cited reference is a pointer."""
    text, anchors = unit["text"], unit["anchors"]
    refs = [a for a in anchors if a["kind"] == "reference"]
    extra = []
    for first, last in zip(refs, refs[1:]):
        if text[first["end"]:last["start"]].strip() not in RANGE_DASH:
            continue
        a, b = re.fullmatch(r"(\D*)(\d+)", first["target"]), re.fullmatch(r"(\D*)(\d+)", last["target"])
        if not a or not b or a.group(1) != b.group(1) or int(b.group(2)) - int(a.group(2)) < 2:
            continue
        for n in range(int(a.group(2)) + 1, int(b.group(2))):
            target = f"{a.group(1)}{n}"
            if target in references:
                extra.append({"start": first["start"], "end": last["end"], "text": text[first["start"]:last["end"]],
                              "kind": "reference", "target": target, "in_range": True})
    if extra:
        unit["anchors"] = sorted(anchors + extra, key=lambda x: (x["start"], x["end"], x["target"]))


def pointers_of(unit: dict, items: dict[str, dict], references: dict) -> list[dict]:
    """A unit's anchors as DAPPER TextPointers (draft ids for targets the fixed records hold)."""
    pointers = []
    for a in unit["anchors"]:
        pointer = {"pointer_kind": POINTER_ENUM[a["kind"]], "start": a["start"], "end": a["end"],
                   "exact_text": a["text"]}
        if a["kind"] == "reference" and a["target"] in references:
            pointer["target"] = f"urn:paper:ref-{a['target']}"
        elif a["kind"] in ("figure", "table", "supplementary") and a["target"] in items:
            pointer["target"] = f"urn:paper:item-{a['target']}"
            # the panel letters after the figure number, whether the markup tags "2b" or "Figure 2b"
            panel = re.sub(r"^(?:[A-Za-z. ]*?)\d+", "", a["text"]).strip() if a["kind"] == "figure" else \
                (a["text"] if a["kind"] == "supplementary" else "")
            if a["kind"] == "supplementary" and re.fullmatch(r"[\d.a-zA-Z–-]+(?:,\s?[a-zA-Z](?:[–-][a-zA-Z])?)*", a["text"]):
                # "Supplementary Figs. 12, 13": a bare number says nothing without the label before it
                label = SUPPLEMENT_LABEL.search(unit["text"][max(0, a["start"] - 80):a["start"]])
                if label:
                    kind = re.sub(r"^Figs\.?$", "Fig.", label.group(2))
                    kind = re.sub(r"^(Table|Video|Note|Algorithm|Figure)s$", r"\1", kind)
                    panel = f"{label.group(1)} {kind} {a['text']}"
            if panel:
                pointer["locator"] = panel
        pointers.append(pointer)
    return pointers


def scope_of(units: list[dict], methods: str, extended: bool) -> list[str]:
    scope = [u["id"] for u in units if u["kind"] in ("abstract", "main", "figure-legend", "table-legend")]
    if extended:
        scope += [u["id"] for u in units if u["kind"] == "extended-legend"]
    method_ids = [u["id"] for u in units if u["kind"] == "methods"]
    if methods == "all":
        scope += method_ids
    elif methods != "none" and method_ids:
        n = min(int(methods), len(method_ids))
        # evenly spaced, deterministic
        picks = sorted({round(i * (len(method_ids) - 1) / max(n - 1, 1)) for i in range(n)})
        scope += [method_ids[i] for i in picks]
    order = {u["id"]: u["order"] for u in units}
    return sorted(scope, key=order.get)


def fixed_records(meta: dict, xml_path: Path, url: str, command: str, curl_version: str, fetched_at: str,
                  items: dict[str, dict], references: dict) -> dict:
    """Records every encoding of this paper shares. Draft ids; the checker mints them and leaves out
    any reference or item that nothing in the encoding names."""
    data = xml_path.read_bytes()
    persons = []
    for i, a in enumerate(meta["authors"], 1):
        if "collab" in a:
            continue
        person = {"id": f"urn:paper:author-{i:02d}", "name": f"{a['given_name']} {a['family_name']}".strip(),
                  "given_name": a["given_name"], "family_name": a["family_name"]}
        if a["orcid"]:
            person["orcid"] = f"orcid:{a['orcid']}"
        persons.append(person)
    first = meta["authors"][0] if meta["authors"] else {}
    lead = first.get("family_name") or first.get("collab", "")
    citation = f"{lead} et al. {meta['title']}. {meta['journal']} {meta['volume']}, {meta['pages']} ({meta['year']})."
    publication = {"id": "urn:paper:publication", "name": meta["title"], "title": meta["title"],
                   "citation": " ".join(citation.split())}
    if meta["doi"]:
        publication["doi"] = f"doi:{meta['doi']}"
    if meta["pmid"]:
        publication["pmid"] = meta["pmid"]
    cited = []
    for rid, r in references.items():
        record = {"id": f"urn:paper:ref-{rid}", "name": f"Reference {r['label'] or rid} of {meta['pmcid'] or meta['title']}",
                  "citation": r["citation"]}
        if r["doi"]:
            record["doi"] = f"doi:{r['doi']}"
        if r["pmid"]:
            record["pmid"] = r["pmid"]
        cited.append(record)
    display = []
    for xml_id, item in items.items():
        label = item["label"] or xml_id
        description = f"{label} of {publication['citation']}"
        if item["title"]:
            description += f" {item['title']}"
        display.append({"id": f"urn:paper:item-{xml_id}", "name": label,
                        "filename": item["href"] or xml_id, "description": description})
    return {
        "publications": [publication] + cited,
        "persons": persons,
        "files": [{"id": "urn:paper:file-xml", "filename": f"sources/{xml_path.name}", "location": url,
                   "description": f"Europe PMC open-access full text of {meta['pmcid']}, as fetched.",
                   "sha256": hashlib.sha256(data).hexdigest(), "size_in_bytes": len(data),
                   "mime_type": "application/xml"}] + display,
        "activities": [
            {"id": "urn:paper:activity-fetch", "name": f"Fetch {meta['pmcid']} full text from Europe PMC",
             "command": command, "software_name": "curl", "software_version": curl_version,
             "generated_at_time": fetched_at},
            {"id": "urn:paper:activity-authoring", "name": "Research and authoring of the article",
             "activity_type": "publication_authoring",
             "description": f"The research reported in, and the writing of, {publication['citation']}"},
            {"id": "urn:paper:activity-extraction", "name": "Extraction of the article into scientific accounts",
             "activity_type": "literature_extraction",
             "description": "An agent read the fetched full text and recorded each paragraph as a "
                            "ScientificAccount.",
             "generated_at_time": fetched_at},
        ],
        "was_generated_by_edges": [{"subject": "urn:paper:file-xml", "predicate": "prov:wasGeneratedBy",
                                    "object": "urn:paper:activity-fetch"}],
        "used_edges": [{"subject": "urn:paper:activity-extraction", "predicate": "prov:used",
                        "object": "urn:paper:file-xml"}],
    }


def persons_of(meta: dict) -> list[dict]:
    persons = []
    for i, a in enumerate(meta["authors"], 1):
        if "collab" in a:
            continue
        person = {"id": f"urn:paper:author-{i:02d}", "name": f"{a['given_name']} {a['family_name']}".strip(),
                  "given_name": a["given_name"], "family_name": a["family_name"]}
        if a.get("orcid"):
            person["orcid"] = f"orcid:{a['orcid']}"
        persons.append(person)
    return persons


def file_record(record_id: str, path: Path, ws: Path, mime: str, description: str) -> dict:
    data = path.read_bytes()
    return {"id": record_id, "filename": str(path.relative_to(ws)), "description": description,
            "sha256": hashlib.sha256(data).hexdigest(), "size_in_bytes": len(data), "mime_type": mime}


def manuscript_records(meta: dict, ws: Path, pdf: Path, xml_path: Path, original: Path | None, export: dict | None,
                       converted_at: str, items: dict[str, dict], references: dict) -> dict:
    """The records every encoding of this manuscript shares: the paper (published, when it has a DOI, otherwise an
    unpublished manuscript), its PDF (the file the records are placed on), the JATS read from it, and how each was
    made. Draft ids, as for an article."""
    persons = persons_of(meta)
    first = meta["authors"][0] if meta["authors"] else {}
    lead = first.get("family_name") or first.get("collab", "")
    if meta.get("doi"):
        where = f"{meta['journal']} " if meta.get("journal") else ""
        citation = " ".join(f"{lead + ' et al. ' if lead else ''}{meta['title']}. {where}({meta['year']}). "
                            f"https://doi.org/{meta['doi']}".split())
    else:
        citation = " ".join(f"{lead + ' et al. ' if lead else ''}{meta['title']}. Unpublished manuscript ({meta['year']}).".split())
    publication = {"id": "urn:paper:publication", "name": meta["title"], "title": meta["title"], "citation": citation}
    if meta.get("doi"):
        publication["doi"] = f"doi:{meta['doi']}"
    if meta.get("pmid"):
        publication["pmid"] = meta["pmid"]
    references_records = []
    for rid, r in references.items():
        record = {"id": f"urn:paper:ref-{rid}", "name": f"Reference {r['label'] or rid} of {meta['title']}",
                  "citation": r["citation"]}
        if r["doi"]:
            record["doi"] = f"doi:{r['doi']}"
        if r["pmid"]:
            record["pmid"] = r["pmid"]
        references_records.append(record)
    display = [{"id": f"urn:paper:item-{xml_id}", "name": item["label"] or xml_id, "filename": item["href"] or xml_id,
                "description": f"{item['label'] or xml_id} of {citation} {item['title']}".strip()}
               for xml_id, item in items.items()]
    files = [file_record("urn:paper:file-pdf", pdf, ws, "application/pdf",
                         f"The PDF of the manuscript {meta['title']!r}: the file its paragraphs were read from."),
             file_record("urn:paper:file-xml", xml_path, ws, "application/xml",
                         "JATS XML that prepare_paper.py read from the manuscript's PDF.")]
    activities = [
        {"id": "urn:paper:activity-convert", "name": f"Read the paragraphs of {pdf.name} into JATS",
         "activity_type": "format_conversion", "software_name": "prepare_paper.py (DAPPER paper skill)",
         "software_version": meta.get("converter_version", ""), "command": meta.get("command", ""),
         "generated_at_time": converted_at},
        {"id": "urn:paper:activity-authoring", "name": "Research and authoring of the manuscript",
         "activity_type": "publication_authoring", "description": f"The research reported in, and the writing of, {citation}"},
        {"id": "urn:paper:activity-extraction", "name": "Extraction of the manuscript into scientific accounts",
         "activity_type": "literature_extraction",
         "description": "An agent read the manuscript's paragraphs and recorded each as a ScientificAccount.",
         "generated_at_time": converted_at},
    ]
    generated = [{"subject": "urn:paper:file-xml", "predicate": "prov:wasGeneratedBy", "object": "urn:paper:activity-convert"}]
    used = [{"subject": "urn:paper:activity-convert", "predicate": "prov:used", "object": "urn:paper:file-pdf"},
            {"subject": "urn:paper:activity-extraction", "predicate": "prov:used", "object": "urn:paper:file-xml"}]
    if original is not None and export is not None:
        files.append(file_record("urn:paper:file-original", original, ws, export["mime"],
                                 f"The manuscript {meta['title']!r} as written, before it was exported to PDF."))
        activities.append({"id": "urn:paper:activity-export", "name": f"Export {original.name} to PDF",
                           "activity_type": "format_conversion", "software_name": "LibreOffice",
                           "software_version": export["version"], "command": export["command"],
                           "generated_at_time": export["at"]})
        generated.append({"subject": "urn:paper:file-pdf", "predicate": "prov:wasGeneratedBy",
                          "object": "urn:paper:activity-export"})
        used.append({"subject": "urn:paper:activity-export", "predicate": "prov:used", "object": "urn:paper:file-original"})
    return {"publications": [publication] + references_records, "persons": persons, "files": files + display,
            "activities": activities, "was_generated_by_edges": generated, "used_edges": used,
            "has_file_edges": [{"subject": "urn:paper:publication", "predicate": "dapper:hasFile",
                                "object": "urn:paper:file-pdf"}]}


WORD = {".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword", ".odt": "application/vnd.oasis.opendocument.text", ".rtf": "application/rtf"}


def soffice() -> str | None:
    for candidate in (shutil.which("soffice"), shutil.which("libreoffice"),
                      "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def export_pdf(original: Path, sources: Path) -> tuple[Path | None, dict | None, str]:
    """Export a Word file (or, when relaxed, any file LibreOffice opens) to PDF with LibreOffice. Returns the PDF,
    how it was made, or why it could not be."""
    office = soffice()
    if office is None:
        return None, None, (f"{original.name} is not a PDF and LibreOffice is not installed to export it. Export it to "
                            "PDF yourself (in Word: File > Save As > PDF), then pass the PDF with --manuscript. The PDF "
                            "is what the records are placed on, so use the one you will read the result against.")
    done = subprocess.run([office, "--headless", "--convert-to", "pdf", "--outdir", str(sources), str(original)],
                          capture_output=True, text=True)
    pdf = sources / f"{original.stem}.pdf"
    if done.returncode != 0 or not pdf.exists():
        return None, None, f"LibreOffice could not export {original.name}: {done.stderr.strip() or done.stdout.strip()}"
    version = subprocess.run([office, "--version"], capture_output=True, text=True).stdout.strip()
    at = datetime.fromtimestamp(pdf.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mime = WORD.get(original.suffix.lower()) or mimetypes.guess_type(original.name)[0] or "application/octet-stream"
    return pdf, {"command": f"soffice --headless --convert-to pdf --outdir sources sources/{original.name}",
                 "version": version, "at": at, "mime": mime}, ""


def parse_authors(text: str) -> list[dict]:
    """Authors separated by ";", each "Family, Given" ("van Eif, Vincent") or "Given Family" (the last word is the
    family name: "Alan M. Turing")."""
    authors = []
    for name in (n.strip() for n in (text or "").split(";") if n.strip()):
        if "," in name:
            family, given = (part.strip() for part in name.split(",", 1))
        else:
            *given_words, family = name.split()
            given = " ".join(given_words)
        authors.append({"given_name": given, "family_name": family, "orcid": "", "corresponding": False})
    return authors


def fetch(url: str) -> bytes | None:
    done = subprocess.run(["curl", "-fsSL", "--max-time", "30", url], capture_output=True)
    return done.stdout if done.returncode == 0 and done.stdout else None


def from_pubmed(pmid: str) -> dict:
    """A paper's title, authors, journal, year and ids from PubMed."""
    data = fetch(PUBMED.format(pmid=pmid))
    if data is None:
        return {}
    root = ET.fromstring(data)
    article = root.find(".//Article")
    if article is None:
        return {}
    authors = []
    for a in article.findall("AuthorList/Author"):
        if a.findtext("CollectiveName"):
            authors.append({"collab": a.findtext("CollectiveName")})
            continue
        orcid = next((re.sub(r"^https?://orcid\.org/", "", (i.text or "").strip()) for i in a.findall("Identifier")
                      if i.get("Source") == "ORCID"), "")
        authors.append({"given_name": a.findtext("ForeName") or a.findtext("Initials") or "",
                        "family_name": a.findtext("LastName") or "", "orcid": orcid, "corresponding": False})
    ids = {i.get("IdType"): (i.text or "").strip() for i in root.findall(".//PubmedData/ArticleIdList/ArticleId")}
    year = (article.findtext("Journal/JournalIssue/PubDate/Year") or root.findtext(".//ArticleDate/Year")
            or (article.findtext("Journal/JournalIssue/PubDate/MedlineDate") or "")[:4])
    return {"title": " ".join("".join(article.find("ArticleTitle").itertext()).split()).rstrip("."),
            "authors": authors, "journal": article.findtext("Journal/Title") or "", "year": year,
            "doi": ids.get("doi", ""), "pmid": pmid, "pmcid": ids.get("pmc", ""), "from": "PubMed"}


def from_crossref(doi: str) -> dict:
    """A paper's title, authors, journal, year and licence from Crossref (which knows a DOI before PubMed does)."""
    data = fetch(CROSSREF.format(doi=doi))
    if data is None:
        return {}
    m = json.loads(data).get("message", {})
    authors = []
    for a in m.get("author", []):
        if a.get("name") and not a.get("family"):
            authors.append({"collab": a["name"]})
            continue
        authors.append({"given_name": a.get("given", ""), "family_name": a.get("family", ""),
                        "orcid": re.sub(r"^https?://orcid\.org/", "", a.get("ORCID", "")), "corresponding": False})
    parts = (m.get("issued") or m.get("published") or {}).get("date-parts") or [[None]]
    licence = next((l["URL"] for l in m.get("license", []) if "creativecommons.org" in l.get("URL", "")), "")
    title = " ".join(re.sub(r"<[^>]+>", "", (m.get("title") or [""])[0]).split())
    return {"title": title, "authors": authors, "journal": (m.get("container-title") or [""])[0],
            "year": str(parts[0][0] or ""), "doi": m.get("DOI", doi), "licence": licence, "from": "Crossref"}


def published_record(pmid: str, doi: str) -> dict:
    """What PubMed and Crossref say of the paper: PubMed for a PMID, Crossref for a DOI (and for the licence)."""
    if not pmid and doi:  # PubMed's id for the DOI, to learn whether PubMed Central holds the paper
        found = fetch(PUBMED_SEARCH.format(term=urllib.parse.quote(f"{doi}[doi]")))
        ids = json.loads(found).get("esearchresult", {}).get("idlist", []) if found else []
        pmid = ids[0] if len(ids) == 1 else ""
    record = from_pubmed(pmid) if pmid else {}
    doi = doi or record.get("doi", "")
    crossref = from_crossref(doi) if doi else {}
    for key, value in crossref.items():
        if value and not record.get(key):
            record[key] = value
    return record


def same_title(a: str, b: str) -> bool:
    """Whether two titles name one paper: most of the words of the shorter are in the longer, or (a title read
    from a PDF can run its words together, or stop at its first line) its letters begin or lie within the other's."""
    words = lambda t: set(re.findall(r"[a-z0-9]{3,}", t.lower()))  # noqa: E731
    x, y = words(a), words(b)
    if x and y and len(x & y) >= 0.7 * min(len(x), len(y)):
        return True
    squeeze = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())  # noqa: E731
    short, long = sorted((squeeze(a), squeeze(b)), key=len)
    return len(short) >= 20 and short in long


def set_front(root, record: dict, report: dict, args) -> None:
    """Write the paper's own details into the JATS front, over what was guessed from the PDF: a title, authors or
    year given on the command line first, then PubMed or Crossref, then what the PDF itself prints."""
    meta = next(e for e in root.iter() if e.tag == "article-meta")
    title = args.title or record.get("title")
    if title:
        meta.find("title-group/article-title").text = title
    authors = parse_authors(args.authors) or record.get("authors") or []
    group = meta.find("contrib-group")
    if authors and group is not None:
        for child in list(group):
            group.remove(child)
        for a in authors:
            contrib = ET.SubElement(group, "contrib", {"contrib-type": "author"})
            if "collab" in a:
                ET.SubElement(contrib, "collab").text = a["collab"]
                continue
            if a.get("orcid"):
                ET.SubElement(contrib, "contrib-id", {"contrib-id-type": "orcid"}).text = a["orcid"]
            name = ET.SubElement(contrib, "name")
            ET.SubElement(name, "surname").text = a.get("family_name", "")
            ET.SubElement(name, "given-names").text = a.get("given_name", "")
    year = args.year or record.get("year")
    if year:
        date = meta.find("pub-date") if meta.find("pub-date") is not None else ET.SubElement(meta, "pub-date")
        (date.find("year") if date.find("year") is not None else ET.SubElement(date, "year")).text = year
    doi = record.get("doi") or report.get("doi", "")
    for kind, value in (("doi", doi), ("pmid", record.get("pmid", ""))):
        if value:
            meta.insert(0, ET.Element("article-id", {"pub-id-type": kind}))
            meta[0].text = value
    if record.get("journal"):
        front = next(e for e in root.iter() if e.tag == "front")
        journal = ET.Element("journal-meta")
        ET.SubElement(ET.SubElement(journal, "journal-title-group"), "journal-title").text = record["journal"]
        front.insert(0, journal)
    href = record.get("licence", "")
    if not href and report.get("licence"):
        kind, _, version = report["licence"].rpartition(" ")
        if kind in LICENCE_URL and re.fullmatch(r"\d\.\d", version):
            href = LICENCE_URL[kind].format(v=version)
    if href:
        permissions = ET.SubElement(meta, "permissions")
        licence = ET.SubElement(permissions, "license", {XLINK: href})
        ET.SubElement(licence, "license-p").text = report.get("licence") or href


SENTENCE_END_RE = re.compile(r"[a-z]{3,}[.!?] [A-Z]")  # two sentences: prose, however many names it holds


def doubts_of(units: list[dict]) -> list[dict]:
    """Units that look misread: a paragraph that starts or stops mid-sentence (its other part is elsewhere, or a
    figure came between), or text that reads like a figure's or table's lettering rather than prose."""
    doubts = []
    for u in units:
        text = u["text"].strip()
        words = text.split()
        why = []
        first = re.sub(r"^[\W\d]+", "", words[0]) if words else ""
        if first[:1].islower() and first.isalpha() and first.islower() and u["kind"] != "extended-legend":
            why.append("starts mid-sentence")
        if words and not re.search(r"[.!?:;)\]\"”’]\W*\d*[\d,–\-]*$", text):
            why.append("stops mid-sentence")
        plain = [w for w in words if re.fullmatch(r"[a-z][a-z\-’']{2,}[.,;:]?", w)]
        if len(words) >= 4 and len(plain) < 0.33 * len(words) and not SENTENCE_END_RE.search(text):
            why.append("reads like a figure's or table's lettering")
        if len(words) < 8 and u["kind"] in ("main", "methods", "abstract"):
            why.append("very short for a paragraph")
        if why:
            doubts.append({"unit": u["id"], "kind": u["kind"], "why": why, "starts": text[:100]})
    return doubts


def prepare_manuscript(args, ws: Path) -> tuple[ET.Element, dict, Path, dict] | int:
    """Copy the manuscript into sources/, export it to PDF if it is a Word file, and read the PDF into JATS."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import manuscript

    given = args.manuscript.expanduser().resolve()
    if not given.exists():
        print(f"{given} does not exist", file=sys.stderr)
        return 2
    sources = ws / "sources"
    copy = sources / given.name
    if copy.resolve() != given:
        shutil.copy2(given, copy)
    suffix = copy.suffix.lower()
    original, export = None, None
    if suffix == ".pdf":
        pdf = copy
    elif suffix in WORD or args.relaxed:
        original = copy
        pdf, export, why = export_pdf(copy, sources)
        if pdf is None:
            print(why, file=sys.stderr)
            return 4
    else:
        print(f"{given.name}: give the manuscript as a PDF (or a Word file: .docx, .doc, .odt, .rtf). With --relaxed, "
              "LibreOffice is tried on any other file type.", file=sys.stderr)
        return 2
    key = args.key or re.sub(r"[^a-z0-9]+", "-", pdf.stem.lower()).strip("-") or "manuscript"
    year = args.year or str(datetime.now(timezone.utc).year)
    root, report = manuscript.to_jats(pdf, title=args.title, authors=parse_authors(args.authors), year=year)
    if not report["lines"]:
        print(f"{pdf.name} has no text to read: it is a scan, or its text is drawn as shapes. Run OCR on it first "
              "(for example: ocrmypdf in.pdf out.pdf) and pass the result.", file=sys.stderr)
        return 6
    record = published_record(args.pmid, args.doi or report.get("doi", "")) if (
        args.pmid or args.doi or report.get("doi")) else {}
    if (args.pmid or args.doi) and not record:
        print("  could not look the paper up in PubMed or Crossref; using what the PDF and the options give",
              file=sys.stderr)
    if not (args.pmid or args.doi) and report.get("doi") and record \
            and not same_title(record.get("title", ""), report["title"]):
        # the DOI on the first page belongs to something else (a data set, a cited paper): not this paper's
        print(f"  the DOI on the PDF's first page ({report['doi']}) is of {record.get('title', '')!r}, not this paper; "
              "ignored (give --doi or --pmid if the paper has one)")
        record, report["doi"] = {}, ""
    if not (record.get("doi") or report.get("doi")):
        report["licence"] = ""  # an unpublished manuscript: whatever licence it mentions, it stays its authors'
    set_front(root, record, report, args)
    report["record"] = record
    xml_path = sources / f"{key}.xml"
    ET.indent(root)
    ET.ElementTree(root).write(xml_path, encoding="utf-8", xml_declaration=True)
    context = {"pdf": pdf, "xml": xml_path, "original": original, "export": export, "key": key, "report": report}
    return ET.parse(xml_path).getroot(), context


def dapper_version() -> str:
    schema = Path(__file__).resolve().parents[3] / "schema" / "dapper.yaml"
    if schema.exists():
        m = re.search(r"^version:\s*(\S+)", schema.read_text(), re.M)
        if m:
            return m.group(1)
    m = re.search(r"version:\s*['\"]?([\w.-]+)", (Path(__file__).resolve().parents[1] / "SKILL.md").read_text())
    return m.group(1) if m else ""


RELEASES = "https://github.com/broadinstitute/dapper.git"


def newer_release(current: str) -> str:
    """The latest DAPPER release on GitHub, if it is newer than this one; "" otherwise, or when GitHub cannot be
    reached in a few seconds. Releases are the tags MAJOR.MINOR.PATCH (pre-releases like 0.3.0-a1 are skipped).
    Set DAPPER_NO_UPDATE_CHECK=1 to skip the check."""
    if os.environ.get("DAPPER_NO_UPDATE_CHECK") or not re.fullmatch(r"\d+\.\d+\.\d+", current or ""):
        return ""
    try:
        done = subprocess.run(["git", "ls-remote", "--tags", "--refs", RELEASES], capture_output=True, text=True,
                              timeout=8, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    tags = re.findall(r"refs/tags/(\d+\.\d+\.\d+)$", done.stdout, re.M)
    key = lambda v: tuple(int(n) for n in v.split("."))  # noqa: E731
    latest = max(tags, key=key, default="")
    return latest if latest and key(latest) > key(current) else ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pmcid", nargs="?", help="PubMed Central id, e.g. PMC11168933")
    parser.add_argument("--manuscript", type=Path,
                        help="a manuscript that is not in PubMed Central: its PDF, or a Word file to export to PDF")
    parser.add_argument("--title", help="the manuscript's title (default: the largest text on its first page)")
    parser.add_argument("--authors", default="",
                        help='the manuscript\'s authors in order, "Given Family; Family, Given" (";" between authors)')
    parser.add_argument("--year", default="", help="the manuscript's year (default: this year)")
    parser.add_argument("--key", default="", help="a short name for the manuscript (default: from the file name)")
    parser.add_argument("--pmid", default="", help="with --manuscript: the paper's PubMed id, to take its title, "
                                                  "authors, journal and year from PubMed")
    parser.add_argument("--doi", default="", help="with --manuscript: the paper's DOI, to take its details from "
                                                 "Crossref (default: a DOI printed on the PDF's first pages)")
    parser.add_argument("--relaxed", action="store_true",
                        help="with --manuscript: never refuse a reading that looks unreliable (encode it, and list the "
                             "doubtful units in paper/reading.json), and try LibreOffice on any file type")
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--methods", default="all",
                        help="methods paragraphs in scope: 'all' (default), 'none', or a number sampled evenly "
                             "across the Methods section")
    parser.add_argument("--extended", action="store_true", help="put extended-data legends in scope")
    parser.add_argument("--only", default="", help="comma-separated unit ids: the scope is exactly these")
    args = parser.parse_args()
    if bool(args.pmcid) == bool(args.manuscript):
        parser.error("give a PMCID, or a manuscript with --manuscript")
    if (args.pmid or args.doi or args.relaxed) and not args.manuscript:
        parser.error("--pmid, --doi and --relaxed go with --manuscript")

    newer = newer_release(dapper_version())
    if newer:
        print(f"UPDATE AVAILABLE: DAPPER {newer} is released; these skills are {dapper_version()}. Ask the user whether "
              f"to upgrade before encoding (release notes: https://github.com/broadinstitute/dapper/releases/tag/{newer};"
              " how: the Update section of docs/guides/paper-skills.md).")
    ws = args.workspace.resolve()
    (ws / "sources").mkdir(parents=True, exist_ok=True)
    (ws / "paper").mkdir(exist_ok=True)
    (ws / "output" / "units").mkdir(parents=True, exist_ok=True)
    if args.manuscript:
        prepared = prepare_manuscript(args, ws)
        if isinstance(prepared, int):
            return prepared
        root, context = prepared
        meta = meta_of(root, "")
        meta.update({"key": context["key"], "source": "manuscript",
                     "manuscript": str(context["pdf"].relative_to(ws)), "converter_version": dapper_version(),
                     "command": " ".join(["prepare_paper.py", "--manuscript", f"sources/{args.manuscript.name}",
                                          "--workspace", "."] + (["--title", repr(args.title)] if args.title else [])
                                         + (["--authors", repr(args.authors)] if args.authors else [])
                                         + (["--pmid", args.pmid] if args.pmid else [])
                                         + (["--doi", args.doi] if args.doi else [])
                                         + (["--relaxed"] if args.relaxed else [])),
                     "year": meta["year"] or args.year, "reading": "relaxed" if args.relaxed else "default",
                     "details_from": context["report"]["record"].get("from", "")})
        meta["sharing"] = "open" if meta["doi"] and is_cc_by(meta["licence"], meta["licence_text"]) else "local"
        converted_at = datetime.fromtimestamp(context["xml"].stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        records = lambda items, references: manuscript_records(  # noqa: E731
            meta, ws, context["pdf"], context["xml"], context["original"], context["export"], converted_at, items,
            references)
        return finish(args, ws, root, meta, records, context["report"])
    pmcid = args.pmcid.upper()
    xml_path = ws / "sources" / f"{pmcid}.xml"
    url = EUROPE_PMC.format(pmcid=pmcid)
    command = f"curl -fsSL -o sources/{pmcid}.xml {url}"
    if not xml_path.exists():
        # Europe PMC answers a busy moment with a 5xx that the next request does not get, so try three times.
        for pause in (2, 5, None):
            done = subprocess.run(["curl", "-fsSL", "-o", str(xml_path), url], capture_output=True, text=True)
            if done.returncode == 0 or pause is None:
                break
            time.sleep(pause)
        if done.returncode != 0:
            xml_path.unlink(missing_ok=True)  # a partial file would be taken for the paper on the next run
            print(f"fetch failed after 3 tries ({done.returncode}): {done.stderr.strip()}\n  {url}\n"
                  f"  If {pmcid} is right and the address opens in a browser, Europe PMC was busy: run the same "
                  "command again.", file=sys.stderr)
            return 2
    version = subprocess.run(["curl", "--version"], capture_output=True, text=True).stdout.split()
    curl_version = version[1] if len(version) > 1 else ""
    fetched_at = datetime.fromtimestamp(xml_path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    root = ET.parse(xml_path).getroot()
    meta = meta_of(root, pmcid)
    meta.update({"key": pmcid.lower(), "source": "pmc"})
    meta["sharing"] = "open" if is_cc_by(meta["licence"], meta["licence_text"]) else "local"
    records = lambda items, references: fixed_records(  # noqa: E731
        meta, xml_path, url, command, curl_version, fetched_at, items, references)
    return finish(args, ws, root, meta, records, None)


def sharing_notice(meta: dict) -> str:
    """What may be done with the encoding, for the agent to tell the user: released, or not for public release.

    "local" limits public release only. Where the workspace is kept, and which collaborators the user shares it
    with, is the user's decision, and the notice says so: an agent that reads "keep it private" keeps the user's
    own files from them.
    """
    if meta.get("sharing") == "open":
        return f"  licence {meta['licence']}: the encoding may be shared"
    if meta.get("source") == "manuscript" and not meta.get("doi"):
        return ("  NOT FOR PUBLIC RELEASE: this is an unpublished manuscript. Its encoding is its authors' to share: "
                "keep it in the user's workspace, or in a project they share with collaborators, wherever they ask. "
                "Do not release it publicly (no public deposit, public repository or web page) until its authors "
                "publish it or agree to.")
    licence = meta.get("licence") or "none found"
    return ("  NOT FOR PUBLIC RELEASE: this paper is not openly licensed (licence: " + licence + "). Encoding it for "
            "your research is fine: you have access to it. Keep the encoding wherever you work, including a project, "
            "folder or private repository you share with collaborators: that is your decision. But the encoding "
            "quotes every paragraph verbatim, so do not release it publicly without the publisher's permission: no "
            "deposit to a public claims repository or collection, no push to a public repository, no publishing of "
            "its files or portal. That would likely breach the publisher's copyright and the terms of your access.")


def finish(args, ws: Path, root, meta: dict, records, report: dict | None) -> int:
    """Split the article into units, choose the scope, and write paper/."""
    units = units_of(root)
    items = items_of(root)
    references = references_of(root)
    own_ids(references, meta)
    for u in units:
        # Some XML labels an extended-data figure plain "Figure 1", like the main one. Tell them apart.
        if u.get("xml_id") in items and re.search(r"extended data", u.get("section", ""), re.I) \
                and not re.match(r"extended data", u.get("label", ""), re.I):
            u["label"] = f"Extended Data {u['label']}".strip()
            u["kind"] = "extended-legend"
            items[u["xml_id"]]["label"] = u["label"]
        # A manuscript's supplementary figures and tables are out of the default scope, like extended data.
        if meta.get("source") == "manuscript" and re.match(r"supplementary", u.get("label", ""), re.I) \
                and u["kind"] in ("figure-legend", "table-legend"):
            u["kind"] = "extended-legend"
    for u in units:
        expand_ranges(u, references)
        u["pointers"] = pointers_of(u, items, references)
        if u.get("xml_id") in items:
            u["item"] = f"urn:paper:item-{u['xml_id']}"
    doubts: list[dict] = []
    if report is not None:
        doubts = doubts_of(units)
        body = [u for u in units if u["kind"] in ("main", "methods")]
        reading = {"pdf": meta["manuscript"], "mode": meta["reading"], "columns": report["columns"],
                   "units": len(units), "in_doubt": len(doubts), "left_out": report["left_out"], "doubts": doubts}
        (ws / "paper" / "reading.json").write_text(json.dumps(reading, indent=2, ensure_ascii=False) + "\n")
        unusable = ("no body text was found" if not body else
                    f"{len(doubts)} of {len(units)} units look misread" if len(doubts) > 0.35 * len(units) else "")
        if unusable and not args.relaxed:
            print(f"refused: {unusable} (see paper/reading.json). Rerun with --relaxed to encode it anyway and say so "
                  "in your report, or give a better source: the PMCID, if the paper is in PubMed Central, or the "
                  "authors' own manuscript.", file=sys.stderr)
            return 5
        if unusable:
            print(f"  WARNING (relaxed): {unusable}; encoding it anyway")
    known = {u["id"] for u in units}
    if args.only:
        scope = [i.strip() for i in args.only.split(",") if i.strip()]
        unknown = [i for i in scope if i not in known]
        if unknown:
            print(f"unknown unit ids: {unknown}", file=sys.stderr)
            return 2
    else:
        scope = scope_of(units, args.methods, args.extended)

    def dump(name: str, value) -> None:
        (ws / "paper" / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")

    meta["dapper_version"] = dapper_version()  # the release this workspace was prepared with
    dump("meta.json", meta)
    dump("units.json", units)
    dump("scope.json", scope)
    dump("references.json", references)
    (ws / "paper" / "fixed_records.yaml").write_text(
        yaml.safe_dump(records(items, references), sort_keys=False, allow_unicode=True, width=120))
    kinds: dict[str, int] = {}
    for u in units:
        kinds[u["kind"]] = kinds.get(u["kind"], 0) + 1
    if report is None:
        print(f"{meta['pmcid']}: {meta['title']}")
        print(f"  {len(meta['authors'])} authors")
        print(sharing_notice(meta))
    else:
        print(f"manuscript {meta['manuscript']}: {meta['title']}")
        print(f"  {report['pages']} pages; {len(meta['authors'])} authors; {report['references']} references "
              f"({report['citation_style']} citations); {report['abstract_paragraphs']} abstract paragraphs")
        if report["left_out"]:
            print("  left out: " + ", ".join(f"{n} {what}" for what, n in report["left_out"].items()))
        if not report["abstract_paragraphs"]:
            print("  WARNING: no abstract found (no \"Abstract\" or \"Summary\" heading). The text before the first "
                  "heading was left out as front matter. Read paper/units.json before encoding.")
        if not meta["authors"]:
            print("  no authors given: pass --pmid or --doi, or --authors \"Given Family; Given Family\"")
        record = report.get("record") or {}
        if record.get("pmcid"):
            print(f"  NOTE: this paper is in PubMed Central as {record['pmcid']}. Prefer: prepare_paper.py "
                  f"{record['pmcid']} --workspace ... (its text comes from the publisher's XML, not read from a PDF)")
        if meta["doi"]:
            print(f"  published: doi:{meta['doi']}" + (f" (details from {record['from']})" if record.get("from") else ""))
        print(sharing_notice(meta))
        print(f"  reading: {report['columns']} column{'s' if report['columns'] > 1 else ''}; "
              f"{len(doubts)} of {len(units)} units in doubt (paper/reading.json)")
        for d in doubts[:8]:
            print(f"    {d['unit']}: {', '.join(d['why'])}: {d['starts'][:60]!r}")
        if len(doubts) > 8:
            print(f"    ... and {len(doubts) - 8} more")
    print("  units: " + ", ".join(f"{n} {k}" for k, n in kinds.items()))
    print(f"  in scope: {len(scope)} ({', '.join(scope)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
