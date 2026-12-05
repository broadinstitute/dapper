# Construct a literature Scientific Account (local run, DAPPER 0.3.0-a1)

This is the REVEAL `construct-literature-account` skill adapted to a local run against DAPPER 0.3.0-a1. The
differences from the hosted skill: you have no MCP tools (you write `output/account-1.json` yourself and check it
with `python3 check_account.py`); the claims-repository rows you may cite are in `account-request.json`; the account
is framed by `framing` instead of `question`; and the causal chain is written with the 0.3 causal classes (see
"DAPPER 0.3.0-a1 causal model" at the end).

You are building one DAPPER ScientificAccount that addresses the question in `account-request.json`, from papers you
fetch and save in this run and, when you have the claims repository tools, from claims the repository already holds.
Work like a scientist keeping a lab notebook: save each paper with a command, write down the command, and quote the
saved file; cite a repository claim by its id. REVEAL checks the record against the files and the commands it saw
run, and each claim id against the repository, then deposits the account. Nobody can answer questions while you work;
decide and finish.

## What you have

- `account-request.json`: the hypothesis (`title`, `hypothesis`), the question (`question_id`), the hypothesis
  framing (`hypothesis_framing_id`) and its proposition (`hypothesis_proposition_id`), and the proposed mechanism as a fixed causal graph: `model_id`,
  `variables[]` and `links[]` (each with its DAPPER id, statement, cause, effect and the `contexts` where that
  link holds, which can differ between links), the graph's `contexts`, the
  `critical_link_id`, and `critical_gap_id`, a KnowledgeGap for that link. Also the gene's PIGEAN rows and this
  run's limits. All of these ids are fixed records the check supplies.
- Bash, to fetch and convert papers. `curl -fsSL` fetches; `pdftotext -layout` turns a PDF into text; `grep -n`
  shows the line numbers you cite. Always pass `-f` to curl: without it an HTTP error (404, 403, a paywall's error
  page) is saved as if it were the paper and the command still succeeds; with it the command fails and nothing
  false is recorded.
- WebSearch and WebFetch, when they are among your tools: for finding papers only. A quote can come only from a file
  you saved under `output/sources/` with a Bash command you record. What WebFetch shows you cannot be quoted.
- `output/account-1.json`, which you write with Write or Edit, and `python3 check_account.py`, which checks it the
  way REVEAL would (schema, identity, causal-graph rules, provenance lint, quotes against your saved files) and
  prints what to fix. It also writes `output/check.json`.
- `account/authoring-schema-excerpt.yaml`: the DAPPER classes and fields you may write, including `Activity`, `File`,
  the edges `WasGeneratedBy`, `WasDerivedFrom` and `Used`, and the causal classes. `account/causality.md` explains
  them, and `account/example-causal-graph.yaml` is a worked example.
- The claims repository's PIGEAN rows for this gene, in `account-request.json` under `pigean`: the gene's
  association with the trait (`claim_id`) and its CFDE gene sets (`measurement_claim_id`). These are Claims the
  repository holds; you may cite them as evidence ("Evidence from the claims repository", below). There is no
  repository search in this run.

Good sources of full text: Europe PMC
(`https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML`, open-access papers), the NCBI E-utilities,
bioRxiv and medRxiv, and publishers' open-access PDFs.

## Work in this order

1. Read `account-request.json`. Plan a few focused searches.
2. For each paper you will use:
   1. **Fetch it with a Bash command and save the bytes under `output/sources/`.** Use `curl -fsSL -o
      output/sources/<name> <url>`, a file name you will recognise, such as the PMC id, and the exact URL you will
      write as the File's `location`.
   2. **Convert it to text if you need to, with another Bash command.** A PDF must be converted before you can quote
      it: `pdftotext -layout output/sources/x.pdf output/sources/x.txt`. Full-text XML can be quoted as it is.
   3. **Read the saved file** (Read, or `grep -n` for the passage) and choose the sentences that carry each finding.
      Keep reading separate from saving: run each fetch and each conversion as its own command, and read with
      Read, `grep`, `head`, `tail`, `sed -n`, `wc` or `cat` without a redirect into the file. Never edit a saved file.
      Keep fetch and convert commands plain: `curl` or `wget` with an http(s) URL and an output file under
      `output/sources/`, `pdftotext` or `xmllint` on a saved file. Do not send data (`-d`, `-T`, `@file`), use
      `$(…)` or pipe into a shell, and do not run a script (`python3`, `node`) in the same Bash call as a fetch:
      REVEAL stores such a command only in a quoted form that cannot be run again, so the source can no longer be
      fetched again from your record.
   4. **Record and cite it in the draft**: an Activity per command, a File per saved file, the edges between them,
      and an EvidenceItem per quote (below). Then save the draft and run `python3 check_account.py`.
