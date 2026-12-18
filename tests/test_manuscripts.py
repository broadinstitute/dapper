"""A manuscript read from its PDF (prepare_paper.py --manuscript, scripts/manuscript.py) is split into the same units
as a PubMed Central article, passes the checker, and is placed on that same PDF by tools/locate_in_pdf.py.

The fixture tests/fixtures/manuscript/draft.pdf is a working manuscript as authors write one (line numbers, double
spacing, front matter, numbered citations in brackets, a page number on each page, legends after the references),
built from draft.tex beside it. Its Results, Methods and legend paragraphs are the ones test_paper_skill.py encodes.
typeset.pdf is a paper as a journal sets it (two columns, a running header and footer, a figure inside a column, a
paragraph running over a page); fragments.pdf holds no prose at all, so its reading is refused unless --relaxed.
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
TYPESET = REPO_ROOT / "tests" / "fixtures" / "manuscript" / "typeset.pdf"
FRAGMENTS = REPO_ROOT / "tests" / "fixtures" / "manuscript" / "fragments.pdf"
TYPESET_ABSTRACT = (
    "Zebrafish regrow an amputated fin within two weeks, rebuilding bone, skin and blood vessels from a mass of dividing "
    "cells called the blastema. Which genes start this process is still unclear. Here we removed gene Y from the "
    "zebrafish genome and measured how far the fin grew back after amputation. Fish without gene Y regrew less than "
    "half of the fin, and their blastema held fewer dividing cells. Gene Y is therefore needed for fin regrowth, and "
    "it acts early, while the blastema forms.")
DISCUSSION = (  # runs from the foot of page 1 to the top of page 2, past the footer and the running header
    "Our results show that gene Y is needed for zebrafish fin regrowth, that it acts by raising cell division in the "
    "blastema, and that it is needed only in the first days after amputation. A gene made in the skin thus sets how "
    "much tissue grows beneath it. How the protein reaches the blastema cells, and which receptor they use to sense "
    "it, remain to be found [4].")
TYPESET_LEGEND = ("Fin regrowth needs gene Y. a, Length of the regrown tail fin after amputation in fish with gene Y "
                  "(control) and without it. Each line joins the means of twelve fish.")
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
    assert "NOT FOR PUBLIC RELEASE: this is an unpublished manuscript" in printed and meta["sharing"] == "local"
    # The notice limits public release only: it must not tell an agent to keep the files from the user's own group.
    assert "a project they share with collaborators" in printed and "keep the encoding private" not in printed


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
    assert report["summary"]["sharing"] == "local" and "NOT FOR PUBLIC RELEASE" in printed  # the checker repeats it
    assert "shared with their collaborators" in printed and "do not deposit, push, upload or share it" not in printed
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


@pytest.fixture(scope="module")
def typeset(tmp_path_factory):
    ws = tmp_path_factory.mktemp("typeset")
    done = prepare(ws, TYPESET)
    assert done.returncode == 0, done.stdout + done.stderr
    return ws, done.stdout


def test_a_paper_set_in_two_columns_is_read_like_an_article(typeset):
    ws, printed = typeset
    units = units_of(ws)
    assert [(u["id"], u["kind"]) for u in units.values()] == [
        ("abs-01", "abstract"), *[(f"main-0{i}", "main") for i in range(1, 7)], ("methods-01", "methods"),
        ("methods-02", "methods"), ("fig-01", "figure-legend")]
    assert units["abs-01"]["text"] == TYPESET_ABSTRACT  # set full width above the columns, with no heading
    assert units["main-06"]["text"] == DISCUSSION
    assert units["main-06"]["section"] == "Discussion"
    assert units["main-04"]["section"] == "Results > The blastema holds fewer dividing cells"
    assert units["fig-01"]["text"] == TYPESET_LEGEND  # its axis labels and tick numbers are left out
    text = (ws / "paper" / "units.json").read_text()
    for furniture in ("Journal of Examples", "Received", "Article", "licensed under", "Days after amputation"):
        assert furniture not in text
    references = json.loads((ws / "paper" / "references.json").read_text())
    assert [r["label"] for r in references.values()] == ["1", "2", "3", "4"]
    assert references["r2"]["citation"].startswith("B. Pfefferli and A. Jazwinska, The art of fin regeneration")
    reading = json.loads((ws / "paper" / "reading.json").read_text())
    assert (reading["columns"], reading["in_doubt"], reading["mode"]) == (2, 0, "default")
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    # It states a CC BY licence but has no DOI: an unpublished paper stays its authors', whatever it says.
    assert meta["licence"] == "" and meta["sharing"] == "local" and "NOT FOR PUBLIC RELEASE" in printed


def test_the_locator_places_every_unit_of_a_two_column_paper(typeset):
    ws, _ = typeset
    spec = importlib.util.spec_from_file_location("locate_in_pdf", LOCATE)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    layer = loaded.Layer(TYPESET)
    for unit in units_of(ws).values():
        assert loaded.norm(unit["text"]) in layer.text, unit["id"]


def test_a_reading_with_no_prose_is_refused_unless_relaxed(tmp_path):
    refused = prepare(tmp_path / "ws", FRAGMENTS)
    assert refused.returncode == 5 and "Rerun with --relaxed" in refused.stderr
    assert not (tmp_path / "ws" / "paper" / "units.json").exists()
    reading = json.loads((tmp_path / "ws" / "paper" / "reading.json").read_text())
    assert reading["doubts"][0]["why"][-1] == "reads like a figure's or table's lettering"

    relaxed = prepare(tmp_path / "ws", FRAGMENTS, "--relaxed")
    assert relaxed.returncode == 0, relaxed.stdout + relaxed.stderr
    assert "WARNING (relaxed)" in relaxed.stdout
    meta = json.loads((tmp_path / "ws" / "paper" / "meta.json").read_text())
    assert meta["reading"] == "relaxed" and meta["command"].endswith("--relaxed")


def test_relaxed_tries_libreoffice_on_any_file_type(tmp_path):
    other = tmp_path / "draft.txt"
    other.write_text("Not a manuscript.")
    done = prepare(tmp_path / "ws", other, "--relaxed")
    assert "give the manuscript as a PDF" not in done.stderr
    if module("prepare_paper").soffice() is None:
        assert done.returncode == 4 and "LibreOffice is not installed" in done.stderr


def test_doubtful_units_are_named():
    prepare_paper = module("prepare_paper")
    units = [{"id": "main-01", "kind": "main", "text": DISCUSSION},
             {"id": "main-02", "kind": "main", "text": "with the gene removed, the fin regrew to half its length, and"},
             {"id": "main-03", "kind": "main", "text": "Control Tail 0.0 2.1 4.2 No gene Y Tail 0.0 0.9 1.8"},
             {"id": "methods-01", "kind": "methods", "text": (
                 "Mice of the GDΔ (strain: mixed FVB/C57BL/6NCrl) and LHBΔ (strain: C57BL/6NCrl) lines were housed at "
                 "LBNL. Stable lines (strain: CD-1) were housed at UC Davis.")}]
    assert [(d["unit"], d["why"]) for d in prepare_paper.doubts_of(units)] == [
        ("main-02", ["starts mid-sentence", "stops mid-sentence"]),
        ("main-03", ["reads like a figure's or table's lettering"])]  # "1.8" could be a sentence and citations


def test_the_pdf_tells_its_doi_and_licence():
    manuscript = module("manuscript")

    def line(page: int, text: str) -> dict:
        words = [{"text": w, "x0": 10.0 * i, "x1": 10.0 * i + 8} for i, w in enumerate(text.split())]
        return {"page": page, "size": 9.0, "words": words}

    lines = [line(1, "Article https://doi.org/10.1038/s41467-024-53009-7"), line(1, "Received: 1 May 2024"),
             line(9, "Open Access This article is licensed under a Creative Commons Attribution 4.0 International "
                     "License, which permits use")]
    assert manuscript.published(lines) == {"doi": "10.1038/s41467-024-53009-7", "licence": "CC BY 4.0"}
    lines[-1] = line(9, "This work is licensed under CC BY-NC-ND 4.0.")
    assert manuscript.published(lines)["licence"] == "CC BY-NC-ND 4.0"
    assert manuscript.published([line(1, "A draft, not yet submitted.")]) == {"doi": "", "licence": ""}
    # a data set's licence is not the paper's
    data = [line(1, "A draft."), line(5, "The fin images are available from Zenodo under CC BY 4.0.")]
    assert manuscript.published(data)["licence"] == ""


def test_a_doi_on_the_first_page_is_the_papers_only_if_its_title_matches():
    prepare_paper = module("prepare_paper")
    assert prepare_paper.same_title("Fin regrowth in zebrafish needs gene Y", "Fin regrowth in zebrafish needs gene Y.")
    assert not prepare_paper.same_title("A census of zebrafish fin images", "Fin regrowth in zebrafish needs gene Y")
    assert prepare_paper.same_title("Highly accurate protein structure prediction with AlphaFold",
                                    "Highlyaccurateproteinstructureprediction")  # read from the PDF: one line, no spaces


PUBMED_XML = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><Article>
<Journal><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue><Title>Nature genetics</Title></Journal>
<ArticleTitle>Inducing CAG contractions is disease modifying.</ArticleTitle>
<AuthorList><Author><LastName>Gall-Duncan</LastName><ForeName>Terence</ForeName></Author>
<Author><CollectiveName>The Example Consortium</CollectiveName></Author></AuthorList></Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pubmed">43149787</ArticleId>
<ArticleId IdType="doi">10.1038/s41588-026-02870-x</ArticleId></ArticleIdList></PubmedData></PubmedArticle>
</PubmedArticleSet>"""
CROSSREF_JSON = json.dumps({"message": {
    "DOI": "10.1038/s41588-026-02870-x", "title": ["Inducing CAG contractions <i>in vivo</i>"],
    "container-title": ["Nature Genetics"], "issued": {"date-parts": [[2026, 12, 7]]},
    "author": [{"given": "Terence", "family": "Gall-Duncan", "ORCID": "https://orcid.org/0000-0002-1825-0097"}],
    "license": [{"URL": "https://creativecommons.org/licenses/by/4.0"}]}}).encode()


