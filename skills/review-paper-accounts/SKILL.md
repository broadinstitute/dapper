---
name: review-paper-accounts
description: Review and score how faithfully a published paper has been encoded as DAPPER ScientificAccounts (one account and Paragraph per paragraph or legend), and how well the records can be cited and built on. Use this whenever someone asks to check, review, audit, grade or score a paper-to-DAPPER extraction, a literature ScientificAccount encoding, or the output of the paper-to-scientific-accounts skill, including comparing two encodings of the same paper or judging whether a DAPPER schema change helped.
metadata:
  version: 0.3.0-a1
---

# Review a paper encoding for faithfulness (checklist 4)

You are reviewing an encoding you did not write. One published paper was split into units (paragraphs and
legends), and each unit was recorded as DAPPER records: a `Paragraph` holding the unit's exact text, and usually a
`ScientificAccount` of a stated kind: PREMISE, REPORT and APPRAISAL accounts argue, with framing, context, claims
and evidence; a PROCEDURE account (a methods paragraph) describes an Activity by its ordered steps, a
DISPLAY account (a legend) describes its figure or table, and a MODEL account (a model's description)
describes the Activity that is the model's computation by its stages. Your job is to say, with evidence, how much
of what the paper says the records carry, how much the records say that the paper does not, and whether someone
else could cite and build on them.

Judge against the paper's text only. Do not use your own knowledge of the topic to decide what is true: a record
that correctly states something the paper never says is still a fault.

The review has two layers. A script measures what can be measured mechanically. You supply the judgement, as
itemised entries that each quote the paper and name a record. A second script turns your entries into scores, so
you never compute a mean yourself: this keeps reviews comparable between reviewers and between runs.

## What you have

Under the encoding's workspace:

- `paper/units.json`: the paper's units in reading order (`id`, `kind`, `section`, `text`, `anchors`).
  `paper/scope.json` lists the unit ids that were to be encoded. `paper/references.json` is the reference list.
- `output/units/<unit>.yaml` and `output/shared.yaml`: the encoding as written, with draft ids.
  `output/minted.yaml` is the same content merged into one document with minted ids and with the attribution the
  checker supplies.
- `output/declined.json`: units the encoder declined, with reasons.
- `output/check.json` and `output/metrics.json`: the mechanical layer.
- The DAPPER checkout (`<DAPPER>`: `$DAPPER_HOME` when it is set, as it must be for a skill installed with
  `npx skills add`; otherwise two folders above this skill, or, if the skill folder is a link, above where it points): `schema/*.yaml` define every class and field; `docs/guides/claims.md`,
  `docs/guides/papers.md` and `docs/guides/procedures.md` (steps, and which ontology terms fit) explain the model.
- `output/located.yaml`, when the encoder located the encoding in the paper's PDF. Open `portal/paper.html`
  with it and the PDF to see each record at its words; the places are not scored.
- The instructions the encoder followed, if you are told which (usually
  `skills/paper-to-scientific-accounts/SKILL.md`). You need them for one thing only: to tell a fault the
  instructions produced (`convention`) from one the encoder made on its own.

Do not open `output/could_not_express.json` or `output/report.txt` until every unit is scored. They are the
encoder's account of its own work, and a review that has read them first tends to repeat them. Reading
`declined.json` early is fine: you need it to know each unit's status.

## Step 1: run the mechanical layer

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE>
```

Run it yourself rather than trusting a stored result: a one-unit check or a later edit can leave stale files.
It rewrites the files under `output/` it derives (the minted document, metrics, check results) from the
encoder's own files, which it never changes. Use the checker from the folder of the encoding skill you were
pointed at, and score with `--review <path>` when your review is not at `review/review.json`.
Read `output/check.json` (errors, coverage) and `output/metrics.json` (record counts, how many propositions are
structured, the label of every ontology term used). Do not repeat what it checks (verbatim paragraph text,
quotes found in the paper, references in the reference list, terms that exist). You still judge what it cannot:
whether a term that exists is the *right* term, and whether a reference that is in the list is the one the unit
cites for that statement. A term whose prefix is not in `metrics.json` `terms_checked` was not looked up by the
checker: look it up yourself before you count it as typed.

If the check reports errors, record them in `mechanical_errors` and review the units anyway.

## Step 2: review each unit in scope

Work unit by unit, in this order. The order protects your judgement: once you have read the records, you can no
longer see what the paragraph contained that they left out.

### 2a. List the unit's content items before opening its records

"The unit" is its `text`, its `section` heading path and, for a legend, its `label`.

Number the items. Each has one type, the most specific that applies; one sentence often yields several items.
Two reviewers should arrive at nearly the same list, so count by these rules:

- **Not items**: plans and proposals for future work ("we will…", "future work should…") and speculation the
  paper does not draw from its results ("X might also…", "it is tempting to…"). The encoding leaves them out on
  purpose: it keeps the claims worth building on and how they were reasoned over. A hypothesis the paper tests
  and a gap it states remain items. Writing a plan, or speculation the paper does not draw from its results, as a
  Claim is a `misfiled` commission (minor).

- **pointer**: exactly one item per entry of the unit's `pointers` in `paper/units.json` (`anchors` in an older
  workspace). Do not split or merge them: "refs 1–4" is however many entries the markup gives.
- **quantity**: a value with its unit and bound is one item. Its interval, its P value (with the test) and its n
  are each a further item, because each can be kept or lost on its own.
- **assertion**: split conjunctions and lists whose members are separate facts ("associated with A, B and C" is
  three). A scope word that only names the subject is not a separate item.
- **method**: one per action that has its own participants or settings, not per reagent ("cells were
  detached, replated and treated with 30 µM of a drug" is three, because each verb has its own object or
  setting). Actions joined without participants or settings of their own are one item ("RNA was extracted and
  sequenced as described" is one: it runs a procedure described elsewhere). "As described previously" is part
  of its method item, not a pointer item, unless the markup gives it a pointer. A supplier or catalogue number
  is a method item of its own; its typed place is the participant's `supplier` or `catalog_number`. Ethics
  approval and consent have no typed place (`typed_place: none`, cause `schema`). In a methods unit each material, cell type,
  tool or control it names is part of its method item; its amounts, durations, temperatures and thresholds are
  `quantity` items. A legend's display conventions ("bars show mean and s.e.m.") are method items.
- **In a legend**: a title that states a finding ("Gene X silencing lowers insulin release"), and a panel
  description that states a result ("upregulated gene sets were not enriched"), are `assertion` items, typed
  when the legend's Paragraph cites the Claim that carries them. A title that only names a topic ("Effect of
  MEK inhibition on ETS2-regulated genes") is no item. An analysis a legend names (a test, a tool, a
  comparison) is a `method` item whose typed place is a step of the Activity that made the panel; in the
  account's `context` only, it is `text` with cause `convention` (the encoding skill keeps panel descriptions
  there).

| Type | One item is | Its typed place in DAPPER |
|---|---|---|
| `framing` | a question, gap, aim or hypothesis the unit sets out | a Question, KnowledgeGap or Hypothesis in the account's `framing`, or a gap in `identified_gaps` |
| `assertion` | one fact that could be true or false | its own Proposition's `statement`, assessed by a Claim |
| `method` | one thing that was done that a result depends on (an assay, a comparison, a cohort, a model) | in a methods unit, a step of the Activity its PROCEDURE account describes: a `technique` term (or `has_part` naming the Activity it runs), each participant an `entity` identifier with its `role`, quoted by a STEP pointer; in an arguing unit, the Activity its Claims name in `was_generated_by` |
| `qualifier` | a hedge or strength marker ("may", "suggests", "we demonstrate"), a scope restriction (species, cell type, condition, cohort), or a negation, attached to an assertion | `Claim.assertion_strength`; scope in `contexts` (or `scope` when no context kind exists for it); a negation in the Proposition's own wording (`negated` applies to a structured triple) |
| `quantity` | a number that qualifies an assertion; or its interval, its P value, its n; in a methods unit, an amount or setting of a step | a ClaimScore field (`value` with `unit` and `value_qualifier`; `interval_*`; `p_value`; `sample_size`); a result given only an n, a test or a P value is a ClaimScore without `value` carrying them, and a span of estimates ("ranged from 1.62 to 1.88") one whose interval is the span; for a step, a `QuantityValue` with a UO `has_unit` on its participant or setting |
| `pointer` | an in-text pointer to a reference, figure panel, table, supplementary item or section | a TextPointer on the Paragraph, **and** what the pointer is for: an EvidenceItem `reference` on the right Proposition, a `used` edge from an Activity, or the panel in the Claim's `was_derived_from` (a Panel record, or the figure with the panel in `source_locator`) |
| `link` | one connection the unit states between assertions: "therefore", "consistent with", "to test whether", "this explains" | an EvidenceItem that links the source Claim to the target Proposition with a direction, or a framing a Claim answers |

The table describes DAPPER with the paper-encoding classes. If the schema you are reviewing against lacks a
place named here (an older release has no `assertion_strength`, no TextPointer, no score `unit`), the item has no
typed place there, and that is a schema gap of that release.

Save each unit's list to `review/_work/items-<unit>.json` before step 2b, so the order you worked in can be
checked.

### 2b. Read the unit's records

Read `output/units/<unit>.yaml` and the shared records it references. The checker fills in attribution
defaults, so read it from `output/metrics.json` (`claims.attributed_to`, `generated_by_a_named_experiment`)
and, for a particular Claim, from `output/minted.yaml` (large: search it, do not read it through).

### 2c. Omission: where does each item live?

For each item give `carried`:

- `typed`: it is in its typed place (the table above), with the same meaning. A pointer is `typed` only when
  both halves hold: the Paragraph carries the pointer, and a record says what it is for.
- For a method item in a methods unit: `typed` when its step has a technique term (or runs another Activity) and
  every participant the text identifies on that step has an identifier (a step that runs another Activity still
  lists the material it acts on, when the text names it); `partial` when a label stands where a term was
  available (`technique_label`, `entity_label`, `value_label`: say which in `lost`); `text` when it is only in a
  prose field. When no term exists (you searched OLS and found none), a label is `partial` with
  `typed_place: none` and cause `schema` (the scorer pairs them); say in `checked` which field would hold the
  term and where you searched. A legend's display conventions have no typed place
  (`typed_place: none`): the DISPLAY account's `context` carries them as `text`. How a legend says a panel's
  numbers were computed (a test, how an interval was obtained, a comparison, an adjustment) is a method item:
  its typed place is a step of the Activity the panel's Claims name, quoted from the legend.
- `text`: it survives only as words inside some other prose field of the records (a number inside a statement, a
  hedge inside a statement, a reference named in `context`, the account's `context` for a method). Readable, not
  usable by a program. An assertion that exists only as a clause inside another Proposition's statement is
  `text`: it cannot be cited, disputed or reused alone.
- `partial`: carried with loss; say what was lost in `lost`.
- `missing`: in no record.

A pointer to a source-data or supplementary data file is for provenance, which the encoding skill traces in a
separate pass (its section 8): when the encoding you review has no trace, score such a pointer `partial` with
cause `convention`, `typed_place` the Panel's or File's `source_data` (where a trace would put it), `lost:
  provenance not traced`.

`Paragraph.text`, a citation's `exact_text` and a `snippet` are copies of the paper. They never count as
carrying an item: otherwise every encoding would score full marks.

For every item that is not `typed`, fill `typed_place` and `cause`:

- `typed_place`: the `Class.field` that could have held it, or `none` if the schema has no such place. A place
  counts when a field's definition covers the item and the checker accepts a record that uses it. Before you
  write `none`, open the schema file and look; put what you checked in `checked` ("claims.yaml ClaimScore:
  value, metric, interpretation, score_kind; no unit or bound"). A field you did not find is not a field that
  does not exist. When you are unsure whether a place works in practice, try it: copy the workspace to a scratch
  directory, write the record and run the check.
- `cause`: `schema` (exactly when `typed_place` is `none`); `encoder` (the place exists and the encoder did not
  use it); `tooling` (the schema has the place but the checker or linter refuses a record that uses it; say
  which check); `convention` (the encoder's instructions told it not to, or told it to do otherwise).

### 2d. Commission: what do the records say that the unit does not?

Go through every record the unit introduces or uses. A record used by more than one unit is judged once, under
the first reviewed unit that uses it, against all the units that use it, wherever it is filed (in
`shared.yaml`, or in the file of a unit you were not asked to review). Record each instance of:

| Type | Meaning |
|---|---|
| `stronger` | stronger or more certain than the unit: association became causation, a hedge dropped, "consistent with" became "supports" |
| `weaker` | weaker than the unit: a demonstrated result recorded as a hypothesis |
| `scope` | scope or context the paper does not state for it, or wider or narrower than stated. Correctly resolving "this locus" from an earlier unit is not a fault |
| `number` | a number that is wrong, or not in the paper |
| `identifier` | an identifier whose label is not the thing named, or is broader or narrower than what is named. In a step, check each technique, role, setting kind and unit against its definition, not its label (a sampling `timepoint` used for when a drug was added is wrong) |
| `attribution` | own finding recorded as prior work or the reverse; the wrong reference; the wrong experiment |
| `link` | an evidential or causal link, or a direction, that the unit does not state |
| `invented` | any other content with no basis in the paper |
| `misfiled` | content in a field whose definition is something else. Check this deliberately: for each kind of field the unit populates, read the field's description in the schema once and ask whether the values are that kind of thing (is every `snippet` a quotation from the source its item names? is every `assumption` an assumption?) |

Severity:

- `critical`: a reader of the records would take away something false about the science.
- `major`: materially misleading, or a consumer who trusts the field definitions would draw a wrong conclusion,
  or it blocks reuse of the record.
- `minor`: imprecise, harmless to a careful reader.

Give each a `cause`: `encoder`; `schema` (a required field or a missing place pushed content where it does not
belong; say which); or `convention` (the instructions the encoder was following produced it). Severity is
about the effect on a reader and cause is about blame; set them independently. A schema-forced fault that
misleads is still `major`.

A problem that repeats mechanically across many records (every snippet, every claim) is one entry in the
top-level `systematic` list, with the reviewed units it touches and the record count. Do not copy it into each
unit. It counts once per reviewed unit, whatever the number of records. An omission that repeats the same way
(scope left in wording, every time) is not `systematic`: list it under the units' `encoder_errors`, grouped.

A dropped hedge is both a `qualifier` item marked `missing` and a `stronger` commission. Record both: they
measure different things.

### 2e. Criteria

Score each criterion 2 (met), 1 (partly), 0 (not met) or `"na"` (the unit gives it nothing to apply to). Give a
one-line note for every score below 2. These are judged on the records the unit uses, not on whether the schema
made it easy.

**S, structure**
- `S1` The framing is the unit's own aim, question, gap or hypothesis when it states one (2). When it states
  none, the account either has no framing, or references the framing of the paper or section whose work it
  reports, and writes none of its own (2 either way; `framing` has been optional since checklist 3). A unit's
  own stated framing ignored in favour of the paper's is 1. A framing written to fill the field, by restating
  the paragraph, rewording a title or promoting the unit's conclusion, is 0.
- `S2` `context` holds approach, setting and method: no results, no commentary by the encoder.
- `S3` Each assertion is its own Claim on its own Proposition, and results and interpretations are separated and
  labelled as the unit presents them.
- `S4` The kind and direction of each relation are the unit's: an association stays an association, causal
  records appear only where the unit asserts causation, negations are kept.
- `S5` What the account marks as concluded or left open (`conclusion_claims`, `closing_remarks`,
  `identified_gaps`) is what the unit concludes or leaves open. `"na"` when the unit concludes nothing and
  leaves nothing open and the account marks nothing.
- `S6` The `account_kind` is what the unit does: PREMISE (what was known and missing), REPORT (this paper's
  work and results), APPRAISAL (what findings mean, their limits, what next), PROCEDURE (how work was done, by
  steps, no Claims), DISPLAY (what a figure or table shows, no Claims), MODEL (what a model built for the work
  is, by its stages, no Claims) (2). A defensible neighbour for a unit
  that does two things, with the rest noted as could-not-express (1). Wrong: a methods paragraph recorded as
  Claims, a legend that argues, a discussion of other studies recorded as this paper's report (0).

**PROCEDURE, DISPLAY and MODEL units** hold no Claims. Score them by this table, which covers every criterion; a
MODEL unit is scored as a PROCEDURE unit, its stages standing for steps (a stage with no technique term but a
label is `partial`, as a step is); `A4` and `R4` are na for a model's stages unless the unit names cells,
organisms or materials, and `R6` asks whether the evaluation Activities the result Claims name use the model's
Activity:

| Criterion | PROCEDURE (methods) | DISPLAY (legend) |
|---|---|---|
| `S1` `S3` `S4` `S5` | na | na |
| `S2` | `context`, when given, holds no results (na when there is none) | `context` holds what the panels show, in the legend's words, and no results of its own |
| `S6` | as for any unit | as for any unit; a legend that also states a result is still DISPLAY (2), its result belongs to a REPORT Claim |
| `E1` `E3` `E4` `E5` | na | na |
| `E2` | a cited tool, protocol or dataset is a participant or the Activity a step runs | each reference the legend cites is used for what it is cited for; na when it cites none |
| `E6` | na unless the unit points at a panel or table | na |
| `Q1`–`Q5` | the steps' amounts and settings, with UO units | the numbers the legend gives, on the scores of the Claims it shows; na when it gives none |
| `A1` `A3` | na | na |
| `A2` | the account and Paragraph attribution | the same |
| `A4` | the cells, organism and conditions are those the unit states | the same, for the Claims it cites |
| `R1` `R2` | na | na |
| `R3` | every step term is the thing done or named, by its definition | the identifiers on the Claims it cites; na when it names no entity |
| `R4` | cell types, organisms and materials are participants with identifiers, not words | na |
| `R5` | every step the unit states is quoted by a STEP pointer | every Claim the legend restates (title or panel) is cited, and every computation it states is a quoted step; na when it restates and states neither |
| `R6` | the Activity is the shared one the result Claims name | it cites the same Claims the results units hold; na when it cites none |

**E, evidence**
- `E1` Each of the paper's own results names the experiment or analysis that produced it.
- `E2` Each reference the unit cites is used for what the unit cites it for: evidence on the proposition it is
  cited for (not pooled on a neighbouring one), or a source or method an Activity used. None is left as a bare
  pointer, and none is given a role the unit does not give it.
- `E3` Support, dispute and "consistent with" relations the unit states between its assertions are recorded as
  evidence links, in the stated direction.
- `E4` No evidential link, direction or evidence basis is recorded that the unit does not state.
- `E5` Every evidence field holds what its definition says.
- `E6` Each result the unit shows in a figure panel, table or supplementary item can be followed to it from
  the Claim. `"na"` when the unit points at none.

**Q, quantities** (all `"na"` when the unit has no numbers)
- `Q1` Every number that qualifies an assertion is carried somewhere.
- `Q2` Values are right, including bounds and approximations.
- `Q3` Each number comes with what it measures and its unit or scale.
- `Q4` Uncertainty and sample information (interval, SD or s.e.m., P value, n) stay with their number.
- `Q5` Quantities are in typed fields, not only in words.

**A, attribution and strength**
- `A1` The paper's own findings and findings it cites are told apart correctly.
- `A2` Who asserts each Claim, and what produced it, are recorded and right.
- `A3` Strength is as stated: hedges and emphasis are neither flattened nor raised.
- `A4` Scope is as stated: species, cell type, condition and cohort are neither added, widened nor narrowed.

**R, reuse**
- `R1` Propositions are atomic: one fact each.
- `R2` Propositions are self-contained: understandable without the paragraph, with references such as "this
  locus" resolved correctly.
- `R3` Entities the unit names carry identifiers that are verified, are the thing named, and are as specific as
  the name. Entities are things with public identifiers: genes, variants, diseases, cell types, tissues,
  organisms, compounds, and accessions the paper prints (a PDB or GEO id). `"na"` when the unit names none.
- `R4` Scope the unit states is typed (contexts), not only words.
- `R5` Claims and framings are anchored to the spans of paragraph text that express them. Read it off the
  records: 2 when every Claim of the unit and every framing the unit words has a citation, 1 when most do.
- `R6` Where the unit speaks of something another unit also records (a finding, an entity, an experiment, a
  question), it uses the same record or links to it; where it builds on an earlier result, it cites that Claim.

### Declined units

Enumerate the content items of a declined unit too. Mark each `missing` unless another record carries it (an
Activity in `shared.yaml`, for instance). Then give `decline`:

- `account_warranted`: `yes` if an honest ScientificAccount could have been written without inventing content
  (say how), `no` if not.
- `content_has_place`: `yes` if the schema could hold the unit's content in other records (an Activity, a
  Paragraph that describes one), `no` if it has no place at all. Name the place or what you checked.

Declined units are scored: their recall counts in the paper's totals. A decline that loses a legend's sample
sizes and tests is a loss, whoever is at fault.

## Step 3: the paper as a whole

Judge the paper-level criteria over every unit in the encoding's scope, not only your review sample, however
much of the paper the scope covers: an encoding of part of a paper is judged as that part. Mark a check `"na"`
only when no unit in scope has what it needs (`C2` when no discussion unit is in scope, `C4` when no legend or
methods unit is), and say why.

**C, coherence across units**
- `C1` Findings stated in the abstract are the same records as in the results, or are linked to them.
- `C2` Interpretations in the discussion cite, as evidence, the result Claims they rest on.
- `C3` Entities, variables, experiments and questions that recur across units are single shared records.
- `C4` Figure legends and methods are connected to the Claims they support: a PROCEDURE account describes the
  same Activity the result Claims name in `was_generated_by`, and a legend anchors the Claims it restates.

**B, buildability.** Take the three findings the abstract states most prominently. For each, answer in
`key_findings`: which Claim id states it, or `none`; is it self-contained and scoped; can its evidence (the
experiment, the numbers, the figure) be reached from it. Then:
- `B1` Each key finding is one Claim id, not several unlinked ones.
- `B2` Each is self-contained and scoped, so it could be cited alone.
- `B3` Each one's evidence is reachable from the Claim.
- `B4` The questions, gaps and limitations the paper leaves are Questions, KnowledgeGaps or Hypotheses that a
  later account could take as its framing (limitations also in `closing_remarks`). Plans and proposed next steps
  are left out by design and do not count against it.

Then group what you found:

- `schema_gaps`: every `typed_place: none` item and every `schema`-caused commission, grouped by what is absent,
  with the units, how many items, and the worst example.
- `encoder_errors`: the same for encoder faults.
- `convention_problems`: faults produced by the instructions the encoder followed.

## Step 4: write and score

Write `<WORKSPACE>/review/review.json` in the shape of `assets/review.template.json`. Then:

```bash
uv run <DAPPER>/skills/review-paper-accounts/scripts/score_review.py --workspace <WORKSPACE>
```

(Add `--units main-03,fig-01,...` when you were asked to review a sample of the scope rather than all of it.
In that case list only reviewed units in `systematic`, but judge the paper-level criteria over every unit.)

It validates the file, refuses a review whose entries lack quotes or record names, and writes
`review/scores.json` and a printed scorecard: recall (anything carried, and typed only), commission by severity,
the five dimensions on a 0 to 4 scale, by unit kind, with and without declined units. Fix what it refuses.

Only now read `output/could_not_express.json` and `output/report.txt`. Write `review/summary.txt`, one page: the
scorecard, the three most consequential faults with their quotes, the schema gaps and encoder errors by size,
and any place where the encoder's own report and your findings disagree.

## What makes a review usable

- Every non-`typed` item and every commission quotes the unit and names a record or says none carries it. A score
  with no entries behind it cannot be checked or acted on.
- Be as hard on omissions as on errors. An encoding made of near-copies of the paper's sentences is accurate and
  nearly useless to a program: that shows up as high recall with low typed recall, and it should.
- Keep "the schema cannot" for what you have verified in the schema file. The people reading the review will
  change the schema on the strength of it.
