# Record patterns for encoding a paper

Each pattern shows the records for one kind of thing a paper says. Ids are draft ids; the `urn:paper:…` ids are
supplied by the checker. The examples are invented (the "Gene X" study of `examples/example_account_collection.yaml`,
which is the same patterns as one minted, linted document).

Contents: 1. a result with a number · 2. a statement about earlier work · 3. a stated inference · 4. framing ·
5. a cited data source or tool · 6. a methods paragraph (PROCEDURE) · 7. a figure legend (DISPLAY) and its
panels · 8. a causal assertion · 9. a genetic association · 10. what the unit file looks like · 11. a model's
description (MODEL)

## Fields the checker requires

Each of these has cost an encoding a failed check. The examples below follow them.

- A Claim names its scores in `has_score` (a list of ClaimScore ids). There is no `scores` field.
- A ClaimScore holds at least one statistic: `value`, `p_value`, `sample_size`, `statistical_test`,
  `interval_lower`, `interval_upper` or `standard_error`. `sample_unit` says what `sample_size` counts, so it
  never stands alone.
- An EvidenceItem with `source_claims` also needs `target_proposition`, `direction`, `explanation` and
  `context`.
- A ScientificAccount has an `account_kind` that fits its unit (the skill's section 4, Step 0).

Contexts, one of each kind, sorted by `context_type`. A mouse result at embryonic day 11.5, in the forelimb:

```yaml
contexts:
  - {context_type: DevelopmentalStageContext, developmental_stage: "MmusDv:0000026"}   # Theiler stage 19, E11.5
  - {context_type: OrganismContext, organism: "NCBITaxon:10090"}
  - {context_type: TissueContext, tissue: "UBERON:0002102"}                          # forelimb
scope: "Forelimbs at E11.5."
```

## 1. A result with a number

> Silenced cells released about 40% less insulin than control cells (Fig. 1a; n = 6 cultures, P < 0.01,
> two-sided t-test).

```yaml
propositions:
  - id: urn:draft:prop-main-03-1
    statement: Cultured beta cells in which Gene X was silenced released about 40% less insulin than control cells.
    proposition_kind: RESULT
    about_entities: [HGNC.SYMBOL:GENEX]          # looked up, never recalled
    scope: Cultured cells, after silencing of Gene X.      # a condition with no context kind
    contexts:
      - {context_type: CellTypeContext, cell_type: "CL:0000169"}   # only because the unit says beta cells
claim_scores:
  - id: urn:draft:score-main-03-1
    score_kind: MEASUREMENT
    value: 40
    unit: "%"
    value_qualifier: APPROXIMATELY               # "about"
    metric: relative reduction in insulin release
    interpretation: Insulin released by silenced cells relative to control cells, as a percentage reduction.
    p_value: 0.01
    p_value_qualifier: LESS_THAN                 # "P < 0.01"
    statistical_test: two-sided t-test
    sample_size: 6
    sample_unit: cultures
claims:
  - id: urn:draft:claim-main-03-1
    proposition: urn:draft:prop-main-03-1
    statement: Silenced cells released about 40% less insulin than control cells (n = 6 cultures, P < 0.01, two-sided t-test).
    assertion_strength: ASSERTED
    has_score: [urn:draft:score-main-03-1]
    was_generated_by: urn:draft:act-silencing    # the experiment, from shared.yaml
```

The Paragraph anchors the Claim on the whole clause, parenthesis included, and the checker adds
`was_derived_from: [urn:paper:item-Fig1]` and `source_locator: Fig. 1a`:

```yaml
    citations:
      - target_id: urn:draft:claim-main-03-1
        exact_text: Silenced cells released about 40% less insulin than control cells (Fig. 1a; n = 6 cultures, P < 0.01, two-sided t-test)
```

An interval: `interval_lower: 0.85`, `interval_upper: 1.16`, `interval_type: 95% confidence interval`,
`interval_kind: CONFIDENCE_INTERVAL`. It goes on the score of the number it surrounds: the confidence interval
of a difference is on a score for the difference (with no `value` when the paper does not print it), not on
the score of the test statistic reported beside it. The checker warns when a `value` lies outside its interval.
A count: `score_kind: COUNT`, `value: 240`, `value_qualifier: GREATER_THAN` for "over 240 risk loci".
An approximate bound: "fewer than about 30 patients" is `value: 30`, `value_qualifier: LESS_THAN`,
`value_approximate: true`.

A result with statistics but no value ("phagocytosis was markedly reduced (n = 7 donors, two-sided Wilcoxon
test, P < 0.05)") is a score without `value`, `score_kind` or `metric`:

```yaml
  - id: urn:draft:score-main-07-15
    interpretation: Difference in phagocytosis index between edited and unedited macrophages.
    statistical_test: two-sided Wilcoxon signed-rank test
    p_value: 0.05
    p_value_qualifier: LESS_THAN
    sample_size: 7
    sample_unit: donors
```

A span of several estimates ("HRs ranged from 1.62 to 1.88 for Black, South Asian and mixed ethnicities") is
a score without `value`:

```yaml
  - id: urn:draft:score-main-07-3
    score_kind: EFFECT_ESTIMATE
    metric: hazard ratio
    interval_kind: ESTIMATE_RANGE
    interval_lower: 1.62
    interval_upper: 1.88
    interval_type: hazard ratios for Black, South Asian and mixed ethnicity
    interpretation: Hazard of COVID-19 death in each of three ethnic groups relative to white people, fully adjusted.
```

No `relation_kind` here: a statement that reports the values of two groups asserts no relation between two
things. "Silencing Gene X reduced insulin release" attributes the change to the silencing, and is `CAUSATION`.
`MEASUREMENT` is for one quantity reading out another ("pLDDT indicates local accuracy"), `ASSOCIATION` for
co-variation. And no `direction`: this is a plain assertion, not an assessment of a proposition someone framed.

## 2. A statement about earlier work

> …consistent with an earlier report in mouse islets [1].

The authors assert it; the cited paper is the evidence. No snippet: the cited paper was not read.

```yaml
propositions:
  - id: urn:draft:prop-main-03-2
    statement: An earlier study reported reduced insulin secretion in mouse islets lacking Gene X.
    proposition_kind: RESULT
    contexts:
      - {context_type: OrganismContext, organism: "NCBITaxon:10090"}
evidence_items:
  - id: urn:draft:ev-main-03-2-CR1
    target_proposition: urn:draft:prop-main-03-2
    direction: SUPPORTS
    reference: urn:paper:ref-CR1
    explanation: The article cites its reference 1 for this finding.
claims:
  - id: urn:draft:claim-main-03-2
    proposition: urn:draft:prop-main-03-2
    statement: An earlier report found the same in mouse islets.
    assertion_strength: ASSERTED
    has_evidence: [urn:draft:ev-main-03-2-CR1]
```

The evidence item has a `direction`; the Claim does not. A cited study's own setting (its cohort, species,
country) goes in the Proposition's `contexts` or `scope`, as for the paper's own results.

