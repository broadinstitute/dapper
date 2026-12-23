"""The paper-encoding skill's checker (skills/paper-to-scientific-accounts/scripts/check_paper.py).

A three-unit paper made here (a result, the methods paragraph behind it, and the figure legend), encoded the way
the skill says: a REPORT account with the result Claim, a PROCEDURE account describing the Activity by its
steps, each step quoted from the paragraph, and a DISPLAY account for the legend. The checker must accept it,
supply what it supplies, and refuse the faults the skill warns about.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import REPO_ROOT

CHECK = REPO_ROOT / "skills" / "paper-to-scientific-accounts" / "scripts" / "check_paper.py"
RESULT = ("Silenced cells released about 40% less insulin than control cells (Fig. 1a). "
          "Gene X may therefore act in the secretory pathway.")
METHODS = ("Beta cells were transfected with a short interfering RNA against Gene X. "
           "Insulin in the supernatant was measured by ELISA.")
LEGEND = "Gene X silencing lowers insulin release. a, Insulin released by control and silenced cells."


def paper(ws: Path) -> None:
    """What prepare_paper.py would write for the three units."""
    (ws / "paper").mkdir(parents=True)
    (ws / "output" / "units").mkdir(parents=True)
    at = RESULT.index("1a")
    units = [
        {"id": "main-01", "order": 1, "kind": "main", "section": "Results", "text": RESULT, "text_readable": RESULT,
         "pointers": [{"pointer_kind": "FIGURE", "start": at, "end": at + 2, "exact_text": "1a",
                       "target": "urn:paper:item-Fig1", "locator": "a"}]},
        {"id": "methods-01", "order": 2, "kind": "methods", "section": "Methods > Insulin release", "text": METHODS,
         "text_readable": METHODS, "pointers": []},
        {"id": "fig-01", "order": 3, "kind": "figure-legend", "section": "Results", "label": "Fig. 1",
         "text": LEGEND, "text_readable": LEGEND, "pointers": [], "item": "urn:paper:item-Fig1"},
    ]
    (ws / "paper" / "units.json").write_text(json.dumps(units))
    (ws / "paper" / "scope.json").write_text(json.dumps([u["id"] for u in units]))
    (ws / "paper" / "references.json").write_text("{}")
    (ws / "paper" / "meta.json").write_text(json.dumps({"pmcid": "PMC0000001", "pmid": "1", "doi": "10.0000/test",
                                                        "title": "Gene X and insulin release"}))
    fixed = {
        "publications": [{"id": "urn:paper:publication", "name": "Gene X and insulin release",
                          "title": "Gene X and insulin release", "citation": "Someone et al. Gene X and insulin release.",
                          "doi": "doi:10.0000/test", "pmid": "1"}],
        "persons": [{"id": "urn:paper:author-01", "name": "A Someone", "given_name": "A", "family_name": "Someone"}],
        "files": [{"id": "urn:paper:file-xml", "filename": "sources/PMC0000001.xml", "mime_type": "application/xml",
                   "description": "The full text, as fetched.", "sha256": "0" * 64, "size_in_bytes": 1},
                  {"id": "urn:paper:item-Fig1", "name": "Fig. 1", "filename": "fig1.jpg",
                   "description": "Fig. 1 of the article."}],
        "activities": [{"id": "urn:paper:activity-fetch", "name": "Fetch the full text", "command": "curl -o x y"},
                       {"id": "urn:paper:activity-authoring", "name": "Research and authoring of the article",
                        "activity_type": "publication_authoring", "description": "The research and its writing."},
                       {"id": "urn:paper:activity-extraction", "name": "Extraction of the article",
                        "activity_type": "literature_extraction", "description": "An agent encoded the article."}],
        "was_generated_by_edges": [{"subject": "urn:paper:file-xml", "predicate": "prov:wasGeneratedBy",
                                    "object": "urn:paper:activity-fetch"}],
        "used_edges": [{"subject": "urn:paper:activity-extraction", "predicate": "prov:used", "object": "urn:paper:file-xml"}],
    }
    (ws / "paper" / "fixed_records.yaml").write_text(yaml.safe_dump(fixed, sort_keys=False))


def encoding() -> dict[str, dict]:
    """The encoder's files, as the skill asks for them."""
    return {
        "shared": {"activities": [{
            "id": "urn:draft:act-assay", "name": "Gene X silencing and insulin release assay",
            "steps": [
                {"technique": "OBI:0001152", "participants": [
                    {"participation": "HAS_INPUT", "entity": "CL:0000169"},
                    {"participation": "HAS_INPUT", "entity_label": "short interfering RNA against Gene X", "role": "OBI:0000847"}]},
                {"technique": "OBI:0000661", "participants": [
                    {"participation": "HAS_INPUT", "entity": "CHEBI:145810", "role": "OBI:0000067"}]}]}]},
        "main-01": {
            "propositions": [{"id": "urn:draft:prop-1", "statement": "Cultured beta cells in which Gene X was silenced "
                              "released about 40% less insulin than control cells.", "proposition_kind": "RESULT"},
                             {"id": "urn:draft:prop-2", "statement": "Gene X acts in the secretory pathway of beta cells.",
                              "proposition_kind": "BIOLOGICAL_INTERPRETATION"}],
            "claim_scores": [{"id": "urn:draft:score-1", "score_kind": "MEASUREMENT", "value": 40, "unit": "%",
                              "value_qualifier": "APPROXIMATELY", "metric": "reduction in insulin release",
                              "interpretation": "Insulin released by silenced cells relative to control cells."}],
            "claims": [{"id": "urn:draft:claim-1", "proposition": "urn:draft:prop-1", "assertion_strength": "ASSERTED",
                        "has_score": ["urn:draft:score-1"], "was_generated_by": "urn:draft:act-assay"},
                       # the authors' inference: generated by their research and writing, the checker's default
                       {"id": "urn:draft:claim-2", "proposition": "urn:draft:prop-2", "assertion_strength": "SUGGESTED",
                        "has_evidence": ["urn:draft:ev-1"]}],
            "evidence_items": [{"id": "urn:draft:ev-1", "source_claims": ["urn:draft:claim-1"],
                                "target_proposition": "urn:draft:prop-2", "direction": "SUPPORTS",
                                "explanation": "The article infers a secretory role from the reduced release.",
                                "context": "Inference from one perturbation readout in cell culture."}],
            "scientific_accounts": [{"id": "urn:draft:account-main-01", "account_kind": "REPORT",
                                     "context": "Gene X was silenced in beta cells and insulin release compared.",
                                     "component_claims": ["urn:draft:claim-1", "urn:draft:claim-2"]}],
            "paragraphs": [{"id": "urn:draft:para-main-01", "location": "main-01",
                            "scientific_account": "urn:draft:account-main-01",
                            "citations": [{"target_id": "urn:draft:claim-1", "exact_text": RESULT.split(". Gene")[0]},
                                          {"target_id": "urn:draft:claim-2",
                                           "exact_text": "Gene X may therefore act in the secretory pathway."}]}]},
        "methods-01": {
            "scientific_accounts": [{"id": "urn:draft:account-methods-01", "account_kind": "PROCEDURE",
                                     "describes": ["urn:draft:act-assay"]}],
            "paragraphs": [{"id": "urn:draft:para-methods-01", "location": "methods-01",
                            "scientific_account": "urn:draft:account-methods-01",
                            "step_spans": [
                                {"activity": "urn:draft:act-assay", "step": 1,
                                 "exact_text": "Beta cells were transfected with a short interfering RNA against Gene X."},
                                {"activity": "urn:draft:act-assay", "step": 2,
                                 "exact_text": "Insulin in the supernatant was measured by ELISA."}]}]},
        "fig-01": {
            "scientific_accounts": [{"id": "urn:draft:account-fig-01", "account_kind": "DISPLAY",
                                     "context": "Insulin released by control and silenced cells, per culture."}],
            "paragraphs": [{"id": "urn:draft:para-fig-01", "location": "fig-01",
                            "scientific_account": "urn:draft:account-fig-01",
                            "citations": [{"target_id": "urn:draft:claim-1",
                                           "exact_text": "Gene X silencing lowers insulin release."}]}]},
    }