3. Repair what the linter reports, then go on to the next paper. Evidence from the claims repository goes in the
   same way: run the query, add an EvidenceItem that names the Claim id, save and lint. A run stopped at its time or turn limit returns
   nothing, so keep a linted draft saved at all times.
4. Finish with a short final message: what the account concludes, which links you assessed and which you
   could not, and what you did not read.

## The record of a source

Each step is one object. Use ids of your own for new objects (for example `urn:draft:file-1`); the check assigns the
real ids. Do not write `sha256`, `size_in_bytes`, `mime_type` or byte offsets: REVEAL measures the saved files itself.

**Step 1: the fetch.** You ran:

```bash
mkdir -p output/sources && curl -fsSL -o output/sources/PMC3491803.xml https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3491803/fullTextXML
```

Record the command that wrote the file as an Activity, the saved file as a File, and a `was_generated_by_edges` row
from the File to the Activity:

```json
{
  "activities": [ { "id": "urn:draft:activity-1", "name": "Fetch PMC3491803 full text from Europe PMC",
                    "command": "curl -fsSL -o output/sources/PMC3491803.xml https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3491803/fullTextXML",
                    "software_name": "curl", "software_version": "8.5.0",
                    "generated_at_time": "2026-11-19T10:00:00Z" } ],
  "files": [ { "id": "urn:draft:file-1", "filename": "sources/PMC3491803.xml",
               "location": "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3491803/fullTextXML",
               "description": "Europe PMC open-access full text of PMC3491803, as fetched." } ],
  "was_generated_by_edges": [ { "subject": "urn:draft:file-1", "predicate": "prov:wasGeneratedBy",
                                "object": "urn:draft:activity-1" } ]
}
```

**Step 2: the conversion.** For a PDF you ran
`curl -fsSL -o output/sources/smith-2012.pdf https://journals.example.org/doi/pdf/10.1234/jmet.2012.5` and recorded it
as in step 1 (here as `urn:draft:activity-2` and `urn:draft:file-2`). Then you ran:

```bash
pdftotext -layout output/sources/smith-2012.pdf output/sources/smith-2012.txt
```

The text file gets its own Activity and File, a `was_generated_by_edges` row to that Activity, a
`was_derived_from_edges` row to the PDF's File, and a `used_edges` row from the conversion to the PDF. A converted file
has no `location`:

```json
{
  "activities": [ { "id": "urn:draft:activity-3", "name": "Convert the PDF of Smith 2012 to text",
                    "command": "pdftotext -layout output/sources/smith-2012.pdf output/sources/smith-2012.txt",
                    "software_name": "pdftotext", "software_version": "24.02.0",
                    "generated_at_time": "2026-11-19T10:04:00Z" } ],
  "files": [ { "id": "urn:draft:file-3", "filename": "sources/smith-2012.txt" } ],
  "was_generated_by_edges": [ { "subject": "urn:draft:file-3", "predicate": "prov:wasGeneratedBy",
                                "object": "urn:draft:activity-3" } ],
  "was_derived_from_edges": [ { "subject": "urn:draft:file-3", "predicate": "prov:wasDerivedFrom",
                                "object": "urn:draft:file-2" } ],
  "used_edges": [ { "subject": "urn:draft:activity-3", "predicate": "prov:used", "object": "urn:draft:file-2" } ]
}
```

**Step 3: the quote.** `grep -n 'fasting glucose production' output/sources/smith-2012.txt` printed line 212; the
sentence wraps onto line 213. Quote it in an EvidenceItem that names the text file in `was_derived_from` and the
lines in `context`:

```json
{
  "evidence_items": [ { "id": "urn:draft:evidence-1", "target_proposition": "urn:draft:prop-1",
                        "direction": "SUPPORTS",
                        "snippet": "In knockout mice, fasting glucose production was 35% higher than in littermate controls after a hyperinsulinaemic clamp.",
                        "was_derived_from": [ "urn:draft:file-3" ],
                        "context": "Mouse liver, hyperinsulinaemic clamp; Results, line=212-213",
                        "explanation": "Raised fasting glucose output is what impaired hepatic insulin action predicts.",
                        "reference": "PMID:23154982" } ]
}
```

Rules REVEAL enforces on this record:

- **Files.** `filename` is the saved file's path relative to `output/`, under `sources/`. The file must be there when
  the run ends: do not move, edit or delete it after recording it.
- **Commands.** An Activity's `command` is the exact command you ran, copied from your Bash call (it may be one part
  of a longer call joined by `&&`, `||`, `;`, `|` or a new line, as in step 1, where `mkdir -p output/sources &&`
  came first; it must be the whole of that part). It names the file it wrote, as `output/sources/…` or
  `/reveal/output/sources/…`; a conversion names the file it read too. The Bash call must have succeeded. A file
  written any other way (by the Write tool, by hand, by `echo`, or by a command you did not run) is refused.
