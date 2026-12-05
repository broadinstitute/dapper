# Trial result: a methods paragraph as structured steps (2026-12-02)

Design, rubric and thresholds: `README.md`, written before the runs. Encodings, looked-up terms, reviews and
comparisons: `results/`.

## Answer

It works well enough to keep and not well enough to call finished.

- Six agents filled the structure for three paragraphs, and every identifier they used exists.
- A reviewer who listed each paragraph's content before seeing the encoding found 59% of it in a typed field
  (72 of 122 items), 21% only as a label, 16% missing and 3% wrong.
- Two agents working apart chose the same term for about half to two-thirds of the terms the guide did not
  hand them (2 of 3, 17 of 34, 7 of 12).
- None of the thresholds set beforehand for dropping the structure was crossed on the substance. One was
  crossed in its letter (below).

## Scores

One review per paragraph, on encoder A's encoding.

| Paragraph | Items | Typed | Label only | Missing | Wrong | Typed share | Wrong share |
|---|---|---|---|---|---|---|---|
| ETS2 `methods-35`: a drug treatment, 3 sentences | 20 | 14 | 1 | 4 | 1 | 0.70 | 0.07 |
| ETS2 `methods-19`: sequencing and analysis pipeline, 8 sentences | 64 | 39 | 16 | 8 | 1 | 0.61 | 0.03 |
| OpenSAFELY `methods-14`: survival models, 7 sentences | 38 | 19 | 9 | 8 | 2 | 0.50 | 0.10 |
| All | 122 | 72 | 26 | 20 | 4 | 0.59 | 0.05 |

Three things about these shares:

- **Some typed items rest on what the harness supplied.** A reference to a stub procedure, or the order of the
  step list, counts as typed. Without those items the typed shares are 0.57, 0.60 and 0.47 (6 such items in
  `methods-35`, 2 in each of the others). In `methods-19` four tools are also typed as references to the cited
  works' records, which the starter supplied.
- **The statistics paragraph was held back by tooling.** Its encoder found a term for the stratification
  variable (NCIT:C16632, for "STP") and fell back to a label because the schema did not declare the NCIT
  prefix. Those two items would make it 21 of 38 (0.55). The other seven label-only items had no term.
- **One wrong item was induced by the guide.** It lists EFO's "timepoint" as the term for a time; both encoders
  used it for "on day 4 of culture" and the reviewer rejected it. The guide now marks it as a near miss.

By kind of content, over the three paragraphs:

| Kind | Items | Typed share | What happened to the rest |
|---|---|---|---|
| Action (what was done) | 26 | 0.85 | 2 wrong, 1 label, 1 missing |
| Amount | 4 | 1.00 | |
| Role | 2 | 1.00 | |
| Dependency on another procedure or step | 12 | 0.67 | 4 missing: a step cannot name another step of its own Activity |
| Participant | 34 | 0.50 | 15 label only: kits, uncited software, intermediate data, study-specific variables |
| Setting | 27 | 0.48 | 9 label, 3 missing, 2 wrong |
| Source (supplier, accession, cited tool) | 9 | 0.44 | 4 missing: no field for a supplier or a URL |

What was done, how much, and in what role is captured. What took part is captured half the time.

## Against the thresholds set beforehand

| Threshold for dropping or changing | Result |
|---|---|
| Typed share under 0.50 on two of three paragraphs | Not crossed: 0.70, 0.61, 0.50. The statistics paragraph sits on the line |
| Wrong share over 0.10 on any paragraph | Not crossed: 0.07, 0.03, 0.10 (0.095 before rounding) |
| An encoding needs more than two rounds to get its terms to resolve | Crossed in its letter: both pipeline encoders needed three. By their reports the cause was prefixes the schema did not declare (EDAM, NCIT, SO, GENEPIO), not terms that did not exist; the log records only counts, so that is their account, not something I verified. EDAM, NCIT and SO are now declared |
| Two encoders share under 30% of technique or entity terms on two of three paragraphs | Not crossed: techniques 1.00, 0.67, 0.50; entities 0.67, 0.56, 0.75 |

## Do two encoders agree?

| Paragraph | Steps (A, B) | Technique terms shared | Entity terms shared | Setting kinds shared | Quantities shared |
|---|---|---|---|---|---|
| `methods-35` | 4, 4 | 2 of 2 | 2 of 3 | 1 of 1 | 3 of 3 |
| `methods-19` | 15, 15 | 10 of 15 | 10 of 18 | 2 of 8 | 2 of 8 |
| `methods-14` | 7, 6 | 3 of 6 | 6 of 8 | 2 of 2 | none stated |

The short wet-lab paragraph looks like near-perfect agreement, but most of it is the guide: seven of the nine
terms both encoders used are listed there (both techniques, both roles, timepoint, micromolar, day). The
honest figure is agreement on terms the guide does not list:

