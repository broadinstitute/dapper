"""Tying records to places in a PDF (0.3.0-a1).

A PDF's bytes cannot be read as text, so a ValueLocator addresses a paged document by page regions and a
data file by a byte span, never both. A Paragraph names its locator; the locator's regions and spans are what
an extractor measured, so they are not part of any identifier. tools/locate_in_pdf.py writes them and checks
them again.
"""
from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import EXAMPLES, REPO_ROOT
from dapper_identity import compute_id
from scientific_claims import check_scientific_content, index_document

sys.path.insert(0, str(REPO_ROOT / "tools"))
import locate_in_pdf as loc  # noqa: E402

REGION = {"page": 1, "x0": 10.0, "y0": 100.0, "x1": 200.0, "y1": 110.0}


def problems(doc):
    return [p for _, p in check_scientific_content(index_document(doc))]


@pytest.fixture
def doc():
    """The example collection with its methods paragraph located on a page."""
    d = yaml.safe_load((EXAMPLES / "example_account_collection.yaml").read_text())
    paragraph = next(p for p in d["paragraphs"] if p.get("pointers") and p["pointers"][0]["pointer_kind"] == "STEP")
    d["value_locators"] = [{
        "id": "urn:test:locator", "file": d["files"][0]["id"], "value_text": paragraph["text"], "regions": [dict(REGION)],
        "spans": [{"start": p["start"], "end": p["end"], "regions": [dict(REGION)]} for p in paragraph["pointers"]]}]
    paragraph["value_locators"] = ["urn:test:locator"]
    return d


def test_a_located_paragraph_passes_the_content_checks(doc):
    assert problems(doc) == []


@pytest.mark.parametrize("change, message", [
    (lambda v, p: v.update(byte_start=0, byte_length=4), "a byte span or page regions, not both"),
    (lambda v, p: v.update(byte_start=0), "byte_start and byte_length go together"),
    (lambda v, p: (v.pop("regions"), v.pop("spans")), "needs a byte span"),
    (lambda v, p: v.update(not_located=True), "not_located has no regions"),
    (lambda v, p: v["regions"][0].update(x1=5.0), "x0 < x1 and y0 < y1"),
    (lambda v, p: v["spans"][0].update(end=10_000), "0 <= start < end <= length of value_text"),
    (lambda v, p: v["spans"][0].update(not_located=True), "a span has regions, or says not_located"),
    (lambda v, p: v["spans"].pop(), "this span is not in the `spans` of"),
    (lambda v, p: v.update(value_text="other words"), "must equal the paragraph's text"),
])
def test_a_locator_addresses_its_value_one_way_and_matches_its_paragraph(doc, change, message):
    paragraph = next(p for p in doc["paragraphs"] if p.get("value_locators"))
    change(doc["value_locators"][0], paragraph)
    assert any(message in p for p in problems(doc)), problems(doc)


def test_a_span_that_was_not_found_says_so_and_a_byte_locator_still_works(doc):
    span = doc["value_locators"][0]["spans"][0]
    span.pop("regions")
    span["not_located"] = True
    assert problems(doc) == []
    doc["value_locators"].append({"id": "urn:test:bytes", "file": doc["files"][0]["id"], "byte_start": 41, "byte_length": 4, "value_text": "3.41"})
    assert problems(doc) == []


def test_regions_are_measurements_and_not_part_of_any_id(doc, sv):
    """Another extractor gives slightly different rectangles for the same words; the records are the same records."""
    locator = {k: v for k, v in doc["value_locators"][0].items() if k != "id"}
    moved = copy.deepcopy(locator)
    moved["regions"][0]["y0"] += 0.37
    moved["spans"][0]["regions"][0]["x1"] -= 1.5
    moved["not_located"] = False
    assert compute_id(locator, "ValueLocator", sv) == compute_id(moved, "ValueLocator", sv)
    assert compute_id(locator, "ValueLocator", sv) != compute_id({**locator, "value_text": locator["value_text"] + " More."}, "ValueLocator", sv)
    bare = {k: v for k, v in locator.items() if k not in ("regions", "spans")}
    assert compute_id(locator, "ValueLocator", sv) == compute_id(bare, "ValueLocator", sv)


def test_the_locator_reuses_the_web_annotation_terms(sv):
    assert sv.get_class("ValueLocator").close_mappings == ["oa:SpecificResource"]
    assert sv.induced_slot("value_text", "ValueLocator").close_mappings == ["oa:exact"]
    assert sv.induced_slot("start", "LocatedSpan").slot_uri == "oa:start"
    assert "schema:encoding" in sv.get_class("HasFile").close_mappings
    assert not sv.induced_slot("byte_start", "ValueLocator").required


# ---- the tool, on a PDF made here ---------------------------------------------------------------------------
LINES = ["Gene X was silenced in cultured beta cells.", "Insulin release fell by forty percent.",
         "Gene X was silenced in cultured beta cells.", "The control cells were unchanged."]


def tiny_pdf(path: Path) -> None:
    """One 400 x 200 point page with four lines of Helvetica, uncompressed, written by hand."""
    stream = "BT /F1 11 Tf 20 160 Td " + " ".join(f"({line}) Tj 0 -18 Td" for line in LINES) + " ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(out)


def test_text_is_compared_without_spaces_hyphens_or_quotes():
    compared, where = loc.norm_map("co-\nexpressed ‘genes’")
    assert compared == "coexpressedgenes"
    assert where[0] == 0 and where[2] == 4
    assert loc.pieces("See Fig. 2. Cells were treated for one hour and collected. Then RNA was extracted from every sample.") == [
        (0, 58), (59, 100)]