def write(ws: Path, files: dict[str, dict]) -> None:
    for name, content in files.items():
        path = ws / "output" / ("shared.yaml" if name == "shared" else f"units/{name}.yaml")
        path.write_text(yaml.safe_dump(content, sort_keys=False))


def check(ws: Path) -> tuple[int, dict, str]:
    r = subprocess.run([sys.executable, str(CHECK), "--workspace", str(ws), "--offline"], capture_output=True, text=True)
    report = json.loads((ws / "output" / "check.json").read_text()) if (ws / "output" / "check.json").exists() else {}
    return r.returncode, report, r.stdout + r.stderr


@pytest.fixture(scope="module")
def checked(tmp_path_factory):
    ws = tmp_path_factory.mktemp("paper")
    paper(ws)
    write(ws, encoding())
    code, report, printed = check(ws)
    return ws, code, report, printed


def test_an_encoding_written_as_the_skill_says_passes(checked):
    ws, code, report, printed = checked
    errors = [f for f in report.get("findings", []) if f["severity"] == "error"]
    assert code == 0 and not errors, printed
    assert report["summary"]["coverage"] == {"encoded": 3, "declined": 0, "missing": 0}


def test_the_checker_supplies_step_pointers_and_what_a_legend_describes(checked):
    ws = checked[0]
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    by_kind = {a["account_kind"]: a for a in minted["scientific_accounts"]}
    activity = next(a for a in minted["activities"] if a.get("steps"))
    assert by_kind["PROCEDURE"]["describes"] == [activity["id"]]
    figure = next(f for f in minted["files"] if f.get("name") == "Fig. 1")
    assert by_kind["DISPLAY"]["describes"] == [figure["id"]], "the legend's account describes its figure"
    methods = next(p for p in minted["paragraphs"] if p["location"].startswith("methods-01"))
    steps = [x for x in methods["pointers"] if x["pointer_kind"] == "STEP"]
    assert [(x["target"], x["locator"]) for x in steps] == [(activity["id"], "1"), (activity["id"], "2")]
    assert methods["text"][steps[1]["start"]:steps[1]["end"]] == "Insulin in the supernatant was measured by ELISA."
    assert "step_spans" not in methods, "an encoder-only key does not reach the document"
    claim = next(c for c in minted["claims"] if c.get("has_score"))
    assert claim["was_generated_by"] == activity["id"] and claim["source_locator"] == "Fig. 1a"
    metrics = json.loads((ws / "output" / "metrics.json").read_text())
    assert metrics["accounts_by_kind"] == {"DISPLAY": 1, "PROCEDURE": 1, "REPORT": 1}
    assert metrics["procedures"]["steps"] == 2 and metrics["procedures"]["step_pointers"] == 2
    assert metrics["procedures"]["participants_with_identifier"] == 2


def test_the_faults_the_skill_warns_about_are_reported(checked, tmp_path):
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    files = encoding()
    del files["main-01"]["scientific_accounts"][0]["account_kind"]                    # no kind
    files["methods-01"]["paragraphs"][0]["step_spans"][1]["exact_text"] = "measured by mass spectrometry"
    files["fig-01"]["scientific_accounts"][0]["account_kind"] = "REPORT"               # a legend that argues
    files["fig-01"]["scientific_accounts"][0]["component_claims"] = ["urn:draft:claim-1"]
    write(ws, files)
    code, report, printed = check(ws)
    messages = [(f["severity"], f["check"], f["message"]) for f in report["findings"]]
    assert code == 1
    assert any(s == "error" and c == "kind" and "account_kind is required" in m and "REPORT" in m for s, c, m in messages), printed
    assert any(s == "error" and c == "anchor" and "must occur exactly once" in m for s, c, m in messages), printed
    assert any(s == "warning" and c == "anchor" and "step(s) 2" in m for s, c, m in messages), printed
    assert any(s == "warning" and c == "kind" and "which is a DISPLAY account" in m for s, c, m in messages), printed


# ---- tracing numbers and panels back to data ------------------------------------------------------------------
def test_the_checker_lists_what_a_trace_accounts_for(checked):
    skeleton = json.loads((checked[0] / "output" / "provenance.skeleton.json").read_text())
    assert [(x["item"], x["kind"]) for x in skeleton] == [("score:urn:draft:score-1", "number"), ("panel:Fig. 1a", "panel"),
                                                          ("display:urn:paper:item-Fig1", "display")]
    assert skeleton[0]["value"] == 40 and skeleton[1]["claims"] == ["urn:draft:claim-1"]


def test_a_trace_is_checked_against_the_files_and_scored_by_level(checked, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    (ws / "sources").mkdir()
    write(ws, encoding())
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Fig. 1a"
    sheet["A1"], sheet["B1"], sheet["A2"], sheet["B2"] = "condition", "reduction (%)", "silenced", 39.6
    book.save(ws / "sources" / "source_data.xlsx")
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump({
        "datasets": [{"id": "urn:draft:ds-rnaseq", "name": "Insulin assay data", "alternate_identifier": ["GEO:GSE000001"],
                      "identifier_type": "accession", "access_level": "public", "was_generated_by": "urn:draft:act-assay"}],
        "files": [{"id": "urn:draft:file-source", "name": "Source data Fig. 1", "filename": "source_data.xlsx"}],
        "value_locators": [{"id": "urn:draft:loc-1", "file": "urn:draft:file-source", "sheet": "Fig. 1a", "cell": "B2",
                            "value_text": "39.6"}]}))
    ledger = [
        {"item": "score:urn:draft:score-1",
         "value_source": {"path": "sources/source_data.xlsx", "locator": "urn:draft:loc-1"}},
        {"item": "panel:Fig. 1a", "data": [{"record": "urn:draft:ds-rnaseq"}],
         "workflow": {"activity": "urn:draft:act-assay"}},
    ]
    (ws / "output" / "provenance.json").write_text(json.dumps(ledger))
    code, report, printed = check(ws)
    assert code == 0, printed
    trace = json.loads((ws / "output" / "metrics.json").read_text())["provenance"]
    assert trace["by_kind"]["number"] == {"items": 1, "not_attempted": 0, "L0": 0, "L1": 0, "L2": 0, "L3": 1}
    assert trace["by_kind"]["panel"]["L2"] == 1, "open data and the quoted procedure: reconstructible, not read"
    assert trace["level_3_read_by"]["workbook cell"] == 1

    sheet["B2"] = 12.0                                  # the cell the trace names does not hold the number
    book.save(ws / "sources" / "source_data.xlsx")
    ledger.append({"item": "panel:Fig. 9z", "untraceable_reason": "x"})
    ledger[1] = {"item": "panel:Fig. 1a"}               # nothing traced and no reason given
    (ws / "output" / "provenance.json").write_text(json.dumps(ledger))
    code, report, printed = check(ws)
    messages = [f["message"] for f in report["findings"] if f["check"] == "provenance"]
    assert code == 1
    assert any("Fig. 1a!B2 holds '12'" in m for m in messages), printed
    assert any("not in provenance.skeleton.json" in m for m in messages), printed
    assert any("needs `untraceable_reason`" in m for m in messages), printed