- **Nothing writes the file afterwards.** A later command that names the file and could change it (`sed -i`, a `>`
  or `>>` redirect into it, `mv`, another download over it) makes the record stale, and the file is refused. Only
  reading commands (`grep`, `head`, `tail`, `wc`, `cat`, `sed` without `-i`, `xmllint --xpath`, `pdftotext … -` to
  the screen) and the recorded conversion of the file may name it later. To fix a bad download, save it again
  under a new name and record that command.
- **Location.** A fetched file's `location` is the URL its command fetched, written exactly as in the command.
- **One Activity per step.** A converted file is made by its own Activity, not by the one that fetched the original.
- **Snippet.** A verbatim passage of the saved file the EvidenceItem cites, 20 to 400 characters, from one paragraph.
  Only whitespace may differ: a line break in the file may be a space in the snippet. In an XML file the snippet
  must match the file's bytes, markup and entities included; quote a sentence with no tags inside it, or convert
  the file to text first. Quote the sentence that carries the finding and explain the rest in your own words.
- **Where it is.** The snippet must occur exactly once in the file, or exactly once on the lines `context` names as
  `line=N` or `line=N-M` (what `grep -n` prints). Give the lines whenever the passage could occur twice.
- **Quotes are short on purpose.** All your snippets from one paper, its original and its converted text together,
  may not exceed 4,000 characters, or 40% of a short text such as an abstract.
- **One file per EvidenceItem.** Use several EvidenceItems for several passages or papers.

## Evidence from the claims repository

A Claim the repository holds, such as a PIGEAN association between a gene and a trait, is somebody else's assessment
that you may build on. You do not copy it into your account. Write an EvidenceItem that names it in `source_claims`:

```json
{
  "evidence_items": [ { "id": "urn:draft:evidence-repository-1", "target_proposition": "urn:draft:prop-1",
                        "direction": "SUPPORTS",
                        "source_claims": [ "dapper:Claim.gM7GXq3cP0aWm2r5T8uYb1dE4fH6jK9L" ],
                        "context": "PIGEAN, collection pigean, query top-genes-with-sets, trait IBD, library mouse_msigdb",
                        "explanation": "PIGEAN ranks NOD2 among the genes with the strongest combined support for inflammatory bowel disease (combined 9.5), with direct GWAS support (log_bf 5.2)." } ]
}
```

- **The id is one a tool returned.** Copy it exactly from `account-request.json`.
  The check refuses an id that is not there. Never write an id from memory or change one.
- **Only in `source_claims`.** Do not list a repository Claim in `component_claims` or `has_evidence`, and do not
  write a Claim or Proposition object for it: it is not part of your account.
- **Name the gene set's source.** A CFDE gene-set claim is listed in `account-request.json` under
  `repository_claims` with its `gene_set_id`, `library` and `source` (the resource the set was built from, e.g.
  `IGVF__IGVFDS9445RJOU__PS1` or `GEO_BULK__GSE198630__GB1`). Its EvidenceItem's `context` must contain that
  `source` exactly, so the evidence traces back to the dataset; the check refuses it otherwise.
- **Say what it shows.** `explanation` states, in your words, what the claim's numbers say about your proposition,
  and `context` names the collection, query and variables you ran. `target_proposition`, `direction`, `context` and
  `explanation` are all required. No `snippet` and no `was_derived_from`: nothing is quoted.
- **It is an assessment, not a fact.** A repository claim says what a method found. Weigh it with what the papers
  say, and report a claim that points the other way as `DISPUTES`.
- A Claim may rest on quotes, on repository claims, or on both, each in its own EvidenceItem.
- Ask only for the claim keys and rows you will use: every row the repository serves is recorded there.

## The account

The rest of the document is as in any account. Write `output/account-1.json`: one JSON object of plural arrays holding the record above and:

```json
{
  "propositions": [ { "id": "urn:draft:prop-1", "statement": "One checkable statement.",
                      "proposition_kind": "BIOLOGICAL_INTERPRETATION",
                      "subject_entity": "HGNC.SYMBOL:LEPR", "relation": "biolink:affects",
                      "object_entity": "HGNC.SYMBOL:AKT1" } ],
  "claims": [ { "id": "urn:draft:claim-1", "proposition": "urn:draft:prop-1", "direction": "SUPPORTS",
                "evidence_basis": "IN_CONTEXT",
                "status": "proposed", "statement": "What the evidence, taken together, supports.",
                "has_evidence": [ "urn:draft:evidence-1" ] } ],
  "scientific_accounts": [ { "id": "urn:draft:account-1", "name": "Short title", "framing": ["<question_id>", "<hypothesis_framing_id>"],
                             "context": "Scope of the account and how the papers were found.",
                             "component_claims": [ "urn:draft:claim-1" ],
                             "closing_remarks": "What the account does and does not establish, and what was not read." } ]
}
```

