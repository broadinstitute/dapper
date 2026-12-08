"""A manuscript read from its PDF (prepare_paper.py --manuscript, scripts/manuscript.py) is split into the same units
as a PubMed Central article, passes the checker, and is placed on that same PDF by tools/locate_in_pdf.py.

The fixture tests/fixtures/manuscript/draft.pdf is a working manuscript as authors write one (line numbers, double
spacing, front matter, numbered citations in brackets, a page number on each page, legends after the references),
built from draft.tex beside it. Its Results, Methods and legend paragraphs are the ones test_paper_skill.py encodes.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import REPO_ROOT
import test_paper_skill as paper_skill

SCRIPTS = REPO_ROOT / "skills" / "paper-to-scientific-accounts" / "scripts"
LOCATE = REPO_ROOT / "tools" / "locate_in_pdf.py"
DRAFT = REPO_ROOT / "tests" / "fixtures" / "manuscript" / "draft.pdf"
INTRODUCTION = ("Beta cells release insulin through regulated exocytosis of dense-core granules, a process that "
                "requires many proteins whose roles are still debated [1]. Gene X is expressed in beta cells and has "
                "been linked to granule trafficking in other secretory cells [2].")


def module(name: str):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def prepare(ws: Path, source: Path = DRAFT, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / "prepare_paper.py"), "--manuscript", str(source),
                           "--workspace", str(ws), "--authors", "A Someone; Other, B", "--year", "2026", *extra],
                          capture_output=True, text=True)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    ws = tmp_path_factory.mktemp("manuscript")
    done = prepare(ws)
    assert done.returncode == 0, done.stdout + done.stderr
    return ws, done.stdout


def units_of(ws: Path) -> dict[str, dict]:
    return {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}


def test_a_manuscript_is_split_into_the_units_of_an_article(prepared):
    ws, printed = prepared
    units = units_of(ws)
    assert [(u["id"], u["kind"]) for u in units.values()] == [
        ("abs-01", "abstract"), ("main-01", "main"), ("main-02", "main"), ("methods-01", "methods"),
        ("fig-01", "figure-legend")]
    assert units["main-01"]["text"] == INTRODUCTION
    assert units["main-02"]["text"] == paper_skill.RESULT
    assert units["methods-01"]["text"] == paper_skill.METHODS
    assert units["methods-01"]["section"] == "Methods > Insulin release"
    assert units["fig-01"]["text"] == paper_skill.LEGEND
    assert json.loads((ws / "paper" / "scope.json").read_text()) == list(units)
    # line numbers, page numbers and the front matter (authors, affiliations, keywords) are left out
    assert "line numbers" in printed and "Correspondence" not in (ws / "paper" / "units.json").read_text()


def test_its_citations_and_pointers_are_the_units_pointers(prepared):
    ws, _ = prepared
    units = units_of(ws)
    cited = [(p["pointer_kind"], p["exact_text"], p["target"]) for p in units["main-01"]["pointers"]]
    assert cited == [("REFERENCE", "1", "urn:paper:ref-r1"), ("REFERENCE", "2", "urn:paper:ref-r2")]
    figure = units["main-02"]["pointers"][0]
    assert (figure["pointer_kind"], figure["exact_text"], figure["locator"]) == ("FIGURE", "1a", "a")
    refs = json.loads((ws / "paper" / "references.json").read_text())
    assert refs["r2"]["doi"] == "10.1242/jcs.000000"
    assert refs["r1"]["citation"].startswith("Rorsman, P. & Ashcroft, F. M. Pancreatic beta-cell")


def test_its_fixed_records_cite_an_unpublished_manuscript_and_its_pdf(prepared):
    ws, printed = prepared
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    assert (meta["source"], meta["key"], meta["pmcid"], meta["doi"]) == ("manuscript", "draft", "", "")
    assert [(a["given_name"], a["family_name"]) for a in meta["authors"]] == [("A", "Someone"), ("B", "Other")]
    fixed = yaml.safe_load((ws / "paper" / "fixed_records.yaml").read_text())
    publication = fixed["publications"][0]
    assert publication["citation"] == "Someone et al. Gene X and insulin release. Unpublished manuscript (2026)."
    assert "doi" not in publication
    pdf = next(f for f in fixed["files"] if f["id"] == "urn:paper:file-pdf")
    assert pdf["sha256"] == hashlib.sha256(DRAFT.read_bytes()).hexdigest()
    assert pdf["filename"] == "sources/draft.pdf"
    assert fixed["has_file_edges"] == [{"subject": "urn:paper:publication", "predicate": "dapper:hasFile",
                                        "object": "urn:paper:file-pdf"}]
    assert {"subject": "urn:paper:activity-convert", "predicate": "prov:used",
            "object": "urn:paper:file-pdf"} in fixed["used_edges"]
    assert "keep its encoding private" in printed


def test_an_encoding_of_it_passes_the_checker_and_is_placed_on_its_pdf(prepared, tmp_path):
    ws = tmp_path / "ws"
    shutil.copytree(prepared[0], ws)
    files = paper_skill.encoding()
    files["main-02"] = files.pop("main-01")  # the Results paragraph follows the Introduction here
    files["main-02"]["paragraphs"][0]["location"] = "main-02"
    paper_skill.write(ws, files)
    (ws / "output" / "declined.json").write_text(json.dumps(
        [{"unit": u, "reason": "not part of this test", "attempted": False} for u in ("abs-01", "main-01")]))
    code, report, printed = paper_skill.check(ws)
    assert code == 0, printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    assert minted["account_collections"][0]["collection_key"] == "draft"

    pdf = ws / "sources" / "draft.pdf"
    located = ws / "output" / "located.yaml"
    done = subprocess.run([sys.executable, str(LOCATE), str(ws / "output" / "minted.yaml"), str(pdf), "--out",
                           str(located)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Sentences located: 6 of 6 (100%). Spans located: 6 of 6." in done.stdout
    verified = subprocess.run([sys.executable, str(LOCATE), "--verify", str(located), str(pdf)],
                              capture_output=True, text=True)
    assert verified.returncode == 0, verified.stdout + verified.stderr
    # the manuscript's own PDF File is the one the records are placed on: no second File for it
    doc = yaml.safe_load(located.read_text())
    pdfs = [f for f in doc["files"] if f.get("mime_type") == "application/pdf"]
    assert len(pdfs) == 1 and pdfs[0]["filename"] == "sources/draft.pdf"


def test_a_word_file_without_libreoffice_asks_for_the_pdf(tmp_path, monkeypatch):
    prepare_paper = module("prepare_paper")
    monkeypatch.setattr(prepare_paper, "soffice", lambda: None)
    pdf, how, why = prepare_paper.export_pdf(tmp_path / "draft.docx", tmp_path)
    assert pdf is None and how is None
    assert "Export it to PDF yourself" in why and "--manuscript" in why


def test_a_file_that_is_neither_pdf_nor_word_is_refused(tmp_path):
    other = tmp_path / "draft.txt"
    other.write_text("Not a manuscript.")
    done = prepare(tmp_path / "ws", other)
    assert done.returncode == 2 and "give the manuscript as a PDF" in done.stderr


def test_authors_are_read_in_either_order():
    prepare_paper = module("prepare_paper")
    assert [(a["given_name"], a["family_name"]) for a in prepare_paper.parse_authors(
        "Alan M. Turing; van Eif, Vincent W. W.; Lovelace, Ada")] == [
        ("Alan M.", "Turing"), ("Vincent W. W.", "van Eif"), ("Ada", "Lovelace")]


def test_a_page_in_two_columns_is_refused():
    manuscript = module("manuscript")
    info = {"body_size": 9.0, "pages": [{"width": 600.0, "height": 800.0}]}

    def line(x0: float, top: float) -> dict:
        return {"page": 1, "size": 9.0, "x0": x0, "x1": x0 + 250, "top": top, "words": [{}] * 8}

    two = [line(x, 50 + 11 * i) for i in range(40) for x in (50, 310)]
    assert manuscript.columns(two, info) == 2
    one = [dict(line(50, 50 + 11 * i), x1=550) for i in range(80)]
    assert manuscript.columns(one, info) == 1


@pytest.mark.parametrize("left, right, vocab, breaks, kept", [
    ("archipela", "gos", set(), True, False),           # a word LaTeX broke
    ("re", "configuration", {"configuration"}, False, True),
    ("SHOX2", "associated", set(), True, True),         # the hyphen of a name
    ("fore", "and", set(), True, True),                 # "fore- and hindlimb"
    ("Cohesin", "mediated", set(), False, True),        # Word does not hyphenate: a line-end hyphen is the text's
    ("devel", "oped", {"developed"}, False, False),     # unless the joined word is in the text
])
def test_a_line_end_hyphen_is_kept_only_when_it_is_the_texts(left, right, vocab, breaks, kept):
    manuscript = module("manuscript")
    assert manuscript.line_end_hyphen(left, right, vocab, breaks) is kept


def test_the_locator_reads_past_line_numbers():
    locate = importlib.util.spec_from_file_location("locate_in_pdf", LOCATE)
    loaded = importlib.util.module_from_spec(locate)
    locate.loader.exec_module(loaded)
    layer = loaded.Layer(DRAFT)
    # each paragraph runs over two numbered lines; the numbers in the margin do not interrupt it
    for text in (INTRODUCTION, paper_skill.RESULT, paper_skill.METHODS):
        assert loaded.norm(text) in layer.text