def test_a_panel_record_and_a_score_without_a_value_are_traced(checked, tmp_path):
    """A Claim derived from a Panel is traced as that panel; a result reported only as a P value is a score with no
    value, and the P value read from a line of a log by a byte span takes it to level 3."""
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    (ws / "sources").mkdir()
    files = encoding()
    files["shared"]["panels"] = [{"id": "urn:draft:panel-1b", "part_of": "urn:paper:item-Fig1", "panel_label": "b",
                                  "description": "Insulin released per culture, control against silenced."}]
    unit = files["main-01"]
    unit["claim_scores"].append({"id": "urn:draft:score-2", "p_value": 0.83, "statistical_test": "test of the "
                                 "proportional-hazards assumption", "interpretation": "Whether the hazards of the two "
                                 "groups were proportional."})
    unit["claims"][0]["has_score"].append("urn:draft:score-2")
    unit["claims"][0]["was_derived_from"] = ["urn:draft:panel-1b"]
    write(ws, files)
    log = "Test of proportional-hazards assumption\n  global test   chi2 = 0.05   Prob>chi2 = 0.83\n"
    (ws / "sources" / "model.log").write_text(log)
    start = log.encode().index(b"0.83")
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump({
        "files": [{"id": "urn:draft:file-log", "name": "Model log", "filename": "model.log"}],
        "value_locators": [{"id": "urn:draft:loc-p", "file": "urn:draft:file-log", "byte_start": start, "byte_length": 4,
                            "value_text": "0.83", "selector": "line=1,2", "media_type": "text/plain"}]}))
    (ws / "sources" / "figure1.csv").write_text("culture,insulin\ncontrol,10.2\nsilenced,6.1\n")
    (ws / "output" / "provenance.json").write_text(json.dumps([
        {"item": "score:urn:draft:score-2", "value_source": {"path": "sources/model.log", "locator": "urn:draft:loc-p"}},
        {"item": "panel:urn:draft:panel-1b", "value_source": {"path": "sources/figure1.csv", "file_record": "urn:draft:file-fig1"}}]))
    prov = yaml.safe_load((ws / "output" / "provenance.yaml").read_text())
    prov["files"].append({"id": "urn:draft:file-fig1", "name": "Source data Fig. 1", "filename": "figure1.csv"})
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    code, report, printed = check(ws)
    assert code == 0, printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    panel = minted["panels"][0]
    assert panel["source_data"] and panel["panel_label"] == "b", "the trace records where the panel's data are"
    score = next(s for s in minted["claim_scores"] if s.get("p_value") == 0.83)
    assert len(score["value_locators"]) == 1 and "value" not in score
    skeleton = json.loads((ws / "output" / "provenance.skeleton.json").read_text())
    items = {x["item"]: x for x in skeleton}
    assert items["score:urn:draft:score-2"]["value"] is None
    assert items["score:urn:draft:score-2"]["statistics"] == {"p_value": 0.83}
    assert items["panel:urn:draft:panel-1b"]["label"] == "Fig. 1b"
    assert "panel:Fig. 1a" in items, "a label no Panel record stands for is still traced from the figure"
    trace = json.loads((ws / "output" / "metrics.json").read_text())["provenance"]
    assert trace["by_kind"]["number"]["L3"] == 1 and trace["level_3_read_by"]["byte span"] == 1


def test_a_panel_record_stands_for_its_label_in_the_skeleton():
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_paper", CHECK)
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    doc = {"files": [{"id": "urn:paper:item-Fig2", "name": "Fig. 2"}],
           "panels": [{"id": "urn:draft:p2b", "part_of": "urn:paper:item-Fig2", "panel_label": "b"}],
           "claims": [{"id": "c1", "source_locator": "Fig. 2b; Fig. 2c",
                       "was_derived_from": ["urn:paper:item-Fig2", "urn:draft:p2b"]}]}
    assert [x["item"] for x in cp.provenance_skeleton(doc, {})] == ["panel:urn:draft:p2b", "panel:Fig. 2c",
                                                                    "display:urn:paper:item-Fig2"]
    doc["claims"][0]["source_locator"] = "Fig. 2b"
    assert [x["item"] for x in cp.provenance_skeleton(doc, {})] == ["panel:urn:draft:p2b", "display:urn:paper:item-Fig2"]


MODEL_TEXT = ("The network has two stages. The trunk processes the alignment through 48 Evoformer blocks. "
              "The structure module turns the pair representation into atomic coordinates.")


def test_a_model_description_is_a_model_account_by_its_stages(checked, tmp_path):
    """Pattern 11 as written in references/patterns.md: the stages are steps of the Activity the account describes,
    each quoted from the paragraph."""
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    units = json.loads((ws / "paper" / "units.json").read_text())
    units.append({"id": "main-02", "order": 4, "kind": "main", "section": "Results", "text": MODEL_TEXT,
                  "text_readable": MODEL_TEXT, "pointers": []})
    (ws / "paper" / "units.json").write_text(json.dumps(units))
    (ws / "paper" / "scope.json").write_text(json.dumps([u["id"] for u in units]))
    files = encoding()
    files["shared"]["activities"].append({
        "id": "urn:draft:act-model", "name": "The network's computation, from alignment to coordinates",
        "steps": [
            {"technique_label": "Evoformer trunk", "participants": [
                {"participation": "HAS_INPUT", "entity_label": "multiple sequence alignment"},
                {"participation": "HAS_OUTPUT", "entity_label": "pair representation"}]},
            {"technique_label": "structure module", "participants": [
                {"participation": "HAS_OUTPUT", "entity_label": "atomic coordinates"}]}]})
    files["main-02"] = {
        "scientific_accounts": [{"id": "urn:draft:account-main-02", "account_kind": "MODEL",
                                 "describes": ["urn:draft:act-model"]}],
        "paragraphs": [{"id": "urn:draft:para-main-02", "location": "main-02",
                        "scientific_account": "urn:draft:account-main-02",
                        "step_spans": [
                            {"activity": "urn:draft:act-model", "step": 1,
                             "exact_text": "The trunk processes the alignment through 48 Evoformer blocks."},
                            {"activity": "urn:draft:act-model", "step": 2,
                             "exact_text": "The structure module turns the pair representation into atomic coordinates."}]}]}
    write(ws, files)
    code, report, printed = check(ws)
    findings = [(f["severity"], f["check"], f["message"]) for f in report["findings"] if f["severity"] != "note"]
    assert code == 0 and not [f for f in findings if f[0] == "error"], printed
    assert not any(c == "kind" for _, c, _ in findings), printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    account = next(a for a in minted["scientific_accounts"] if a["account_kind"] == "MODEL")
    assert len(account["describes"]) == 1 and not account.get("component_claims")

    files["main-02"]["scientific_accounts"][0]["component_claims"] = ["urn:draft:claim-1"]   # a MODEL account argues
    write(ws, files)
    code, report, printed = check(ws)
    assert code == 1 and any("describes and holds no claims" in f["message"] for f in report["findings"]), printed


