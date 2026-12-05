---
name: paper-to-scientific-accounts
description: Encode a published paper into DAPPER, paragraph by paragraph, as ScientificAccounts that are faithful to the text and that other accounts can cite and build on. Use this whenever someone wants to extract, encode, ingest, structure or "DAPPER-ize" a paper, preprint or article (a PMCID, DOI or full-text XML) into ScientificAccounts, Claims, Propositions or an AccountCollection, or asks for the claims of a paper with their evidence, numbers and references as records, even if they do not name DAPPER classes.
---

# Encode a paper as DAPPER ScientificAccounts

You turn one open-access paper into DAPPER records: one `ScientificAccount` and one `Paragraph` for each unit of
the paper (a paragraph of the abstract or body, a figure or table legend, a methods paragraph), gathered in one
`AccountCollection`. Nobody can answer questions while you work; decide and finish.

The encoding has two readers. A person or agent reading the records without the paper should recover what each
paragraph says. A program should be able to find a claim by what it is about, read its number and its strength,
follow it to the experiment, the figure and the references behind it, and cite it by id. The first reader is
served by careful wording; the second only by typed fields. An encoding made of well-copied sentences serves the
first and fails the second, and that is the usual way these encodings fall short.

**Faithful** means both of these:

- Everything the unit conveys has a home in the records: what it sets out to do, what was done, each thing it
  asserts and in what scope, how strongly, with which numbers, on what evidence, pointing where.
- The records say nothing the paper does not say: no stronger wording, no added scope, no number, identifier or
  link between statements that the paper does not give. You encode the paper, not what you know of the field.

Requires DAPPER 0.3.0-a1 with the paper-encoding classes (`AccountCollection`, `TextPointer`,
`Claim.assertion_strength`, the `ClaimScore` quantity fields). `<DAPPER>` below is the checkout that holds this
skill. Before the first run, read `references/patterns.md` here (the record patterns, with YAML) and skim
`<DAPPER>/docs/guides/papers.md` and `<DAPPER>/docs/guides/claims.md`. Look a field up in `<DAPPER>/schema/` when
unsure: a field that is not there does not exist.

