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
    (lambda v, p: v.update(byte_start=0, byte_length=4), "one of a byte span, a cell or page regions"),
    (lambda v, p: v.update(sheet="Fig. 1", cell="B2"), "one of a byte span, a cell or page regions"),
    (lambda v, p: v.update(cell="B2"), "sheet and cell go together"),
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


def test_two_paragraphs_of_one_text_share_a_locator_that_holds_the_spans_of_both(tmp_path):
    """Two accounts may each quote the same unit of a paper (a knowledge-gap encoding does). Their Paragraphs have
    the same text, so the same locator: it must place what each of them quotes."""
    pdf = tmp_path / "tiny.pdf"
    tiny_pdf(pdf)
    text = " ".join(LINES[1:4])
    cite = lambda target, a, b: {"target_id": target, "citation_metadata_revision": 1, "start": a, "end": b,
                                 "exact_text": text[a:b]}
    whole = len(LINES[1])
    document = {
        "publications": [{"id": "urn:t:pub", "name": "A tiny paper", "title": "A tiny paper"}],
        "activities": [{"id": "urn:t:run", "name": "A tiny encoding"}],
        "propositions": [{"id": f"urn:t:prop-{n}", "statement": f"Statement {n}."} for n in (1, 2)],
        "claims": [{"id": f"urn:t:claim-{n}", "proposition": f"urn:t:prop-{n}", "was_generated_by": "urn:t:run",
                    "was_attributed_to": ["urn:t:someone"]} for n in (1, 2)],
        "scientific_accounts": [{"id": f"urn:t:account-{n}", "account_kind": "REPORT", "name": f"Account {n}",
                                 "component_claims": [f"urn:t:claim-{n}"], "was_generated_by": "urn:t:run",
                                 "was_attributed_to": ["urn:t:someone"]} for n in (1, 2)],
        "paragraphs": [{"id": "urn:t:para-1", "scientific_account": "urn:t:account-1", "publication": "urn:t:pub",
                        "text": text, "citations": [cite("urn:t:claim-1", 0, whole)]},
                       {"id": "urn:t:para-2", "scientific_account": "urn:t:account-2", "publication": "urn:t:pub",
                        "text": text, "citations": [cite("urn:t:claim-2", whole + 1, len(text))]}],
        "was_generated_by_edges": [{"subject": f"urn:t:account-{n}", "predicate": "prov:wasGeneratedBy",
                                    "object": "urn:t:run"} for n in (1, 2)],
    }
    source, out = tmp_path / "doc.yaml", tmp_path / "located.yaml"
    source.write_text(yaml.safe_dump(document, sort_keys=False))
    r = subprocess.run([sys.executable, str(REPO_ROOT / "tools/locate_in_pdf.py"), str(source), str(pdf), "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "Spans located: 2 of 2" in r.stdout, r.stdout + r.stderr
    located = yaml.safe_load(out.read_text())
    assert len(located["value_locators"]) == 1
    locator = located["value_locators"][0]
    assert [p["value_locators"] for p in located["paragraphs"]] == [[locator["id"]], [locator["id"]]]
    assert sorted((x["start"], x["end"]) for x in locator["spans"]) == [(0, whole), (whole + 1, len(text))]
    assert all(x.get("regions") for x in locator["spans"])
    assert problems(located) == []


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


# ---- values in data files: a cell of a CSV, TSV or workbook, a line of a log (0.3.0-a1) ------------------------
sys.path.insert(0, str(REPO_ROOT / "tools"))
import locate_in_data as lid  # noqa: E402


def test_cell_and_line_addresses_convert_between_the_standards():
    """A1 'C12' is RFC 7111 'cell=12,3'; line 120 is RFC 5147 'line=119,120'."""
    for cell, rc in [("A1", (1, 1)), ("C12", (12, 3)), ("Z9", (9, 26)), ("AA10", (10, 27)), ("XFD1048576", (1048576, 16384))]:
        assert lid.a1_to_row_col(cell) == rc and lid.row_col_to_a1(*rc) == cell
    with pytest.raises(ValueError):
        lid.a1_to_row_col("c12")


def test_a_number_inside_a_formatted_cell_or_a_log_line_is_a_byte_span(tmp_path):
    table = tmp_path / "table2.csv"
    table.write_text('group,"HR (95% CI)"\r\nBlack,"1.62 (1.40-1.88)"\nSouth Asian,1.48\n')
    loc = lid.locate(table, cell="B2", part="1.62")
    assert loc["value_text"] == "1.62" and loc["selector"] == "cell=2,2" and loc["media_type"] == "text/csv"
    assert table.read_bytes()[loc["byte_start"]:loc["byte_start"] + loc["byte_length"]] == b"1.62"
    assert lid.check(loc, table) is None
    assert lid.locate(table, cell="B3")["value_text"] == "1.48"
    with pytest.raises(ValueError, match="occurs 3 times"):
        lid.locate(table, cell="B2", part="1.")
    log = tmp_path / "cox.log"
    log.write_text("stcox ...\n  global test |  chi2 = 0.05  Prob>chi2 = 0.83\n")
    loc = lid.locate(log, line=2, part="0.83")
    assert loc["selector"] == "line=1,2" and loc["media_type"] == "text/plain" and lid.check(loc, log) is None
    log.write_text("stcox ...\n  global test |  chi2 = 0.05  Prob>chi2 = 0.38\n")
    assert "hold '0.38'" in lid.check(loc, log)


def test_a_workbook_cell_is_located_by_sheet_and_cell(tmp_path, sv):
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "source_data.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Fig. 2b"
    sheet["C3"], sheet["D3"], sheet["E3"] = 0.888, "1.59 (1.53-1.65)", 42.0
    book.save(path)
    assert lid.locate(path, sheet="Fig. 2b", cell="C3") == {"value_text": "0.888", "sheet": "Fig. 2b", "cell": "C3"}
    assert lid.locate(path, sheet="Fig. 2b", cell="E3")["value_text"] == "42"
    part = lid.locate(path, sheet="Fig. 2b", cell="D3", part="1.53")
    assert part == {"value_text": "1.53", "sheet": "Fig. 2b", "cell": "D3", "text_start": 6, "text_end": 10}
    assert lid.check(part, path) is None
    record = {"id": "urn:t:loc", "file": "urn:t:file", **part}
    assert check_value_locator_problems(record) == []
    assert compute_id(record, "ValueLocator", sv) != compute_id({**record, "cell": "D4"}, "ValueLocator", sv)
    for change, message in [({"text_end": 11}, "text_end - text_start"), ({"byte_start": 1, "byte_length": 4}, "one of a byte span"),
                            ({"sheet": None}, "sheet and cell go together")]:
        broken = {k: v for k, v in {**record, **change}.items() if v is not None}
        assert any(message in m for m in check_value_locator_problems(broken)), (change, check_value_locator_problems(broken))


def check_value_locator_problems(record):
    from scientific_claims import check_value_locator
    return [m for _, m in check_value_locator(record["id"], record)]


def test_a_number_computed_from_cells_is_derived_and_checked(tmp_path):
    import locate_in_data as lid
    table = tmp_path / "counts.csv"
    table.write_text('group,n,total\na,10,"1,350"\nb,20,30\nc,,40\n')
    out = lid.derive(table, "SUM", ranges=["B2:B4"])
    assert out["result"] == 30 and out["ranges"] == [{"cell_range": "B2:B4", "value_count": 2, "selector": "cell=2,2-4,2", "media_type": "text/csv"}]
    pct = lid.derive(table, "PERCENTAGE", cells=["B2", "C2"])
    assert abs(pct["result"] - 100 * 10 / 1350) < 1e-12 and [i["value_text"] for i in pct["operands"]] == ["10", "1,350"]
    locators = {f"l{i}": {**loc, "file": "f"} for i, loc in enumerate(pct["operands"])}
    derivation = {"operation": "PERCENTAGE", "operands": list(locators), "result": pct["result"]}
    assert lid.check_derivation(derivation, locators, lambda f: table) == (pct["result"], None)
    block = {"operation": "SUM", "ranges": [{"file": "f", "cell_range": "B2:B4", "value_count": 3}]}
    assert "holds 2 values" in lid.check_derivation(block, {}, lambda f: table)[1]
    with pytest.raises(ValueError, match="exactly two"):
        lid.compute("RATIO", ["1", "2", "3"])


def test_a_derivation_operand_may_be_part_of_a_formatted_cell(tmp_path):
    table = tmp_path / "t.csv"
    table.write_text('a,b\nx,"1.59 (1.53-1.65)"\ny,"2.00 (1.9-2.1)"\n')
    out = lid.derive(table, "SUM", cells=["B2=1.59", "B3=2.00"])
    assert [o["value_text"] for o in out["operands"]] == ["1.59", "2.00"] and out["result"] == pytest.approx(3.59)


def test_a_range_of_a_tab_delimited_text_file_is_checked_with_its_delimiter(tmp_path):
    table = tmp_path / "snps.txt"
    table.write_text("snp\tp\nrs1\t0.1\nrs2\t0.2\nrs3\t0.3\n")
    out = lid.derive(table, "COUNT", ranges=["A2:A4"], delimiter="\t")
    assert out["ranges"][0]["media_type"] == "text/tab-separated-values" and out["result"] == 3
    derivation = {**out, "ranges": [{**out["ranges"][0], "file": "urn:t:f"}]}
    result, problem = lid.check_derivation(derivation, {}, lambda _: table)
    assert problem is None and result == 3


def test_a_derivation_may_be_computed_from_another_derivation(tmp_path):
    table = tmp_path / "t.csv"
    table.write_text("group,n\na,30\nb,10\nall,200\n")
    total = lid.derive(table, "SUM", cells=["B2", "B3"])
    share = lid.derive(table, "PERCENTAGE", cells=["derived:urn:t:sum=40", "B4"])
    assert share["operands"][0] == "urn:t:sum" and share["result"] == pytest.approx(20.0)
    locators = {}
    for i, loc in enumerate(total["operands"] + [share["operands"][1]]):
        locators[f"urn:t:l{i}"] = {**loc, "id": f"urn:t:l{i}", "file": "urn:t:f"}
    sum_record = {**total, "id": "urn:t:sum", "operands": ["urn:t:l0", "urn:t:l1"]}
    share_record = {**share, "id": "urn:t:pct", "operands": ["urn:t:sum", "urn:t:l2"]}
    derivations = {"urn:t:sum": sum_record, "urn:t:pct": share_record}
    result, problem = lid.check_derivation(share_record, locators, lambda _: table, derivations)
    assert problem is None and result == pytest.approx(20.0)
    looped = {**sum_record, "operands": ["urn:t:pct"]}
    result, problem = lid.check_derivation(share_record, locators, lambda _: table,
                                           {"urn:t:sum": looped, "urn:t:pct": share_record})
    assert result is None and "depends on this one" in problem
