# Releasing a DAPPER version

DAPPER identifiers are computed from content and the schema. Stores such as the claims repository hold records
minted under earlier releases and must be able to carry them forward. So every release ships its own converter
from the release before it, and a release cannot be published without one.

## The rule

**A release that changes any shape ships a converter step.** If a record valid under the previous release
is not valid under the new one, or would mint a different identifier, the release must include a step in
`converter/migrate.py` that converts it. The step must either convert faithfully or refuse.

DAPPER owns these converters, not the stores that use them. A store such as the claims repository installs
a DAPPER release and runs its converter. It never writes its own.

A release that changes no shape still adds an entry to `STEPS`, mapping the previous version to the new one
with a step that changes nothing. That records that the move was checked.

## What a step must do

- **Convert faithfully or refuse.** When content cannot move into the new shape without inventing something
  (a DISMECH page nobody recorded, an account with nothing to frame it), the step raises `Refusal` and lists
  every problem. Nothing is written.
- **Never drop content silently.** Content the new release has no place for is returned as a note, which the
  CLI prints.
- **Leave minting to the end.** Steps reshape records and may create new ones with placeholder ids;
  `migrate()` re-mints the whole document once, so references move together. It then runs `verify` and the
  scientific-content checks.
- **Report every id.** `--id-map` writes `{old id: new id}` for every original record, unchanged ones included,
  so a store can record the old id as deprecated by the new one while the object itself stays current.
- **Chain.** `STEPS` maps a release to `(next release, step)`. A document from two releases back runs both
  steps in order.

## What a release must include

1. The schema change, with `version:` raised in every module.
2. The converter step in `converter/migrate.py` and its entry in `STEPS`.
3. **Fixtures of the previous release**, under `tests/fixtures/dapper-<previous version>/`, the folder named with
   the exact version string in `STEPS`: documents copied unchanged from the previous release's tag that use every
   reshaped class. Do not re-mint them; they are the input the step must handle. A document that needs more than
   itself to convert (a DISMECH page a 0.2.1 record never stored) names it in the folder's `_inputs.yaml`.
4. Tests in `tests/test_migrate.py` showing that each fixture converts, re-mints and verifies, that records
   using no reshaped field keep their ids, and that each refusal fires.
5. The release notes' migration section, naming what the converter does and what it refuses.
6. Frozen identity vectors (`identity/test_vectors.json`) that still reproduce, or an explicit identity
   profile change.

The release is published (tagged) only when all six are in place and the suite passes.

Applications install a release as a Python package from its tag ([Depending on DAPPER by version](installing.md)).
The package's version is the `version:` of `schema/dapper.yaml`, so item 1 raises it too, and the test workflow
builds the wheel, installs it and runs it from outside the checkout. A new folder that a module reads must be
added to `pyproject.toml` and to `FOLDERS` in `dapper/__init__.py`, or the installed release will not
have it.

`tests/test_migration_chain.py` enforces 1 to 3 for every release at once, on every pull request:

- `STEPS` is one unbroken chain ending at the version in `schema/dapper.yaml`, and every schema module declares
  that version. Raising `version:` without a step fails.
- Every release a step starts from has fixtures.
- Every fixture of every earlier release runs through all the steps after it: no refusal, every original record
  in the id map, ids that verify, every record fitting this release's schema (each key a slot of its class, each
  required slot present).
- A converted document is final: migrating it again changes nothing.

It checks that the steps build on each other without errors. Whether each step converts *correctly* is what the
step's own tests in `tests/test_migrate.py` show.

## Using the converter

```bash
uv run converter/migrate.py old.yaml --from 0.3.0-a1 -o new.yaml --id-map ids.json
```

`--to` defaults to this checkout's version. A checkout mints only its own version, so check out the target
release's tag to convert to it. `--dismech-pages pages.json` supplies `{disease CURIE: DISMECH page URL}` for
0.2.1 records whose DISMECH fields name a disease but no page.

## 0.3.5-a2 to 0.3.5-a3

Nothing changes shape. 0.3.5-a3 adds three warnings to the paper checker (a score whose value lies outside its
interval, a p-value with no test named, a supplementary item named in a Claim's quoted span and absent from its
locator) and changes the wording of the knowledge-gap skill, not the schema, so every 0.3.5-a2 record is valid
as it is and keeps its id. The step changes nothing.

## 0.3.5-a1 to 0.3.5-a2

