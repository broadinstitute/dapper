# Pilot3 findings, 2026-11-27 (Haiku, DAPPER 0.3.0-a1 at d515697)

Pilot3 reuses the pilot's INFER and runs SCREEN fresh. What's new in SCREEN:
- links can carry their own contexts;
- each link has one effect;
- a risk variant is a GENOTYPE variable, checked against Ensembl.

What's new elsewhere:
- step 3 encourages BY_ANALOGY;
- the genetics vocabulary distinguishes genome-wide from candidate-gene studies and records meta-analysis;
- the judge uses the BY_ANALOGY-aware rubric.

SCREEN kept 9 of 11 leads, all with usable graphs, giving 18 accounts (2 replicates each). Five genes overlap
pilot2 (ICOSLG, IPMK, NKX2-3, RNASET2, ZMIZ1), with new graphs; four are new (DLD, ELF1, REV3L, THADA).

Pilot2 figures below are from its re-judge with the same rubric (`runs/pilot2/04_judge_basis/`).

## Against pilot2

| Measure | Pilot2 | Pilot3 |
|---|---|---|
| Accounts passing the check | 10/10 | 18/18 |
| Clean at first check; most repair rounds | 4/10; 3 | 7/18; 2 |
| Supplied links with a Claim | 32/32 | 56/56 |
| Verdict justified on supplied links (yes / partly / not assessed) | 19 / 12 / 1 | 25 / 30 / 1 |
| The same, on the five shared genes | 19 / 12 / 1 | 16 / 16 / 0 |
| Calibration, mean (shared genes) | 3.5 (3.5) | 3.33 (3.5) |
| Evidence basis justified (yes / partly) | 22 / 9 | 37 / 19 |
| Rivals modelled and assessed | 8/10 | **17/18** |
| Discriminating experiment recorded | 8/10 | 13/18 (all 5 without one concluded NOT SUPPORTED) |
| Judge experiment quality, mean | 3.1 | 2.9 |
| Accounts with an own gap | 0/10 | 6/18 (no longer uniform) |
| Replicates agreeing on the outcome | 3/5 | 6/9 |
| Ontology or variant term errors | 0 | 0 |
| Cost per account | $0.76 | $0.77 ($13.81 in all) |

Calibration is flat: equal on the shared genes, and the four new genes score lower. The pilot3 changes didn't
move calibration. They improved how rivals are handled.

## What the new SCREEN produced

- **Per-link contexts:** used once (ICOSLG's neutrophil step in an endothelial mechanism). The harness merges them
  correctly, and agents receive them.
- **Genotype variables:** one (NKX2-3). SCREEN didn't verify its rsID, so it became a plain GENOTYPE variable.
  The account then could not link it to the GenotypeVariable it wrote for rs10883365.
- None of the 9 hypotheses names an rsID.

## What still goes wrong

1. **Evidence about a different variable is called BY_ANALOGY.** Examples:
   - DLST for DLD;
   - NKT cytokines for cytotoxic genes;
   - FTSJ1 loss (several modifications) for Nm32;
   - HEK293 mtRNA levels for colonocyte mtRNA release.

   The judge says these are INDIRECT. Our wording ("expect BY_ANALOGY often") pushed the label onto cases that
   change the variable rather than the context. BY_ANALOGY should mean the same cause and effect in another
   organism or cell. Another gene, subunit or readout is INDIRECT.
2. **End-to-end results sit on the hypothesis, not in the graph.** A whole-animal knockout's colitis result is
   attached as DISPUTES to the hypothesis proposition (ELF1, IPMK, ICOSLG), so every link reads SUPPORTS while the
   account concludes NOT SUPPORTED. That result is the total effect of the gene on disease. A `CausalEstimand`
   (AVERAGE_EFFECT, treatment the gene, outcome the disease) is its home, and the skill doesn't say so. Pilot2
   raised the same point.
3. **Variants still go unrecorded.** Six accounts list a risk variant they didn't record in
   `could_not_express`: rs7282490, rs10883365, rs2149092, rs10495903, rs732917, the ZMIZ1 cDC2 eQTL. The reason
   is mostly that no effect size was available (abstract only). The skill makes a GeneticEffectEstimate sound
   required, but it is optional: the variant and its association should be recorded even without numbers.
4. **Experiment arms in prose only.** The FANCD2 arm, the angiogenin arm, and rival predictions that make the
   experiment unable to discriminate (RNASET2) are all described but not structured. Experiment quality fell
   slightly (2.9).
5. **Signs that contradict the hypothesis.** The composed signs of ZMIZ1's graph predict that ZMIZ1 loss lessens
   colitis, the opposite of the hypothesis wording (both replicates). Nothing computes this. SCREEN or the
   harness could compose signs along the graph and flag the conflict before step 3.
6. **Rivals that aren't exclusive.** REV3L's rival is written as "rather than", but its own Claim says the two
   steps are sequential. Smaller issues:
   - a cell-free system (Xenopus egg extract) has no context kind;
   - variable granularity (Lgr5+ cells against crypt progenitors; myofibroblast against smooth muscle).
7. **Measurement premises:** 16 recorded as MEASUREMENT propositions, but 3 accounts still list one in
   `could_not_express`.

## Proposed next changes

- **Skill and prompt:**
  - BY_ANALOGY versus INDIRECT, with these examples (same variables elsewhere against different variables);
  - put end-to-end knockout or trait results on a CausalEstimand for the gene's total effect on the disease;
  - record a variant and its association even with no effect size;
  - every experiment arm named in the description has an estimand and predictions;
  - a rival is exclusive; sequential steps belong in one model.
- **Harness:** at `accept screen`, compose signs from each gene variable to the disease variable and record the net
  sign. Add a SCREEN instruction that it must agree with the hypothesis wording.
- **DAPPER (optional):** an EvidenceItem slot naming the variable its evidence measures. Then "evidence on a
  different variable" becomes checkable rather than judged; it is the most common judge note in pilot2 and pilot3.