| Paragraph | Terms the guide lists: shared | Terms it does not: shared |
|---|---|---|
| `methods-35` | 7 of 7 | 2 of 3 (the drug and the vehicle; they differ on the cells) |
| `methods-19` | 1 of 1 | 17 of 34 |
| `methods-14` | 1 of 1 | 7 of 12 |

So where an encoder had to find a term itself, the two agreed on about half. Most of the disagreement is the
same concept taken from two ontologies:

- "sequence trimming" from OBI and from EDAM;
- "read length" from GENEPIO and from NCIT;
- "age" from PATO and from EFO.

Compared by looked-up label instead of identifier, technique agreement on the pipeline rises from 0.67 to
0.79 and entity agreement on the survival models from 0.75 to 1.00. So the encoders mostly agree on what was
done and disagree on which vocabulary to name it in. A stated order of preference per field (OBI before EDAM
for a technique, and so on) would remove most of that, and the checker could enforce it.

## What did not fit

In order of how often it cost items:

1. **Things with no identifier** (15 participants, 9 settings). Commercial kits, software with no cited paper
   (MultiQC, Trim Galore, BBSplit, R), intermediate data ("ribosomal reads", "BAM files"), a study's own
   variables ("index of multiple deprivation quintile"), and things narrower than the ontology's term ("TPP
   macrophages" under "macrophage"). The label fallback held all of them. Software is the largest group and
   has registries (bio.tools, RRID) that were not tried.
2. **Either-or.** "PD-0325901 or vehicle" became two inputs of one step, which reads as both being added.
   "NextSeq 2000 or NovaSeq 6000, depending on the experiment" became two consecutive steps; the reviewer
   scored that a major false statement. A step list has no branches and no arms. This is the one place the
   structure made an encoder say something untrue.
3. **One step referring to another.** "Hazard ratios from the age/sex adjusted and fully adjusted models",
   "models were also refitted": `has_part` names an Activity, and nothing names a step.
4. **How a variable enters a model.** "Modelled using restricted cubic splines", "fitted as a categorical
   variable": a setting has a kind and a value and no modifier. Also the timescale of a survival model and the
   null of a test.
5. **Where a thing came from.** A supplier (Sigma-Aldrich, Qiagen, Takara), a tool's URL, "according to the
   manufacturer's instructions".
6. **A time that is not a sampling time.** EFO's "timepoint" is defined as when a sample is taken. Both
   encoders used it for "on day 4 of culture", when a drug was added, and the reviewer marked it wrong.
7. **A thing defined by another section.** "Comorbidities listed above" was recorded as the Covariates
   procedure, which is a procedure and not a set of variables. Marked wrong.

## The four settings DAPPER defined

| Setting | Used by | Note |
|---|---|---|
| `ADJUSTED_FOR` | both survival-model encoders, both pipeline encoders ("donor as a covariate") | needed |
| `STRATIFIED_BY` | both survival-model encoders | needed |
| `ANALYSIS_THRESHOLD` | one pipeline encoder, for "reads < 20 bp" | the other found a term for it (GENEPIO:0100829 minimum posttrimming read length) |
| `REPLICATE_COUNT` | nobody | no paragraph stated one |

One encoder also found a term my own lookup had missed: OBI:0200195, proportional hazards model estimation,
for the Cox model. The earlier "not found" results were two or three searches each, and this shows what that
is worth: a term for "adjusted for" or "stratified by" may exist too.

## What this does not show

- Three paragraphs, one reviewer each, all agents the same model. No person checked a term.
- Reviewers judged a term by its label and definition against the paragraph's words, strictly. A less strict
  reviewer would have passed the three "close" terms and raised the typed share by a few points.
- The stub Activities made "as described" resolvable. In a whole paper those would be the other methods
  paragraphs, encoded; that was not tested.
- AlphaFold-style descriptions of how a model is built were not tried.
- The extraction skill was not changed. It still writes one METHOD claim per methods sentence.

## What I would change next, from this evidence

1. Give a step a way to say **alternatives**: arms of an experiment, or conditions under which a step applies.
   It is the only fault that produced a false statement.
2. Let a step **refer to an earlier step** of its Activity.
3. State an **order of preference among ontologies** for each field, and check it.
4. Add **where a participant came from** (a supplier as an Organization, a URL).
5. Look for a term for the time an intervention is applied, and try bio.tools or RRID for software.
6. Leave model-term modifiers (splines, categorical) until a second statistics paragraph shows the same need.
7. Check whether "generated as described previously" is better said with PROV's `wasInformedBy` (one activity
   uses what another produced) than with `has_part` (one activity is part of another). The trial used
   `has_part` for both that and "sequenced as described", and they are not the same relation.

The encodings kept under `results/` were checked against the schema as it was during the trial. EDAM, NCIT and
SO were declared afterwards with their canonical prefixes, so the two pipeline encodings, which declare EDAM
themselves, would need that line removed to lint against the current schema.