def test_a_published_papers_details_come_from_pubmed_and_crossref(monkeypatch):
    prepare_paper = module("prepare_paper")
    asked = []

    def fetch(url: str) -> bytes | None:
        asked.append(url)
        return PUBMED_XML if "efetch" in url else CROSSREF_JSON if "crossref" in url else None

    monkeypatch.setattr(prepare_paper, "fetch", fetch)
    record = prepare_paper.published_record("43149787", "")
    assert (record["title"], record["journal"], record["year"], record["doi"], record["from"]) == (
        "Inducing CAG contractions is disease modifying", "Nature genetics", "2026", "10.1038/s41588-026-02870-x",
        "PubMed")
    assert record["authors"][0]["family_name"] == "Gall-Duncan" and record["authors"][1] == {
        "collab": "The Example Consortium"}
    assert record["licence"] == "https://creativecommons.org/licenses/by/4.0"  # PubMed has none: Crossref's
    asked.clear()
    record = prepare_paper.published_record("", "10.1038/s41588-026-02870-x")  # a DOI alone: Crossref
    assert record["title"] == "Inducing CAG contractions in vivo"
    assert record["authors"][0]["orcid"] == "0000-0002-1825-0097"
    assert any("esearch" in url for url in asked)  # PubMed was asked for the DOI's PMID (and had none)


