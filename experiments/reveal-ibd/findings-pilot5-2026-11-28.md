# Pilot5 findings, 2026-11-28 (Haiku, DAPPER 0.3.0-a1 at 9cd9691)

Pilot5 reruns step 3 on pilot3's frozen INFER and SCREEN (the same 9 hypotheses and graphs, 2 replicates each).

What changed since pilot4:
- **DAPPER:** `CausalEstimand.predicted_change`, the change the estimand's model predicts. The check refuses a
  Claim with a direction on an estimand that has none.
- **Prompt and skill:**
  - UNKNOWN direction for evidence that leaves the sign open;
  - the standard for INDIRECT SUPPORTS: the evidence on another variable must imply the link;
  - `predicted_change` taken from `composed_effects`, flipped for a knockout;
  - `conclusion_claims` hold both the critical link's Claim and the total-effect Claim, and the report says how
    they combine.
- **Judge:** the same INDIRECT standard and UNKNOWN. A Claim on an estimand reads against its `predicted_change`.

Because the rubric changed, pilot4's accounts were re-judged with the new rubric (`runs/pilot4j`). The pilot4j
column isolates the account changes. The pilot4 column is the old rubric.

## Against pilot4

| Measure | Pilot4 (old rubric) | Pilot4 (new rubric) | Pilot5 |
|---|---|---|---|
| Accounts passing the check | 18/18 | 18/18 | 18/18 |
| Judge: verdict justified on supplied links (yes / partly / no) | 17 / 36 / 1 | 24 / 32 / 3 | **38 / 20 / 0** |
| Judge: basis justified (yes / partly / no) | 45 / 11 / 0 | 40 / 20 / 0 | 39 / 18 / 1 |
| Judge calibration, mean | 3.17 | 3.00 | **3.67** |
| Judge model–report agreement, mean | 3.72 | 3.83 | 3.89 |
| Judge fidelity, mean | 4.44 | 4.44 | 4.72 |
| Judge experiment quality, mean | 3.28 | 3.28 | **2.89** |
| Rivals modelled and assessed | 17 | 17 | 15 |
| Directions (supports / disputes / mixed / neutral / unknown) | 106 / 12 / 20 / 4 / 0 | (same) | 70 / 10 / 16 / 0 / **23** |
| Evidence basis (in context / analogy / indirect / untested) | 28 / 63 / 51 / 6 | (same) | 20 / 61 / 38 / 12 |
| Estimands with `predicted_change` | 0 | (same) | 47 |
| Claims on a total-effect estimand | 24 | (same) | 27 |
| Conclusion names the critical link's Claim / the total-effect Claim | 18 / 15 | (same) | **18 / 18** |
| Discriminating experiment recorded | 15/18 | (same) | 13/18 |
| Accounts with a GenotypeVariable | 8 | (same) | 5 |
| Replicates agreeing on the outcome | 5/9 | (same) | 5/9 |
| Cost | $15.31 | | $15.59 |

## Reading it

The changes did what they were for:
- **Verdicts.** Verdicts justified on the supplied links rose from 24 to 38 (new rubric on both sides), with no "no".
  Calibration rose from 3.00 to 3.67.
- **Unresolved directions.** 23 Claims now say UNKNOWN where pilot4 wrote SUPPORTS, and SUPPORTS fell from 106 to 70.
- **Estimands.** Every account concludes on both the critical link and the total effect. 47 estimands state the change they predict, so the judge can read a Claim's SUPPORTS against something.

What got worse:
- **Experiments.** Five accounts (ELF1 ×2, IPMK r1, ZMIZ1 ×2) have none, against three in pilot4. Experiment
  quality fell to 2.89.
- **Rivals.** Two fewer rivals are modelled.

  The five accounts without an experiment are exactly the five that had none in pilot3, and all concluded NOT
  SUPPORTED. Pilot4, with three, was the exception, so this is not the longer prompt. Agents skip the
  experiment when they reject the hypothesis, and only one of the five says so in `could_not_express`
  (IPMK r1).

## What the notes say is still missing

1. **`predicted_change` is sometimes wrong-signed.** In NKX2-3 r2 the stored estimand says INCREASES while the graph implies a
   loss lowers the outcome. The knockout flip is error-prone. NKX2-3 r1 used CHANGES, which nothing can
   discriminate. The harness could compute the expected sign for a knockout estimand from `composed_effects` and
   flag a mismatch, as it does for links.
2. **The hypothesis's own stated total effect has no home** when it contradicts the graph (ZMIZ1, both replicates).
   An estimand whose `predicted_change` follows the hypothesis wording, with the model's estimand beside it,
   would make the contradiction structural. Or a Hypothesis could carry its own predicted change.
3. **Intervention scope.** A global or hematopoietic knockout is used as the treatment for a cell-specific
   variable (ELF1 r2, IPMK r2). Nothing records that the intervention is broader than the variable.
4. **Evidence basis is per Claim.** An INDIRECT item can sit under a BY_ANALOGY Claim (REV3L r1). The
   strongest-basis rule hides it. A per-item basis, or `measured_variables` checked per item, would show it.
5. **Rivals without estimands.** The rival's prediction on the total effect is in prose only (IPMK r1).
6. **Measured variables listing what was not varied** (THADA r2: THADA expression).

## Proposed next changes

- **Harness:** compute the expected `predicted_change` for each total-effect estimand from `composed_effects`
  and the intervention (knockout flips the sign), and give the agent the mismatch as a graph note. This is the
  same mechanism as the sign composition.
- **Prompt:** NOT SUPPORTED does not excuse a DiscriminatingExperiment when a rival or a contradiction remains,
  because the experiment then discriminates the rival or settles the contradiction. An account without one must
  say why in `could_not_express`.
- **DAPPER (to decide):**
  - a hypothesis-level predicted total effect (on Hypothesis, or a second estimand naming the hypothesis as its
    explanatory model);
  - an `EvidenceItem.evidence_basis` per item.
