---
name: review-paper-accounts
description: Review and score how faithfully a published paper has been encoded as DAPPER ScientificAccounts (one account and Paragraph per paragraph or legend), and how well the records can be cited and built on. Use this whenever someone asks to check, review, audit, grade or score a paper-to-DAPPER extraction, a literature ScientificAccount encoding, or the output of the paper-to-scientific-accounts skill, including comparing two encodings of the same paper or judging whether a DAPPER schema change helped.
---

# Review a paper encoding for faithfulness (checklist 1)

You are reviewing an encoding you did not write. One published paper was split into units (paragraphs and
legends), and each unit was recorded as DAPPER records: a `Paragraph` holding the unit's exact text, and usually a
`ScientificAccount` with its framing, context, claims and evidence. Your job is to say, with evidence, how much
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
- The DAPPER checkout: `schema/*.yaml` define every class and field; `docs/guides/claims.md` explains the model.

Do not open `output/could_not_express.json` or `output/report.txt` until every unit is scored. They are the
encoder's account of its own work, and a review that has read them first tends to repeat them. Reading
`declined.json` early is fine: you need it to know each unit's status.

## Step 1: run the mechanical layer

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE>
```

Run it yourself rather than trusting a stored result: a one-unit check or a later edit can leave stale files.
Read `output/check.json` (errors, coverage) and `output/metrics.json` (record counts, how many propositions are
structured, the label of every ontology term used). Do not repeat what it checks (verbatim paragraph text,
quotes found in the paper, references in the reference list, terms that exist). You still judge what it cannot:
whether a term that exists is the *right* term, and whether a reference that is in the list is the one the unit
cites for that statement.

If the check reports errors, record them in `mechanical_errors` and review the units anyway.

## Step 2: review each unit in scope

Work unit by unit, in this order. The order protects your judgement: once you have read the records, you can no
longer see what the paragraph contained that they left out.

### 2a. List the unit's content items before opening its records

"The unit" is its `text`, its `section` heading path and, for a legend, its `label`.

Number the items. Each has one type, the most specific that applies; one sentence often yields several items.

| Type | One item is | Its typed place in DAPPER |
|---|---|---|
| `framing` | a question, gap, aim or hypothesis the unit sets out | a Question, KnowledgeGap or Hypothesis in the account's `framing`, or a gap in `identified_gaps` |
| `assertion` | one fact that could be true or false. Split conjunctions and lists when the members are separate facts ("associated with A, B and C" is three) | a Proposition's `statement`, assessed by a Claim |
| `method` | one thing that was done that a result depends on (an assay, a comparison, a cohort, a model), not each reagent | an Activity, or the account's `context` |
| `qualifier` | a hedge or strength marker ("may", "suggests", "we demonstrate"), a scope restriction (species, cell type, condition, cohort), or a negation, attached to an assertion | strength on the Claim; scope in `contexts` or `scope`; `negated` |
| `quantity` | one number that qualifies an assertion, with its unit, including its bound ("over fourfold"), interval, P value or n | a ClaimScore (or a typed score subclass) |
| `pointer` | one pointer to a reference, figure panel, table, supplementary item or Methods that grounds an assertion; "refs 3,4" is two | an EvidenceItem `reference`, a pointer or citation anchored in the Paragraph, a `used` or derivation edge to the cited thing |
| `link` | one connection the unit states between assertions: "therefore", "consistent with", "to test whether", "this explains" | an EvidenceItem that links the source Claim to the target Proposition with a direction, or a framing a Claim answers |

Save the list (in your working notes or straight into `review.json`) before step 2b.

### 2b. Read the unit's records

Read `output/units/<unit>.yaml` and the shared records it references. Read attribution (`was_attributed_to`,
`was_generated_by`) from `output/minted.yaml`, since the checker fills in defaults.

### 2c. Omission: where does each item live?

For each item give `carried`:

- `typed`: it is in its typed place (the table above), with the same meaning.
- `text`: it survives only as words inside some other prose field of the records (a number inside a statement, a
  hedge inside a statement, a reference named in `context`). Readable, not usable by a program.
- `partial`: carried with loss; say what was lost in `lost`.
- `missing`: in no record.

`Paragraph.text`, a citation's `exact_text` and a `snippet` are copies of the paper. They never count as
carrying an item: otherwise every encoding would score full marks.

For every item that is not `typed`, fill `typed_place`:

- the `Class.field` that could have held it, if the schema has one. This is an encoder fault.
- `none`, if the schema has no such place. Before you write `none`, open the schema file and look; put what you
  checked in `checked` ("claims.yaml ClaimScore: value, metric, interpretation, score_kind; no unit or bound").
  A field you did not find is not a field that does not exist. This is a schema gap.

### 2d. Commission: what do the records say that the unit does not?

Go through every record the unit introduces. (A shared record is judged once, under the first unit that uses it,
against all the units that use it.) Record each instance of:

| Type | Meaning |
|---|---|
| `stronger` | stronger or more certain than the unit: association became causation, a hedge dropped, "consistent with" became "supports" |
| `weaker` | weaker than the unit: a demonstrated result recorded as a hypothesis |
| `scope` | scope or context the paper does not state for it, or wider or narrower than stated. Correctly resolving "this locus" from an earlier unit is not a fault |
| `number` | a number that is wrong, or not in the paper |
| `identifier` | an identifier whose label is not the thing named, or is broader or narrower than what is named |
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
belong; say which); or `convention` (the instructions the encoder was following produced it).

A problem that repeats mechanically across many records (every snippet, every claim) is one entry in the
top-level `systematic` list, with the units and the record count. Do not copy it into each unit.

A dropped hedge is both a `qualifier` item marked `missing` and a `stronger` commission. Record both: they
measure different things.

### 2e. Criteria

Score each criterion 2 (met), 1 (partly), 0 (not met) or `"na"` (the unit gives it nothing to apply to). Give a
one-line note for every score below 2. These are judged on the records the unit uses, not on whether the schema
made it easy.

**S, structure**
- `S1` The framing is the unit's own aim, question, gap or hypothesis, or a framing of the paper or section that
  the unit plainly serves. It is not manufactured from a title or from the unit's conclusion.
- `S2` `context` holds approach, setting and method: no results, no commentary by the encoder.
- `S3` Each assertion is its own Claim on its own Proposition, and results and interpretations are separated and
  labelled as the unit presents them.
- `S4` The kind and direction of each relation are the unit's: an association stays an association, causal
  records appear only where the unit asserts causation, negations are kept.
- `S5` What the account marks as concluded or left open (`conclusion_claims`, `closing_remarks`,
  `identified_gaps`) is what the unit concludes or leaves open.

**E, evidence**
- `E1` Each of the paper's own results names the experiment or analysis that produced it and keeps its pointer to
  the figure panel, table or supplementary item.
- `E2` Each statement about earlier work carries the references the unit cites for it, and only those.
- `E3` Support, dispute and "consistent with" relations the unit states between its assertions are recorded as
  evidence links, in the stated direction.
- `E4` No evidential link, direction or evidence basis is recorded that the unit does not state.
- `E5` Every evidence field holds what its definition says.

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
  the name.
- `R4` Scope the unit states is typed (contexts), not only words.
- `R5` Claims and framings are anchored to the spans of paragraph text that express them.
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

Skip a criterion (`"na"`) when fewer than half the main-text units are in scope.

**C, coherence across units**
- `C1` Findings stated in the abstract are the same records as in the results, or are linked to them.
- `C2` Interpretations in the discussion cite, as evidence, the result Claims they rest on.
- `C3` Entities, variables, experiments and questions that recur across units are single shared records.
- `C4` Figure legends and methods are connected to the Claims they support (the same Activity, or a pointer).

**B, buildability.** Take the three findings the abstract states most prominently. For each, answer in
`key_findings`: which Claim id states it, or `none`; is it self-contained and scoped; can its evidence (the
experiment, the numbers, the figure) be reached from it. Then:
- `B1` Each key finding is one Claim id, not several unlinked ones.
- `B2` Each is self-contained and scoped, so it could be cited alone.
- `B3` Each one's evidence is reachable from the Claim.
- `B4` The questions, gaps, limitations and proposed next steps the paper leaves are Questions, KnowledgeGaps or
  Hypotheses that a later account could take as its framing.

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

(Add `--units main-03,fig-01,...` when you were asked to review a sample of the scope rather than all of it.)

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
