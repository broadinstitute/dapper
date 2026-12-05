# Encode a paper as DAPPER ScientificAccounts (baseline brief, DAPPER 0.3.0-a1 as it stands)

You are encoding one published, CC BY paper into DAPPER. Each unit of the paper (a paragraph of the abstract or
body, or a figure legend) becomes one `ScientificAccount`, with one `Paragraph` record that carries the unit's
exact text. Nobody can answer questions while you work; decide and finish.

**Faithful** means two things at once:

- A reader who has only your records can recover what the unit says: what it asks or sets out to do, what was
  done, each thing it asserts and in what scope, how strongly, with which numbers, on whose authority, and on what
  evidence.
- Your records say nothing the unit does not say. No stronger wording, no added scope, no number, identifier or
  link between statements that the paper does not give.

You encode what the paper says, not what you know. Use no outside knowledge of the topic.

## The schema is fixed

Use only the classes and fields DAPPER 0.3.0-a1 defines. Do not invent a field, and do not bend a field to hold
something it was not meant for. Read these before you start (paths relative to the DAPPER checkout):

- `docs/guides/claims.md`: the reasoning model (Proposition, Claim, EvidenceItem, Framing, ScientificAccount,
  Paragraph)
- `docs/guides/causality.md` and `docs/guides/citations.md`
- `schema/claims.yaml` and `schema/core.yaml`: every class and field; `schema/biology.yaml`, `schema/genetics.yaml`,
  `schema/scm.yaml`, `schema/mechanisms.yaml` for the domain classes
- `examples/example_scientific_account.yaml`, `examples/example_claim_provenance_trace.yaml`,
  `examples/example_genetic_discriminating_account.yaml`: worked documents

Two honest outcomes exist for content the schema cannot hold. Both are results of this work, not failures:

- **Could not express.** The unit is encoded, but something it says has no place. Leave it out of the records and
  add an entry to `output/could_not_express.json`:
  `{"unit": "main-05", "what": "...", "attempted": "class or field you tried, if any", "workaround": "what you did instead, or none"}`.
- **Declined.** The unit cannot be written as a ScientificAccount without inventing content to fill required
  fields. Do not encode it. Add `{"unit": "methods-09", "reason": "...", "attempted": "..."}` to
  `output/declined.json`.

Inventing content to satisfy a required field is the worst outcome. Declining is always better.