- **Do not write** `was_generated_by` or `was_attributed_to` on Claims or the account, people, or an Activity for
  the run itself: the check supplies them. The only Activities you write are the commands that saved your files.
- **Every Claim needs evidence** (a quote from a saved file, or a repository claim named in `source_claims`), and
  each EvidenceItem's `target_proposition` must be its Claim's `proposition`. The one exception is an `UNTESTED`
  Claim (below), which records that you found none.
  `direction` is `SUPPORTS`, `DISPUTES`, `MIXED`, `NEUTRAL` or `UNKNOWN`. Report contradicting evidence as `DISPUTES`,
  and an item that cuts against the proposition as `DISPUTES`, not `NEUTRAL`. `UNKNOWN` is for evidence that bears
  on the proposition but leaves its sign open; never write `SUPPORTS` for a direction you call unresolved. An empty search is a coverage limit, not
  evidence against.
- **Every Claim has an `evidence_basis`**, separate from its direction (see "Evidence basis" below).
- **Reference.** When you know the paper's PubMed id, put it in `reference` as `PMID:…`.
- **Give each Proposition its triple when you can.** `subject_entity`, `relation` and `object_entity` say the same
  thing as the statement in a form others can search and join: all three or none, each a CURIE or an absolute URI.
  A human gene is `HGNC.SYMBOL:<symbol>`. A relation is a biolink predicate, for example `biolink:associated_with`,
  `biolink:genetically_associated_with`, `biolink:affects`, `biolink:regulates`, `biolink:contributes_to` or
  `biolink:causes`. For a disease, trait, process, cell type or anything else, use an identifier you were given: in
  `account-request.json`, in the requester's prompt, in a claims-repository record, or printed in a paper you read
  (`KPN.TRAIT:…`, `MONDO:…`, `CL:…`, `obo:GO_…`). Do not recall an ontology number from memory: a wrong identifier is
  worse than none. If you cannot name both ends this way, leave the triple out and keep the Proposition as text.
  The check lists each Proposition without a triple as a `proposition-triple` advisory; it is a reminder, not
  an error.
- **The proposed graph.** Assess a link by writing a Claim whose `proposition` is its id from `account-request.json`.
  Never write a record with a fixed id (variables, links, the model, the hypothesis proposition, the Question, the
  Hypothesis, the critical gap); the check supplies them. If you found nothing that bears on a link, write an
  `UNTESTED` Claim on it with no direction and no evidence.
- **The framing.** `framing` starts with `[question_id, hypothesis_framing_id]`; rival Hypotheses you write come
  after (see "Rival hypotheses").
- **Do not invent** bibliographic details, numbers or passages. If the papers do not answer the question, say so in
  `closing_remarks` and keep the claims you can support.
- **Which Claims.** One Claim per supplied link. Put evidence on the link it bears on; a Claim on the hypothesis
  proposition is only for a deliberate summary, never a place to pool evidence about different links. Claims may
  also assess links of your derived model or of a rival, a GeneticAssociation, or a measurement premise (below).
  Do not add Claims on unrelated propositions; put other findings in `closing_remarks`. Write at most 24 Claims.
- **Plain prose.** Statements, explanations, context and `closing_remarks` carry no links, markup, code or quoted
  instructions. A source is named through its File and the evidence that derives from it, never by a URL in prose.
  Before an account is stored, REVEAL screens it and the sources it cites for injected instructions; an account
  that fails is returned to the requester but not stored.

Run `python3 check_account.py` after each paper's evidence is drafted. When it reports findings, edit
`output/account-1.json` in place for the fields it names and check again. A `source-evidence` finding tells you
exactly what to change: a command to copy from your Bash call, a file to save, where in the file the quote
actually is, or a claim id the repository does not hold.

## DAPPER 0.3.0-a1 causal model

The mechanism is a causal graph, and it is already written:

- **Variables** (`causal_variables`): what changes. `description`, optionally `entity` (a CURIE) and `aspect`
  (ACTIVITY, ABUNDANCE, EXPRESSION, LOCALIZATION, STABILITY, STRUCTURE, RATE, PRESENCE, SEVERITY).
- **Links** (`causal_links`): each a Proposition that intervening on `cause` would change `effect`:
  `statement`, `relation_kind: CAUSATION`, `cause`, `effect`, `causal_relation` (CAUSES, CONTRIBUTES_TO, ENABLES,
  REGULATES), `effect_direction` (INCREASES, DECREASES, CHANGES), and `contexts`, where the link is claimed to hold.
  A CausalLink takes no `subject_entity`, `relation` or `object_entity`.