def test_a_located_number_is_the_scores_value_when_it_has_one():
    """A cell holding a score's n or P does not take a score with a value to level 3; a P value is matched as
    printed, not as any number inside its bound."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_paper", CHECK)
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    with_value = {"value": 1.59, "sample_size": 7, "p_value": 0.05, "p_value_qualifier": "LESS_THAN"}
    assert [k for k, _, _ in cp._score_numbers(with_value)] == ["value"]
    without = {"sample_size": 7, "p_value": 0.05, "p_value_qualifier": "LESS_THAN"}
    numbers = cp._score_numbers(without)
    assert any(cp._same_number("7", v, q) for _, v, q in numbers)
    assert not any(cp._same_number("0.0001", v, q) for _, v, q in numbers)


def _trace_workspace(checked, tmp_path, *, extra_score=None):
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    (ws / "sources").mkdir()
    files = encoding()
    if extra_score:
        files["main-01"]["claim_scores"].append(extra_score)
        files["main-01"]["claims"][0]["has_score"].append(extra_score["id"])
    write(ws, files)
    (ws / "sources" / "figure1.csv").write_text("culture,insulin\ncontrol,10.2\nsilenced,6.1\n")
    return ws


def test_a_number_computed_from_cells_is_recomputed_and_reaches_level_3(checked, tmp_path):
    """A mean the paper reports and no cell holds: the derivation names the cells, the checker reads them again,
    computes the mean and compares it with the score's value."""
    ws = _trace_workspace(checked, tmp_path, extra_score={
        "id": "urn:draft:score-3", "score_kind": "MEASUREMENT", "value": 8.15, "unit": "ng/ml", "metric": "mean insulin",
        "interpretation": "Mean insulin released over the two cultures."})
    prov = {"files": [{"id": "urn:draft:file-fig1", "name": "Source data Fig. 1", "filename": "figure1.csv"}],
            "value_derivations": [{"id": "urn:draft:der-mean", "operation": "MEAN", "result": 8.15,
                                   "ranges": [{"file": "urn:draft:file-fig1", "cell_range": "B2:B3", "value_count": 2}]}]}
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    ledger = [{"item": "score:urn:draft:score-3", "value_source": {"derivation": "urn:draft:der-mean"}}]
    (ws / "output" / "provenance.json").write_text(json.dumps(ledger))
    code, report, printed = check(ws)
    assert code == 0, printed
    trace = json.loads((ws / "output" / "metrics.json").read_text())["provenance"]
    assert trace["level_3_read_by"]["computed from cells"] == 1 and trace["by_kind"]["number"]["L3"] == 1
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    score = next(s for s in minted["claim_scores"] if s.get("value") == 8.15)
    assert len(score["value_derivations"]) == 1, "the score names how its value is computed"
    # a derivation that does not give the score's value is refused
    prov["value_derivations"][0].update(operation="SUM", result=16.3)
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    code, report, printed = check(ws)
    assert code != 0 and "none of the score's numbers" in printed


def test_every_figure_and_table_says_where_its_data_are_or_that_there_are_none(checked, tmp_path):
    ws = _trace_workspace(checked, tmp_path)
    skeleton = json.loads((checked[0] / "output" / "provenance.skeleton.json").read_text())
    assert any(x["item"] == "display:urn:paper:item-Fig1" and x["display"] == "figure" for x in skeleton)
    (ws / "output" / "provenance.json").write_text(json.dumps([
        {"item": "display:urn:paper:item-Fig1", "source_data_status": "NO_SOURCE_DATA"}]))
    code, report, printed = check(ws)
    assert code != 0 and "source_data_searched" in printed, "a 'no source data' label says where the search looked"
    (ws / "output" / "provenance.json").write_text(json.dumps([
        {"item": "display:urn:paper:item-Fig1", "source_data_status": "NO_SOURCE_DATA",
         "source_data_searched": "the article page's supplementary files; no data availability statement"}]))
    code, report, printed = check(ws)
    assert code == 0, printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    fig = next(f for f in minted["files"] if f.get("name") == "Fig. 1")
    assert fig["source_data_status"] == "NO_SOURCE_DATA" and "supplementary" in fig["source_data_searched"]
    trace = json.loads((ws / "output" / "metrics.json").read_text())["provenance"]
    assert trace["source_data"]["display"]["NO_SOURCE_DATA"] == 1
    # an entry for a figure that neither names its data nor labels them is an error
    (ws / "output" / "provenance.json").write_text(json.dumps([
        {"item": "display:urn:paper:item-Fig1", "untraceable_reason": "looked"}]))
    code, report, printed = check(ws)
    assert code != 0 and "source_data_status" in printed


CWL = """cwlVersion: v1.2
class: Workflow
inputs:
  insulin_table: File
outputs:
  figure:
    type: File
    outputSource: plot/figure
steps:
  plot:
    run: plot.cwl
    in: {table: insulin_table}
    out: [figure]
"""


def test_a_pipeline_run_names_its_definition_and_its_ports(checked, tmp_path):
    """The run of a CWL pipeline is one Activity: what it used and generated fill the workflow's own inputs and
    outputs, and no intermediate file is recorded."""
    ws = _trace_workspace(checked, tmp_path)
    (ws / "output" / "pipelines").mkdir()
    (ws / "output" / "pipelines" / "fig1.cwl").write_text(CWL)
    prov = {"files": [{"id": "urn:draft:file-fig1", "name": "Source data Fig. 1", "filename": "figure1.csv"},
                      {"id": "urn:draft:file-cwl", "name": "Fig. 1 pipeline", "filename": "fig1.cwl",
                       "location": "output/pipelines/fig1.cwl"}],
            "pipelines": [{"id": "urn:draft:pipe-fig1", "name": "Fig. 1 from its source data",
                           "definition": "urn:draft:file-cwl", "workflow_language": "EDAM:format_3857",
                           "language_version": "v1.2", "origin": "RECONSTRUCTED"}],
            "activities": [{"id": "urn:draft:act-fig1", "name": "Plot Fig. 1", "pipeline": "urn:draft:pipe-fig1"}],
            "used_edges": [{"subject": "urn:draft:act-fig1", "predicate": "prov:used", "object": "urn:draft:file-fig1",
                            "port": "insulin_table"}],
            "was_generated_by_edges": [{"subject": "urn:paper:item-Fig1", "predicate": "prov:wasGeneratedBy",
                                        "object": "urn:draft:act-fig1", "port": "figure"}]}
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    code, report, printed = check(ws)
    assert code == 0, printed
    metrics = json.loads((ws / "output" / "metrics.json").read_text())
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    assert minted["pipelines"][0]["origin"] == "RECONSTRUCTED"
    assert minted["activities"] and any(a.get("pipeline") for a in minted["activities"])
    prov["used_edges"][0]["port"] = "counts"
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    code, report, printed = check(ws)
    assert code != 0 and "not an input of fig1.cwl" in printed
    assert metrics is not None


def test_an_approximate_bound_is_a_bound_with_value_approximate():
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_paper", CHECK)
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    score = {"value": 30, "value_qualifier": "LESS_THAN", "value_approximate": True}
    numbers = cp._score_numbers(score)
    assert cp._matches("32", *numbers[0][1:]) and not cp._matches("34", *numbers[0][1:])
    assert not cp._matches("32", *cp._score_numbers({"value": 30, "value_qualifier": "LESS_THAN"})[0][1:])