## Set up

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/prepare_paper.py <PMCID> --workspace <WORKSPACE> [options you were given]
```

This fetches the full text and writes, under the workspace:

- `paper/units.json`: every unit in reading order. Each has an `id` (`abs-01`, `main-07`, `fig-02`,
  `methods-17`), its `kind` and `section`, its exact `text`, a `text_readable` copy with reference markers set off
  as `[ref N]` (for reading only), and `anchors`: every in-text pointer to a reference, figure, table or
  supplementary item, with code-point offsets into `text`.
- `paper/scope.json`: the unit ids you are to encode. Units outside it are there to read, not to encode.
- `paper/references.json`: the reference list, keyed by the `target` of a reference anchor (`CR12`), with DOI,
  PMID and citation text.
- `paper/meta.json` and `paper/fixed_records.yaml`: the publication, its authors, the fetched file and three
  Activities. The checker adds these records to your encoding; do not write them again.

## What you write

- `output/units/<unit id>.yaml`: one file per encoded unit. A DAPPER document: plural record groups
  (`propositions`, `claims`, `evidence_items`, `questions`, `knowledge_gaps`, `hypotheses`, `scientific_accounts`,
  `paragraphs`, `claim_scores`, `causal_variables`, `causal_links`, `activities`, ...) and edge groups
  (`used_edges`, `was_derived_from_edges`, ...). It holds exactly one ScientificAccount and one Paragraph.
- `output/shared.yaml`: records more than one unit uses. Write a record once. When a later unit talks about the
  same proposition, claim, variable, experiment or question as an earlier one, reference the earlier record
  (move it to `shared.yaml`) instead of writing a second copy.
- `output/declined.json` and `output/could_not_express.json`: JSON lists, possibly empty.
- `output/report.txt`: at the end, a short report (below).

Conventions the checker relies on:

- **Ids.** Give every record a draft id of your own, unique in the whole encoding, such as
  `urn:draft:claim-main-07-2`. The checker mints the real content-derived ids. Never write a `dapper:` id.
- **Paragraph.** `location` is the unit id. `text` is the unit's `text`, copied exactly. `scientific_account` is
  the unit's account. Use `citations` to anchor Claims, Questions and KnowledgeGaps to the spans of text that
  express them (offsets are Unicode code points; `exact_text` must equal the span; use
  `citation_metadata_revision: 1`).
- **Who asserts.** A Claim is the paper's authors' assertion unless you say otherwise. Leave `was_attributed_to`
  off a Claim and the checker fills in the paper's authors; leave `was_generated_by` off and it fills in
  `urn:paper:activity-authoring` (the research and writing of the article). If a Claim comes from a specific
  experiment or analysis the paper reports, write an `Activity` for that experiment or analysis and name it in
  `was_generated_by`. When the paper reports what earlier work found, the authors are still the ones asserting it
  here: record the cited work as evidence, an `EvidenceItem` whose `reference` is the cited paper's `PMID:…` or
  `doi:…` from `paper/references.json`.
- **Accounts.** Leave `was_generated_by` and `was_attributed_to` off a ScientificAccount: the checker fills in
  the extraction Activity and the extracting agent.
- **Fixed ids you may reference:** `urn:paper:publication`, `urn:paper:file-xml`, `urn:paper:authors` (expands to
  all authors), `urn:paper:activity-authoring`, `urn:paper:activity-extraction`.
- **Statements stand alone.** A Proposition's `statement` must be understandable without the paragraph. When the
  unit says "this locus", "these cells" or "the network", name the thing, taking the name from the earlier units
  of the same paper. That is reading the paper, not adding to it. It does not license adding scope: if the paper
  nowhere says the cells are human, do not say so.
- **Quotes.** An `EvidenceItem.snippet` is a verbatim passage of this paper. The checker refuses one that does
  not occur in it.
- **References.** A `PMID:` or `doi:` you write must be this paper's or come from `paper/references.json`.
- **Identifiers and ontology terms.** Never recall one from memory. Use an identifier printed in the paper, or
  look the term up (the EBI Ontology Lookup Service: its MCP tools if you have them, or
  `curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=macrophage&ontology=cl&rows=5&fieldList=obo_id,label"`;
  ontologies `ncbitaxon`, `uberon`, `cl`, `mondo`, `efo`, `go`, `hp`, `chebi`). A human gene is
  `HGNC.SYMBOL:<symbol>`. If you cannot find a term, leave the identifier out. Send no name, email address or
  other personal identifier with any request. The checker verifies every term.

## Check as you go

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE> --unit main-07   # one unit
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE>                  # the paper
```

It merges your files, mints ids, runs DAPPER's content checks and linter, and verifies coverage, verbatim text,
quotes, references and terms. Check each unit after writing it and fix what it reports. A unit that cannot pass
without bending the schema or inventing content is a unit to decline, or a `could_not_express` entry. Finish with
a whole-paper check that reports no errors and no missing units. Keep every file saved as you go: a run that
stops early should still leave checked units behind.

Work through the units in reading order.

## The report

`output/report.txt`, under a page:

1. Counts: units encoded, declined, and `could_not_express` entries.
2. What DAPPER 0.3.0-a1 represented well.
3. What it could not represent, or represented only awkwardly. Group the entries; name the class or field that
   was missing or got in the way, and how often it came up.
4. Conventions you had to make up because nothing told you what to do.

Your final message is a short summary of that report.