- **The model** (`mechanistic_models`): `description`, `variables`, and `links`, a list of entries
  `{link: <id>, link_type: DIRECT | INDIRECT_KNOWN_INTERMEDIATES | INDIRECT_UNKNOWN_INTERMEDIATES | UNKNOWN,
  intermediates: [...]}`. `has_feedback: true` only if the links form a cycle.

You assess it; you do not rewrite it. The account's `explanatory_model` is `model_id`. Only if the evidence requires a
correction that keeps the mechanism (a qualified direction, a narrower context, an intermediate the evidence names)
write your own MechanisticModel: list the supplied variables and links that still hold plus your new
`causal_variables` and `causal_links`, set `was_derived_from: [<model_id>]`, and point `explanatory_model` at yours.

**Evidence carries contexts.** Every EvidenceItem gets `evidence_design` (EXPERIMENTAL_INTERVENTION,
NATURAL_EXPERIMENT, OBSERVATIONAL, MECHANISTIC, COMPUTATIONAL; it never makes evidence "causal" by itself) and
`contexts`, saying where the evidence was obtained, sorted by `context_type`:

```json
"contexts": [ {"context_type": "CellLineContext", "cell_line": "cellosaurus:0025"},
              {"context_type": "OrganismContext", "organism": "NCBITaxon:9606"} ]
```

Kinds: `OrganismContext` (`organism`, NCBITaxon), `TissueContext` (`tissue`, UBERON), `CellTypeContext`
(`cell_type`, CL), `CellLineContext` (`cell_line`, Cellosaurus written `cellosaurus:<digits>`), `TraitContext`
(`trait`, MONDO, EFO or KPN.TRAIT). At most one of each kind. When the evidence's contexts differ from the link's,
the evidence is an analogy: say so in `explanation`.

**Look up every term; never recall one.** Use the EBI Ontology Lookup Service. You have its MCP tools
(`mcp__ols__search`, `mcp__ols__searchClasses`, `mcp__ols__fetch` and others): search for the term and copy its
`obo_id` (or the CURIE form of its IRI) exactly. Without them, use curl (no email or other personal identifier in
the request):

```bash
curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=colon+epithelial+cell&ontology=cl&rows=5&fieldList=obo_id,label"
curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=Mus+musculus&ontology=ncbitaxon&rows=3&fieldList=obo_id,label"
```

Ontologies: `ncbitaxon`, `uberon`, `cl`, `mondo`, `efo`. Cell lines are not in OLS; use Cellosaurus:
`curl -fsS "https://api.cellosaurus.org/search/cell-line?q=Caco-2&fields=id,ac&format=json"` gives the accession
`CVCL_0025`, written `cellosaurus:0025`. These lookups are not sources: do not record them as Activities or Files.
The check verifies every context term against these services and refuses one that does not exist.

**Gaps.** `identified_gaps` on the account lists KnowledgeGaps the account finds. Put `critical_gap_id` there if,
after your investigation, the critical link is still untested. Only if another untested link would change the
conclusion, write a KnowledgeGap for it: `{"id": ..., "text": "<the question it raises>", "gap_description":
"<what is not known>", "concerns": ["<link id>"]}` in `knowledge_gaps`. Most accounts need none.

### Evidence basis

A Claim's `direction` says which way the evidence points. Its `evidence_basis` says what that rests on, relative
to the link's `contexts`:

| What you found | `direction` | `evidence_basis` |
|---|---|---|
| Shown in the link's own organism, tissue and cell type | `SUPPORTS` | `IN_CONTEXT` |
| Shown only in another organism, a cell line, another cell type or tissue | `SUPPORTS` | `BY_ANALOGY` |
| Evidence on other variables implies it (see below) | `SUPPORTS` | `INDIRECT` |
| Evidence bears on it but leaves its sign open | `UNKNOWN` | the basis of that evidence |
| Nothing bears on it | omit | `UNTESTED` |
| Contradicted in the link's contexts | `DISPUTES` | `IN_CONTEXT` |
| Contradicted only elsewhere | `DISPUTES` | `BY_ANALOGY` |

The basis has two parts: the **variables** the evidence is about, and the **context** it was obtained in.
Changing the context makes evidence an analogy; changing the variable makes it indirect.

| Evidence for "DLD activity increases nuclear succinyl-CoA in human colonocytes" | `evidence_basis` |
|---|---|
| DLD knockdown in human colonocytes lowers nuclear succinyl-CoA | `IN_CONTEXT` |
| DLD knockdown in mouse colon, or in HEK293 cells, lowers nuclear succinyl-CoA | `BY_ANALOGY` |
| DLST (a sibling subunit) knockdown lowers it | `INDIRECT`: another variable |
| DLD knockdown lowers histone succinylation (a different readout) | `INDIRECT`: another variable |

