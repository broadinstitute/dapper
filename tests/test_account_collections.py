"""Encoding a paper paragraph by paragraph (0.3.0-a1).

An AccountCollection holds the ScientificAccounts of one document in reading
order, so a paper is one checkable document. Paragraphs record what their
text points at and what it describes; a ClaimScore carries the bound, interval,
test and n a paper reports; a Claim records how strongly it is asserted; and a
document can build on Claims it does not carry by declaring them external.
"""
from __future__ import annotations

import copy

import pytest
import yaml

from conftest import EXAMPLES, SCHEMA
from dapper_identity import assign_ids, compute_id, verify

import lint_provenance as lp
from scientific_claims import check_scientific_content, index_document, render_account

EXAMPLE = EXAMPLES / "example_account_collection.yaml"
FOLLOW_ON = EXAMPLES / "example_followon_account.yaml"
SINGLE = EXAMPLES / "example_scientific_account.yaml"
GENETICS = EXAMPLES / "example_genetic_discriminating_account.yaml"


@pytest.fixture(scope="module")
def vocab(sv):
    return lp.Vocabulary.build(sv, yaml.safe_load(lp.PROFILES_PATH.read_text()))


@pytest.fixture(scope="module")
def validator():
    return lp.build_validator(SCHEMA)


@pytest.fixture
def doc() -> dict:
    return yaml.safe_load(EXAMPLE.read_text())


def lint_doc(doc, tmp_path, vocab, sv, validator, profile=None):
    path = tmp_path / "candidate.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
    return lp.lint(path, vocab, sv, validator, profile)


def errors(report, check=None):
    return [f for f in report.findings if f.severity == "error" and (check is None or f.check == check)]


def problems(doc):
    return [p for _, p in check_scientific_content(index_document(doc))]


def remint(doc, sv):
    assign_ids(doc, sv)
    assert verify(doc, sv) == []
    return doc


def by_name(doc, group, fragment):
    return next(r for r in doc[group] if fragment in r.get("name", ""))


def by_text(doc, group, fragment):
    """Propositions, claims, scores and evidence carry no name; find them by what they say."""
    return next(r for r in doc[group]
                if fragment in " ".join(str(r.get(k, "")) for k in ("statement", "explanation")))


def test_example_is_one_clean_document(doc, tmp_path, vocab, sv, validator):
    assert verify(doc, sv) == []
    report = lint_doc(doc, tmp_path, vocab, sv, validator)
    assert report.profile == "account-collection"
    assert not [f for f in report.findings if f.severity in ("error", "warning")]
    assert len(doc["scientific_accounts"]) == 3


def test_accounts_without_a_collection_are_still_one_per_document(doc, tmp_path, vocab, sv, validator):
    del doc["account_collections"]
    doc["was_generated_by_edges"] = []
    report = lint_doc(doc, tmp_path, vocab, sv, validator, "scientific-account")
    assert any("expected at most 1" in f.message for f in errors(report, "terminal"))


def test_membership_does_not_change_an_account(doc, sv):
    account = doc["scientific_accounts"][0]
    before = account["id"]
    collection = doc["account_collections"][0]
    collection["members"] = collection["members"][:2]
    collection["n_members"] = 2
    old_collection = collection["id"]
    remint(doc, sv)
    assert account["id"] == before
    assert collection["id"] != old_collection


def test_member_order_is_identity(doc, sv):
    collection = {k: v for k, v in doc["account_collections"][0].items() if k != "id"}
    reordered = {**collection, "members": list(reversed(collection["members"]))}
    assert compute_id(collection, "AccountCollection", sv) != compute_id(reordered, "AccountCollection", sv)


def test_member_count_and_text_are_checked(doc):
    broken = copy.deepcopy(doc)
    broken["account_collections"][0]["n_members"] = 5
    assert any("n_members is 5" in p for p in problems(broken))
    broken = copy.deepcopy(doc)
    broken["paragraphs"] = [p for p in broken["paragraphs"] if "Methods" not in p["name"]]
    assert any("has no Paragraph" in p for p in problems(broken))


def test_a_paragraph_of_another_publication_is_refused(doc):
    doc["paragraphs"][0]["publication"] = "doi:10.0000/another"
    assert any("names publication doi:10.0000/another" in p for p in problems(doc))