def test_a_published_paper_is_cited_by_its_doi(typeset):
    ws, _ = typeset
    prepare_paper = module("prepare_paper")
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    meta.update({"doi": "10.5555/example", "pmid": "123", "journal": "Journal of Examples"})
    records = prepare_paper.manuscript_records(meta, ws, ws / "sources" / "typeset.pdf",
                                               ws / "sources" / "typeset.xml", None, None, "2026-12-08T00:00:00Z",
                                               {}, {})
    publication = records["publications"][0]
    assert publication["citation"] == ("Someone et al. Fin regrowth in zebrafish needs gene Y. Journal of Examples "
                                       "(2026). https://doi.org/10.5555/example")
    assert (publication["doi"], publication["pmid"]) == ("doi:10.5555/example", "123")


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


def test_a_paper_without_an_open_licence_is_prepared_to_keep_locally(typeset, tmp_path):
    """A licence is never a reason to stop: a PubMed Central article that is not CC BY is prepared, and marked and
    announced as not for public release (its encoding quotes the paper). The notice leaves the user free to keep it
    where they work and share it with collaborators."""
    ws = tmp_path / "ws"
    (ws / "sources").mkdir(parents=True)
    shutil.copy(typeset[0] / "sources" / "typeset.xml", ws / "sources" / "PMC0000002.xml")  # no licence in it
    done = subprocess.run([sys.executable, str(SCRIPTS / "prepare_paper.py"), "PMC0000002", "--workspace", str(ws)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "NOT FOR PUBLIC RELEASE: this paper is not openly licensed (licence: none found)" in done.stdout
    assert "do not release it publicly" in done.stdout
    assert "private repository you share with collaborators" in done.stdout
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    assert (meta["source"], meta["sharing"]) == ("pmc", "local")
    assert units_of(ws)["main-06"]["text"] == DISCUSSION


def test_a_manuscript_prepared_before_sharing_was_recorded_stays_local(prepared, tmp_path):
    """A 0.3.2 workspace has no "sharing" in meta.json; a manuscript then was always unpublished."""
    ws = tmp_path / "ws"
    shutil.copytree(prepared[0], ws)
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    del meta["sharing"]
    (ws / "paper" / "meta.json").write_text(json.dumps(meta))
    _, report, printed = paper_skill.check(ws)
    assert report["summary"]["sharing"] == "local" and "NOT FOR PUBLIC RELEASE" in printed


def test_a_newer_release_is_announced(monkeypatch):
    prepare_paper = module("prepare_paper")
    tags = "\n".join(f"abc\trefs/tags/{t}" for t in ("0.2.1-a1", "0.3.0-a1", "0.3.2", "0.3.10", "0.4.0-a1"))
    monkeypatch.delenv("DAPPER_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(prepare_paper.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=tags, stderr=""))
    assert prepare_paper.newer_release("0.3.3") == "0.3.10"  # by number, not by text; pre-releases skipped
    assert prepare_paper.newer_release("0.3.10") == ""
    monkeypatch.setenv("DAPPER_NO_UPDATE_CHECK", "1")
    assert prepare_paper.newer_release("0.3.3") == ""

    def offline(*a, **k):
        raise subprocess.TimeoutExpired("git", 8)
    monkeypatch.delenv("DAPPER_NO_UPDATE_CHECK")
    monkeypatch.setattr(prepare_paper.subprocess, "run", offline)
    assert prepare_paper.newer_release("0.3.3") == ""  # no network: no notice, and no failure


def test_a_workspace_from_an_older_release_is_noted(prepared, tmp_path):
    ws = tmp_path / "ws"
    shutil.copytree(prepared[0], ws)
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    assert meta["dapper_version"] == yaml.safe_load((REPO_ROOT / "schema" / "dapper.yaml").read_text())["version"]
    meta["dapper_version"] = "0.3.1"
    (ws / "paper" / "meta.json").write_text(json.dumps(meta))
    _, _, printed = paper_skill.check(ws)
    assert "prepared with DAPPER 0.3.1" in printed and "Do not prepare the paper again" in printed


def test_a_reference_list_set_in_two_columns_keeps_the_entries_of_both():
    """Entries of the right-hand column start at that column's edge, not at the list's leftmost one; measured
    against the leftmost, they would all be read as the tail of the left column's last entry."""
    manuscript = module("manuscript")

    def line(text: str, x0: float, top: float) -> dict:
        words, x = [], x0
        for token in text.split():
            words.append({"text": token, "x0": x, "x1": x + 5 * len(token), "sup": False})
            x += 5 * len(token) + 3
        return {"words": words, "x0": x0, "x1": x, "top": top, "size": 8, "page": 9, "column": "full"}

    def entry(n: int, x0: float, top: float) -> list[dict]:
        return [line(f"{n}. Author{n}, A. B. et al. A study of thing {n}. J. Exampl.", x0, top),
                line(f"{n + 10}, 100–{n + 110} (2020).", x0 + 17, top + 10)]   # a turned line that starts with a number

    left = [l for n in range(1, 7) for l in entry(n, 40, 100 + 20 * n)]
    right = [l for n in range(7, 13) for l in entry(n, 306, 100 + 20 * (n - 6))]
    references = manuscript.references_from([{"lines": left}, {"lines": right}], set())
    assert [r["label"] for r in references] == [str(n) for n in range(1, 13)]
    assert references[5]["citation"].endswith("16, 100–116 (2020).")
    assert references[6]["citation"].startswith("Author7, A. B. et al.")