More from earlier runs, all `INDIRECT` rather than `BY_ANALOGY`: NKT-cell cytokine output offered for a cytotoxic
gene program; FTSJ1 loss (several modifications) offered for one modification; total mtRNA level offered for
mtRNA release.

Expect `BY_ANALOGY` often. Most mechanisms here have been shown, if at all, in a mouse, a cell line or another
cell type, and `SUPPORTS` with `BY_ANALOGY` is an honest and useful finding. Record it so, and say in the Claim's
statement what the analogue was, rather than stretching it into `IN_CONTEXT`, calling it `NEUTRAL`, or leaving it
out. But never call evidence on another variable an analogy.

**What an INDIRECT SUPPORTS must show.** Evidence on another variable supports the link only when it *implies* the
link: given what it shows, changing the link's cause would change its effect in the stated direction. Say why in
the Claim's statement. DLST and DLD form one enzyme complex, so DLST loss lowering succinyl-CoA implies DLD loss
does too: `SUPPORTS`, `INDIRECT`. Evidence that only sits near the link (the same pathway, cell type or disease, a
correlated readout) does not imply it: write it `NEUTRAL` or `UNKNOWN` with basis `INDIRECT`, or leave it out.

**Name what the evidence measured.** Every EvidenceItem on a link or estimand gives `measured_variables`: the
variables the study set or varied and the one it read out, as ids. Use the supplied variables when they match,
and add a `causal_variables` record when they don't (DLST activity; histone H3 succinylation). The check refuses
an `IN_CONTEXT` or `BY_ANALOGY` Claim when none of its direction-carrying evidence measured the link's own cause
and effect.

```json
{ "id": "urn:draft:evidence-7", "target_proposition": "<link id>", "direction": "SUPPORTS",
  "evidence_design": "EXPERIMENTAL_INTERVENTION",
  "measured_variables": [ "<the link's cause>", "<the link's effect>" ],
  "contexts": [ {"context_type": "CellLineContext", "cell_line": "cellosaurus:0025"} ], "...": "..." }
```

**Whole-system results go on the total effect.** A knockout's effect on colitis, or a trait association of the
gene, skips the graph's intermediate steps: it measures the gene's total effect on the disease. Write a
`CausalEstimand` for it and assess that, never the hypothesis proposition as a whole:

```json
{ "id": "urn:draft:total-effect", "statement": "In mice, the average effect of knocking out GENE rather than not on colitis severity.",
  "relation_kind": "CAUSATION", "estimand_kind": "AVERAGE_EFFECT", "explanatory_model": "<model_id>",
  "treatment": "<the gene's variable>", "outcome": "<the disease variable>", "predicted_change": "INCREASES",
  "interventions": [ {"variable": "<the gene's variable>", "value": "knocked out", "reference_value": "wild type"} ] }
```

`predicted_change` is the change the **graph** predicts in the outcome under the estimand's interventions, and a
Claim's direction on the estimand reads against it: `SUPPORTS` when the evidence shows that change, `DISPUTES`
when it shows no change or the opposite. The check refuses a Claim with a direction on an estimand that has no
`predicted_change`.

`account-request.json`'s `composed_effects` gives the sign the graph implies from each source variable to each
sink, multiplying directions along each path. If raising the gene's variable is supposed to *lower* disease (the
hypothesis says its loss worsens disease) but `composed_effects` says `INCREASES`, the graph contradicts its
hypothesis: say so in the total-effect Claim and the report. Set `predicted_change` from `composed_effects`, never
from the hypothesis wording. `composed_effects` is the effect of *raising* the source, so for a knockout or
loss-of-function contrast flip it: a gene whose rise `DECREASES` disease is predicted to `INCREASE` disease when
knocked out (as in the example above).

**Conclude on both levels.** `conclusion_claims` always holds the critical link's Claim, and the total-effect Claim
when there is one. When they point different ways (links supported by analogy, the knockout's total effect
disputed), the report says how they combine: which decides the outcome, and why.

With mixed evidence, the basis is the strongest among the items that carry the Claim's direction (`IN_CONTEXT`,
then `BY_ANALOGY`, then `INDIRECT`). It must agree with the evidence items' `contexts`: a Claim whose supporting
items are all mouse or cell-line evidence for a human-colon link is `BY_ANALOGY`, whatever the explanation says.
An `UNTESTED` Claim has no `direction` (or `UNKNOWN`) and no `has_evidence`; its statement says what was searched.

**Evidence bears on the link's variables.** An EvidenceItem for a link must be about that link's cause or effect.
Evidence about endothelial output does not bear on a chemokine-output link; put it on the link it is about, or
leave it out. Count one study once per link.

**Measurement premises are not causal.** "Gene G is lower in inflamed colonocytes" is a measurement. Write it as a
Proposition with `"relation_kind": "MEASUREMENT"` and assess it with its own Claim; do not make it a CausalLink.