def test_a_claim_derived_from_a_panel_does_not_also_derive_from_its_figure(checked, tmp_path):
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    files = encoding()
    files["shared"]["panels"] = [{"id": "urn:draft:panel-1a", "part_of": "urn:paper:item-Fig1", "panel_label": "a",
                                  "description": "Insulin released by control and silenced cells."}]
    files["main-01"]["claims"][0]["was_derived_from"] = ["urn:draft:panel-1a"]
    write(ws, files)
    code, report, printed = check(ws)
    assert code == 0, printed
    merged = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    claim = next(c for c in merged["claims"] if len(c.get("was_derived_from") or []) and
                 any(str(d).startswith("dapper:Panel.") for d in c["was_derived_from"]))
    assert len(claim["was_derived_from"]) == 1, "the panel stands for 'Fig. 1a'; the figure's File is not added"


def test_a_citation_start_must_be_where_its_quote_is(checked, tmp_path):
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    files = encoding()
    files["main-01"]["paragraphs"][0]["citations"][1]["start"] = 3
    write(ws, files)
    code, report, printed = check(ws)
    assert code != 0 and "is not at start 3" in printed


def test_a_number_computed_from_other_computed_numbers_is_recomputed(checked, tmp_path):
    """A percentage of a sum: the outer derivation names the inner one as an operand, and the checker recomputes
    both from the cells."""
    ws = _trace_workspace(checked, tmp_path, extra_score={
        "id": "urn:draft:score-3", "score_kind": "MEASUREMENT", "value": 50, "unit": "%",
        "metric": "share of insulin in one culture", "interpretation": "The mean as a share of the total."})
    block = {"file": "urn:draft:file-fig1", "cell_range": "B2:B3", "value_count": 2}
    prov = {"files": [{"id": "urn:draft:file-fig1", "name": "Source data Fig. 1", "filename": "figure1.csv"}],
            "value_derivations": [
                {"id": "urn:draft:der-mean", "operation": "MEAN", "result": 8.15, "ranges": [block]},
                {"id": "urn:draft:der-sum", "operation": "SUM", "result": 16.3, "ranges": [block]},
                {"id": "urn:draft:der-share", "operation": "PERCENTAGE", "result": 50.0,
                 "operands": ["urn:draft:der-mean", "urn:draft:der-sum"]}]}
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    ledger = [{"item": "score:urn:draft:score-3", "value_source": {"derivation": "urn:draft:der-share"}}]
    (ws / "output" / "provenance.json").write_text(json.dumps(ledger))
    code, report, printed = check(ws)
    assert code == 0, printed
    trace = json.loads((ws / "output" / "metrics.json").read_text())["provenance"]
    assert trace["by_kind"]["number"]["L3"] == 1
    prov["value_derivations"][1]["result"] = 16.0
    (ws / "output" / "provenance.yaml").write_text(yaml.safe_dump(prov))
    code, report, printed = check(ws)
    assert code != 0 and "urn:draft:der-sum" in printed, "an inner derivation that does not recompute is refused"


def test_speculation_is_left_out(checked, tmp_path):
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    files = encoding()
    files["main-01"]["claims"][1]["assertion_strength"] = "SPECULATED"
    write(ws, files)
    code, report, printed = check(ws)
    assert code != 0 and "leaves speculation and plans out" in printed


def _copied_skill(tmp_path: Path) -> Path:
    """The skill folder as `npx skills add` leaves it: a copy outside the DAPPER checkout."""
    skill = tmp_path / "paper-to-scientific-accounts"
    shutil.copytree(CHECK.parents[1], skill, ignore=shutil.ignore_patterns("__pycache__"))
    return skill


def _run_copy(skill: Path, ws: Path, env_home: Path | None) -> str:
    env = {k: v for k, v in os.environ.items() if k != "DAPPER_HOME"}
    if env_home is not None:
        env["DAPPER_HOME"] = str(env_home)
    r = subprocess.run([sys.executable, str(skill / "scripts" / "check_paper.py"), "--workspace", str(ws), "--offline"],
                       capture_output=True, text=True, env=env)
    return r.stdout + r.stderr


def test_a_copied_skill_finds_dapper_through_dapper_home(tmp_path):
    skill = _copied_skill(tmp_path)
    ws = tmp_path / "ws"
    paper(ws)
    assert "cannot find a DAPPER checkout: set DAPPER_HOME" in _run_copy(skill, ws, None)
    out = _run_copy(skill, ws, REPO_ROOT)
    assert "cannot find a DAPPER checkout" not in out and "this skill is version" not in out


def test_a_skill_of_another_release_is_refused(tmp_path):
    skill = _copied_skill(tmp_path)
    text = (skill / "SKILL.md").read_text()
    (skill / "SKILL.md").write_text(text.replace("  version: ", "  version: 9.9.9-", 1))
    ws = tmp_path / "ws"
    paper(ws)
    assert "this skill is version 9.9.9-" in _run_copy(skill, ws, REPO_ROOT)


@pytest.mark.parametrize("name", ["paper-to-scientific-accounts", "review-paper-accounts", "build-paper-portal",
                                  "paper-to-gap-accounts", "review-gap-accounts"])
def test_skill_versions_match_the_schema(name):
    front = yaml.safe_load((REPO_ROOT / "skills" / name / "SKILL.md").read_text().split("---", 2)[1])
    schema = yaml.safe_load((REPO_ROOT / "schema" / "dapper.yaml").read_text())
    assert str(front["metadata"]["version"]) == str(schema["version"])