"…as shown in several studies [3–6]" is four evidence items, one per reference. When a sentence cites different
references for different parts ("X binds Y [3] and represses Z [4]"), each part is its own Proposition with its
own reference. A reference that only names a thing ("the Protein Data Bank [5]", "our earlier system [10]")
supports no statement: it is something an Activity used (pattern 5), or it stays a pointer.

## 3. A stated inference

> Gene X may therefore act in the secretory pathway.

"Therefore" is a link from the result to the interpretation; "may" is its strength.

```yaml
propositions:
  - id: urn:draft:prop-main-03-3
    statement: Gene X acts in the secretory pathway of beta cells.
    proposition_kind: BIOLOGICAL_INTERPRETATION
    about_entities: [HGNC.SYMBOL:GENEX]
evidence_items:
  - id: urn:draft:ev-main-03-3
    source_claims: [urn:draft:claim-main-03-1]
    target_proposition: urn:draft:prop-main-03-3
    direction: SUPPORTS
    explanation: The article infers a role in the secretory pathway from the reduced insulin release.
    context: Inference from one perturbation readout in cell culture.
claims:
  - id: urn:draft:claim-main-03-3
    proposition: urn:draft:prop-main-03-3
    statement: Gene X may therefore act in the secretory pathway.
    assertion_strength: SUGGESTED
    has_evidence: [urn:draft:ev-main-03-3]
```

`explanation` and `context` say what the paper says about the link. They are attributed to the authors, so
they hold no remark of yours about the encoding.

