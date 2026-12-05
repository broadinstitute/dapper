# Trial: can a methods paragraph be recorded as structured steps?

Written on 2026-12-02, before any encoder ran. The rubric and the thresholds below were fixed first.

## The question

`docs/guides/procedures.md` proposes that a methods paragraph is a `PROCEDURE` account that describes an
Activity whose `steps` hold only ontology terms, references and numbers with units. Three things are not known:

1. Can an agent fill that structure at all, with identifiers that exist and mean what the text says?
2. How much of what a methods paragraph says ends up in a typed field, and what does not fit?
3. Do two agents, working apart, choose the same terms? If not, nothing can be reasoned over across encodings.

## Design

| | |
|---|---|
| Paragraphs | `ets2/methods-35` (wet lab, 3 sentences), `ets2/methods-19` (sequencing and analysis pipeline, 8 sentences), `opensafely/methods-14` (survival models, 7 sentences) |
| Encoders | two per paragraph, independent, each with the guide, the schema, an ontology lookup tool and `finish.py` |
| Starter | `prepare.py` gives each encoder the paragraph, the records it should not write, and a stub Activity for every other methods heading of the paper, so "as described" has something to name |
| Mechanical check | `finish.py`: mint, lint, and ask the Ontology Lookup Service for the label of every term used. An encoding must be clean before it is reviewed |
| Review | one reviewer per paragraph, on encoder A's encoding, with the rubric below |
| Agreement | `compare.py` on the two encodings of each paragraph, by script, with no second review |

None of the three paragraphs appears in the guide, the schema or the worked example. Some terms an encoder
would need do, because the guide lists general-purpose terms: OBI:0000274 (adding a material entity into a
target), OBI:0000659 (specimen collection process), the role terms, EFO:0000724 (timepoint), and the units
micromolar and day. Agreement between encoders is therefore reported separately for terms the guide lists and
terms it does not (`results.md`). An earlier version of this sentence named only OBI:0000274; that was wrong.

## Rubric (frozen)

The reviewer first lists what the paragraph says, **before opening the encoding**: one item per thing a reader
would want to query. Each item has a kind:

| Kind | What it is |
|---|---|
| `action` | something that was done (a technique, an analysis, a transformation) |
| `participant` | a thing that took part: material, cells, people, data, a reagent, a kit, an instrument, software |
| `role` | the part a participant played, when the text states it: control, treatment, covariate, reference |
| `amount` | how much of a participant: concentration, dose, count, volume, read length |
| `setting` | a condition or parameter of an action: a time, a duration, a threshold, a version, a model term |
| `dependency` | that the step runs or follows another procedure ("as described"), or the order of steps where it matters |
| `source` | where something came from: a supplier, an accession, a cited method paper |
| `purpose` | why a step was done or what it was for |
| `other` | anything else the paragraph states |

Then, for each item, one verdict against the encoding:

| Verdict | Meaning |
|---|---|
| `typed` | In a field as an identifier whose looked-up label means what the text says, or a number with a Units Ontology unit (or a plain count), or a reference to a record of the document |
| `label` | Present only as a label field (`technique_label`, `entity_label`, `value_label`, `unit_label`) or only as the `name` or `description` of a record |
| `missing` | Not in the encoding |
| `wrong` | Present, but the identifier's label does not mean what the text says, or the number, unit, role or step is wrong |

And separately, every thing the encoding asserts that the paragraph does not say (`commission`).

Scores, computed by `score_review.py`:

- **typed share** = typed / all items. This is the headline.
- typed share without `purpose` and `other` items, which the structure leaves out by design.
- wrong share = wrong / (typed + wrong).
- label share and missing share, and all of these by item kind.

## What would make me drop or change the structure

Fixed before the runs:

- **It does not hold the content:** typed share under 0.50 on two of the three paragraphs.
- **The identifiers cannot be trusted:** wrong share over 0.10 on any paragraph, or any encoding that needs
  more than two rounds of `finish.py` to get its terms to resolve.
- **It is not comparable across encoders:** the two encoders of a paragraph share fewer than 30% of their
  technique terms, or fewer than 30% of their entity terms (Jaccard), on two of the three paragraphs.

Anything short of those is a result to report with its numbers, not a pass.

## Files

`prepare.py` writes the workspaces under `../runs/proc-*` (git-ignored). `finish.py` checks one. `compare.py`
compares two. `review.template.json` and `score_review.py` are the review. `results.md` is written afterwards.