def _prepare():
    """prepare_paper.py as a module: its parsing needs no network."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("prepare_paper", CHECK.parent / "prepare_paper.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_methods_paragraph_is_in_scope_by_default():
    prepare = _prepare()
    units = [{"id": f"methods-{i:02}", "kind": "methods", "order": i} for i in range(1, 21)]
    assert prepare.scope_of(units, "all", False) == [u["id"] for u in units]
    assert len(prepare.scope_of(units, "6", False)) == 6
    r = subprocess.run([sys.executable, str(CHECK.parent / "prepare_paper.py"), "--help"], capture_output=True, text=True)
    assert "'all' (default)" in r.stdout


@pytest.mark.parametrize("after, panels", [("a, b and", "a"), ("A, B)", "A, B"), ("A–C)", "A–C"), ("B. Next", "B"),
                                           (" shows", None), ("And then", None)])
def test_panel_letters_after_a_figure_number_are_read_in_either_case(after, panels):
    match = _prepare().PANELS.match(after)
    assert (match.group(0) if match else None) == panels


@pytest.mark.parametrize("text, anchor, locator", [
    ("(Supplementary Fig. 1A).", "1A", "Supplementary Fig. 1A"),
    ("(Supplementary Fig. 3A, B).", "3A, B", "Supplementary Fig. 3A, B"),
    ("(Supplementary Fig. 2b).", "2b", "Supplementary Fig. 2b"),
    # the nearest label before the number names it, not an earlier one in the same parenthesis
    ("(Supplementary Table 1 and Supplementary Fig. 4C).", "4C", "Supplementary Fig. 4C"),
])
def test_a_bare_supplementary_number_takes_the_label_before_it(text, anchor, locator):
    start = text.index(anchor, text.index("Supplementary Fig."))
    unit = {"text": text, "anchors": [{"start": start, "end": start + len(anchor), "text": anchor,
                                       "kind": "supplementary", "target": "S1"}]}
    pointer, = _prepare().pointers_of(unit, {"S1": {}}, {})
    assert pointer["locator"] == locator


def test_an_upper_case_panel_letter_is_named_on_the_claim(checked, tmp_path):
    ws = tmp_path / "paper"
    shutil.copytree(checked[0] / "paper", ws / "paper")
    (ws / "output" / "units").mkdir(parents=True)
    units = json.loads((ws / "paper" / "units.json").read_text())
    units[0]["text"] = units[0]["text_readable"] = RESULT.replace("1a", "1A")
    units[0]["pointers"][0].update(exact_text="1A", locator="A")
    (ws / "paper" / "units.json").write_text(json.dumps(units))
    files = encoding()
    files["main-01"]["paragraphs"][0]["citations"][0]["exact_text"] = RESULT.replace("1a", "1A").split(". Gene")[0]
    write(ws, files)
    code, report, printed = check(ws)
    assert code == 0, printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    claim = next(c for c in minted["claims"] if c.get("has_score"))
    assert claim["source_locator"] == "Fig. 1A"


def test_a_mouse_gene_is_looked_up_and_an_unknown_one_reported(monkeypatch, tmp_path):
    import importlib.util
    import io
    import urllib.error
    spec = importlib.util.spec_from_file_location("check_paper", CHECK)
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    asked = []

    def answer(url, timeout=None):
        asked.append(url)
        if url == "https://www.alliancegenome.org/api/gene/MGI:1201673":
            return io.BytesIO(json.dumps({"gene": {"geneSymbol": {"displayText": "Shox2"}}}).encode())
        if "alliancegenome" in url:
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(b'{"errors":["No gene found"]}'))
        if url.endswith("MGI:2450929"):  # a transgene: not a gene, so MGI's own page answers
            return io.BytesIO(b"<title>Tg(Prrx1-cre)1Cjt Transgene Detail MGI Mouse (MGI:2450929)</title>")
        return io.BytesIO(b"<html><head><title>Error Page</title></head></html>")
    monkeypatch.setattr(cp.urllib.request, "urlopen", answer)
    assert cp.lookup_term("MGI:1201673", {}) == {"checked": True, "exists": True, "label": "Shox2", "obsolete": False}
    assert cp.lookup_term("MGI:2450929", {})["exists"] is True
    assert cp.lookup_term("MGI:99999999", {})["exists"] is False
    assert asked[0] == "https://www.alliancegenome.org/api/gene/MGI:1201673"
    (tmp_path / "output").mkdir()
    out = cp.Check()
    cp.check_terms(tmp_path, {"propositions": [{"id": "p1", "about_entities": ["MGI:99999999"]}]}, out)
    assert any("MGI:99999999 does not exist" in f["message"] for f in out.findings)


# --- A knowledge-gap encoding (the paper-to-gap-accounts skill): check_paper.py --gaps -------------------------

INTRO = "Insulin secretion is well mapped, but whether Gene X takes part in it is not known."


def gap_paper(ws: Path) -> None:
    """The three-unit paper with an introduction that argues the gap."""
    paper(ws)
    units = json.loads((ws / "paper" / "units.json").read_text())
    units.insert(0, {"id": "main-00", "order": 0, "kind": "main", "section": "Introduction", "text": INTRO,
                     "text_readable": INTRO, "pointers": []})
    (ws / "paper" / "units.json").write_text(json.dumps(units))
    (ws / "output" / "units").rmdir()
    (ws / "output" / "gaps").mkdir()


def gap_encoding() -> dict[str, dict]:
    """One gap, as the gap skill asks for it: the gap rated, a result, the conclusion it backs, each quoted."""
    main = encoding()["main-01"]
    return {
        "shared": {"activities": [{"id": "urn:draft:act-assay", "name": "Gene X silencing and insulin release assay",
                                   "description": "Gene X was silenced in beta cells and insulin release measured."}]},
        "gap-01": {
            "knowledge_gaps": [{"id": "urn:draft:gap-01", "text": "Does Gene X take part in insulin secretion?",
                                "gap_description": "Whether Gene X takes part in insulin secretion was not known.",
                                "impact": [{"rating_value": 3, "rating_explanation": "For beta-cell biology: groups "
                                            "modelling the secretory pathway would know whether to include Gene X."}]}],
            "propositions": main["propositions"], "claim_scores": main["claim_scores"], "claims": main["claims"],
            "evidence_items": main["evidence_items"],
            "scientific_accounts": [{"id": "urn:draft:account-01", "account_kind": "REPORT",
                                     "framing": ["urn:draft:gap-01"],
                                     "context": "Gene X was silenced in beta cells and insulin release compared.",
                                     "component_claims": ["urn:draft:claim-1", "urn:draft:claim-2"],
                                     "conclusion_claims": ["urn:draft:claim-2"]}],
            "paragraphs": [
                {"id": "urn:draft:para-01-main-00", "location": "main-00", "scientific_account": "urn:draft:account-01",
                 "citations": [{"target_id": "urn:draft:gap-01",
                                "exact_text": "whether Gene X takes part in it is not known"}]},
                {"id": "urn:draft:para-01-main-01", "location": "main-01", "scientific_account": "urn:draft:account-01",
                 "citations": main["paragraphs"][0]["citations"]}]},
    }


def write_gaps(ws: Path, files: dict[str, dict]) -> None:
    for name, content in files.items():
        path = ws / "output" / ("shared.yaml" if name == "shared" else f"gaps/{name}.yaml")
        path.write_text(yaml.safe_dump(content, sort_keys=False))


def check_gaps(ws: Path) -> tuple[int, dict, str]:
    r = subprocess.run([sys.executable, str(CHECK), "--workspace", str(ws), "--offline", "--gaps"],
                       capture_output=True, text=True)
    report = json.loads((ws / "output" / "check.json").read_text()) if (ws / "output" / "check.json").exists() else {}
    return r.returncode, report, r.stdout + r.stderr


def gap_errors(tmp_path: Path, change) -> list[str]:
    """The gap errors the checker reports after `change` has altered the encoding."""
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    change(files)
    write_gaps(ws, files)
    report = check_gaps(ws)[1]
    return [f["message"] for f in report["findings"] if f["severity"] == "error" and f["check"] == "gap"]


def test_a_gap_encoding_written_as_the_skill_says_passes(tmp_path):
    ws = tmp_path / "ws"
    gap_paper(ws)
    write_gaps(ws, gap_encoding())
    code, report, printed = check_gaps(ws)
    assert code == 0 and not [f for f in report["findings"] if f["severity"] == "error"], printed
    assert "1 gap account(s)" in printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    # the units nothing quotes (the methods paragraph, the legend) are simply not in the encoding
    assert sorted(p["location"].split(":")[0] for p in minted["paragraphs"]) == ["main-00", "main-01"]
    rating = minted["knowledge_gaps"][0]["impact"][0]
    assert (rating["worst_rating"], rating["best_rating"]) == (1, 5), "the checker supplies the skill's scale"
    assert rating["rated_by"] == "urn:dapper:agent:paper-to-gap-accounts", "a rating is the encoder's, not the authors'"
    collection = minted["account_collections"][0]
    assert collection["collection_key"].endswith("-gaps"), "not a version of the paragraph-by-paragraph encoding"
    # a reader of the paper's accounts sees each by the question it answers
    assert minted["scientific_accounts"][0]["name"] == "Knowledge gap: Does Gene X take part in insulin secretion?"
    row = json.loads((ws / "output" / "metrics.json").read_text())["gaps"][0]
    assert (row["claims"], row["conclusion_claims"], row["units_quoted"], row["impact"]) == (2, 1, 2, [3])
    assert row["evidence_links_between_claims"] == 1 and row["claims_with_figure_or_table"] == 1


def test_an_impact_rating_is_not_part_of_the_gaps_id(tmp_path):
    ids = []
    for value in (2, 5):
        ws = tmp_path / f"ws{value}"
        gap_paper(ws)
        files = gap_encoding()
        files["gap-01"]["knowledge_gaps"][0]["impact"][0]["rating_value"] = value
        write_gaps(ws, files)
        assert check_gaps(ws)[0] == 0
        ids.append(json.loads((ws / "output" / "id_map.json").read_text())["urn:draft:gap-01"])
    assert ids[0] == ids[1]


def test_two_gap_accounts_may_quote_the_same_unit_and_share_a_claim(tmp_path):
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    second = {
        "knowledge_gaps": [{"id": "urn:draft:gap-02", "text": "How much insulin release depends on Gene X?",
                            "gap_description": "The size of Gene X's effect on insulin release was not known.",
                            "impact": [{"rating_value": 2, "rating_explanation": "For beta-cell biology: a number."}]}],
        "scientific_accounts": [{"id": "urn:draft:account-02", "account_kind": "REPORT", "framing": ["urn:draft:gap-02"],
                                 "component_claims": ["urn:draft:claim-2", "urn:draft:claim-1"],
                                 "conclusion_claims": ["urn:draft:claim-1"]}],
        "paragraphs": [
            {"id": "urn:draft:para-02-main-00", "location": "main-00", "scientific_account": "urn:draft:account-02",
             "citations": [{"target_id": "urn:draft:gap-02", "exact_text": "whether Gene X takes part in it is not known"}]},
            {"id": "urn:draft:para-02-main-01", "location": "main-01", "scientific_account": "urn:draft:account-02",
             "citations": files["gap-01"]["paragraphs"][1]["citations"]}]}
    # the shared Claims, with what they reference, move to shared.yaml
    for group in ("propositions", "claim_scores", "claims", "evidence_items"):
        files["shared"][group] = files["gap-01"].pop(group)
    files["gap-02"] = second
    write_gaps(ws, files)
    code, report, printed = check_gaps(ws)
    assert code == 0, printed
    assert "2 gap account(s)" in printed


@pytest.mark.parametrize("change,told", [
    (lambda f: f["gap-01"]["knowledge_gaps"][0].pop("impact"), "rate the gap"),
    (lambda f: f["gap-01"]["knowledge_gaps"][0]["impact"][0].update(rating_value=7), "must be a number from 1 to 5"),
    (lambda f: f["gap-01"]["scientific_accounts"][0].pop("framing"), "framing names no KnowledgeGap"),
    (lambda f: f["gap-01"]["scientific_accounts"][0].pop("conclusion_claims"), "conclusion_claims is empty"),
    (lambda f: f["gap-01"]["paragraphs"].pop(0), "urn:draft:gap-01 is quoted nowhere"),
    (lambda f: f["gap-01"]["paragraphs"][1]["citations"].pop(0), "urn:draft:claim-1 is quoted nowhere"),
    (lambda f: f["gap-01"]["paragraphs"].append(dict(f["gap-01"]["paragraphs"][0], id="urn:draft:para-again")),
     "a second Paragraph"),
    (lambda f: f["gap-01"]["claims"][1].pop("has_evidence"), "must be followable to what backs it"),
])
def test_the_faults_of_a_gap_encoding_are_reported(tmp_path, change, told):
    errors = gap_errors(tmp_path, change)
    assert any(told in e for e in errors), errors


def test_a_gap_account_argues(tmp_path):
    errors = gap_errors(tmp_path, lambda f: f["gap-01"]["scientific_accounts"][0].update(account_kind="DISPLAY"))
    assert any("a gap account argues" in e for e in errors), errors


def test_a_gap_workspace_checked_without_gaps_is_refused(tmp_path):
    ws = tmp_path / "ws"
    gap_paper(ws)
    write_gaps(ws, gap_encoding())
    r = subprocess.run([sys.executable, str(CHECK), "--workspace", str(ws), "--offline"], capture_output=True, text=True)
    assert r.returncode == 2 and "check it with --gaps" in r.stderr


def gap_warnings(tmp_path: Path, change) -> list[str]:
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    change(files)
    write_gaps(ws, files)
    report = check_gaps(ws)[1]
    return [f["message"] for f in report["findings"] if f["severity"] == "warning" and f["check"] == "gap"]


def test_a_result_that_backs_no_answer_and_one_with_no_experiment_are_pointed_out(tmp_path):
    assert gap_warnings(tmp_path / "as-written", lambda f: None) == []

    def unlinked(f):  # the result is no longer evidence for the conclusion, which stands on its own Activity
        f["gap-01"]["claims"][1].pop("has_evidence")
        f["gap-01"]["claims"][1]["was_generated_by"] = "urn:draft:act-assay"
        f["gap-01"].pop("evidence_items")
    assert any("neither one of the account's conclusion_claims nor evidence" in w
               for w in gap_warnings(tmp_path / "unlinked", unlinked))
    # a result an answer rests on names the experiment that produced it; a premise or a drawn conclusion need not
    warned = gap_warnings(tmp_path / "no-activity", lambda f: f["gap-01"]["claims"][0].pop("was_generated_by"))
    assert len(warned) == 1 and "a result that an answer rests on, with no was_generated_by" in warned[0]


def test_a_small_number_written_without_a_point_is_read_as_a_number(tmp_path):
    """`p_value: 5e-9` is text to YAML 1.1; an encoder who writes it means the number."""
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    files["gap-01"]["claim_scores"][0]["p_value"] = 0.125
    write_gaps(ws, files)
    path = ws / "output" / "gaps" / "gap-01.yaml"
    assert "p_value: 0.125" in path.read_text()
    path.write_text(path.read_text().replace("p_value: 0.125", "p_value: 5e-9"))
    code, report, printed = check_gaps(ws)
    assert code == 0, printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    assert [s["p_value"] for s in minted["claim_scores"] if "p_value" in s] == [5e-9]


def test_the_code_a_paper_releases_is_a_record_of_its_own(tmp_path):
    """Data and code are separate Datasets; each is reached through the Activity that made it."""
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    activity = files["shared"]["activities"][0]["id"]
    files["shared"].setdefault("datasets", []).append({
        "id": "urn:draft:ds-code", "name": "Analysis code of the paper", "resource_type": "software",
        "location": "https://example.org/lab/analysis-code", "alternate_identifier": ["doi:10.5281/zenodo.0000000"],
        "was_generated_by": activity})
    write_gaps(ws, files)
    code, report, printed = check_gaps(ws)
    assert code == 0 and not [f for f in report["findings"] if f["severity"] == "error"], printed
    minted = yaml.safe_load((ws / "output" / "minted.yaml").read_text())
    assert [d["resource_type"] for d in minted["datasets"] if d.get("resource_type")] == ["software"]


def test_a_record_written_where_an_id_belongs_is_reported_not_a_crash(tmp_path):
    """An encoder wrote a ClaimScore as a mapping under `has_score`; the checker died with a traceback (0.3.5-a1)."""
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    score = files["gap-01"]["claim_scores"][0]
    files["gap-01"]["claims"][0]["has_score"] = [dict(score, id="urn:draft:score-inline")]
    files["gap-01"]["claims"][1]["proposition"] = dict(files["gap-01"]["propositions"][1])
    files["gap-01"]["scientific_accounts"][0]["identified_gaps"] = [{"gap_description": "What regulates Gene X."}]
    write_gaps(ws, files)
    code, report, printed = check_gaps(ws)
    assert "Traceback" not in printed, printed
    told = [f for f in report["findings"] if f["check"] == "reference"]
    assert code != 0 and {f["where"] for f in told} == {"urn:draft:claim-1", "urn:draft:claim-2",
                                                        "urn:draft:account-01"}, printed
    by = {f["where"]: f["message"] for f in told}
    assert "`identified_gaps` holds a record where an id belongs" in by["urn:draft:account-01"]
    assert "`has_score` holds a record where an id belongs" in by["urn:draft:claim-1"]
    assert "under `claim_scores:`" in by["urn:draft:claim-1"] and "under `propositions:`" in by["urn:draft:claim-2"]


def _checker():
    spec = importlib.util.spec_from_file_location("check_paper_for_tests", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("text, items", [
    ("(Supplementary Fig. 24, Supplementary Table 3)", [("fig", 24), ("table", 3)]),
    ("Supplementary Figs. 5–7", [("fig", 5), ("fig", 6), ("fig", 7)]),
    ("Supplementary Figs. 5-7", [("fig", 5), ("fig", 6), ("fig", 7)]),
    ("Supplementary Data 3a-c and Supplementary Data 6a, b", [("data", 3), ("data", 6)]),
    ("Fig. S12; Tables S2 and S3", [("fig", 12), ("table", 2), ("table", 3)]),
    # one item followed by a count is one item; a plural names each
    ("Supplementary Table 3 and 4 samples", [("table", 3)]),
    ("Supplementary Tables 3 and 4", [("table", 3), ("table", 4)]),
    ("Supplementary Data 3 and 12 genes", [("data", 3)]),
    # a main figure and an unnumbered item are not supplementary items to look for
    ("Fig. 5e, Tables 1 and 2 and the Supplementary Note", []),
])
def test_the_supplementary_items_a_text_names_are_read(text, items):
    assert _checker().supplementary_items(text) == items


def score_warnings(tmp_path: Path, change) -> tuple[list[tuple[str, str, str]], str]:
    ws = tmp_path / "ws"
    gap_paper(ws)
    files = gap_encoding()
    change(files)
    write_gaps(ws, files)
    code, report, printed = check_gaps(ws)
    return [(f["check"], f["where"], f["message"]) for f in report.get("findings", [])
            if f["severity"] == "warning" and f["check"] in ("score", "locator")], printed


def test_a_value_outside_its_interval_is_pointed_out(tmp_path):
    """A grader found the interval of a difference stored on the test statistic (0.3.5-a2 trial)."""
    assert score_warnings(tmp_path / "as-written", lambda f: None)[0] == []

    def interval(low, high, **more):
        def change(f):
            f["gap-01"]["claim_scores"][0].update(interval_lower=low, interval_upper=high,
                                                  interval_type="95% confidence interval", **more)
        return change
    value = gap_encoding()["gap-01"]["claim_scores"][0]["value"]
    assert score_warnings(tmp_path / "around", interval(value - 1, value + 1))[0] == []
    (check, where, message), = score_warnings(tmp_path / "outside", interval(value + 1, value + 2))[0]
    assert (check, where) == ("score", "urn:draft:score-1") and "lies outside its interval" in message
    (check, where, message), = score_warnings(tmp_path / "reversed", interval(value + 1, value - 1))[0]
    assert "is above interval_upper" in message

    def alone(f):  # the span of several estimates, or the interval of a number the paper does not give
        interval(1, 2)(f)
        f["gap-01"]["claim_scores"][0].pop("value")
    assert score_warnings(tmp_path / "alone", alone)[0] == []


def test_a_score_whose_numbers_are_not_numbers_is_not_a_crash(tmp_path):
    def change(f):
        f["gap-01"]["claim_scores"][0].update(value="about 40", interval_lower=[1], interval_upper=True)
    warned, printed = score_warnings(tmp_path, change)
    assert "Traceback" not in printed, printed
    assert not [w for w in warned if "interval" in w[2]]


def test_p_values_with_no_test_are_pointed_out_once_for_their_claim(tmp_path):
    def change(f):
        first = f["gap-01"]["claim_scores"][0]
        first.pop("statistical_test", None)
        first["p_value"] = 0.01
        f["gap-01"]["claim_scores"].append(dict(first, id="urn:draft:score-second", value=3))
        f["gap-01"]["claims"][0]["has_score"] = [first["id"], "urn:draft:score-second"]
    (check, where, message), = score_warnings(tmp_path / "untested", change)[0]
    assert (check, where) == ("score", "urn:draft:claim-1")
    assert message.startswith("2 score(s) give a p_value and no statistical_test")

    def named(f):
        change(f)
        for score in f["gap-01"]["claim_scores"]:
            score["statistical_test"] = "two-sided t-test"
    assert score_warnings(tmp_path / "tested", named)[0] == []


def test_a_supplementary_item_in_the_quoted_span_is_expected_in_the_locator(tmp_path):
    """A paper read from its PDF has no target for a supplementary pointer, so the checker cannot fill it in."""
    first = RESULT.split(". Gene")[0]
    sentence = first + " (Supplementary Fig. 4 and Supplementary Tables 2–3)"

    def run(folder, locator):
        ws = tmp_path / folder
        gap_paper(ws)
        units = json.loads((ws / "paper" / "units.json").read_text())
        unit = next(u for u in units if u["id"] == "main-01")
        unit["text"] = unit["text_readable"] = RESULT.replace(first, sentence)
        (ws / "paper" / "units.json").write_text(json.dumps(units))
        files = gap_encoding()
        for citation in files["gap-01"]["paragraphs"][1]["citations"]:
            if citation["target_id"] == "urn:draft:claim-1":
                citation["exact_text"] = sentence
        if locator:
            files["gap-01"]["claims"][0]["source_locator"] = locator
        write_gaps(ws, files)
        code, report, printed = check_gaps(ws)
        assert code == 0, printed
        return [f["message"] for f in report["findings"] if f["check"] == "locator"]

    message, = run("none", None)
    assert "names Supplementary Fig. 4, Supplementary Table 2, Supplementary Table 3, which" in message
    message, = run("part", "Supplementary Fig. 4")
    assert "names Supplementary Table 2, Supplementary Table 3, which" in message
    assert run("all", "Supplementary Fig. 4; Supplementary Tables 2-3") == []
    assert run("as-s", "Fig. S4; Tables S2 and S3") == []


def test_a_failed_fetch_is_tried_again_and_names_the_address(tmp_path, monkeypatch, capsys):
    """Europe PMC answered one request with a 500 and the next with the paper (0.3.5-a1): the fetch is retried, and
    a fetch that keeps failing names the address and leaves no partial file for the next run to take for the paper."""
    prepare = _prepare()
    calls = []

    class Done:
        returncode, stderr, stdout = 22, "curl: (22) The requested URL returned error: 500", ""

    def run(command, **kwargs):
        calls.append(command)
        Path(command[command.index("-o") + 1]).write_text("<partial")
        return Done()

    monkeypatch.setattr(prepare.subprocess, "run", run)
    monkeypatch.setattr(prepare.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(sys, "argv", ["prepare_paper.py", "PMC0000001", "--workspace", str(tmp_path / "ws")])
    assert prepare.main() == 2
    printed = capsys.readouterr().err
    assert len(calls) == 3 and "after 3 tries" in printed and calls[0][-1] in printed
    assert not (tmp_path / "ws" / "sources" / "PMC0000001.xml").exists()