**A key finding needs this most.** The abstract's "Here we show that X" and the discussion's "Together, these
results establish X" are conclusions drawn from results. The shared Claim for X gets one evidence item per
result it rests on, with those result Claims in `source_claims`, written when you reach the results. Without
them the paper's headline cannot be followed to an experiment or a number, which is the first thing anyone
building on the paper needs.

"Consistent with [result B]" is the same shape with B's Claim in `source_claims` and the agreeing result as
target; say "presented as consistent with" in the explanation. A discussion paragraph that interprets a result
of the Results section cites that result's Claim, from whichever file holds it.

## 4. Framing

The paper's framing, in `shared.yaml`, from the abstract or introduction:

```yaml
knowledge_gaps:
  - id: urn:draft:gap-paper
    text: What role does Gene X play in insulin secretion?
    gap_description: The contribution of Gene X to insulin secretion has not been established.
    gap_kind: KNOWLEDGE_GAP
    about_entities: [HGNC.SYMBOL:GENEX]
```

A unit's own hypothesis ("To test whether Gene X contributes to insulin secretion, …"): the Proposition it puts
forward, wrapped in a Hypothesis, listed in that unit's `framing`, and anchored like a Claim.

```yaml
hypotheses:
  - id: urn:draft:hyp-main-03
    proposition: urn:draft:prop-role
    text: Gene X contributes to insulin secretion.
scientific_accounts:
  - id: urn:draft:account-main-03
    account_kind: REPORT
    framing: [urn:draft:hyp-main-03]
```

