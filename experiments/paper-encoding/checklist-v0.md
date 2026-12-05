# Faithfulness review of a paper encoding (checklist v0)

You are reviewing an encoding of a published paper as DAPPER ScientificAccounts: one account and one Paragraph
per unit of the paper (a paragraph or a figure legend). You did not write it. Judge it against the paper only.
You have:

- `paper/units.json`: the paper, split into units (`id`, `kind`, `section`, `text`, `anchors`), and
  `paper/scope.json`, the units that were to be encoded. `paper/references.json` is its reference list.
- `output/units/<unit>.yaml` and `output/shared.yaml`: the encoding, with draft ids. `output/minted.yaml` is the
  same content merged, with minted ids. `output/declined.json` lists units the encoder declined.
- `output/check.json` and `output/metrics.json`: what the script already measured (coverage, verbatim text,
  quotes, references, ontology terms with their labels, lint). Do not redo those checks; read them.
- The DAPPER schema (`schema/*.yaml`) and `docs/guides/claims.md`, for what a class or field means.

## Method, per unit

Do these in order. The order matters: enumerate what the unit says **before** you read its records, so that the
encoding does not decide for you what the paragraph contains.

1. **Read the unit's text and list its content items**, numbered. A content item is one thing the unit conveys
   that a faithful encoding must carry:
   - `assertion`: one atomic statement that could be true or false (a result, an interpretation, a statement
     about prior work, a method fact stated as fact). Split conjunctions: "A and B increased" is two.
   - `framing`: a question, gap, aim or hypothesis the unit sets out.
   - `method`: what was done to obtain a result, where the unit says it.
   - `qualifier`: a hedge or strength marker ("may", "suggests", "consistent with", "demonstrates"), a scope
     restriction (cell type, species, condition, cohort), or a negation, attached to an assertion.
   - `quantity`: a number that qualifies an assertion (effect size, P value, n, percentage, fold change, range),
     with its unit.
   - `pointer`: a pointer to a reference, figure panel, table or supplementary item that grounds an assertion.
   - `link`: an inferential or evidential connection the unit states between assertions ("therefore",
     "consistent with X, we found Y", "to test whether").
2. **Read the unit's records** (its file, and the shared records it references).
3. **Omission.** For each content item, find the record and field that carries it: `full` (carried, same
   meaning), `partial` (carried with loss; say what was lost), `missing`. Free-text fields count when they state
   the item; a typed field counts more for reuse (dimension R below) but not for omission.
4. **Commission.** For each record the account uses, ask whether the unit says it. Record every instance of:
   - `stronger`: stronger causal or certain wording than the unit (association became causation; "may" dropped)
   - `scope`: scope or context the unit does not state, or wider or narrower than stated
   - `number`: a number that is wrong, or not in the unit
   - `identifier`: an identifier or ontology term whose label (see `metrics.json`, `terms_checked`) is not the
     thing the unit names
   - `attribution`: the authors' own finding recorded as prior work or the reverse; the wrong reference
   - `link`: an evidential or causal link between records that the unit does not state
   - `invented`: any other content with no basis in the unit
   - `misfiled`: content placed in a field whose meaning is something else
   Each with severity: `critical` (a reader would take away something false about the science), `major`
   (materially misleading or blocks reuse), `minor`.
5. **Cause.** For each `partial`, `missing` and commission entry, say why:
   - `encoder`: DAPPER 0.3.0-a1 has a place for it; the encoder did not use it or used it wrongly. Name the class
     and field.
   - `schema`: DAPPER 0.3.0-a1 has no place for it. Before you write this, open the schema file and check; name
     the class you looked at and what is absent. A field you did not find is not the same as a field that does
     not exist.
   - `unclear`.

Declined units: read the reason and judge it. `justified` if a ScientificAccount for the unit would need invented
content; `should_encode` if it could have been written honestly (say how).

## Scores, per unit

