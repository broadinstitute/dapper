# Describing a procedure

**Status:** Experimental, added to 0.3.0-a1 and under trial (`experiments/paper-encoding/procedures/`).

A methods paragraph argues nothing. It says what was done: a lab notebook in prose. DAPPER records that as an
**Activity with structured steps**, and the paragraph as a **ScientificAccount of kind `PROCEDURE`** that
`describes` the Activity and holds no Claims. The result Claims elsewhere in the paper name the same Activity
in `was_generated_by`, so a finding and how it was obtained meet on one record.

Nothing in a step is prose. Every field is an ontology term, a reference to a DAPPER record, an enumerated
value, or a number with a unit. The words stay where they were written, in the Paragraph, and each step points
back at the span that states it.

## The shape

The methods paragraph of the [worked example](../../examples/example_account_collection.yaml) (a fictional
article) reads:

> Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control and
> stimulated with 16.7 mM glucose for 1 h. Insulin in the supernatant was measured by ELISA.

```yaml
activities:
  - id: urn:draft:act-silencing
    name: Gene X silencing and insulin release assay        # a label; an Activity's name is part of its id
    steps:
      - technique: OBI:0001152                              # transfection
        participants:
          - {participation: HAS_INPUT, entity: CL:0000169}                                     # type B pancreatic cell
          - {participation: HAS_INPUT, entity_label: short interfering RNA against Gene X, role: OBI:0000847}   # test substance
          - {participation: HAS_INPUT, entity_label: non-targeting short interfering RNA, role: OBI:0000214}    # negative control
      - technique: OBI:0000274                              # adding a material entity into a target
        participants:
          - {participation: HAS_INPUT, entity: CHEBI:17234,                                    # glucose
             has_quantitative_value: {has_numeric_value: 16.7, has_unit: UO:0000063}}          # millimolar
        attributes:
          - {has_attribute_type: PATO:0001309,                                                 # duration
             has_quantitative_value: {has_numeric_value: 1, has_unit: UO:0000032}}             # hour
      - technique: OBI:0000661                              # enzyme-linked immunosorbent assay
        participants:
          - {participation: HAS_INPUT, entity: CHEBI:145810, role: OBI:0000067}                # insulin, the evaluant
scientific_accounts:
  - id: urn:draft:account-methods
    account_kind: PROCEDURE
    describes: [urn:draft:act-silencing]
paragraphs:
  - id: urn:draft:para-methods
    scientific_account: urn:draft:account-methods
    pointers:
      - {pointer_kind: STEP, target: urn:draft:act-silencing, locator: "1",
         exact_text: "Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control"}
      - {pointer_kind: STEP, target: urn:draft:act-silencing, locator: "2", exact_text: "stimulated with 16.7 mM glucose for 1 h"}
      - {pointer_kind: STEP, target: urn:draft:act-silencing, locator: "3", exact_text: "Insulin in the supernatant was measured by ELISA."}
```

The two siRNAs have no identifier, so each is an `entity_label`. That is the escape hatch, and it is counted:
a participant, technique, unit or value known only by a label does not count as typed.

## The parts

**Activity.** One procedure: the thing a result Claim names in `was_generated_by`. `technique` says what kind
of process the whole activity is, when one term covers it. `steps` is the ordered list of what was done; the
order is part of the Activity's identity.

**Step** (`ActivityStep`). One action with its own participants or settings.

| Field | Holds |
|---|---|
| `technique` | what was done, as an ontology term |
| `technique_label` | the same, as the source words it, only when no term fits |
| `participants` | what took part |
| `attributes` | the settings applied |
| `has_part` | another Activity that this step consists of running ("generated as described previously") |

A step names a technique or the Activity it runs; it may do both when the text adds a setting to a procedure
described elsewhere.

**Participant** (`StepParticipant`).

| Field | Holds |
|---|---|
| `participation` | `HAS_INPUT` (material acted on or consumed, data read), `HAS_OUTPUT` (material or data produced), `HAS_PARTICIPANT` (anything else involved: the device or software that carried the step out) |
| `entity` | what took part: an ontology term or a DAPPER record (a Dataset, a File, the Publication of a published tool) |
| `entity_label` | the same, as the source names it, only when it has no identifier |
| `role` | the role it had, as an ontology term |
| `has_quantitative_value` | how much: a concentration, a dose, a count |