def test_pointers_are_anchored_like_citations(doc):
    paragraph = by_name(doc, "paragraphs", "Results")
    assert {p["pointer_kind"] for p in paragraph["pointers"]} == {"FIGURE", "REFERENCE"}
    for pointer in paragraph["pointers"]:
        assert paragraph["text"][pointer["start"]:pointer["end"]] == pointer["exact_text"]
    assert problems(doc) == []
    paragraph["pointers"][0]["exact_text"] = "Fig. 2b"
    assert any("exact_text does not match the pointer's span" in p for p in problems(doc))


def test_a_pointer_names_a_document_not_a_claim(doc):
    paragraph = by_name(doc, "paragraphs", "Results")
    paragraph["pointers"][0]["target"] = doc["claims"][0]["id"]
    assert any("a pointer names a Publication, a File, a Paragraph or a Dataset" in p for p in problems(doc))


def test_pointer_targets_are_followed(doc, tmp_path, vocab, sv, validator):
    """The cited reference is reachable only through the pointer and the evidence that name it."""
    paragraph = by_name(doc, "paragraphs", "Results")
    paragraph["pointers"][1]["target"] = "dapper:Publication.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    report = lint_doc(doc, tmp_path, vocab, sv, validator)
    assert any("pointers[1].target" in f.where for f in errors(report, "refs"))


def test_a_legend_is_a_display_account_of_its_figure(doc):
    figure = next(f for f in doc["files"] if f["filename"] == "figure-1.png")
    account = by_name(doc, "scientific_accounts", "Legend")
    assert account["account_kind"] == "DISPLAY" and account["describes"] == [figure["id"]]
    assert "component_claims" not in account
    account["describes"] = [by_name(doc, "activities", "silencing")["id"]]
    assert any("must resolve to a File for a DISPLAY account" in p for p in problems(doc))


def test_a_paragraph_describes_activities_and_files_only(doc):
    legend = by_name(doc, "paragraphs", "Legend")
    legend["describes"] = [doc["claims"][0]["id"]]
    assert any("a paragraph describes an Activity" in p for p in problems(doc))


def test_every_account_says_what_kind_it_is(doc, tmp_path, vocab, sv, validator):
    assert [a["account_kind"] for a in doc["scientific_accounts"]] == ["REPORT", "PROCEDURE", "DISPLAY"]
    del doc["scientific_accounts"][0]["account_kind"]
    report = lint_doc(doc, tmp_path, vocab, sv, validator)
    assert any("account_kind" in f.message for f in errors(report, "nodes"))


# ---- a methods paragraph as a PROCEDURE account ----------------------------------------------------------
def methods(doc):
    account = by_name(doc, "scientific_accounts", "Methods")
    activity = by_name(doc, "activities", "silencing")
    paragraph = next(p for p in doc["paragraphs"] if p["scientific_account"] == account["id"])
    return account, activity, paragraph


def test_a_procedure_account_describes_an_activity_and_holds_no_claims(doc, tmp_path, vocab, sv, validator):
    account, activity, paragraph = methods(doc)
    assert account["account_kind"] == "PROCEDURE" and account["describes"] == [activity["id"]]
    assert "component_claims" not in account and "context" not in account
    assert len(activity["steps"]) == 3
    assert [p["locator"] for p in paragraph["pointers"]] == ["1", "2", "3"]
    assert all(paragraph["text"][p["start"]:p["end"]] == p["exact_text"] for p in paragraph["pointers"])
    assert not errors(lint_doc(doc, tmp_path, vocab, sv, validator))
    segments = render_account(doc, account["id"])
    assert [s["role"] for s in segments] == ["describes", "step", "step", "step"]
    assert "CHEBI:17234 16.7 UO:0000063" in segments[2]["text"]


@pytest.mark.parametrize("change, message", [
    (lambda a, c: a.update(component_claims=[c]), "has component claims or describes something, not both"),
    (lambda a, c: a.pop("describes"), "needs component claims, or something it describes"),
    (lambda a, c: a.update(describes=[c]), "must resolve to an Activity for a PROCEDURE account"),
    (lambda a, c: a.update(account_kind="REPORT"), "a REPORT account holds component claims"),
    (lambda a, c: a.update(account_kind="DISPLAY"), "must resolve to a File for a DISPLAY account"),
])
def test_an_account_argues_or_describes_and_its_kind_says_which(doc, change, message):
    account, _, _ = methods(doc)
    change(account, doc["claims"][0]["id"])
    assert any(message in p for p in problems(doc)), problems(doc)


