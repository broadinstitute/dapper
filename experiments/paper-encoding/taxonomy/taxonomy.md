# What sentences and paragraphs do in three papers, and what that means for ScientificAccount

2026-12-02. Every paragraph of the three papers of the encoding experiment (ETS2, *Nature* 2024; AlphaFold,
*Nature* 2021; OpenSAFELY, *Nature* 2020) was split into sentences and each sentence labelled for what it does.
All counts below are in `analysis.md`, which `analyze.py` regenerates from the labelled corpus.

## The short version

1. **Fifteen sentence functions cover the three papers**, and they reduce to seven roles by the record each
   needs. Only 6 of 1,251 sentences needed "other", 5 of them in the paper the codes were not written from.
   Two independent labellings agree on 92% of sentences (kappa 0.90).
2. **There are six paragraph types, and they are sharp.** 72% of paragraphs are at least three-quarters one
   role. The types were read off a clustering of the paragraphs by their sentences, with no headings in it,
   and then written down as a rule, so the rule and the clusters agreeing (adjusted Rand 0.73 at six clusters, 0.85 at
   eight) shows the rule is a fair summary, not an independent test.
3. **Three types describe a thing and argue nothing**: PROCEDURE (an activity), DISPLAY (a figure or table),
   APPARATUS (the paper's data deposits, funding, authorship). They are 72% of paragraphs and 73% of sentences.
   97% of the connections between their sentences are "next item" or "more detail". They have no question, no
   conclusion and nothing a ScientificAccount's fields were made for.
4. **Three types argue**: PREMISE (prior work to a gap or aim), REPORT (aim, method, findings, what they mean),
   APPRAISAL (what the findings mean, their limits, what next). They share one shape, grounds leading to a
   conclusion, and differ in what the grounds are.
5. **A paragraph is not always the unit of argument, and the evidence for that is one paper of three.** 8 of
   ETS2's 13 REPORT paragraphs hold two or more pieces of work (up to four), each with its own aim, method,
   result and conclusion; the round-2 encoder named two or more activities behind the results of 11 of the
   13. AlphaFold has none. OpenSAFELY goes the other way: one piece of work is spread over four sections
   (aim in the introduction, method in Methods, findings in Results, meaning in the Discussion).
6. **Your reading of the sections was right, with one exception.** Introductions are about other work (73% of
   sentences are prior work or framing) and methods are a different thing (88% procedure). "Results" is the
   exception: the heading predicts the type for only 53% of paragraphs, because AlphaFold's results sections
   are a description of the method (12 of 16 paragraphs are PROCEDURE).

The proposal, in one line: make the Paragraph the universal unit of text, let it either describe a record or
express accounts, and make a ScientificAccount one piece of work, not one paragraph.

**Update, later on 2026-12-02.** Part of section 6 has since been applied, in a different form agreed with the
owner: `account_kind` (five kinds, required since later the same day), `describes` on the account, `context` and `component_claims` no
longer required, and a methods paragraph recorded as a `PROCEDURE` account that describes an Activity with
structured steps (`docs/guides/procedures.md`, trial in `../procedures/`). Not applied: a Paragraph expressing
several accounts, an account handing on a Hypothesis or Question, and anything for a legend's panels.

## 1. Method

- **Corpus.** `paragraphs.jsonl`: 225 paragraphs, one JSON line each, with the paper, the section heading path,
  the unit kind, the exact text, and its sentences as offset spans that tile the text exactly (asserted).
  In: the abstract, every body and methods paragraph, every legend, and the back matter (acknowledgements,
  contributions, availability, interests, footnotes; 26 of these were read straight from the XML because the
  prepared units left them out). Out: the reference list, the editor's summary, subject terms, the list of
  supplementary files, and one ethics footnote that repeats a methods paragraph word for word.
- **Codebook.** `codebook-v1.md`, written from 23 paragraphs of ETS2 and AlphaFold and then frozen. OpenSAFELY
  was not looked at while writing it.
- **Labelling.** Ten labellers (model agents), one chunk each. They saw the paper in reading
  order with opaque paragraph ids and no headings, so a label could not be read off a section name. Each
  sentence got: one to three function codes, a strength, its relation to an earlier sentence of the paragraph,
  and whether it leans on another paragraph. A script refused incomplete or invalid output.
- **Agreement.** 40 paragraphs (184 sentences, about 15% of each paper and unit kind) were labelled again by
  labellers who saw nothing of the first pass.
- **Paragraph types** come from the sentence labels only, by one rule (section 3). Headings were used
  afterwards, to test how well a section predicts a type.

One correction along the way: OpenSAFELY sets reference numbers after the full stop ("worldwide.1 There
is"), which the first splitter read as one sentence. Thirteen paragraphs were split again and labelled afresh;
the first labels for them are kept in `labels/superseded/`.

## 2. What sentences do

A sentence's function is defined by what it does, and two functions are kept apart only when they need
different records. The "role" column groups functions that need the same kind of record.

| Role | Function | The sentence… | Share | Record it needs | Does DAPPER have the place? |
|---|---|---|---|---|---|
| PRIOR | `BACKGROUND` | states something known before or apart from this work | 5% | Claim on a Proposition, EvidenceItem naming the reference (72% carry one) | yes |
| FRAMING | `GAP` | says what is unknown, lacking or needed | 2% | KnowledgeGap | yes |
| | `AIM` | says what the work sets out to find or do | 1% (3% as a clause) | Question | yes |
| | `HYPOTHESIS` | puts forward a conjecture to test | <1% | Hypothesis | yes |
| PROCEDURE | `METHOD` | says what was done, used or built, or how the system works | 40% | Activity, Dataset, `prov:used` | partly: the Activity has no typed parameters or step order; round 2 wrote one METHOD Claim per sentence (96%) |
| FINDING | `RESULT` | reports what this work observed or measured | 10% | Claim, ClaimScore, the figure panel (53% point at a figure or table) | yes |
| APPRAISAL | `INTERPRETATION` | says what the results mean | 5% | Claim with `assertion_strength`, EvidenceItem from the result Claims | yes |
| | `COMPARISON` | relates this work's result to another work's | <1% (1% as a clause) | EvidenceItem between a Claim of this work and a cited one | yes |
| | `LIMITATION` | states a weakness or boundary of this work | 1% | none of its own | no |
| | `OUTLOOK` | says what should or could come next | 2% | ProposedExperiment, `identified_gaps` | partly: recommendations and expectations have no place |
| DISPLAY | `DISPLAY` | says what a figure, panel or table shows or how to read it | 20% | the figure's File, panel by panel | no: round 2 wrote METHOD Claims (87%) |
| | `DEFINITION` | defines a term, symbol or abbreviation | 1% | none | no |
| APPARATUS | `NAVIGATION` | sends the reader elsewhere in the paper | 2% | TextPointer | yes |
| | `AVAILABILITY` | says where data, code or materials are | 3% | Dataset or File with its accession | yes |
| | `ADMIN` | ethics, consent, funding, contributions, interests | 7% | Award, attribution roles; nothing for ethics or governance | partly |

What stands out:

- **60% of all sentences are METHOD or DISPLAY.** A paper is mostly a description of what was done and what
  its figures show. Findings and their interpretation are 15%.
- **12% of sentences do two things.** The commonest is a purpose clause on a method sentence ("To determine
  whether…, we…": 23 sentences). An aim is usually a clause, not a sentence.
- **Hedging lives in the appraisal.** Every RESULT sentence was labelled asserted, and 27% of INTERPRETATION
  and 30% of OUTLOOK sentences suggested or speculated. Every BACKGROUND sentence was labelled asserted too,
  which is slightly too clean: a search finds one that hedges ("emerging evidence suggests…") and three that
  call something unclear.
- **What the codes missed** (the six `OTHER`, and what labellers reported as hard): a *strength* of the study
  (the mirror of a limitation, twice), a normative opinion, a pointer to a companion paper, a statement of
  the authors' affiliation, a public contact address, bare link labels in
  legends ("Source Data"), and figure credits. A version 2 should add `STRENGTH` beside `LIMITATION`.

### Agreement

| | Same label | Cohen's kappa |
|---|---|---|
| Function, first code (16 codes) | 92% | 0.90 |
| Role (7) | 94% | 0.92 |
| Relation to an earlier sentence (9 codes) | 92% | 0.89 |
| Leans on another paragraph (3 codes) | 92% | 0.73 |
| Strength, where both graded | 95% | 0.76 |
| Paragraph type, computed from each labelling | 38 of 40 | 0.93 |

The weakest boundaries are RESULT against INTERPRETATION (5 of the 14 disagreements) and BACKGROUND against
GAP (3). Both labellers are the same model reading the same codebook, so this shows the codebook is applied
consistently, not that two people would agree this well.

## 3. Paragraph types

**Rule.** Weigh each sentence by its role (first code 1, further codes ½). If one group holds at least half
the paragraph, it names the type. If none does, the paragraph is a REPORT when at least a fifth of it is
findings. The groups are setup (PRIOR and FRAMING together), procedure, finding, appraisal, display,
apparatus.

| Type | What it does | Paragraphs | Made of (mean share) | Typical order |
|---|---|---|---|---|
| **PREMISE** | builds from prior work to a gap or an aim | 13 | setup 0.83 | prior → framing |
| **REPORT** | reports work and what it showed | 28 | finding 0.52, procedure 0.17, setup 0.15, appraisal 0.14 | framing → procedure → finding → appraisal, often looped |
| **PROCEDURE** | says how something was done or how a system works | 96 | procedure 0.92 | a list of steps |
| **DISPLAY** | says what a figure or table shows | 31 | display 0.82, procedure 0.08 | panel after panel |
| **APPRAISAL** | weighs the findings: meaning, limits, next steps | 22 | appraisal 0.75, setup 0.09, finding 0.09 | appraisal, sometimes after a prior statement |
| **APPARATUS** | points at data, code, funding, people, other text | 35 | apparatus 0.96 | a list |

Five types are close to pure. REPORT is the composite: 14 of the 17 paragraphs with no dominant role are
REPORTs, and its median paragraph is only half findings.

**Does the section predict the type?**

| Placed in | PREMISE | REPORT | PROCEDURE | DISPLAY | APPRAISAL | APPARATUS | Most common type holds |
|---|---|---|---|---|---|---|---|
| Abstract | 2 | 2 | 1 | 0 | 1 | 0 | 33% |
| Introduction | 7 | 1 | 0 | 0 | 1 | 0 | 78% |
| Results | 1 | 20 | 12 | 1 | 3 | 1 | 53% |
| Discussion | 2 | 1 | 2 | 0 | 15 | 0 | 75% |
| Methods | 0 | 4 | 75 | 0 | 0 | 4 | 90% |
| Legends | 0 | 0 | 0 | 30 | 0 | 0 | 100% |
| Back matter | 1 | 0 | 6 | 0 | 2 | 30 | 77% |

- Legends and methods can be typed from where they sit, and back matter mostly: the exceptions are
  AlphaFold's code-availability paragraphs, which list the software each step used and so read as PROCEDURE.
- "Results" cannot. In ETS2 it is 12 REPORTs of 13. In AlphaFold it is 12 PROCEDUREs of 16, because the body
  of a methods paper describes the method. In OpenSAFELY it is 7 REPORTs of 9, and those REPORTs are lists of
  findings with the aim and method left in other sections.
- Four methods paragraphs are REPORTs: AlphaFold reports small experiments (database ablations, run times)
  inside its Methods.
- The abstract is not a type of its own. It is a restatement: 72% of its sentences repeat something the paper
  says in full elsewhere, against 33% in discussions and 2% in results. OpenSAFELY's four-paragraph abstract
  is one PREMISE, one PROCEDURE, one REPORT and one APPRAISAL: the paper in miniature.

So a design keyed to section headings would misfile about half of what sits under results headings. A design
keyed to what the paragraph does would not.

## 4. How the pieces fit together

**Sentences inside a paragraph.** In the describing types, sentences are a list: 97% of ties are "next item"
or "adds detail". In the arguing types they form a chain. ETS2 `main-12` shows it; it is one paragraph and
three pieces of work:

| # | Function | Tie to an earlier sentence | Sentence (shortened) |
|---|---|---|---|
| 1 | AIM | | We next investigated how ETS2 might control such diverse macrophage functions. |
| 2 | GAP | contrasts 1 | Studying ETS2 biology is challenging because no ChIP-grade antibodies exist… |
| 3 | METHOD + AIM | responds to 2 | We therefore first used a guilt-by-association approach… |
| 4 | RESULT | result of 3 | This identified PFKFB3… as the most highly co-expressed gene… |
| 5 | BACKGROUND | elaborates 4 | Together, these genes facilitate a 'glycolytic switch'…35. |
| 6 | HYPOTHESIS | concludes 4, 5 | We therefore hypothesized that ETS2 might control inflammation through metabolic reprogramming… |
| 7 | METHOD + AIM | responds to 6 | To assess the metabolic consequences of disrupting ETS2, we quantified label incorporation… |
| 8–9 | RESULT | result of 7 | Widespread modest reductions in labelled and total glucose metabolites… |
| 10 | INTERPRETATION | concludes 8, 9 | These results are consistent with glycolytic suppression… |
| 11 | METHOD + AIM | responds to 6 | To determine whether metabolic changes accounted for… we treated… with roxadustat… |
| 12 | RESULT | result of 11 | This… did not rescue the effects of ETS2 disruption… |
| 13 | INTERPRETATION | concludes 8, 12 | Thus, while disrupting ETS2 impairs macrophage glycometabolism, this does not fully explain… |

The first piece of work ends in a hypothesis; the second and third each take that hypothesis as their
question. Round 2 had to put all of this in one account with one list of framings and one list of claims,
which loses which result answers which question.

Of the 275 ties between sentences in arguing paragraphs:

| Tie | Share | Where DAPPER can hold it |
|---|---|---|
| Grounds to conclusion (evidence, inference) | 18% | EvidenceItem |
| Result to the step that produced it | 9% | `Claim.was_generated_by` |
| Work to the question it takes up | 5% | `ScientificAccount.framing`, if the account is that one piece of work |
| Next item in a sequence | 23% | order of the text only |
| Detail, example or specification | 29% | nowhere |
| A statement that prompts the next step ("this did not resolve it; we therefore…") | 9% | nowhere |
| Contrast or concession | 6% | nowhere |

About a third of the ties have a typed home, and that third is the argument's skeleton. The 44% with no home are
what the round-2 reviewers scored as weak links (0.36 to 0.58 typed).

**Paragraphs inside a paper.** Three mechanisms, the first two mechanical:

- **Pointers in the markup.** 21 of 28 REPORT paragraphs point at one or more legends, and every one of the
  30 legends is pointed at, by a median of 3 paragraphs. The figure is the hub that joins a result paragraph,
  its legend and, through the legend's panels, the methods.
- **Leaning on earlier text.** 88 sentences take something established elsewhere as their starting point
  ("Given the central role of ETS2…", "generated as described"), mostly in REPORT (34) and PROCEDURE (31).
- **Restating.** 25 paragraphs are at least half restatement: 5 of the 6 abstract paragraphs, 8 discussion
  paragraphs, 10 back-matter paragraphs (availability and ethics statements that repeat the methods) and 2
  others.

The paper's own order is PREMISE → REPORT (each pointing at DISPLAY and leaning on PROCEDURE) → APPRAISAL,
with the abstract restating all of it and APPARATUS at the end.

## 5. What this says about ScientificAccount as it is

Today a Paragraph must name exactly one ScientificAccount, and an account must have a `context` and at least
one component Claim (and, until this week, a framing). Round 2 followed that for every unit. Measured on those
encodings:

| Paragraph type | Accounts | Framing worded in the paragraph | Framing only borrowed | Two or more framings | Result sentences from two or more activities |
|---|---|---|---|---|---|
| PREMISE | 9 | 5 | 4 | 2 | 1 |
| REPORT | 22 | 14 | 8 | 8 | 15 |
| PROCEDURE | 13 | 0 | 13 | 0 | 0 |
| DISPLAY | 6 | 0 | 6 | 1 | 0 |
| APPRAISAL | 12 | 0 | 12 | 1 | 1 |

The last column counts the activities behind Claims anchored inside sentences labelled RESULT, leaving out the
paper's own authoring and encoding activities.

- **The account fits REPORT and nothing else as it stands.** Every one of the 31 PROCEDURE, DISPLAY and
  APPRAISAL accounts carried a framing that no word of its paragraph expresses. That is the fault optional
  framing now removes, but the same forcing applies to `context` and `component_claims`.
- **Describing paragraphs were turned into claims to satisfy the shape.** 96% of METHOD sentences and 87% of
  DISPLAY sentences became a Claim on a METHOD Proposition. Those two functions are 60% of a paper.
- **REPORT accounts are too coarse in one paper.** 15 of 22 hold result sentences from two or more activities:
  11 of ETS2's 13, 4 of OpenSAFELY's 6, none of AlphaFold's 3. By the sentence labels alone the count is
  smaller and all ETS2: 8 of its 13 REPORT paragraphs have two or more separate runs of results, and no
  REPORT paragraph of the other two papers does.

## 6. Proposal

Not applied. Each item says what evidence it rests on.

**A. The Paragraph is the unit of text; the ScientificAccount is the unit of argument. Stop tying them one to
one.** `Paragraph.scientific_account` becomes optional and may list several accounts; an account may be
expressed by several paragraphs (already allowed). A paragraph then does one or both of two things:

- `describes` records (an Activity, a figure's File, a Dataset): PROCEDURE, DISPLAY, APPARATUS;
- expresses accounts: PREMISE, REPORT, APPRAISAL.

Rests on: 72% of paragraphs argue nothing (all three papers); REPORT paragraphs holding several pieces of
work (ETS2 only).

**B. A ScientificAccount is one piece of work or one step of reasoning: a question or hypothesis (optional),
how it was approached (optional), what was found or held, and what follows.** `context` becomes optional like
`framing`. ETS2 `main-12` becomes three accounts; the first lists the hypothesis it arrives at, and the other
two take it as their framing. That needs one small widening: an account can today hand on only a KnowledgeGap
(`identified_gaps`), and should be able to hand on a Hypothesis or Question too.

Rests on: the chain in section 4 and ETS2's 8 multi-work paragraphs, so one paper; with accounts cut this way, "responds to" and "result of" ties land on
fields that exist.

**C. Three kinds of account, as one class with a `account_kind`, not three classes.**

| Kind | Grounds | Arrives at | Fields it fills |
|---|---|---|---|
| PREMISE | Claims of earlier work, each with its reference | a gap, question or aim | `component_claims`, what it hands on; no framing, no context |
| REPORT | an Activity and the Claims it generated | an interpretation | `framing`, `context`, `component_claims`, `conclusion_claims` |
| APPRAISAL | Claims of this paper (by id) and of earlier work | interpretations, limits, next steps | `component_claims` with `source_claims` evidence, `proposed_experiments`, what it hands on |

All three use the same fields; they differ in which are filled. A kind value lets the linter require the right
ones (a REPORT's result Claims name an Activity; a PREMISE's Claims carry references; an APPRAISAL's evidence
names Claims) and tells a reader what to expect. Subclasses would add three classes and three sets of ids for
no new field. If a kind later needs a field the others must not have, that is the moment to split.

Rests on: the three arguing types share a shape (section 3) and the encoders used the same fields for all
three.

**D. Describing paragraphs get the described record, not claims.**

- PROCEDURE: the Paragraph `describes` the Activity, and its text is the procedure. A METHOD Claim is written
  only for a step a result depends on or that someone would cite. Round 2 wrote about one per sentence.
- DISPLAY: the legend `describes` the figure's File. What is missing is the panel: a small inline record on
  the Paragraph (panel label, span of text, the Claims the panel shows) would carry 20% of a paper's sentences
  that now have no honest place, and would give every result Claim a route to its panel's n and test.
- APPARATUS: Dataset, File, Award and attribution records, which exist. No account.

Rests on: 96% and 87% forced into METHOD Claims; every legend is a hub for a median of 3 paragraphs.

**E. A summary restates; it should reuse.** An abstract or a concluding paragraph expresses accounts that
exist, by naming the same Claims. It needs no account of its own. The extraction skill already asks for this
("key findings" written once); the schema change in A is what makes it natural.

**F. What would still have no place.**

| Gap | Size in this corpus |
|---|---|
| A tie between two statements that is not evidence: detail, example, contrast, "this prompted that" | 44% of ties in arguing paragraphs |
| A limitation (and a strength) of the work | 18 sentences (21 counting clauses), 11 of them in the observational study |
| A recommendation or expectation that is not an experiment | most of 29 OUTLOOK sentences |
| Order of steps and parameters of an Activity | 209 "next step" ties in PROCEDURE paragraphs |
| Definitions of terms and symbols | 18 sentences |

The first is the same gap the encoding experiment found from the other side. One typed, non-evidential link
between two Claims or Propositions (elaborates, contrasts, motivates) would cover it.

### A sketch of the schema change

```yaml
Paragraph:
  attributes:
    scientific_accounts:      # was scientific_account, required, single
      range: ScientificAccount
      multivalued: true       # none for a paragraph that only describes
    paragraph_kind:           # optional: PREMISE, REPORT, PROCEDURE, DISPLAY, APPRAISAL, APPARATUS
      range: ParagraphKindEnum
ScientificAccount:
  attributes:
    account_kind:             # optional: PREMISE, REPORT, APPRAISAL
      range: AccountKindEnum
    context:
      required: false         # was true
    raises:                   # widens identified_gaps
      range: Framing
      multivalued: true
```

`Paragraph.scientific_account` is hashed, so this re-mints every Paragraph; nothing else moves.

## 7. How to test it before adopting it

Re-encode the same eight ETS2 units with accounts cut per piece of work and describing paragraphs left
without accounts, and score with the frozen checklist. The proposal predicts three things, each checkable:

1. link typed recall rises from 0.36–0.58, because "responds to" and "result of" ties get fields;
2. records per unit fall, because METHOD and DISPLAY sentences stop becoming Claims;
3. more abstract claims reach both an experiment and a number (3 of 18 today), because each result sits in an
   account with its own Activity.

If the first does not move, the paragraph was not the problem and B should be dropped.

## 8. Limits

- Three papers from one journal: one wet-lab genetics paper, one machine-learning methods paper, one
  observational cohort study. No theory paper, no review, no clinical trial, no short-format paper.
- Labellers and the second labeller are the same model. Agreement measures consistency, not validity. No
  person checked the labels.
- The paragraph-type rule and its two thresholds were chosen after looking at all three papers. It describes
  this corpus; it has not been tested on a fourth.
- The codebook was fixed before labelling and has known soft spots: RESULT against INTERPRETATION for
  capability claims with no data, METHOD against DISPLAY inside legends, and a strength recorded only for the
  first code, so a hedge in a second clause is lost.
- "Where DAPPER can hold it" in section 4 is my mapping of tie types to fields, not something an encoder
  demonstrated.
- The comparison with existing schemes for labelling scientific sentences (argumentative zoning, CoreSC, de
  Waard's discourse segments, Swales's moves) was not done. The functions here were grouped by the record a
  sentence needs, which is the question DAPPER has to answer; whether an existing scheme would serve as well
  is open.

## Files

| File | What it is |
|---|---|
| `paragraphs.jsonl` | the three papers, one paragraph per line, with sentences as offset spans and the pointers in each |
| `paragraphs.labelled.jsonl` | the same with every sentence's labels and each paragraph's one-line gist |
| `sentences.jsonl` | the labels flattened to one sentence per line |
| `paragraph-types.jsonl` | each paragraph's type, role shares, function sequence and restating share |
| `agreement.pairs.jsonl` | both labellings of the doubly labelled sample |
| `codebook-v1.md` | the labelling instructions, frozen before labelling |
| `analysis.md` | every table, regenerated by `analyze.py` |
| `build_corpus.py`, `build_label_inputs.py`, `check_labels.py`, `merge_labels.py`, `analyze.py` | the pipeline, in that order. `build_corpus.py` and section 9 of `analyze.py` read the prepared papers and round-2 encodings under `../runs/`, which is git-ignored; the JSONL files here do not need it |
| `labels/`, `labelling/` | each labeller's output, and what labellers were shown |