- `omission_recall`: (full + 0.5 × partial) / content items.
- `commission`: counts by severity.
- Five dimensions, each 0 to 4 (0 absent or wrong, 1 poor, 2 partial, 3 good with small gaps, 4 faithful):
  - **S, structure.** The account's roles match the paragraph's: what it frames, what it gives as context or
    method, what it claims, what it concludes. Results and interpretations are separated as the paragraph
    separates them, and the kind of relation asserted (association, measurement, causation) is the paragraph's.
  - **E, evidence.** Each claim's support is what the paragraph says it is: the right figure or reference, the
    right result behind the right interpretation, direction and strength as stated.
  - **Q, quantities.** Numbers, units, statistics and comparisons are carried and correct.
  - **A, attribution and provenance.** Who asserts what, own work against cited work, and which experiment or
    analysis produced a result.
  - **R, reuse.** Could another account cite and build on these records without reading the paragraph?
    Propositions are atomic and self-contained (understandable alone, with their scope), carry typed contexts
    and real identifiers where the paper names entities, are assessed by their own Claims, are anchored to their
    text spans, and are shared rather than duplicated when several units speak of the same thing.

## Scores, whole paper

- Means of the per-unit scores, overall and by unit kind (`abstract`, `main`, `figure-legend`, `methods`).
- **Cross-unit coherence, 0 to 4.** The same finding, entity, experiment or question is one record across the
  abstract, results, legends and discussion, and later paragraphs that build on earlier results reference those
  Claims as evidence.
- **Buildability, 0 to 4.** Pick the three findings of the paper a later paper is most likely to cite. For each:
  is there one Claim id that states it, self-contained and scoped, with its evidence reachable? Pick the gaps or
  open questions the paper leaves: is each a KnowledgeGap or Question a later account could take as its framing?
- **Top schema gaps:** the `schema` causes, grouped, with how many units each affected and the worst example.
- **Top encoder errors:** the `encoder` causes, grouped the same way.

## Output

Write `review/review.json`:

```json
{
  "checklist_version": "v0",
  "units": [
    {
      "unit": "main-05",
      "kind": "main",
      "status": "encoded",
      "content_items": [
        {"n": 1, "type": "assertion", "text": "…the unit's words, shortened…",
         "carried": "full", "by": "urn:draft:claim-main-05-1.statement", "lost": "", "cause": ""}
      ],
      "commission": [
        {"record": "urn:draft:prop-main-05-3", "field": "relation_kind", "type": "stronger", "severity": "major",
         "unit_says": "…quote…", "record_says": "…quote…", "cause": "encoder", "cause_detail": "…"}
      ],
      "scores": {"omission_recall": 0.0, "S": 0, "E": 0, "Q": 0, "A": 0, "R": 0},
      "note": "one or two sentences"
    }
  ],
  "declined": [{"unit": "methods-09", "judgement": "justified", "why": "…"}],
  "paper": {
    "means": {"omission_recall": 0.0, "S": 0.0, "E": 0.0, "Q": 0.0, "A": 0.0, "R": 0.0},
    "means_by_kind": {"main": {"omission_recall": 0.0, "S": 0.0, "E": 0.0, "Q": 0.0, "A": 0.0, "R": 0.0}},
    "commission_totals": {"critical": 0, "major": 0, "minor": 0},
    "cross_unit_coherence": 0,
    "buildability": 0,
    "buildability_findings": [{"finding": "…", "claim": "id or none", "self_contained": true, "evidence_reachable": true, "note": "…"}],
    "schema_gaps": [{"gap": "…", "units": ["main-05"], "schema_checked": "claims.yaml: ClaimScore has value, metric, interpretation; no …", "worst_example": "…"}],
    "encoder_errors": [{"error": "…", "units": ["…"], "worst_example": "…"}]
  }
}
```

Every `partial`, `missing` and commission entry quotes the unit and names a record. A score without its entries
is not a review. Also write `review/summary.txt`: a one-page summary of the paper-level results for a person.
