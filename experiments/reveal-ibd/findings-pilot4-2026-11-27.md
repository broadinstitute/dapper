# Pilot4 findings, 2026-11-27 (Haiku, DAPPER 0.3.0-a1 at 7aedace)

Pilot4 reruns step 3 on pilot3's frozen INFER and SCREEN (the same 9 hypotheses and graphs, 2 replicates each).
What changed:
- **DAPPER:** `EvidenceItem.measured_variables`, and a check that IN_CONTEXT or BY_ANALOGY needs evidence that
  measured the link's own cause and effect;
- **Prompt and skill:** BY_ANALOGY against INDIRECT with worked examples; whole-system results on a total-effect
  CausalEstimand; variants recorded without numbers; every experiment arm structured; rivals that are true
  alternatives;
- **Request:** `composed_effects`, the sign each graph implies from source to sink.

The judge rubric is the same as pilot3's.

## Against pilot3

| Measure | Pilot3 | Pilot4 |
|---|---|---|
| Accounts passing the check | 18/18 | 18/18 |
| Evidence naming its measured variables | 0/170 | 204/222 |
| Evidence basis (in context / analogy / indirect / untested) | 20 / 85 / 5 / 13 | 28 / 63 / **51** / 6 |
| Judge: basis justified on supplied links (yes / partly) | 37 / 19 | **45 / 11** |
| Claims on the hypothesis as a whole | 5 | **0** |
| Claims on a total-effect estimand | 0 | **24** |
| Accounts with a GenotypeVariable / GeneticAssociation | 3 / 3 | **8 / 8** |
| Discriminating experiment recorded | 13/18 | 15/18 |
| Judge experiment quality, mean | 2.89 | **3.28** |
| Rivals modelled and assessed | 17/18 | 17/18 |
| Judge: verdict justified on supplied links (yes / partly / no) | 25 / 30 / 0 | 17 / 36 / 1 |
| Judge calibration, mean | 3.33 | 3.17 |
| Judge model–report agreement, mean | 4.06 | 3.72 |
| Replicates agreeing on the outcome | 6/9 | 5/9 |
| Cost | $13.81 | $15.31 |

## Reading it

The behaviour we asked for happened:
- Indirect evidence is now called INDIRECT rather than BY_ANALOGY (5 → 51), and the judge agrees with the basis
  more often.
- Whole-animal results moved off the hypothesis onto total-effect estimands.
- More accounts record their variant.
- Experiments improved.

The judge's verdict scores fell for a reason the notes make plain: the structure now shows what it used to hide.
- **SUPPORTS on INDIRECT evidence reads as over-reading.** A link marked SUPPORTS whose only evidence is on a
  neighbouring variable (DLST for DLD; intramitochondrial degradation for release) is now visibly indirect, and
  the judge marks the direction "partly". In pilot3 the same evidence was labelled BY_ANALOGY and passed more
  often.
- **The conclusion now rests on the estimand, not the links.** When the total-effect estimand is DISPUTED (a
  knockout's colitis result) while the mechanism's links read SUPPORTS, the report's conclusion follows the
  estimand. The judge calls the structure unable to say how the two combine (ELF1, ICOSLG, IPMK).

## What the notes say is missing

1. **An estimand has no predicted direction.** "SUPPORTS" or "DISPUTES" on a CausalEstimand is ambiguous, because
   an estimand is a quantity, not a claim about which way it goes. ZMIZ1 r2 wrote its estimand in the hypothesis's
   direction while the graph composes the opposite; IPMK r2 says the DISPUTES "is read against prose". The
   estimand needs the change the model predicts (`predicted_change`, as an experiment's predictions already have),
   so a Claim's direction reads against it.
2. **An unresolved direction is forced into SUPPORTS.** NKX2-3 (both replicates), DLD r2 and RNASET2 r1 mark
   SUPPORTS while saying the direction is unresolved or untested. EvidenceDirectionEnum already has UNKNOWN; the
   prompt lists only SUPPORTS, DISPUTES, MIXED and NEUTRAL. Allow UNKNOWN for evidence that bears on a link but
   leaves its direction open.
3. **INDIRECT support needs its own standard.** Say what an INDIRECT SUPPORTS means: the neighbouring evidence
   implies the link, not merely sits near it. Give the judge the same rule.
4. **Measured variables are sometimes wrong**:
   - REV3L r1 lists the target crypt pool for mouse fibroblast data;
   - ELF1 r1 names variables its snippets don't measure.

   The check can only test them against the claim's basis, not the snippet.
5. **A non-specific intervention** (Ftsj1 loss removes Nm32 and Nm34 together) can't be flagged.
6. **The variant is an LD proxy** (RNASET2 r2 records rs2149092 where the source tagged an LD partner).

## Proposed next changes

- **DAPPER:** `CausalEstimand.predicted_change` (`PredictedChangeEnum`: the change the estimand's model predicts),
  and a check that a Claim with a direction on an estimand has one.
- **Prompt and skill:**
  - allow UNKNOWN;
  - define INDIRECT SUPPORTS;
  - name in `conclusion_claims` both the critical link's Claim and the total-effect Claim, and say in the report how
    they combine;
  - set the estimand's `predicted_change` from `composed_effects`, not from the hypothesis wording.
- **Judge:** the same INDIRECT standard; read a Claim on an estimand against its `predicted_change`.
