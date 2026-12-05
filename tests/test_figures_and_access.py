"""Figure panels as records, the access levels a paper's data come in, and the MODEL account kind (0.3.0-a1)."""
import json

import pytest
from jsonschema import Draft202012Validator
from linkml.generators.jsonschemagen import JsonSchemaGenerator

from conftest import REPO_ROOT
from dapper_identity import compute_id


@pytest.fixture(scope="module")
def schema():
    return json.loads(JsonSchemaGenerator(str(REPO_ROOT / "schema/dapper.yaml")).serialize())


def errors(schema, cls, node):
    return list(Draft202012Validator({**schema, "$ref": f"#/$defs/{cls}"}).iter_errors(node))


PANEL = {"id": "urn:t:panel", "part_of": "urn:t:fig2", "panel_label": "b",
         "description": "Phagocytosis index of edited and unedited macrophages."}


def test_a_panel_is_part_of_its_figure_and_named_by_its_label(schema):
    assert not errors(schema, "Panel", PANEL)
    for field in ("part_of", "panel_label"):
        assert errors(schema, "Panel", {k: v for k, v in PANEL.items() if k != field}), field


def test_what_a_trace_adds_to_a_panel_does_not_change_which_panel_it_is(sv):
    traced = {**PANEL, "source_data": ["urn:t:source-data"], "source_data_sheet": "Fig. 2b",
              "value_locators": ["urn:t:loc"], "regions": [{"page": 3, "x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}]}
    assert compute_id(PANEL, "Panel", sv) == compute_id(traced, "Panel", sv)
    assert compute_id(PANEL, "Panel", sv) != compute_id({**PANEL, "panel_label": "c"}, "Panel", sv)
    assert compute_id(PANEL, "Panel", sv).startswith("dapper:Panel.")


def test_the_panel_reuses_part_of_and_says_why_it_is_not_a_figure(sv):
    panel = sv.get_class("Panel")
    assert "prov:Entity" in panel.close_mappings and "IAO:0000308" in panel.related_mappings
    assert sv.induced_slot("part_of", "Panel").slot_uri == "dcterms:isPartOf"


def test_a_score_names_where_its_numbers_were_read_without_changing_its_id(sv):
    score = {"id": "urn:t:s", "score_kind": "EFFECT_ESTIMATE", "value": 1.59, "metric": "hazard ratio",
             "interpretation": "Hazard of COVID-19 death."}
    assert compute_id(score, "ClaimScore", sv) == compute_id({**score, "value_locators": ["urn:t:loc"]}, "ClaimScore", sv)


@pytest.mark.parametrize("level, mapping", [("public", "coar_access:c_abf2"), ("embargoed", "coar_access:c_f1cf")])
def test_access_levels_map_to_the_coar_vocabulary(sv, level, mapping):
    assert sv.get_enum("AccessLevelEnum").permissible_values[level].meaning == mapping


def test_access_levels_cover_what_papers_deposit(schema, sv):
    values = set(sv.get_enum("AccessLevelEnum").permissible_values)
    assert {"public", "registered", "controlled", "embargoed", "in_place", "mixed"} <= values
    dataset = {"id": "urn:t:ds", "name": "Primary care records", "access_level": "in_place"}
    assert not errors(schema, "Dataset", dataset)
    assert errors(schema, "Dataset", {**dataset, "access_level": "on request"})


@pytest.mark.parametrize("example, level", [("example_claim_provenance_trace.yaml", "public"),
                                            ("example_bottom_line_af_aa.yaml", "controlled")])
def test_existing_access_levels_keep_their_ids(sv, example, level):
    """Mapping `public` and `controlled` to COAR adds meaning to the enum, not to the record: Datasets minted
    before still verify."""
    import yaml
    from dapper_identity import verify
    doc = yaml.safe_load((REPO_ROOT / "examples" / example).read_text())
    assert any(r.get("access_level") == level for group in doc.values() if isinstance(group, list)
               for r in group if isinstance(r, dict))
    assert verify(doc, sv) == []


def test_a_model_account_describes_the_model(schema, sv):
    assert "MODEL" in sv.get_enum("AccountKindEnum").permissible_values
    from scientific_claims import DESCRIBED_BY_KIND
    assert DESCRIBED_BY_KIND["MODEL"] == ("Activity", "File")


def test_a_participant_can_say_who_supplied_it(schema):
    step = {"technique": "OBI:0000661", "participants": [
        {"participation": "HAS_INPUT", "entity_label": "human insulin ELISA kit", "supplier": "Mercodia",
         "catalog_number": "10-1113-01"}],
        "attributes": [{"has_attribute_type": "EUPATH:0023051",
                        "has_quantitative_value": {"has_numeric_value": 2, "has_unit": "UO:0000032"}},
                       {"setting": "MATCHED_ON", "has_qualitative_value": "NCIT:C25150"}]}
    assert not errors(schema, "ActivityStep", step), errors(schema, "ActivityStep", step)


SPAN = {"id": "urn:t:span", "interpretation": "Hazard ratios of COVID-19 death across three ethnic groups.",
        "interval_kind": "ESTIMATE_RANGE", "interval_lower": 1.62, "interval_upper": 1.88,
        "interval_type": "range of the hazard ratios for Black, South Asian and mixed ethnicity"}


def test_a_span_of_estimates_has_its_own_interval_kind_and_no_value(schema):
    assert not errors(schema, "ClaimScore", SPAN)
    assert errors(schema, "ClaimScore", {**SPAN, "value": 1.7, "score_kind": "EFFECT_ESTIMATE", "metric": "HR"})
    assert errors(schema, "ClaimScore", {k: v for k, v in SPAN.items() if k != "interval_upper"})


def test_an_approximate_bound_and_a_setting_with_two_bounds_validate(schema):
    bound = {"id": "urn:t:b", "score_kind": "COUNT", "value": 30, "metric": "patients", "value_qualifier": "LESS_THAN",
             "value_approximate": True, "interpretation": "Patients with the variant."}
    assert not errors(schema, "ClaimScore", bound)
    assert not errors(schema, "QuantityValue", {"has_minimum_numeric_value": 18, "has_maximum_numeric_value": 65,
                                                "has_unit": "UO:0000036"})
    assert errors(schema, "QuantityValue", {"has_unit": "UO:0000036"}), "a quantity gives a number or a bound"


def test_interval_kinds_reuse_stato(sv):
    values = sv.get_enum("IntervalKindEnum").permissible_values
    assert values["CONFIDENCE_INTERVAL"].meaning == "STATO:0000196" and values["CREDIBLE_INTERVAL"].meaning == "STATO:0000455"
    ops = sv.get_enum("DerivationOperationEnum").permissible_values
    assert ops["SUM"].meaning == "STATO:0000669" and ops["MEAN"].meaning == "STATO:0000573"


def test_a_derivation_is_identified_by_its_operation_and_inputs_not_its_result(sv, schema):
    d = {"id": "urn:t:d", "operation": "SUM", "operands": ["urn:t:l1", "urn:t:l2"]}
    assert not errors(schema, "ValueDerivation", d)
    assert errors(schema, "ValueDerivation", {"id": "urn:t:d", "operation": "SUM"})
    assert compute_id(d, "ValueDerivation", sv) == compute_id({**d, "result": 3.0}, "ValueDerivation", sv)
    assert compute_id(d, "ValueDerivation", sv) != compute_id({**d, "operation": "MEAN"}, "ValueDerivation", sv)
    score = {"id": "urn:t:s", "score_kind": "COUNT", "value": 3, "metric": "n", "interpretation": "Cells."}
    assert compute_id(score, "ClaimScore", sv) == compute_id({**score, "value_derivations": ["urn:t:d"]}, "ClaimScore", sv)


def test_a_display_without_source_data_is_labelled_without_changing_its_id(sv, schema):
    figure = {"id": "urn:t:fig", "name": "Fig. 3", "filename": "fig3.jpg"}
    labelled = {**figure, "source_data_status": "NO_SOURCE_DATA", "source_data_searched": "supplementary files"}
    assert not errors(schema, "File", labelled)
    assert compute_id(figure, "File", sv) == compute_id(labelled, "File", sv)
    assert compute_id(PANEL, "Panel", sv) == compute_id({**PANEL, "source_data_status": "NOT_OPEN"}, "Panel", sv)
    assert "NCIT:C67329" in sv.get_enum("SourceDataStatusEnum").permissible_values["NO_SOURCE_DATA"].broad_mappings


def test_a_pipeline_is_a_computational_workflow_run_by_an_activity(sv, schema):
    pipeline = {"id": "urn:t:p", "definition": "urn:t:cwl", "workflow_language": "EDAM:format_3857",
                "origin": "RECONSTRUCTED"}
    assert not errors(schema, "Pipeline", pipeline)
    assert errors(schema, "Pipeline", {k: v for k, v in pipeline.items() if k != "origin"})
    assert sv.get_class("Pipeline").class_uri == "bioschemas:ComputationalWorkflow"
    assert sv.induced_slot("pipeline", "Activity").slot_uri == "schema:instrument"
    assert compute_id(pipeline, "Pipeline", sv) != compute_id({**pipeline, "origin": "AUTHORS"}, "Pipeline", sv)
    assert not errors(schema, "Used", {"subject": "urn:t:a", "predicate": "prov:used", "object": "urn:t:f", "port": "table"})