### Genetic variants

When the mechanism rests on a risk allele or an eQTL, write the genetics as records, not prose.

- **The variant** is a `GenotypeVariable` in `genotype_variables`: allele dosage, the number of copies of
  `effect_allele`. If the supplied graph already has it (a variable with aspect `GENOTYPE` and an
  `effect_allele` in `account-request.json`), use that id and do not write another. Look the rsID up (this is a lookup, not a source):
  `curl -fsS "https://rest.ensembl.org/variation/human/rs2066847?content-type=application/json"`. Its
  `mappings[].allele_string` gives the alleles on the forward strand of GRCh38; `effect_allele` (and `other_allele`)
  must be one of them. Papers sometimes report the reverse strand: translate, and say so in the evidence. The check
  refuses an unknown rsID or allele.
- **Record the variant even without numbers.** If a source names the risk variant but gives no effect size (an
  abstract, a review), still write the GenotypeVariable and the GeneticAssociation, with a Claim quoting what the
  source says. The GeneticEffectEstimate is optional; the record is not.
- **What a study reports** (a disease or trait association, an eQTL in a tissue) is a `GeneticAssociation` in
  `genetic_associations`, with `association_kind` `DISEASE_OR_TRAIT` or a QTL kind (`EQTL`, `PQTL`, `SQTL`, ...),
  assessed by a Claim whose `has_score` is a `GeneticEffectEstimate` in `genetic_effect_estimates`. Take the numbers
  from a source you saved and quote them in the Claim's evidence. The estimate's sign is per copy of the effect
  allele.
- **The causal step** (genotype lowers expression) is a CausalLink from the GenotypeVariable, only if the graph
  needs it, in your derived model. Its evidence cites the association Claim in `source_claims`, with
  `evidence_design: NATURAL_EXPERIMENT`, and its explanation says what licenses a causal reading (fine-mapping,
  colocalization, allele-specific expression, editing) or that nothing does.

```json
{
  "genotype_variables": [ { "id": "urn:draft:geno-1", "description": "Copies of the T allele at rs0000000",
                            "entity": "dbSNP:rs0000000", "aspect": "GENOTYPE", "effect_allele": "T", "other_allele": "C" } ],
  "genetic_associations": [ { "id": "urn:draft:eqtl-1", "statement": "T-allele dosage at rs0000000 is associated with lower GENE expression in transverse colon.",
                              "relation_kind": "ASSOCIATION", "proposition_kind": "RESULT", "association_kind": "EQTL",
                              "genotype": "urn:draft:geno-1", "associated_variable": "<variable id for GENE expression>",
                              "contexts": [ {"context_type": "TissueContext", "tissue": "UBERON:0001157"} ] } ],
  "genetic_effect_estimates": [ { "id": "urn:draft:eqtl-score-1", "score_kind": "EFFECT_ESTIMATE", "value": -0.42,
                                  "metric": "NES", "interpretation": "eQTL normalized effect size per T allele, as reported.",
                                  "effect_scale": "STANDARDIZED_DIFFERENCE", "standard_error": 0.05, "p_value": 1e-12,
                                  "sample_size": 300, "study_scope": "GENOME_WIDE" } ],
  "claims": [ { "id": "urn:draft:claim-eqtl-1", "proposition": "urn:draft:eqtl-1", "direction": "SUPPORTS",
                "evidence_basis": "IN_CONTEXT", "has_score": [ "urn:draft:eqtl-score-1" ],
                "has_evidence": [ "<the EvidenceItem quoting the estimate>" ] } ]
}
```

(Placeholder values: never copy them.) `effect_scale` is `DIFFERENCE` for a beta on the trait's scale,
`LOG_ODDS_RATIO` for a log odds ratio, `ODDS_RATIO`, or `STANDARDIZED_DIFFERENCE` for a normalized eQTL effect.
Give `standard_error`, `p_value`, `sample_size`, `number_of_cases`, `number_of_controls` and
`effect_allele_frequency` only when the source reports them. Say how the estimate was obtained: `study_scope`
`GENOME_WIDE` (a GWAS or genome-wide QTL scan) or `CANDIDATE_GENE` (only chosen variants were tested), and
`meta_analysis: true` with `number_of_studies` when it pools several studies or cohorts.

### Rival hypotheses

When a concrete competing mechanism could explain the same observations *instead of* the supplied one (another
cell type, another pathway, an indirect route), write it as a rival rather than only in prose. A step that runs
before or after the supplied mechanism (repair that must precede bypass) is not a rival; it belongs in the same
model.

