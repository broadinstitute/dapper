# Record patterns for encoding a paper

Each pattern shows the records for one kind of thing a paper says. Ids are draft ids; the `urn:paper:…` ids are
supplied by the checker. The examples are invented (the "Gene X" study of `examples/example_account_collection.yaml`,
which is the same patterns as one minted, linted document).

Contents: 1. a result with a number · 2. a statement about earlier work · 3. a stated inference · 4. framing ·
5. a cited data source or tool · 6. a methods paragraph · 7. a figure legend · 8. a causal assertion ·
9. a genetic association · 10. what the unit file looks like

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

An interval: `interval_lower: 0.85`, `interval_upper: 1.16`, `interval_type: 95% confidence interval`.
A count: `score_kind: COUNT`, `value: 240`, `value_qualifier: GREATER_THAN` for "over 240 risk loci".

No `relation_kind` here: a statement that reports a value asserts no relation between two things.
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
    assertion_strength: SPECULATED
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
    framing: [urn:draft:hyp-main-03]
```

A results or discussion unit that words no aim of its own: `framing: [urn:draft:gap-paper]`. A methods
paragraph or legend: no `framing`. A gap the unit *arrives at* ("how Gene X is
regulated remains unknown") is a KnowledgeGap in `identified_gaps`, with `concerns` naming the Proposition
whose truth is the missing knowledge when there is one.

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

## 6. A methods paragraph

> Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control and
> stimulated with 16.7 mM glucose for 1 h. Insulin in the supernatant was measured by ELISA.

```yaml
propositions:
  - id: urn:draft:prop-methods-04-1
    statement: Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control and stimulated with 16.7 mM glucose for 1 h.
    proposition_kind: METHOD
  - id: urn:draft:prop-methods-04-2
    statement: Insulin in the culture supernatant was measured by ELISA.
    proposition_kind: METHOD
claims:
  - {id: urn:draft:claim-methods-04-1, proposition: urn:draft:prop-methods-04-1, assertion_strength: ASSERTED}
  - {id: urn:draft:claim-methods-04-2, proposition: urn:draft:prop-methods-04-2, assertion_strength: ASSERTED}
scientific_accounts:
  - id: urn:draft:account-methods-04
    name: "Methods: silencing and insulin assay"
    context: The procedure behind the insulin-release measurement.
    component_claims: [urn:draft:claim-methods-04-1, urn:draft:claim-methods-04-2]
paragraphs:
  - id: urn:draft:para-methods-04
    location: methods-04
    scientific_account: urn:draft:account-methods-04
    describes: [urn:draft:act-silencing]         # the Activity the result claims name in was_generated_by
    citations:
      - {target_id: urn:draft:claim-methods-04-1, exact_text: "Beta cells were transfected with a short interfering RNA against Gene X or a non-targeting control and stimulated with 16.7 mM glucose for 1 h."}
      - {target_id: urn:draft:claim-methods-04-2, exact_text: "Insulin in the supernatant was measured by ELISA."}
```

Keep one METHOD Proposition per step a result depends on, not per reagent. A count the paragraph reports
("2,423 participants were recalled") is a RESULT with a `COUNT` score.

## 7. A figure legend

> Gene X silencing lowers insulin release. a, Insulin released by control and Gene X-silenced beta cells. Bars
> show the mean and s.e.m. of n = 6 cultures.

The title restates a finding: the account lists the result Claim of pattern 1, and the Paragraph anchors it on
the title. What the bars show is a METHOD statement. The checker adds `describes: [urn:paper:item-Fig1]`.

```yaml
scientific_accounts:
  - id: urn:draft:account-fig-01
    context: Legend of the figure that shows the insulin-release measurement.
    component_claims: [urn:draft:claim-main-03-1, urn:draft:claim-fig-01-bars]
```

If the legend gives the n or the test and the sentence did not, add them to the score of pattern 1.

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

No `text`, no offsets, no pointers, no attribution, no collection: the checker supplies them.