def test_an_arguing_account_cannot_take_a_describing_kind(doc):
    by_name(doc, "scientific_accounts", "Results")["account_kind"] = "PROCEDURE"
    assert any("a PROCEDURE account describes and holds no claims" in p for p in problems(doc))


@pytest.mark.parametrize("change, message", [
    (lambda s: s[0].pop("technique"), "a step names its technique"),
    (lambda s: s[0].update(technique_label="transfection"), "give technique or technique_label, not both"),
    (lambda s: s[0]["participants"][0].pop("entity"), "a participant names its entity"),
    (lambda s: s[0]["participants"][0].update(entity_label="beta cells"), "give entity or entity_label, not both"),
    (lambda s: s[1]["participants"][0]["has_quantitative_value"].update(has_unit="mM"), "is not a Units Ontology term"),
    (lambda s: s[1]["attributes"][0].update(setting="REPLICATE_COUNT"), "a setting names its kind once"),
    (lambda s: s[1]["attributes"][0].pop("has_attribute_type"), "a setting names its kind once"),
    (lambda s: s[1]["attributes"][0].update(value_label="one hour"), "a setting has exactly one value"),
    (lambda s: s[1]["attributes"][0].pop("has_quantitative_value"), "a setting has exactly one value"),
])
def test_a_step_is_terms_references_and_numbers(doc, change, message):
    _, activity, _ = methods(doc)
    change(activity["steps"])
    assert any(message in p for p in problems(doc)), problems(doc)


def test_a_setting_without_an_ontology_term_uses_a_dapper_kind(doc, sv, tmp_path, vocab, validator):
    """Stratified-by, adjusted-for, an analysis threshold and a replicate count have no term; DAPPER defines them."""
    _, activity, _ = methods(doc)
    activity["steps"][2]["attributes"] = [
        {"setting": "REPLICATE_COUNT", "has_quantitative_value": {"has_numeric_value": 6, "has_unit": "UO:0000189"}},
        {"setting": "ANALYSIS_THRESHOLD", "has_quantitative_value": {"has_numeric_value": 0.05, "value_qualifier": "LESS_THAN"}},
        {"setting": "ADJUSTED_FOR", "value_label": "plate"},
        {"setting": "STRATIFIED_BY", "has_qualitative_value": "EFO:0002091"}]
    assert not errors(lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator))
    activity["steps"][2]["attributes"][0]["setting"] = "DOSE"
    assert errors(lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator), "nodes")


def test_a_step_can_run_another_activity_and_the_reference_is_checked(doc, sv, tmp_path, vocab, validator):
    """References two levels inside a step are minted, followed and refused when they dangle."""
    _, activity, _ = methods(doc)
    other = by_name(doc, "activities", "authoring")
    activity["steps"].insert(0, {"has_part": other["id"]})
    for pointer in methods(doc)[2]["pointers"]:
        pointer["locator"] = str(int(pointer["locator"]) + 1)
    assert not errors(lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator))
    _, activity, _ = methods(doc)
    activity["steps"][0]["has_part"] = OTHER
    report = lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator)
    assert any("steps[0].has_part" in f.where for f in errors(report, "refs"))
    activity["steps"][0]["has_part"] = doc["publications"][0]["id"]
    assert any("must resolve to Activity" in p for p in problems(remint(doc, sv)))
    activity["steps"][1]["participants"][0]["entity"] = OTHER
    doc["_external"] = [OTHER]
    activity["steps"][0]["has_part"] = by_name(doc, "activities", "authoring")["id"]
    assert not errors(lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator), "refs")


