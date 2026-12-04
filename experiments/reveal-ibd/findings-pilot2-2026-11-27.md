# Pilot2 findings, 2026-11-27 (Haiku, DAPPER 0.3.0-a1 at 58a8f37)

Pilot2 reruns step 3 of the pilot on the same INFER and SCREEN output: the same 5 hypotheses and the same fixed
graphs, 2 replicates each, then the blinded judge. What changed:
- **Schema:** evidence basis on Claims; genetics (GenotypeVariable, GeneticAssociation, GeneticEffectEstimate);
  rival hypotheses (`alternative_to`); DiscriminatingExperiment.
- **Step 3 prompt and skill:** one Claim per link; evidence must bear on the link's variables; UNTESTED claims;
  MEASUREMENT premises; no implied extra gap.
- **Harness:** the hypothesis is in the request; the schema excerpt is 44 KB instead of 64 KB.

The changes were tested together, so no single one can be credited with a difference.

## Against the pilot

| Measure | Pilot | Pilot2 |
|---|---|---|
| Gate pass | 10/10 | 10/10 |
| Clean at first check | 4 | 4 |
| Repair rounds, at most | 2 | 3 |
| Supplied links assessed | 26/32 | **32/32** |
| Judge: verdict justified on supplied links (yes / partly / not assessed) | 8 / 15 / 6, and 3 not reviewed | **14 / 15 / 3** |
| Judge calibration, mean | 3.1 | 3.2 (3.5 with the basis-aware rubric, below) |
| Judge fidelity, mean | 4.3 | 4.6 |
| Accounts adding a gap of their own | 10/10 (exactly one each) | **0/10** |
| Ontology or variant term errors | 0 | 0 |
| Recorded commands seen in transcripts | 71/71 | 71/71 |
| Replicates agreeing on the outcome | 4/5 | 3/5 (ICOSLG and NKX2-3 split) |
| Account cost | $6.35 | $7.58 |

## What the new structure was used for

- **Evidence basis.**
  - Stated on 68 of 69 Claims: 9 IN_CONTEXT, 49 BY_ANALOGY, 2 INDIRECT, 8 UNTESTED.
  - The judge found the basis justified on 28 of 32 supplied links and partly on 3; 1 Claim had none.
  - By the contexts check, 2 Claims disagree with their own evidence.
  - Mostly BY_ANALOGY is the honest picture for these hypotheses: almost nothing has been tested in human colon.
- **UNTESTED claims** replaced skipped links: every supplied link now has a Claim.
- **Rivals:**
  - 8 of 10 accounts wrote a rival Hypothesis with its own model, and 6 assessed at least one of its links.
  - The judge rated 8 as "modelled and assessed" and 2 as prose only.
- **Discriminating experiment:**
  - 8 of 10 accounts wrote one, each testing the critical link or the hypothesis, with 2 to 4 estimands.
  - The 2 accounts without one are both ZMIZ1 runs that concluded NOT SUPPORTED. The prompt only requires an
    experiment for a hypothesis that warrants investigation.
  - Judge experiment quality: mean 3.3, with 4 in 7 runs.
  - None used an instrument.
- **Genetics:** used least.
  - 4 runs wrote a GenotypeVariable, 3 a GeneticAssociation, and only the 2 NKX2-3 runs an estimate.
  - 6 runs listed a risk variant or its effect size in `could_not_express`, although the classes exist. Either Haiku
    did not find the guidance, or the sources lacked the numbers (several entries say so).

## The judge's rubric penalised BY_ANALOGY

The calibration rubric penalises "an untested link marked supported". It read every SUPPORTS + BY_ANALOGY claim
whose statement says "untested in colon" as that error. All 7 such claims are BY_ANALOGY, which is exactly what
the schema means by it: supported only by analogy, untested where claimed.

Re-judged with one added sentence (now part of `kit/judge_prompt.txt`; the exact prompt is saved in each job under `runs/pilot2/04_judge_basis/`):

- verdict justified on supplied links: 19 yes / 12 partly / 1 not assessed;
- calibration: 3.5.

Treat this as indicative. The Haiku judge itself varies: its "not assessed" count changed from 3 to 1 on the same
accounts. Adopt the basis-aware rubric for the next round, and re-judge the pilot with it if a like-for-like
number is needed.

## What still goes wrong

1. **Contexts are per graph, not per link** (judge notes on RNASET2 r1 and r2; `could_not_express` in NKX2-3 r2).
   - SCREEN gives one context set per graph, and the harness copies it onto every link.
   - So a mechanism that crosses cell types (epithelium → myeloid cells, stroma → endothelium) puts the epithelial
     cell type on its myeloid links.
   - This is a harness and SCREEN-schema limit, not a DAPPER one: CausalLink already takes its own `contexts`.
2. **Links with two effects.** One ZMIZ1 link asserts goblet *and* Paneth output. A Claim can't dispute one half and
   leave the other untested.
3. **The risk-variant step is missing from the supplied graph.** NKX2-3's hypothesis says risk variants change
   stromal expression, but the graph has no genotype variable, so agents put that step in prose or in
   `could_not_express`.
4. **Evidence still lands on the wrong variable sometimes.** For example, follicle-maturation evidence was put on a
   chemokine-output link, and PNPase-in-HeLa evidence on an RNASET2 link. The prompt rule reduced this but didn't
   remove it.
5. **Link statements that exceed their evidence.** One frozen SCREEN statement reads "…as shown in an epithelial
   model…". The SCREEN fix is in place, but pilot2 reused the old graphs.
6. **Association kind.** Two runs had a candidate-gene meta-analysis, not a GWAS, and `GeneticAssociationKindEnum`
   has no value for it.
7. **Experiments in mouse for human propositions.** The contexts show it, but nothing flags it.

## Proposed next changes

- **SCREEN schema and prompt:**
  - contexts per link (or per variable);
  - one effect variable per link;
  - when the hypothesis names a risk variant, a genotype variable and a genotype → expression link.
- **DAPPER:** add `CANDIDATE_GENE` to `GeneticAssociationKindEnum`.
- **Harness check, as advisories:**
  - a hypothesis or evidence that names an rsID but no GenotypeVariable;
  - an experiment whose contexts differ from those of the propositions it tests.
- **Judge:** adopt the basis-aware rubric.
- **Optional, if item 4 persists:** an EvidenceItem slot naming the variable it bears on, so "evidence on the wrong
  variable" becomes checkable.

Then run pilot3 with a fresh SCREEN, since items 1 to 3 and 5 are SCREEN changes.