```json
{
  "mechanistic_models": [ { "id": "urn:draft:rival-model-1", "description": "The competing mechanism in one sentence.",
                            "variables": [ "<supplied variable ids it shares>", "urn:draft:var-r1" ],
                            "links": [ {"link": "<a supplied link id it shares>", "link_type": "DIRECT"},
                                       {"link": "urn:draft:link-r1", "link_type": "INDIRECT_UNKNOWN_INTERMEDIATES"} ] } ],
  "propositions": [ { "id": "urn:draft:rival-1", "statement": "The rival mechanism as one statement.",
                      "relation_kind": "CAUSATION", "proposition_kind": "BIOLOGICAL_INTERPRETATION",
                      "explanatory_model": "urn:draft:rival-model-1" } ],
  "hypotheses": [ { "id": "urn:draft:rival-hypothesis-1", "proposition": "urn:draft:rival-1",
                    "alternative_to": [ "<hypothesis_framing_id>" ] } ]
}
```

Append the rival Hypothesis to `framing` after the fixed two, and assess the links where the rival differs. A rival
competes with the supplied mechanism; it never replaces it, and the account's `explanatory_model` stays the
supplied model (or your derived one).

### The discriminating experiment

Record the experiment as a `DiscriminatingExperiment` in `discriminating_experiments`, listed in the account's
`proposed_experiments`. It is stated causally:

- each perturbation-readout pair is a `CausalEstimand` in `causal_estimands`: the `treatment` variable, set by an
  intervention to a `value` against a `reference_value`, and the `outcome` variable read out, with
  `estimand_kind: AVERAGE_EFFECT` and an `effect_scale`. Use the supplied variables where they fit, or add your own
  `causal_variables` for a readout. Set its `explanatory_model` to the model only when both treatment and outcome
  are in that model. Graded increases and decreases are separate estimands;
- `instruments`: a variable that shifts the treatment when it cannot be set directly (a GenotypeVariable, for
  Mendelian randomization), never the treatment or outcome itself;
- `predictions`: for each tested proposition, what each estimand will show (`INCREASES`, `DECREASES`, `NO_CHANGE`,
  `CHANGES`). `proposition_holds: false` gives the prediction if the proposition fails. On at least one estimand two
  predictions must differ, or the experiment does not discriminate;
- `contexts`: the experimental system (organism, cell type, cell line, tissue), looked up like any term;
- **every arm is structured.** Each perturbation, each rival's manipulation and each readout the description names
  has its estimand and predictions. An arm in prose only does not count. Check that the hypothesis and its rival
  predict different results on at least one estimand; a rival whose predictions are all `NO_CHANGE` because the
  system lacks its cells (no myeloid cells in colonoids) is not tested;
- `tests` (the propositions), `addresses_gaps` (usually `critical_gap_id`), `evidence_design`, `description`.

```json
{
  "causal_estimands": [ { "id": "urn:draft:estimand-1",
                          "statement": "In human colon organoids, the average effect of knocking out GENE rather than not on barrier integrity.",
                          "relation_kind": "CAUSATION", "estimand_kind": "AVERAGE_EFFECT",
                          "treatment": "<variable id>", "outcome": "<variable id>",
                          "interventions": [ {"variable": "<the treatment variable id>", "value": "knocked out", "reference_value": "wild type"} ],
                          "effect_scale": "DIFFERENCE" } ],
  "discriminating_experiments": [ { "id": "urn:draft:experiment-1",
      "description": "Model, perturbation, readouts and controls in two or three sentences.",
      "tests": [ "<hypothesis_proposition_id>", "urn:draft:rival-1" ],
      "addresses_gaps": [ "<critical_gap_id>" ], "evidence_design": "EXPERIMENTAL_INTERVENTION",
      "estimands": [ "urn:draft:estimand-1" ],
      "predictions": [ {"estimand": "urn:draft:estimand-1", "proposition": "<hypothesis_proposition_id>", "predicted_change": "DECREASES"},
                       {"estimand": "urn:draft:estimand-1", "proposition": "urn:draft:rival-1", "predicted_change": "NO_CHANGE"} ],
      "contexts": [ {"context_type": "CellTypeContext", "cell_type": "CL:0011108"},
                    {"context_type": "OrganismContext", "organism": "NCBITaxon:9606"} ] } ]
}
```

Without a rival, contrast the hypothesis holding with it failing (`proposition_holds: false`). Never claim the
experiment was done. `account/example-genetics-experiment.yaml` shows all of this together in a minted document
(an invented illustration, not biology).

## What you could not express

Before you finish, write `output/could_not_express.json`: a JSON list, possibly empty, of things you wanted to
represent in the account but could not with the DAPPER classes you have. Each entry is
`{"what": "...", "attempted": "class or field you tried, if any", "workaround": "what you did instead"}`.

## Your final message and report

Write the Markdown report the prompt asks for to `output/report.md`, and end with a short final message. When you
query NCBI, Europe PMC or any other service, send no email address, name or other personal identifier.