@pytest.mark.parametrize("change, message", [
    (lambda p, c: p.update(locator="4"), "locator is the step's position, 1 to 3"),
    (lambda p, c: p.update(locator="b"), "locator is the step's position, 1 to 3"),
    (lambda p, c: p.update(target=c), "a STEP pointer's target is the Activity"),
])
def test_a_step_pointer_names_an_activity_and_a_step_it_has(doc, change, message):
    _, _, paragraph = methods(doc)
    change(paragraph["pointers"][0], doc["claims"][0]["id"])
    assert any(message in p for p in problems(doc)), problems(doc)


def test_the_steps_are_part_of_the_activitys_identity_in_order(doc, sv):
    _, activity, _ = methods(doc)
    record = {k: v for k, v in activity.items() if k != "id"}
    assert compute_id(record, "Activity", sv) == activity["id"]
    assert compute_id({**record, "steps": record["steps"][::-1]}, "Activity", sv) != activity["id"]
    assert compute_id({k: v for k, v in record.items() if k != "steps"}, "Activity", sv) != activity["id"]


def test_every_term_the_step_structure_reuses_is_declared(sv):
    """The relations come from OBI and RO, the shapes from Biolink and PROV; DAPPER defines five setting kinds."""
    meanings = {v.meaning for v in sv.get_enum("ParticipationEnum").permissible_values.values()}
    assert meanings == {"OBI:0000293", "OBI:0000299", "RO:0000057"}
    assert sv.get_class("QuantityValue").class_uri == "biolink:QuantityValue"
    assert sv.induced_slot("entity", "StepParticipant").slot_uri == "prov:entity"
    assert sv.induced_slot("role", "StepParticipant").slot_uri == "prov:hadRole"
    assert sv.induced_slot("has_part", "ActivityStep").slot_uri == "BFO:0000051"
    assert set(sv.get_enum("AnalysisSettingEnum").permissible_values) == {
        "STRATIFIED_BY", "ADJUSTED_FOR", "ANALYSIS_THRESHOLD", "REPLICATE_COUNT", "MATCHED_ON"}


def test_a_citation_may_anchor_a_hypothesis(doc):
    paragraph = by_name(doc, "paragraphs", "Results")
    hypothesis = doc["hypotheses"][0]["id"]
    assert any(c["target_id"] == hypothesis for c in paragraph["citations"])
    assert problems(doc) == []
    paragraph["citations"][0]["target_id"] = doc["propositions"][0]["id"]
    assert any("citation target must resolve to Claim, Question, KnowledgeGap or Hypothesis" in p
               for p in problems(doc))


def test_a_reported_quantity_keeps_its_bound_test_and_n(doc, tmp_path, vocab, sv, validator):
    score = doc["claim_scores"][0]
    assert score["value_qualifier"] == "APPROXIMATELY" and score["unit"] == "%"
    assert score["p_value_qualifier"] == "LESS_THAN" and score["sample_unit"] == "cultures"
    bare = {k: v for k, v in score.items() if k not in ("id", "value_qualifier")}
    assert compute_id(bare, "ClaimScore", sv) != score["id"], "a bound is part of what the score says"


@pytest.mark.parametrize("change, message", [
    ({"interval_lower": 0.9, "interval_upper": 0.8, "interval_type": "95% confidence interval"},
     "interval_lower (0.9) is above interval_upper (0.8)"),
    ({"interval_lower": 0.8, "interval_upper": 0.9}, "an interval needs interval_type"),
    ({"interval_type": "range"}, "interval_type without interval_lower or interval_upper"),
    ({"score_kind": "COUNT", "value": 2.5}, "a COUNT is a non-negative whole number"),
    ({"p_value": None, "p_value_qualifier": "LESS_THAN"}, "p_value_qualifier without p_value"),
    ({"sample_size": None, "sample_unit": "donors"}, "sample_unit without sample_size"),
])
def test_inconsistent_quantities_are_refused(doc, change, message):
    score = doc["claim_scores"][0]
    for key, value in change.items():
        if value is None:
            score.pop(key, None)
        else:
            score[key] = value
    assert any(message in p for p in problems(doc))


def test_new_score_kinds_and_proposition_kind_validate(doc, tmp_path, vocab, sv, validator):
    doc["claim_scores"][0].update(score_kind="COUNT", value=6, unit="cultures")
    doc["claim_scores"][0].pop("value_qualifier")
    remint(doc, sv)
    report = lint_doc(doc, tmp_path, vocab, sv, validator)
    assert not errors(report)
    # METHOD is still a proposition kind, for a statement about how work was done that someone would cite.
    doc["propositions"][0]["proposition_kind"] = "METHOD"
    assert not errors(lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator), "nodes")