## 1. Prepare

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/prepare_paper.py <PMCID> --workspace <WORKSPACE> [--methods all|N|none] [--extended] [--only id,id]
```

It fetches the Europe PMC full text, refuses a paper that is not CC BY (the encoding stores every paragraph
verbatim), and writes under `<WORKSPACE>/paper/`:

- `units.json`: every unit in reading order: `id` (`abs-01`, `main-07`, `fig-02`, `methods-17`), `kind`,
  `section`, exact `text`, a `text_readable` copy with reference markers set off as `[ref N]`, and the unit's
  `pointers` (each in-text pointer to a reference, figure panel, table, supplementary item or section).
- `scope.json`: the unit ids to encode. The rest is there to read.
- `references.json`: the reference list. `fixed_records.yaml`: records the checker supplies.

## 2. What you write, and what you do not

You write:

- `output/shared.yaml`: records more than one unit uses.
- `output/units/<unit id>.yaml`: one file per unit, holding exactly one ScientificAccount and one Paragraph and
  the records only that unit uses. Plural record groups (`propositions`, `claims`, `claim_scores`,
  `evidence_items`, `questions`, `knowledge_gaps`, `hypotheses`, `activities`, `datasets`, `causal_variables`,
  `causal_links`, `scientific_accounts`, `paragraphs`, ...) and edge groups (`used_edges`, ...).
- `output/declined.json`, `output/could_not_express.json`, `output/report.txt` (section 6).

Give every record a draft id, unique in the encoding, such as `urn:draft:claim-main-07-2`. The checker mints the
real ids. Never write a `dapper:` id.

Give a `name` only to accounts, Activities and Datasets. `name` is part of a record's computed id, so a label
you make up for a Proposition, Claim, score, evidence item or framing keeps another encoding of the very same
statement from getting the same id. For those records the statement is the label. For the same reason, leave an
optional field out when you have nothing to say; do not write `UNSPECIFIED`.

The checker supplies the following, so do not write them. Each is either identical for every encoding of the
paper or mechanical, and a hand-written copy is where errors come from.

| Supplied | Reference it as |
|---|---|
| The publication, its authors, the fetched file | `urn:paper:publication`, `urn:paper:authors`, `urn:paper:file-xml` |
| A Publication for each reference | `urn:paper:ref-<key>`, the key from `references.json` (`urn:paper:ref-CR12`) |
| A File for each figure, table and supplementary item | `urn:paper:item-<xml id>` (`urn:paper:item-Fig2`) |
| Activities: the article's research and writing; this extraction | `urn:paper:activity-authoring`, `urn:paper:activity-extraction` |
| `Paragraph.text`, and `start`/`end` of each citation | write `location: <unit id>` and, per citation, `target_id` and `exact_text` |
| `Paragraph.pointers`, and `describes` for a legend's figure | nothing to write |
| On a Claim whose anchored span contains "(Fig. 2b)": the figure in `was_derived_from`, the panel in `source_locator` | anchor the span to include the parenthesis |
| The `AccountCollection` of all accounts in reading order | nothing to write |
| `was_attributed_to` and `was_generated_by` defaults | Claims: the authors and the authoring Activity. Accounts: the extractor and the extraction |

## 3. First pass: read the whole paper and write the shared records

Read every unit before encoding any, including those out of scope. A paper says the same thing in its abstract,
results, legends and discussion; if you meet each mention cold you will write it four times, and the four copies
cannot be cited as one finding. Then write `output/shared.yaml`:

- **The paper's framing.** The Question, KnowledgeGap or Hypothesis the paper as a whole addresses, in the words
  of its abstract or introduction. Units with no aim of their own reference this (section 4, step 2).
- **The key findings**: the handful of results and conclusions the abstract states. One Proposition and one
  Claim each, written once here, at the strength the paper's fullest statement of it gives. The abstract, the
  results paragraph and the discussion all put that same Claim in `component_claims`.
- **The experiments and analyses**: one `Activity` per assay, cohort analysis, benchmark or model the paper
  reports, named as its Methods names it. Result claims point at these with `was_generated_by`, and the methods
  paragraph that describes one lists it in `Paragraph.describes`. That pair of links is what connects a result
  to how it was obtained.
- **What those activities used that the paper cites**: a dataset, cohort or resource is a `Dataset` with
  `is_described_by: [urn:paper:ref-…]`; a tool or method paper is the reference's Publication. Connect each with
  a `used_edges` row from the Activity. A citation that names a source is not evidence for a statement, and
  recording it as evidence misstates what the paper did with it.
- **Recurring entities and settings**: look up each ontology term once (section 5) and note the identifiers you
  will reuse in `about_entities` and `contexts`.

Add to `shared.yaml` as you go whenever a later unit needs a record an earlier unit wrote.

## 4. Second pass: each unit, in reading order

### Step 1. List what the unit conveys

Before writing any record, list the unit's content. Every item must end up in a record, in
`could_not_express.json`, or (rarely) the unit is declined. The reviewer makes the same list from the same text.

| Item | What it is | Its home |
|---|---|---|
| framing | a question, gap, aim or hypothesis the unit sets out | Question, KnowledgeGap or Hypothesis in `framing`; a gap the unit *finds* goes in `identified_gaps` |
| assertion | one fact that could be true or false | its own Proposition, assessed by a Claim |
| method | something done that a result depends on | the Activity (typed fields and description); a METHOD Proposition when the unit states it as fact |
| qualifier | a hedge or emphasis; a scope restriction; a negation | `Claim.assertion_strength`; `contexts` and `scope`; `negated` |
| quantity | a number with its unit, bound, interval, P, test, n | a ClaimScore on the Claim |
| pointer | a pointer to a reference, panel, table, supplement, Methods | supplied on the Paragraph; you say what each reference *is* (step 5) |
| link | "therefore", "consistent with", "to test whether", "this explains" | an EvidenceItem from the source Claim to the target Proposition |

### Step 2. Framing

Use the unit's own aim, question, gap or hypothesis when it states one ("To test whether…", "It is unknown
whether…", "we reasoned that…"). When it states none (most legends, methods paragraphs, descriptions and many
discussion paragraphs), reference the paper's framing from `shared.yaml`, or the framing of the results section
the unit belongs to. Do not write a Question that restates the paragraph, and do not promote the unit's
conclusion into its framing: both put words in the authors' mouths, and a reviewer cannot tell them from the
paper's real questions.

### Step 3. Propositions and Claims

- **Atomic.** One fact per Proposition. "Associated with A, B and C" is three; a fact in a subordinate clause
  ("X, which requires Y, …") is its own Proposition. A fact buried inside another's statement cannot be cited,
  disputed or reused alone.
- **Self-contained.** `statement` must be understandable without the paragraph. Resolve "this locus", "these
  cells", "the network" from the earlier units; that is reading the paper. It does not license scope the paper
  does not give: if it nowhere says the cells are human, neither do you.
- **Two wordings.** `Proposition.statement` is the content, unhedged and self-contained. `Claim.statement` is
  the paper's own words for it in this unit (the sentence or clause), hedge included.
- **Kind.** `proposition_kind`: `RESULT` (an observation, measurement or analysis output), `BIOLOGICAL_INTERPRETATION`
  (what the results are taken to mean about the system), `METHOD` (how the work was done, how a method or model
  is built, a definition). Leave it out only when none fits.
- **Relation.** `relation_kind` as the unit asserts it: `ASSOCIATION`, `MEASUREMENT`, `PREDICTION`,
  `CONSTITUTION`, `CAUSATION`. An association stays an association however suggestive. Write a `CausalLink` only
  where the paper asserts that changing one thing changes another (see `references/patterns.md`).
- **What it is about.** Put the identifiers of the entities the statement names in `about_entities` (genes,
  variants, diseases, cell types, compounds, datasets, accessions the paper prints). Use the
  `subject_entity`/`relation`/`object_entity` triple only when the statement really is one binary relation.
- **Scope.** Typed `contexts` for the organism, tissue, cell type, cell line or trait the unit states; words in
  `scope` for conditions that have no context kind (a stimulation, a benchmark, a cohort). One context per kind:
  a result shown in two cell types is two Propositions.
- **Strength.** Set `assertion_strength` on every Claim, from the wording:

  | The paper writes | `assertion_strength` |
  |---|---|
  | "X is", "we found", "we show", "demonstrates", no hedge | `ASSERTED` |
  | "suggests", "indicates", "consistent with", "most likely", "appears to" | `SUGGESTED` |
  | "may", "might", "could", "we hypothesize", "we expect", "we hope", "it is tempting" | `SPECULATED` |

  Dropping a hedge is the commonest way an encoding ends up claiming more than its paper.
- **Reuse.** When the unit asserts something an earlier unit or `shared.yaml` already has, reference that Claim
  in `component_claims`. Write a second Claim on the same Proposition only when this unit asserts it at a
  different strength or on different evidence.
- **`direction`** is for an assessment of a proposition someone else framed (the paper tests a hypothesis and
  supports or disputes it). Leave it off a plain assertion.

### Step 4. Quantities

Every number that qualifies an assertion gets a `ClaimScore` on the Claim (`has_score`), and stays in the
statements too. Fill what the paper gives and nothing else:

- `value`, `unit` ("%", "fold", "Å"), `metric` (what is measured, in the paper's term), `interpretation` (one
  sentence: what the number is and over what).
- `score_kind`: `MEASUREMENT` for a measured or descriptive quantity, `COUNT` for a number of things,
  `EFFECT_ESTIMATE` for an effect size, `PROBABILITY`, or `SCORE` for a method's own score.
- `value_qualifier` when the paper gives a bound or an approximation: "over fourfold" is `value: 4`,
  `unit: fold`, `GREATER_THAN`; "around 90%" is `APPROXIMATELY`. Writing 4 alone states something the paper does
  not.
- `interval_lower`, `interval_upper`, `interval_type` ("95% confidence interval"); `p_value` with
  `p_value_qualifier` ("P < 0.001" is `0.001`, `LESS_THAN`) and `statistical_test`; `sample_size` with
  `sample_unit` ("donors").

Statistics often sit in the figure legend, not the sentence. Put them on the score of the Claim the panel shows;
the legend's account then lists that same Claim.

### Step 5. Evidence and references

- **The paper's own result**: name the Activity in `Claim.was_generated_by`. Anchor the Claim's span so that it
  includes its "(Fig. 2b)" or "(Extended Data Table 1)"; the checker then records the figure and panel.
- **A statement about earlier work**: the authors assert it here, so it is their Claim. Add an `EvidenceItem`
  with `target_proposition`, `direction: SUPPORTS` (or `DISPUTES` when they cite it as contrary),
  `reference: urn:paper:ref-<key>`, and an `explanation` of what the unit says the cited work showed. One item
  per reference, attached to the Proposition that reference is cited for, not pooled on the sentence. No
  `snippet`: you have not read the cited paper, and a quotation of *this* paper beside *that* paper's identifier
  reads as a quotation of the cited one.
- **A reference that names a data source, tool, method or metric**: a `used_edges` row from the Activity to the
  Dataset or to the reference's Publication (section 3).
- **A stated inference**: where the unit says one of its assertions supports, disputes or agrees with another
  ("therefore", "consistent with", "this explains", "indicating that"), write an `EvidenceItem` with
  `source_claims` (the Claim reasoned from), `target_proposition`, `direction`, `explanation` and `context`, and
  list it in the target Claim's `has_evidence`. Do this across units too: an interpretation in the discussion
  cites the result Claims it rests on. Add `evidence_design` and `evidence_basis` only where the paper's own
  words settle them. Record only links the paper states; a link you can see but the paper does not draw is
  yours, not the paper's.
- A `snippet` is only ever a verbatim passage of the source the item names. With `reference:
  urn:paper:publication` it may quote this paper; that is rarely needed, since the Claim's span already does.

### Step 6. The account and the paragraph

- `context`: the approach, setting and method the unit gives, in a sentence or two. No results, and no remarks
  of your own about how you encoded it.
- `conclusion_claims`: the Claims the unit ends on, if it draws a conclusion. `closing_remarks`: a limitation or
  caveat the unit states. `identified_gaps`: KnowledgeGaps for what the unit says remains unknown.
  A proposal for future work is a Hypothesis in `framing` or a Claim marked `SPECULATED`, as the paper words it.
- The Paragraph: `location: <unit id>`, `scientific_account`, and `citations`: one `{target_id, exact_text}` per
  Claim and per framing the unit words itself, where `exact_text` is the clause that expresses it, copied from
  the unit's `text` (not `text_readable`) and including its parenthetical pointers and reference markers. For a
  methods paragraph add `describes: [<the Activities it gives the procedure of>]`.

### Unit kinds

- **Methods paragraph.** The procedure belongs on the Activity it describes: fill the shared Activity's typed
  fields (`software_name`, `software_version`, `description`) and list it in `Paragraph.describes`. The unit's
  statements of what was done are `METHOD` Propositions with Claims; numbers it reports (cohort sizes, counts)
  are scores. Its framing is the paper's.
- **Figure or table legend.** The title usually restates a finding: reference that result Claim. Statements of
  what a panel shows or how it was made are `METHOD` Propositions; n, tests and error-bar conventions go on the
  scores of the Claims the panels show.
- **Background.** Statements about prior work, each with its references as evidence; the gap the paragraph
  arrives at is a KnowledgeGap in `framing` (it is what the paper sets out to address).
- **Decline** only a unit with no scientific content at all (a reporting-summary pointer, a bare list of subject
  terms): `{"unit": …, "reason": …}` in `declined.json`. A unit that is hard to fit is not one to decline.

## 5. Identifiers

Never recall an identifier from memory: a wrong term is worse than none, and the checker verifies every one. Use
an identifier the paper prints, or look the term up and copy it exactly:

```bash
curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=inflammatory+macrophage&ontology=cl&rows=5&fieldList=obo_id,label"
```

Ontologies: `ncbitaxon`, `uberon`, `cl`, `mondo`, `efo`, `go`, `hp`, `chebi`. A human gene is
`HGNC.SYMBOL:<symbol>`; a variant `dbSNP:rs…`; a cell line from Cellosaurus is `cellosaurus:<digits>`. Choose the
term as specific as the paper's words ("inflammatory macrophage", not "macrophage"). If no term fits, leave the
identifier out and keep the words. Send no name, email address or other personal identifier with any request.

## 6. Check, and report what would not fit

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE> --unit main-07   # after each unit
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE>                  # the paper
```

It merges your files with what it supplies, mints ids, runs DAPPER's content checks and the `account-collection`
lint profile, and verifies coverage, anchors, references, ontology terms and the conventions above. Fix what it
reports and finish on a whole-paper run with no errors and no missing units. The minted document is
`output/minted.yaml`; `output/metrics.json` shows how much of the encoding is typed (scores, strengths,
`about_entities`, cross-unit evidence), which is worth a look before you call it done.

When the paper says something the schema cannot hold, do not bend a field to take it. Keep it in the nearest
prose field and add `{"unit": …, "what": …, "attempted": …, "workaround": …}` to `output/could_not_express.json`.
These entries are how the schema improves.

`output/report.txt`, under a page: counts (encoded, declined, could-not-express); what could not be expressed,
grouped; conventions you had to make up; any problem with the scripts. Your final message is a summary of it.

## Before you finish, reread one dense unit against its records

Pick the results paragraph with the most numbers and check it the way a reviewer will: is every number in a
score with its unit, bound and n; every hedge in a strength; every "consistent with" and "therefore" an evidence
link; every reference either evidence for a named proposition or something an Activity used; every assertion
its own Proposition, understandable alone? What you find there, fix everywhere.