**Setting** (`ProcessAttribute`). Its kind is an ontology term in `has_attribute_type` or, where none exists,
a DAPPER value in `setting`; exactly one. Its value is exactly one of `has_quantitative_value` (a number),
`has_qualitative_value` (an ontology term or a DAPPER record) or `value_label` (the source's words, not typed).

**Number** (`QuantityValue`). `has_numeric_value`; `has_unit`, a Units Ontology term; `value_qualifier` for a
bound ("at least", "around"). A count has no unit or UO:0000189 (count unit). When UO has no term for the
unit, leave `has_unit` out and give `unit_label`.

## Which terms to use

Look every term up; do not recall one. A term counts only if its definition means what the text says.

The schema declares the prefixes of OBI, COB, RO, BFO, IAO, PATO, UO, ChEBI, STATO, NCIT, SO, EFO, EDAM and the
Cell Ontology. A term from any other ontology needs its prefix declared in the document's own `prefixes:`.

| For | Look in | Terms confirmed on 2026-12-02 |
|---|---|---|
| A lab technique | OBI | OBI:0001152 transfection, OBI:0000274 adding a material entity into a target, OBI:0000661 enzyme-linked immunosorbent assay, OBI:0000659 specimen collection process, OBI:0600043 genetic transformation |
| A computation on data | OBI data transformations, then EDAM operations | OBI:0200000 data transformation |
| A statistical test or model | STATO, then OBI | STATO:0000092 Wilcoxon signed rank test, OBI:0000673 statistical hypothesis test |
| Choosing subjects or data | OBI | OBI:0001928 selection |
| A chemical | ChEBI | |
| A cell type | Cell Ontology | |
| A device | OBI (under COB:0001300 device) | |
| Software | no general ontology was found; use the DAPPER Publication of the tool when the text cites one, otherwise a label. `IAO:0000129` version number is the setting for its version | |
| A dataset or file | a DAPPER Dataset or File record | |
| A role | OBI | OBI:0000214 negative reference substance role (a negative or vehicle control), OBI:0000064 positive reference substance role, OBI:0000086 reagent role, OBI:0000847 test substance role, OBI:0000067 evaluant role; EFO:0002091 biological replicate, EFO:0002090 technical replicate |
| A setting | EFO, PATO, OBI, IAO | EFO:0000724 timepoint (the time a sample or observation is taken; for the time something is added or applied, EUPATH:0023051 time treatment started, below), PATO:0001309 duration, PATO:0000033 concentration of, PATO:0000146 temperature, OBI:0000984 dose, IAO:0000129 version number |
| A unit | Units Ontology | UO:0000063 millimolar, UO:0000064 micromolar, UO:0000032 hour, UO:0000033 day, UO:0000189 count unit, UO:0000187 percent |

Some terms are the nearest fit, not an exact one. In the trial, two encoders used `timepoint` for the day a
drug was added and a reviewer rejected it; use it for a sampling or observation time. Another time has no
setting kind yet, and a setting needs one (`value_label` is a value, not a kind), so leave it out of the step
and say so where the encoding reports what it could not express, until a term is found.
Two of the role terms are near misses too. `test substance role` is "the substance used as
the independent variable": use it for a drug, a stimulus or a perturbing reagent, and leave the role out for a
perturbation that is not a substance. `evaluant role` is what an assay produces data about; there is no general
term for the thing a processing step acts on, so a `HAS_INPUT` participant there carries no role.

### The kind of procedure

DAPPER keeps no enumeration of activity kinds. The technique's place in its ontology says what broad kind of
work it is: under OBI:0000070 assay, COB:0000110 material processing, OBI:0200000 data transformation,
OBI:0000673 statistical hypothesis test (itself a data transformation), OBI:0001928 selection, OBI:0000659
specimen collection process or OBI:0600043 genetic transformation.

### Settings DAPPER defines

Five kinds of setting had no term in OBI, STATO, EFO or NCIT when searched (two or three queries per ontology,
not exhaustive). They are values of `setting`, and each is to be replaced by a term when one is found.

| `setting` | Meaning | Nearest term, and why it does not fit |
|---|---|---|
| `STRATIFIED_BY` | the variable an analysis was stratified on | STATO:0000096 is stratification before sampling |
| `ADJUSTED_FOR` | a variable a model was adjusted for | OBI:0000750 study design independent variable is wider; NCIT's confounding variable is a claim the text may not make |
| `ANALYSIS_THRESHOLD` | a cutoff an analysis applied (r² > 0.5, adjusted P < 0.05) | OBI:0000172 is specific to flow cytometry |
| `REPLICATE_COUNT` | how many replicates | the kinds of replicate have EFO terms; the count does not |
| `MATCHED_ON` | a variable compared groups were matched on (one setting per variable, the variable in `has_qualitative_value`) | OBI:0500005 matched pairs design and NCIT:C142604 name the design, not the variable |

The time something was added ("2 h after stimulation") has a term: EUPATH:0023051 time treatment started.
EFO:0000724 timepoint is for when a sample or observation was taken. A participant's `supplier` and
`catalog_number` (NCIT:C99286) say where a reagent came from, as printed; a reagent with an RRID is identified
by it in `entity`.

## How fine to cut

One step per action that has its own participants or settings. "Cells were detached, replated at 10⁵ per well
and treated with 30 µM of a drug" is three steps. "RNA was extracted and sequenced as described" is one step
that runs the sequencing Activity. A reagent, a concentration or a time is never a step; it belongs to one.

What a methods paragraph says that is not a step stays out of the Activity: why a method was chosen, what a
method is for, ethics and consent, where to find further detail. None has a field here, and none is to be
written into a label.

## What is reused

| Element | Taken from | Recorded as |
|---|---|---|
| Activity | PROV (`prov:Activity`) | class URI, as before |
| The step | P-Plan `Step`, schema.org `HowToStep`; BioCompute `pipeline_steps` is the same shape for software pipelines | close mappings on `ActivityStep` |
| Step order | position in the list (schema.org `position`, BioCompute `step_number`, P-Plan `isPreceededBy`) | `steps` maps to `schema:step` |
| Kind of process | the term itself; schema.org `additionalType` | `technique` |
| Took in / produced / involved | OBI `has specified input` (OBI:0000293), `has specified output` (OBI:0000299); RO `has participant` (RO:0000057). Biolink's `has input`, `has output`, `has participant` map to the same relations | `meaning` of each `ParticipationEnum` value |
| A participant with its role | PROV qualified usage: `prov:entity`, `prov:hadRole` | slot URIs on `StepParticipant` |
| One procedure running another | BFO `has part` (BFO:0000051) | `has_part` |
| A setting and its value | Biolink `attribute`, `has attribute type`, `has quantitative value`, `has qualitative value` (which Biolink maps to SIO and QUDT) | class mapping and slot URIs on `ProcessAttribute` |
| A number with a unit | Biolink `quantity value`, `has numeric value`, `has unit`; units from the Units Ontology | class and slot URIs on `QuantityValue` |
| A bound | DAPPER's `ValueQualifierEnum`, as on ClaimScore; Biolink's binary relation has three of its five values | close mapping |
| Techniques, entities, roles, setting kinds | OBI, COB, STATO, EDAM, ChEBI, Cell Ontology, EFO, PATO, IAO | values, not schema |
| Four setting kinds | DAPPER (`AnalysisSettingEnum`) | the only vocabulary this adds |

Why not the classes DAPPER already had: a `LineageStep` states its step as free text; a `BioComputeObject`
points at an IEEE 2791 document held outside DAPPER and covers software pipelines only; a `prov:used` edge
names a record, so it cannot say that a chemical took part or how much of it. `prov:used` edges remain the way
an Activity names the Datasets and Files it read.

## Kinds of account

`ScientificAccount.account_kind` says what an account is an account of. It is required.

| Kind | An account of | Holds |
|---|---|---|
| `PREMISE` | what was known and what was missing | Claims of earlier work, each with its reference |
| `REPORT` | one piece of work and what it showed | Claims generated by an Activity |
| `APPRAISAL` | what findings mean, their limits, what next | Claims whose evidence names other Claims |
| `PROCEDURE` | how work was done | `describes` one or more Activities; no Claims |
| `DISPLAY` | what a figure or table shows | `describes` its File; no Claims |
| `MODEL` | what a model or system built for the work is | `describes` the Activity that is its computation (its stages as steps) and any File of its code or weights; no Claims |

An account has component Claims or `describes` something, never both, and the checks refuse the fields a kind
must not have. A paragraph that reports a small result inside its methods is two accounts; a Paragraph still
names one account today, so that case is not yet expressible.

## Checking

```sh
uv run lint/lint_provenance.py examples/example_account_collection.yaml --strict
```

The checks refuse a step with no technique and no Activity to run, a participant with no entity, a setting
with no kind or with two, a unit that is not a Units Ontology term, a step pointer whose locator is not a step
of its Activity, and a reference inside a step that does not resolve. They do not resolve ontology terms: a
well-formed identifier that names the wrong thing passes, so an encoding's terms need looking up as a
separate step.