A results or discussion unit that words no aim of its own: `framing: [urn:draft:gap-paper]`. A methods
paragraph or legend: no `framing`. A gap the unit *arrives at* ("how Gene X is
regulated remains unknown") is a KnowledgeGap in `identified_gaps`, with `concerns` (a list) naming the
Propositions whose truth is the missing knowledge, or the results the gap was drawn from. A discussion that
restates a gap an earlier unit gave names that KnowledgeGap; it does not write a second one.

```yaml
knowledge_gaps:
  - id: urn:draft:gap-main-22-ethnicity
    gap_kind: KNOWLEDGE_GAP
    gap_description: Why people from non-white backgrounds were at higher risk of COVID-19-related death.
    concerns: [urn:draft:prop-main-07-black, urn:draft:prop-main-07-south-asian]
```

## 5. A cited data source or tool

> Fine-mapping used summary statistics from a published GWAS [3], with SuSiE [18].

Neither citation is evidence for a statement: the Activity used them.

```yaml
datasets:
  - id: urn:draft:ds-gwas
    name: GWAS summary statistics used for fine-mapping
    description: Summary statistics of the published genome-wide association study the article fine-mapped.
    is_described_by: [urn:paper:ref-CR3]
activities:
  - id: urn:draft:act-finemapping
    name: Statistical fine-mapping of the locus
    software_name: SuSiE
    description: Statistical fine-mapping of the association using published summary statistics.
used_edges:
  - {subject: urn:draft:act-finemapping, predicate: "prov:used", object: urn:draft:ds-gwas}
  - {subject: urn:draft:act-finemapping, predicate: "prov:used", object: urn:paper:ref-CR18}
```

Data the paper **produced** and deposited, with the accession the data-availability statement prints (that
statement is then declined; its content is here):

```yaml
datasets:
  - id: urn:draft:ds-silencing-rnaseq
    name: RNA-seq data of Gene X-silenced beta cells
    description: RNA-seq data of the silencing experiment, deposited at GEO.
    alternate_identifier: ["GEO:GSE000000"]      # as the paper prints it
    identifier_type: accession
    was_generated_by: urn:draft:act-silencing      # an Activity of this encoding
```

Record only the Datasets of Activities the encoding has: one generated by an experiment nothing else records
cannot be reached from the accounts, and the checker reports it.

## 6. A methods paragraph: a PROCEDURE account

> Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control and
> stimulated with 16.7 mM glucose for 1 h. Insulin in the supernatant was measured by ELISA.

It argues nothing: it says what was done. The record is the steps of the Activity the result Claims name
(pattern 1's `urn:draft:act-silencing`), written into that Activity in `shared.yaml`. Every term was looked up;
the comment is its label.

```yaml
# output/shared.yaml
activities:
  - id: urn:draft:act-silencing
    name: Gene X silencing and insulin release assay
    steps:
      - technique: OBI:0001152                              # transfection
        participants:
          - {participation: HAS_INPUT, entity: CL:0000169}                                     # type B pancreatic cell
          - {participation: HAS_INPUT, entity_label: short interfering RNA against Gene X, role: OBI:0000847}   # test substance role
          - {participation: HAS_INPUT, entity_label: non-targeting short interfering RNA, role: OBI:0000214}    # negative reference substance role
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
```

```yaml
# output/units/methods-04.yaml
scientific_accounts:
  - id: urn:draft:account-methods-04
    account_kind: PROCEDURE
    describes: [urn:draft:act-silencing]
paragraphs:
  - id: urn:draft:para-methods-04
    location: methods-04
    scientific_account: urn:draft:account-methods-04
    step_spans:
      - {activity: urn:draft:act-silencing, step: 1, exact_text: "Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control"}
      - {activity: urn:draft:act-silencing, step: 2, exact_text: "stimulated with 16.7 mM glucose for 1 h"}
      - {activity: urn:draft:act-silencing, step: 3, exact_text: "Insulin in the supernatant was measured by ELISA."}
```

No Propositions, no Claims, no `context` needed. The two siRNAs have no identifier, so each is an
`entity_label`; the cells, the glucose and the insulin do, so each is an `entity`. The control is told apart
from the test reagent by its role, not by a second step.

"TPP macrophages were generated as described previously" is a step that runs another Activity:
`{has_part: urn:draft:act-tpp-differentiation}`, where that Activity is named and may have no steps of its own.
"…using limma with voom (ref. 52)" is a step whose technique is the analysis and whose participant is the tool:
`{participation: HAS_PARTICIPANT, entity: urn:paper:ref-CR52}`. A setting with no ontology term uses a DAPPER
`setting` (`ANALYSIS_THRESHOLD` for "FDR < 0.05", `REPLICATE_COUNT` for "three biological replicates").

## 7. A figure legend: a DISPLAY account

> Gene X silencing lowers insulin release. a, Insulin released by control and Gene X-silenced beta cells. Bars
> show the mean and s.e.m. of n = 6 cultures.

The account describes the figure (the checker adds `describes: [urn:paper:item-Fig1]`) and holds no Claims.
What the panel shows and what the bars mean go in `context`, in the legend's words. The title restates pattern
1's finding, so the Paragraph anchors it as a citation of that Claim, and the n goes on that Claim's score.

```yaml
scientific_accounts:
  - id: urn:draft:account-fig-01
    account_kind: DISPLAY
    context: Panel a shows insulin released by control and Gene X-silenced beta cells; bars show the mean and s.e.m. of n = 6 cultures.
paragraphs:
  - id: urn:draft:para-fig-01
    location: fig-01
    scientific_account: urn:draft:account-fig-01
    citations:
      - {target_id: urn:draft:claim-main-03-1, exact_text: "Gene X silencing lowers insulin release."}
```

If the legend gives the n or the test and the sentence did not, add them to the score of pattern 1; if the
sentence gave no value, they make a score without one (pattern 1).

The panel a Claim rests on is a record of its own, in `shared.yaml`, and the Claim derives from it:

```yaml
panels:
  - id: urn:draft:panel-fig1-a
    part_of: urn:paper:item-Fig1
    panel_label: a
    description: Insulin released by control and Gene X-silenced beta cells.
claims:
  - id: urn:draft:claim-main-03-1
    was_derived_from: [urn:draft:panel-fig1-a]    # the checker keeps source_locator "Fig. 1a"
```

## 8. A causal assertion

Only where the paper says that changing one thing changes another ("deleting the enhancer reduced ETS2
expression"). The relata are variables: an entity plus the aspect that varies.

```yaml
causal_variables:
  - {id: urn:draft:var-enhancer, description: Presence of the enhancer at the locus, aspect: PRESENCE}
  - {id: urn:draft:var-expression, description: ETS2 expression in macrophages, entity: "HGNC.SYMBOL:ETS2", aspect: EXPRESSION}
causal_links:
  - id: urn:draft:link-enhancer-expression
    statement: In human macrophages, the enhancer at the locus increases ETS2 expression.
    relation_kind: CAUSATION
    cause: urn:draft:var-enhancer
    effect: urn:draft:var-expression
    causal_relation: CONTRIBUTES_TO      # CAUSES only when the paper presents it as the main difference-maker
    effect_direction: INCREASES
    proposition_kind: BIOLOGICAL_INTERPRETATION
```

The Claim on the link has `has_evidence` naming the result Claim (the deletion experiment), with
`evidence_design: EXPERIMENTAL_INTERVENTION` and `measured_variables` naming what was set and read out. A
CausalLink takes no `subject_entity`, `relation` or `object_entity`. See `<DAPPER>/docs/guides/causality.md`
before writing a `mechanistic_models` record for a whole chain.

## 9. A genetic association

A variant is a `GenotypeVariable` (`entity: dbSNP:rs…`, `aspect: GENOTYPE`, `effect_allele`); what a GWAS or QTL
study reports is a `GeneticAssociation` assessed by a Claim whose score is a `GeneticEffectEstimate`. Follow
`<DAPPER>/examples/example_genetic_discriminating_account.yaml`. When the paper gives a haplotype or a locus
and no single variant, write an ordinary Proposition with `relation_kind: ASSOCIATION` and say so in
`could_not_express.json` if the distinction mattered.

## 10. A unit file, whole

```yaml
# output/units/main-03.yaml
propositions: [...]        # patterns 1 to 3
claim_scores: [...]
evidence_items: [...]
claims: [...]
hypotheses: [...]
scientific_accounts:
  - id: urn:draft:account-main-03
    name: Silencing Gene X lowers insulin release
    account_kind: REPORT
    framing: [urn:draft:hyp-main-03]
    context: Gene X was silenced in cultured beta cells and insulin release compared with control cells.
    component_claims: [urn:draft:claim-main-03-1, urn:draft:claim-main-03-2, urn:draft:claim-main-03-3]
    conclusion_claims: [urn:draft:claim-main-03-3]
paragraphs:
  - id: urn:draft:para-main-03
    location: main-03
    scientific_account: urn:draft:account-main-03
    citations:
      - {target_id: urn:draft:hyp-main-03, exact_text: "Gene X contributes to insulin secretion"}
      - {target_id: urn:draft:claim-main-03-1, exact_text: "Silenced cells released about 40% less insulin than control cells (Fig. 1a; n = 6 cultures, P < 0.01, two-sided t-test)"}
      - {target_id: urn:draft:claim-main-03-2, exact_text: "consistent with an earlier report in mouse islets [1]"}
      - {target_id: urn:draft:claim-main-03-3, exact_text: "Gene X may therefore act in the secretory pathway."}
```

No `text`, no offsets, no pointers, no attribution, no collection: the checker supplies them. A methods unit's
file is pattern 6's second block; its steps live on the shared Activity.

## 11. A model's description: a MODEL account

> The network has two stages. First, the trunk processes the inputs through 48 Evoformer blocks to produce an
> MSA representation and a pair representation. Second, the structure module turns them into 3D coordinates.

The paragraph says what the model is, not what it showed. Its stages are the steps of the Activity that is the
model's computation, in `shared.yaml`; the account describes that Activity and holds no Claims.

```yaml
# output/shared.yaml
activities:
  - id: urn:draft:act-model
    name: The network's computation, from inputs to coordinates
    steps:
      - technique_label: Evoformer trunk           # an EDAM operation when one fits; looked up, never recalled
        participants:
          - {participation: HAS_INPUT, entity_label: multiple sequence alignment}
          - {participation: HAS_OUTPUT, entity_label: pair representation}
        # "48 blocks" is a size of the model with no setting kind yet: it stays in the quoted words
      - technique_label: structure module
        participants:
          - {participation: HAS_OUTPUT, entity_label: atomic coordinates}
# output/units/main-05.yaml
scientific_accounts:
  - id: urn:draft:account-main-05
    account_kind: MODEL
    describes: [urn:draft:act-model]
paragraphs:
  - id: urn:draft:para-main-05
    location: main-05
    scientific_account: urn:draft:account-main-05
    step_spans:
      - {activity: urn:draft:act-model, step: 1, exact_text: "the trunk processes the inputs through 48 Evoformer blocks"}
      - {activity: urn:draft:act-model, step: 2, exact_text: "the structure module turns them into 3D coordinates"}
```

How accurate the model's predictions were is a REPORT Claim generated by the Activity that ran the model on a
benchmark, not part of this account.
