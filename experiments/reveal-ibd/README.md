# Local test: DAPPER 0.3.0-a1 Scientific Accounts from the REVEAL IBD flow

The run outputs (`runs/`) and the fetched candidates (`cache/`) were deleted on 2026-12-04; the `findings-*.md`
files hold the results. `harness.py fetch` fetches the candidates again.

This experiment tests how well DAPPER 0.3.0-a1 represents the Scientific Accounts that reveal-claims asks agents
to write, and uses what it finds to improve both the schema and the prompts. It runs the reveal-claims flow locally
with `claude -p` agents, so it spends local Claude tokens, not REVEAL API credit. Each agent starts with no context
beyond its prompt and its workspace.

## The flow

| Step | What happens | Here |
|---|---|---|
| 0. Candidates | The QA claims service returns IBD genes with PIGEAN prior < 0.5, ranked by combined score. Each gene comes with its top 5 CFDE gene sets and its UniProt function. | `fetch`, run once and frozen in `cache/ibd/` |
| 1. INFER | Generates leads across all the genes and decides which to keep. reveal-claims' prompt and schema are used unchanged. | one agent, no tools |
| 2. SCREEN | Screens each lead against the literature. **Changed:** each retained lead is a causal graph (below). | one agent; WebSearch, WebFetch, OLS MCP |
| 3. Account | One Scientific Account per retained hypothesis. **Changed:** it assesses the fixed graph (below). | hypotheses × replicates; Bash, the web, OLS MCP |

Budgets and timeouts follow `route.ts`: $1 for INFER, $4 for SCREEN, $5 and an hour per account. The hosted turn
caps have no `claude -p` flag. There is one arm, DAPPER 0.3.0-a1; no 0.2.1 baseline is planned.

## The mechanism is a causal graph, end to end

Upstream, reveal-claims had SCREEN emit `causal_steps` as a list of sentences. Step 3 then asked for a
MechanisticModel of ordered `CausalStep`s (`step_index`, `step_subject`, `step_object`), and nothing connected a
step to its claims. Here:

1. **SCREEN emits a small causal graph** (`prompts/screen_prompt.dag.txt`, `prompts/screen_schema.dag.json`; the
   diff against the original is alongside):
   - variables, each a description with an optional entity CURIE and aspect;
   - links, each with cause, effect, statement, `causal_relation`, `effect_direction` and `link_type`;
   - contexts (organism, tissue, cell type, trait), each looked up in the EBI Ontology Lookup Service (OLS);
   - `critical_link`, naming one link.
2. **`accept screen` checks each graph.** It rejects duplicate ids, dangling causes or effects, and a critical link
   that names no link. It also checks every context term against OLS, dropping missing or obsolete ones and
   recording why in `02_screen/graph_notes.json`.
3. **The harness mints the graph as fixed DAPPER records**:
   - CausalVariables, CausalLinks (carrying the contexts) and a MechanisticModel;
   - the hypothesis Proposition, whose `explanatory_model` is that model;
   - the Question and the Hypothesis framing;
   - a KnowledgeGap that `concerns` the critical link.

   Their ids depend only on content, so the same proposed link has the same id in every replicate.
4. **The step 3 agent assesses the graph and doesn't rewrite it** (`prompts/validate_prompt.dag.txt`):
   - It writes one Claim per link, each with a `direction` and an `evidence_basis` (IN_CONTEXT, BY_ANALOGY,
     INDIRECT, or UNTESTED with no direction and no evidence).
   - Each EvidenceItem gets `evidence_design` and `contexts` saying where the evidence was obtained. Evidence
     whose contexts differ from the link's is an analogy, which can now be computed rather than written in prose.
   - It lists the critical gap in `identified_gaps` if the critical link is still untested.
   - It may write a derived model (`was_derived_from` the fixed one) only to correct scope while keeping the
     mechanism.
   - Since pilot2, it also records:
     - genetics as records: a `GenotypeVariable` for a risk allele, a `GeneticAssociation` with a
       `GeneticEffectEstimate` for each GWAS or QTL result, and a causal link from the genotype only when needed;
     - a competing mechanism as a rival Hypothesis (`alternative_to` the fixed one) with its own model;
     - measurement premises as `MEASUREMENT` propositions;
     - the discriminating experiment as a `DiscriminatingExperiment`: causal estimands, any instruments, and the
       predictions of the hypothesis and its rival (or of the hypothesis failing).

The scientific instructions of the step 3 prompt (integrity, falsification gate, investigation, discriminating
experiment, report) are verbatim from reveal-claims. `prompts/validate_prompt.dag.diff` shows what was replaced:
the DAPPER sections.

## The local gate

`check_account.py` (`harness.py check`) does what REVEAL's tools and deposit gate do. It requires:
- exactly one account, framed by `[question_id, hypothesis_framing_id]`, then only rival Hypotheses whose
  `alternative_to` names the fixed one;
- no rewritten fixed record;
- saved, measured source files;
- each quote occurring exactly once, within the size limits;
- repository claim ids that come from the request;
- **every context term and ontology-backed entity to exist in OLS (or Cellosaurus, or the KPN trait index) and not
  be obsolete.** Lookups are cached in `cache/terms.json`.
- every `GenotypeVariable` to name a dbSNP variant Ensembl knows, with alleles that are among its forward-strand
  alleles.

