# Pilot findings, 2026-11-27 (Haiku, DAPPER 0.3.0-a1 at 918e1d9)

Experiment `runs/pilot`: the top 20 IBD genes, no research interest; INFER → SCREEN (causal graph) → 5 hypotheses ×
2 account replicates → blinded judge. Everything ran on Haiku.

## Cost

| Stage | Result | Cost |
|---|---|---|
| INFER | 11 of 20 leads kept | $0.015 |
| SCREEN | 5 of 11 retained; all 5 graphs usable; every context term a real, current OLS term | $0.56 |
| Accounts | 10 runs, 52–95 turns, 8–15 min each | $6.35 ($0.39–0.87 per run) |
| Judge | 10 runs | $0.09 |

## What worked

- **The gate:** all 10 accounts pass. 4 were clean at the first check and the other 6 within 2 rounds.
- **No invented ontology terms:** 0 errors across 399 context terms, verified against OLS and Cellosaurus.
- **Provenance:** every recorded fetch command matches a Bash call in the transcript (71 of 71).
- **The graph is used as designed:**
  - All 10 accounts have a Claim on the critical link, and all 10 list it as a gap.
  - All 10 give every evidence item contexts and an evidence design.
  - 6 assess every link; ICOSLG (r1, r2), RNASET2 (r2) and ZMIZ1 (r2) each skipped some.
  - 3 accounts wrote a derived model to qualify a direction or add an intermediate, keeping the mechanism.
- **Fidelity:** the judge scored 4–5 on all 10. No account swapped the mechanism.
- **Replicate agreement:** the outcome matched for 4 of 5 hypotheses. ICOSLG split: "not supported" in r1,
  "requires further evidence" in r2.

## What did not

- **Calibration is the weak point.** The judge scored it 3 in 9 of 10 runs. It found a claim's direction justified
  by its snippets in only 10 of 26 assessed links. Its notes name the causes:
  - **The schema can't express "supported only by analogy, untested in the target context".** Agents forced it
    into SUPPORTS (on HeLa or mouse data) or DISPUTES (absence of colon data). The prompt asks for five evidential
    statuses (demonstrated, analogue, indirect, untested, contradicted), but a Claim has only a direction.
  - **Evidence pinned to the wrong link.** Evidence about endothelial output was attached to a chemokine-output
    link, and Notch-target data to a ZMIZ1 link. Nothing says which variable an evidence item bears on.
  - **Claims at the wrong level.** Several put link-level evidence on the whole hypothesis proposition, merging
    supporting and disputing evidence about different steps.
  - **Mislabelled and double-counted evidence.** Some NEUTRAL items are really counter-evidence, and one study was
    counted twice as two DISPUTES items.
- **The uniformity is suspicious.** Every account has exactly one gap of its own, and every critical link is
  "both" claimed and listed. The prompt probably pushes this. Distinguish requirement from habit.

## What agents could not express (`could_not_express.json`, 28 entries)

| Theme | Runs |
|---|---|
| A discriminating experiment (perturbation, model, readouts, contrasting predictions) | 5 |
| A risk allele or eQTL as a causal step (genotype → expression), with its direction and size | 5 |
| Competing mechanisms as alternative models | 2 |
| Signs composed along opposing routes (RNASET2: loss both raises and lowers inflammation) | 1 + judge |
| A measurement premise ("expression is lower in inflamed colonocytes"), which isn't causal | 1 |
| Absence of evidence as a finding | 1 |
| The hypothesis statement wasn't in the request (a harness bug) | 1 |

## Proposed changes

**DAPPER schema**

1. **A Claim-level evidential status for causal links.** For example `support_context: DEMONSTRATED_IN_CONTEXT |
   ANALOGUE_ONLY | INDIRECT | UNTESTED | CONTRADICTED`. It could be derived from evidence contexts, or stated. This
   is the main calibration fix.
2. **The discriminating experiment as an Intervention-based plan.** Already deferred, now with the strongest
   signal: 5 of 10 runs asked for it.
3. **Genetic variants as cause variables.** A variant entity prefix (dbSNP `rs`) and an aspect for genotype or
   allele dosage. An eQTL becomes a CausalLink from genotype to expression, and its effect size a ClaimScore.
4. **Alternative models.** A way for an account to hold a competing MechanisticModel, for example a second
   Hypothesis framing marked as an alternative. This also gives `strongest_alternative` a typed home.
5. (Later) **Composing signs along paths.** This is SCM territory; for now, state the net prediction as its own
   CausalLink.

**Prompts and skill**

- **SCREEN:** a link statement states the relationship only, never its evidence ("…as shown in…").
- **Step 3:**
  - Claim per link, not on the whole hypothesis, unless deliberately summarising.
  - Each evidence item must bear on that link's cause or effect.
  - Don't count one study twice.
  - A NEUTRAL item that cuts against a link is DISPUTES.
  - Measurement premises go in plain Propositions with `relation_kind: MEASUREMENT`.
- Drop the implied "add one gap of your own".

**Harness**

- Put the hypothesis statement in `account-request.json`.
- Trim the 60 KB schema excerpt: one run overflowed Read on it.
- Since this pilot ran, gene-set `source`s are carried and enforced (below).

## Gene-set sources (claims repository)

- `pigean-cfde` rows carry `columns.source`: an IGVF dataset accession, GEO series, KPMP sample, or just the library
  (RummaGEO, GTEx).
- The `cfde_gene_set` claim template and the GeneSet objects drop it. reveal-claims doesn't send it, and the
  lineage stops at extractor Activities and unstored C2M2File nodes.
- The harness now passes `source` to the agents, and the check requires evidence citing a CFDE gene-set claim to
  name it.
- Proposed upstream: put `{row.source}` in the template's evidence context, and derive GeneSets from a typed
  source-dataset record.