def test_unknown_strength_is_refused(doc, tmp_path, vocab, sv, validator):
    doc["claims"][0]["assertion_strength"] = "CERTAIN"
    report = lint_doc(doc, tmp_path, vocab, sv, validator)
    assert any("CERTAIN" in f.message for f in errors(report))


def test_strength_is_part_of_the_claim_not_the_proposition(doc, sv):
    claim = by_text(doc, "claims", "may therefore act")
    proposition = claim["proposition"]
    assert claim["assertion_strength"] == "SPECULATED"
    before = claim["id"]
    claim["assertion_strength"] = "ASSERTED"
    remint(doc, sv)
    assert claim["id"] != before and claim["proposition"] == proposition


def test_genetic_estimates_keep_their_ids_after_the_statistics_moved_to_claim_score(sv):
    """standard_error, p_value and sample_size are now ClaimScore's; the records are unchanged."""
    genetics = yaml.safe_load(GENETICS.read_text())
    assert genetics["genetic_effect_estimates"], "the example must exercise the moved slots"
    assert any("p_value" in e for e in genetics["genetic_effect_estimates"])
    assert verify(genetics, sv) == []


def test_existing_account_ids_are_unchanged(sv):
    assert verify(yaml.safe_load(SINGLE.read_text()), sv) == []


# ---- building on records another document holds -----------------------------

OTHER = "dapper:Claim.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def with_external_source(doc, sv, declare=True):
    evidence = by_text(doc, "evidence_items", "infers a role in the secretory pathway")
    evidence["source_claims"] = evidence["source_claims"] + [OTHER]
    if declare:
        doc["_external"] = [OTHER]
    return remint(doc, sv)


def test_an_undeclared_outside_claim_is_an_error(doc, tmp_path, vocab, sv, validator):
    report = lint_doc(with_external_source(doc, sv, declare=False), tmp_path, vocab, sv, validator)
    assert errors(report, "refs") and errors(report, "scientific-content")


def test_a_declared_outside_claim_is_accepted_and_typed(doc, tmp_path, vocab, sv, validator):
    report = lint_doc(with_external_source(doc, sv), tmp_path, vocab, sv, validator)
    assert not errors(report)
    # The id names its class, so a declared external record cannot stand in for another kind.
    doc["_external"] = ["dapper:Proposition.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"]
    evidence = by_text(doc, "evidence_items", "infers a role in the secretory pathway")
    evidence["source_claims"][-1] = doc["_external"][0]
    report = lint_doc(remint(doc, sv), tmp_path, vocab, sv, validator)
    assert any("must resolve to Claim; found Proposition" in f.message for f in errors(report, "scientific-content"))


def test_external_declarations_are_checked(doc, tmp_path, vocab, sv, validator):
    doc["_external"] = [doc["claims"][0]["id"], "not-an-id", OTHER]
    report = lint_doc(doc, tmp_path, vocab, sv, validator)
    messages = [f.message for f in report.findings if f.check == "external"]
    assert any("this document carries it" in m for m in messages)
    assert any("is not a DAPPER identifier" in m for m in messages)
    assert any("nothing references it" in m for m in messages)


@pytest.mark.parametrize("group", ["propositions", "claims", "claim_scores", "evidence_items", "hypotheses",
                                   "scientific_accounts", "paragraphs", "account_collections"])
def test_a_name_is_a_label_on_content_records(doc, sv, group):
    """Two records that say the same thing share an id whatever either is called."""
    from dapper_identity import DOC_GROUPS
    cls = DOC_GROUPS[group]
    record = {k: v for k, v in doc[group][0].items() if k not in ("id", "name")}
    assert compute_id(record, cls, sv) == compute_id({**record, "name": "a label"}, cls, sv) \
        == compute_id({**record, "name": "another label"}, cls, sv) == doc[group][0]["id"]