def test_locate_writes_places_and_verify_checks_them(tmp_path, sv):
    pdf = tmp_path / "tiny.pdf"
    tiny_pdf(pdf)
    text = " ".join(LINES[1:4])   # the second, third and fourth lines: the repeated sentence must resolve to the THIRD line
    first = LINES[2]
    document = {
        "publications": [{"id": "urn:t:pub", "name": "A tiny paper", "title": "A tiny paper"}],
        "activities": [{"id": "urn:t:run", "name": "A tiny encoding"}],
        "propositions": [{"id": "urn:t:prop", "statement": first}],
        "claims": [{"id": "urn:t:claim", "proposition": "urn:t:prop", "was_generated_by": "urn:t:run", "was_attributed_to": ["urn:t:someone"]}],
        "scientific_accounts": [{"id": "urn:t:account", "account_kind": "REPORT", "component_claims": ["urn:t:claim"],
                                 "was_generated_by": "urn:t:run", "was_attributed_to": ["urn:t:someone"]}],
        "paragraphs": [{"id": "urn:t:para", "scientific_account": "urn:t:account", "publication": "urn:t:pub", "text": text,
                        "citations": [{"target_id": "urn:t:claim", "citation_metadata_revision": 1, "start": text.index(first),
                                       "end": text.index(first) + len(first), "exact_text": first},
                                      {"target_id": "urn:t:claim", "citation_metadata_revision": 1, "start": 0, "end": 7, "exact_text": text[:7]}]}],
        "was_generated_by_edges": [{"subject": "urn:t:account", "predicate": "prov:wasGeneratedBy", "object": "urn:t:run"}],
    }
    source = tmp_path / "doc.yaml"
    source.write_text(yaml.safe_dump(document, sort_keys=False))
    out = tmp_path / "located.yaml"
    run = lambda *args: subprocess.run([sys.executable, str(REPO_ROOT / "tools/locate_in_pdf.py"), *map(str, args)], capture_output=True, text=True)
    r = run(source, pdf, "--out", out, "--url", "https://example.org/tiny.pdf")
    assert r.returncode == 0, r.stdout + r.stderr
    located = yaml.safe_load(out.read_text())
    locator = located["value_locators"][0]
    paragraph = located["paragraphs"][0]
    assert paragraph["value_locators"] == [locator["id"]] and locator["value_text"] == text
    # Locating says nothing new about the paragraph: its id is the one it had before.
    from dapper_identity import assign_ids
    before = yaml.safe_load(source.read_text())
    assign_ids(before, sv)
    assert before["paragraphs"][0]["id"] == paragraph["id"]
    assert "activities" in located and not any(a.get("activity_type") == "file_retrieval" for a in located["activities"]), \
        "the PDF was already on disk, so no fetch is recorded"
    assert problems(located) == []
    # three lines of the page: the paragraph starts at the second line, so the repeated sentence is the third
    ys = sorted({round(r["y0"]) for r in locator["regions"]}, reverse=True)
    assert len(ys) == 3 and all(r["page"] == 1 for r in locator["regions"])
    repeated = next(s for s in locator["spans"] if s["end"] - s["start"] == len(first))
    assert round(repeated["regions"][0]["y0"]) == ys[1], "the repeated sentence resolves beside its neighbours"
    pdf_file = next(f for f in located["files"] if f["filename"] == "tiny.pdf")
    assert pdf_file["location"] == "https://example.org/tiny.pdf" and len(pdf_file["sha256"]) == 64
    assert {"subject": located["publications"][0]["id"], "predicate": "dapper:hasFile", "object": pdf_file["id"]} in located["has_file_edges"]

    assert run("--verify", out, pdf).returncode == 0
    shifted = copy.deepcopy(located)
    for region in shifted["value_locators"][0]["spans"][0]["regions"]:
        region["y0"] -= 60
        region["y1"] -= 60
    wrong = tmp_path / "shifted.yaml"
    wrong.write_text(yaml.safe_dump(shifted, sort_keys=False))
    r = run("--verify", wrong, pdf)
    assert r.returncode == 1 and "do not read as" in r.stdout
    other = tmp_path / "other.pdf"
    other.write_bytes(pdf.read_bytes() + b"\n% another file\n")
    r = run("--verify", out, other)
    assert r.returncode == 1 and "measured on other bytes" in r.stdout


def test_a_pdf_of_another_text_is_refused(tmp_path):
    pdf = tmp_path / "tiny.pdf"
    tiny_pdf(pdf)
    document = {"publications": [{"id": "urn:t:pub", "name": "p"}],
                "paragraphs": [{"id": "urn:t:para", "scientific_account": "urn:t:a", "publication": "urn:t:pub",
                                "text": "Nothing in this paragraph appears in the file at all. It is another rendition of the work entirely."}]}
    source = tmp_path / "doc.yaml"
    source.write_text(yaml.safe_dump(document))
    r = subprocess.run([sys.executable, str(REPO_ROOT / "tools/locate_in_pdf.py"), str(source), str(pdf), "--out", str(tmp_path / "o.yaml")],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "Nothing written" in r.stdout and not (tmp_path / "o.yaml").exists()


def test_the_paper_viewer_is_built_from_its_sources():
    r = subprocess.run([sys.executable, str(REPO_ROOT / "portal/build_paper.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