It then supplies what REVEAL supplies (the fixed records, the run Activity, attribution, an `HGNC.SYMBOL` prefix),
mints ids, and runs `verify`, the scientific-content checks and the `scientific-account` lint profile.

Advisories, which never fail the check:
- a Claim on neither a model link nor the hypothesis;
- evidence without contexts.

**Known limit:** the REVEAL Bash-ledger check isn't replayed. `score` reports `commands_seen` from the transcript
instead.

## Measures

| Measure | Question |
|---|---|
| `gate_pass`, `first_check_errors`, `agent_check_runs`, `rounds_to_zero` | Can the agent produce a valid account, and how many repair rounds does it take? |
| `fixed_links_assessed` / `fixed_links`, `critical_link_assessed`, `critical_gap_identified`, `own_gaps`, `hypothesis_assessed` | Does assessment attach to the graph? |
| `derived_model`, `agent_links` | How often does the agent need to correct the graph? |
| `evidence_with_design`, `evidence_with_contexts`, `evidence_analogies`, `context_terms`, `ontology_term_errors` | Are design and contexts used, and are the terms real? |
| `directions` | SUPPORTS/DISPUTES/MIXED/NEUTRAL counts, as S/D/M/N. |
| `basis`, `claims_without_basis`, `basis_conflicts` | IN_CONTEXT/BY_ANALOGY/INDIRECT/UNTESTED counts (I/A/X/U), and claims whose stated basis disagrees with their evidence's contexts. |
| `rival_hypotheses`, `rivals_with_model`, `claims_on_rivals` | Are competing mechanisms modelled and assessed? |
| `experiments`, `experiment_estimands`, `experiment_tests_critical`, `experiment_instruments` | Is the discriminating experiment recorded, and does it target the critical link? |
| `genotype_variables`, `genetic_associations`, `genetic_estimates` | Is genetics recorded as records? |
| `quoted_evidence`, `repository_evidence`, `files`, `commands_seen` | Provenance. |
| `could_not_express` | Schema gaps the agent reported. Read the files. |
| `outcome` | The three-way scientific assessment. |
| `turns`, `cost_usd`, `wall_seconds`, `outside_workspace_refs` | Cost and hygiene. |

A blinded judge with no tools (`kit/judge_prompt.txt`) returns, for each link, whether the claim's direction is
justified, whether any analogy was handled and (since pilot2) whether the evidence basis is justified. It also
reports how the critical link and rivals were handled, and scores fidelity, calibration, agreement between model
and report, overclaiming and (since pilot2) the experiment. The `verdict_justified` wording is unchanged, so pilot
and pilot2 are comparable on it.

## Runbook

```bash
python3 harness.py fetch                          # done 2026-11-27 (50 genes)
python3 harness.py init pilot --genes 20          # done
python3 harness.py render infer pilot && python3 harness.py run runs/pilot/01_infer --model haiku
python3 harness.py accept infer pilot
python3 harness.py render screen pilot && python3 harness.py run runs/pilot/02_screen --model haiku
python3 harness.py accept screen pilot
python3 harness.py render accounts pilot --replicates 2
python3 harness.py run runs/pilot/03_accounts/*/*/r* --parallel 4 --model haiku
python3 harness.py render judge pilot && python3 harness.py run runs/pilot/04_judge/* --parallel 4 --model haiku
python3 harness.py score pilot
```

**pilot2** reuses the pilot's INFER and SCREEN output unchanged (copied into `runs/pilot2/`), so its accounts
differ from the pilot's only by the schema at 58a8f37, the step 3 prompt and the skill:

```bash
python3 harness.py init pilot2 --genes 20 --model haiku
cp -R runs/pilot/01_infer runs/pilot/02_screen runs/pilot2/
python3 harness.py render accounts pilot2 --replicates 2
python3 harness.py run runs/pilot2/03_accounts/*/*/r* --parallel 4 --model haiku
python3 harness.py render judge pilot2 && python3 harness.py run runs/pilot2/04_judge/* --parallel 4 --model haiku
python3 harness.py score pilot2
```

**pilot3** reuses the pilot's INFER output and runs SCREEN fresh. Since pilot3:
- SCREEN gives each link its own contexts where it holds somewhere else (the harness merges them over the graph's,
  kind by kind);
- each link has one effect;
- a risk variant is a GENOTYPE variable checked against Ensembl, minted as a GenotypeVariable;
- the judge uses the BY_ANALOGY-aware rubric;
- the check adds two advisories: `variant-not-recorded` (an rsID in the account with no GenotypeVariable) and
  `experiment-analogy` (an experiment in another context than what it tests).

```bash
python3 harness.py init pilot3 --genes 20 --model haiku && cp -R runs/pilot/01_infer runs/pilot3/
python3 harness.py render screen pilot3 && python3 harness.py run runs/pilot3/02_screen --model haiku
python3 harness.py accept screen pilot3
python3 harness.py render accounts pilot3 --replicates 2
python3 harness.py run runs/pilot3/03_accounts/*/*/r* --parallel 4 --model haiku
python3 harness.py render judge pilot3 && python3 harness.py run runs/pilot3/04_judge/* --parallel 5 --model haiku
python3 harness.py score pilot3
```

`run` skips a job that already has `result.json`. A different gene count or research interest is a new `init`.
If SCREEN keeps nothing, record it; don't rerun it until it keeps something.