@pytest.mark.parametrize("group", ["activities", "publications", "files"])
def test_a_name_still_identifies_the_records_it_distinguishes(doc, sv, group):
    """An Activity, Publication or File is often told apart by its name alone, so the name stays hashed."""
    from dapper_identity import DOC_GROUPS
    record = {k: v for k, v in doc[group][0].items() if k != "id"}
    assert compute_id(record, DOC_GROUPS[group], sv) != compute_id({**record, "name": "renamed"}, DOC_GROUPS[group], sv)


def test_units_that_set_out_nothing_have_no_framing(doc, tmp_path, vocab, sv, validator):
    """The methods and legend accounts of the example carry no framing, and the document is clean."""
    framed = [bool(a.get("framing")) for a in doc["scientific_accounts"]]
    assert framed == [True, False, False]
    assert not errors(lint_doc(doc, tmp_path, vocab, sv, validator))


def test_the_follow_on_example_cites_the_article_without_copying_it(vocab, sv, validator):
    follow_on, article = yaml.safe_load(FOLLOW_ON.read_text()), yaml.safe_load(EXAMPLE.read_text())
    held = {r["id"] for rows in article.values() if isinstance(rows, list) for r in rows if isinstance(r, dict) and "id" in r}
    own = {r["id"] for rows in follow_on.values() if isinstance(rows, list) for r in rows if isinstance(r, dict) and "id" in r}
    assert set(follow_on["_external"]) <= held and not own & held
    assert follow_on["scientific_accounts"][0]["framing"][0] in follow_on["_external"]
    report = lp.lint(FOLLOW_ON, vocab, sv, validator, None, [EXAMPLE])
    assert not report.findings


def test_an_account_can_list_another_documents_claim_as_its_own_component(tmp_path, vocab, sv, validator):
    """Citing without copying holds for every reference, including an account's component claims."""
    follow_on = yaml.safe_load(FOLLOW_ON.read_text())
    outside = next(i for i in follow_on["_external"] if i.startswith("dapper:Claim."))
    account = follow_on["scientific_accounts"][0]
    account["component_claims"] = [outside] + account["component_claims"]
    remint(follow_on, sv)
    path = tmp_path / "follow_on.yaml"
    path.write_text(yaml.safe_dump(follow_on, sort_keys=False, allow_unicode=True))
    assert not errors(lp.lint(path, vocab, sv, validator, None, [EXAMPLE]))
    segments = render_account(follow_on, follow_on["scientific_accounts"][0]["id"])
    assert any(outside in s["text"] and "held in another document" in s["text"] for s in segments)


def test_an_invented_external_id_is_refused_when_its_holder_is_named(tmp_path, vocab, sv, validator):
    """Declared ids are only known to be well formed until the document said to hold them is given."""
    follow_on = yaml.safe_load(FOLLOW_ON.read_text())
    real = follow_on["_external"][-1]
    invented = real[:-1] + ("A" if real[-1] != "A" else "B")
    text = FOLLOW_ON.read_text().replace(real, invented)
    path = tmp_path / "follow_on.yaml"
    path.write_text(text)
    assert not [f for f in lp.lint(path, vocab, sv, validator).findings if f.check == "external"]
    report = lp.lint(path, vocab, sv, validator, None, [EXAMPLE])
    assert any(invented in f.message and "is not a record of" in f.message for f in errors(report, "external"))


def test_a_rendering_keeps_the_bound_the_statistics_and_the_hedge(doc):
    account = by_name(doc, "scientific_accounts", "Results")["id"]
    segments = render_account(doc, account)
    score = next(s["text"] for s in segments if s["role"] == "score")
    assert "about 40%" in score and "P < 0.01, two-sided t-test" in score and "n = 6 cultures" in score
    strengths = [s["text"] for s in segments if s["role"] == "strength"]
    assert "Asserted strength: speculated." in strengths


def test_an_account_that_builds_on_outside_records_renders(doc, sv):
    """An external framing or source claim is named, never guessed at."""
    account = by_name(doc, "scientific_accounts", "Results")
    outside = "dapper:Question.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    account["framing"] = [outside] + account["framing"]
    with_external_source(doc, sv)
    doc["_external"].append(outside)
    remint(doc, sv)
    segments = render_account(doc, account["id"])
    assert segments[0]["role"] == "external_framing" and outside in segments[0]["text"]