Nothing changes shape. 0.3.5-a2 changes the paper skills and their scripts (a knowledge-gap encoding is reviewed
by a second agent and revised once; the checker reports a record written where an id belongs; a failed fetch
from Europe PMC is tried again), not the schema, so every 0.3.5-a1 record is valid as it is and keeps its id.
The step changes nothing.

## 0.3.4 to 0.3.5-a1

Nothing changes shape. 0.3.5-a1 moves the classes of attribution and provenance out of `schema/core.yaml` into
`schema/attribution.yaml` and `schema/provenance.yaml` without changing one of them, and adds an optional
`impact` rating to `Framing` (a knowledge gap, a question, a hypothesis) that is not part of a record's
identity. It also adds the skills that encode a paper by its knowledge gaps. So every 0.3.4 record is valid as
it is and keeps its id. The step changes nothing.

## 0.3.3 to 0.3.4

Nothing changes shape. 0.3.4 makes DAPPER an installable package (`pyproject.toml`, `dapper/`), corrects the
paper skill's notice for a paper that is not openly licensed, and adds the paper viewer as a static site
(`tools/paper_site.py`, the `build-paper-portal` skill), not the schema, so every 0.3.3 record is valid as it is
and keeps its id. The step changes nothing.

## 0.3.2 to 0.3.3

Nothing changes shape. 0.3.3 changes the paper skills (a journal's two-column PDF is read, with a relaxed mode and
a list of doubtful units) and the PDF locator (running headers on a two-page paper), not the schema, so every
0.3.2 record is valid as it is and keeps its id. The step changes nothing.

## 0.3.1 to 0.3.2

Nothing changes shape. 0.3.2 changes the paper skills (a manuscript is read from its PDF) and the PDF locator
(it skips margin line numbers, page numbers and running headers), not the schema, so every 0.3.1 record is valid
as it is and keeps its id. The step changes nothing.

## 0.3.0 to 0.3.1

Nothing changes shape. 0.3.1 adds an optional context kind, `DevelopmentalStageContext`, so every 0.3.0 record
is valid as it is and keeps its id. The step changes nothing.

## 0.3.0-a1 to 0.3.0

The step converts:

- an account with no `account_kind` to `REPORT` when one of its claims carries a score or assesses a result,
  and to `APPRAISAL` otherwise (noted, to be confirmed).

Re-minting then gives a new id to every record of a `NameIsLabel` class (Proposition and its subclasses, Claim,
ClaimScore, EvidenceItem, the framings, ScientificAccount, Paragraph, AccountCollection) that carried a `name`,
because `name` no longer counts towards its id, and to every record that references one. Every other record keeps
its id. The step refuses nothing: every 0.3.0-a1 example converts and validates.

## 0.2.1-a1 to 0.3.0-a1

The step converts:

- `mechanistic_model` to `explanatory_model`, on every record;
- `ancestry` and `trait` into sorted, typed `contexts`;
- each `CausalStep` to a `CausalLink` between `CausalVariable`s, one per entity. The step's
  `causal_link_type`, `intermediate_mechanisms` and `via_mechanism` move onto its entry in the model's `links`,
  in `step_index` order. 0.2 did not record which aspect of an entity varies, so the variable's description
  says so;
- a model with no steps but `subject_entity` and `object_entity`: those become its one link (noted);
- `ScientificAccount.question` and `.hypothesis` to `framing`, wrapping the hypothesis Proposition in a
  `hypotheses` record;
- DISMECH fields to a `corresponds_to_dismech_edges` entry, whose object is `dismech_source_url` or the page
  `--dismech-pages` gives for the disease term.

It notes:
- `dismech_disease_term`, which has no place on the edge;
- a model endpoint that is the end of none of its steps, which is kept as a variable of the model, in no link
  (0.3 models have no subject or object);
- a CausalStep in no model, which becomes a standalone link;
- a CausalStep with no `step_subject` or `step_object` (0.2 allowed either to be left out). Every missing end,
  the first step's and the last step's included, becomes a CausalVariable of its own with no entity, described
  from the step. The model's endpoints are not taken to be its first and last steps' ends: a first step need not
  start from the model's subject. Nothing is merged: two unnamed ends are never taken to be the same variable.

It refuses:
- DISMECH fields with no page;
- a model with neither steps nor endpoints;
- an account with neither a question nor a hypothesis.

Single-record illustration files (a bare record with no document groups) are not converted.
