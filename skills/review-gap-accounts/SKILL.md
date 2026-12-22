---
name: review-gap-accounts
description: Review and score a knowledge-gap encoding of a paper (the output of the paper-to-gap-accounts skill) - whether the gaps are the ones the paper addresses, whether each account holds the paper's answers, the evidence behind them and where it came from, whether the records say only what the paper says, and whether the result is small enough to reason over. Use this whenever someone asks to check, review, audit, grade or score a gap-based or summary encoding of a paper in DAPPER, to compare two such encodings of one paper, or to judge whether a change to the gap skill helped.
metadata:
  version: 0.3.5-a2
---

# Review a knowledge-gap encoding of a paper

You are reviewing an encoding you did not write. One paper was encoded as a few DAPPER `ScientificAccount`s, one
for each knowledge gap the paper addresses: the gap with an impact rating, the Claims in which the paper answers
it, the result Claims behind those, the Activities and data the results came from, and Paragraphs that quote
each from the paper. The encoding is a structured summary. It leaves most of the paper out on purpose, so do not
score it for covering every paragraph; score it for holding the paper's argument, correctly and compactly.

Judge against the paper's text only. A record that states something true that the paper does not say is a
fault. The one exception is the impact rating, which is the encoder's own judgement and is scored for being
reasoned and plausible.

You supply itemised judgements; a script turns them into scores, so reviews stay comparable between reviewers
and between runs. Never compute a mean yourself.

## What you have

Under the workspace: `paper/units.json` (the paper's units in reading order: `id`, `kind`, `section`, exact
`text`), `paper/references.json`, `output/gaps/<gap>.yaml` and `output/shared.yaml` (the encoding as written,
with draft ids), `output/minted.yaml` (the same merged, with minted ids and supplied attribution; large, search
it), `output/metrics.json` (a row per gap under `gaps`), `output/located.yaml` when the encoding was placed in
the PDF. `<DAPPER>` is the DAPPER checkout (`$DAPPER_HOME`, or two folders above this skill): its `schema/`
defines every class and field. If you are told which instructions the encoder followed (usually
`skills/paper-to-gap-accounts/SKILL.md`), read them after step 2; you need them to tell a fault the
instructions produced from one the encoder made on its own.

Do not open `output/report.txt` until step 6. It is the encoder's account of its own work. Do not open
`review-before-revision/` at all: when it is there, the encoding was revised once from an earlier review
(section 8 of the encoding skill), and that folder holds the earlier review and the encoding as it was. You are
reviewing the encoding as it is now, and must not know what the earlier reviewer found.

## Step 1: run the mechanical check

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE> --gaps
```

Record its error and warning counts in `mechanical`. Do not repeat what it checks (quotes occur in the paper,
ids mint, every Claim is quoted, terms exist). If it reports errors, review the encoding anyway.

## Step 2: list the paper's gaps yourself, before opening the encoding

This order protects your judgement: once you have read the encoder's gaps you can no longer see the ones it
missed. Read every unit of `paper/units.json`. Then write `review/_work/my_gaps.json`: the knowledge gaps the
paper addresses, by this definition.

A knowledge gap is something specific that was not known, or could not be done, before the paper, that the
authors argue was missing (they need not say "gap" or cite a reference for it), and that the paper's own
results supply at least in part. "X is understudied" is a premise, not a gap; the gap is the knowledge whose
absence it reports. The paper's aim restated as a question is not a gap. A gap is scoped to the system,
population or setting the paper actually studied, not the wider class it uses as motivation. A methods paper's
gap is the problem earlier methods cannot handle; a resource paper's is the knowledge that could not be had
without the resource. Usually one to four per paper. An analysis run to show that a method or resource is useful is
evidence under the main gap; it is a gap of its own as well only when the authors also say that what it finds
was not known before (give them the benefit of the doubt), and then its results may serve both.

For each of your gaps record: `missing_knowledge` (one sentence), `argued_in` (unit ids), `answers` (the
paper's conclusions that answer it, one sentence each, with unit ids), `decisive_results` (the two to five
results per answer that the paper leans on, each with its unit id, its number and its figure or table),
`limits` (results or caveats the paper states that bound the answer), and `impact` (your own rating, on the
scale below, with one sentence of reasoning).

| Rating | Closing the gap would |
|---|---|
| 5 | change what most of the field does or assumes: many groups are blocked on it, or nearly everyone working in the area would use the answer |
| 4 | open or unblock a substantial line of work: a class of studies becomes possible, for a large subfield, population or disease |
| 3 | be a solid advance for one subfield, population or system: those working on it would use the answer, others would not notice |
| 2 | refine or extend what is already largely known or possible |
| 1 | change little |

If `review/_work/my_gaps.json` is already there, it is this paper's reference list, made by a reviewer who had
seen no encoding, and kept so that reviews of different encodings of the paper are comparable. Read every unit
of the paper as above, read the list, and use it unchanged: do not write your own.

Do not change `my_gaps.json` after you open the encoding. If the encoding shows you a gap you missed and now
think is real, add it to the review as an encoded gap you accept (`verdict: gap`), not to your own list.

## Step 3: read the encoding and match the gaps

Read `output/gaps/*.yaml` and `output/shared.yaml`. For each of your gaps give `match`: 2 when an encoded gap
is the same missing knowledge; 1 when it is there in part (folded into another gap so that part of it is lost,
or worded so that it is a different or narrower thing); 0 when no encoded gap carries it. An encoded gap that
holds all of yours and is worded wider is a 2: the widening is scored under `G2`, `G3` or `G4`, not here. Write
`impact` in `review.json` as the rating alone. For each
encoded gap give `verdict`: `gap`, `not_a_gap` (a topic, an aim, a limitation, something the paper does not
address) or `duplicate` (the same missing knowledge as another encoded gap).

## Step 4: score each encoded gap and its account

Score each criterion 2 (met), 1 (partly), 0 (not met) or `"na"` (nothing to apply it to). Every score below 2
needs a note that quotes the paper or names a record. Score the gaps that frame an account; a gap an account
only lists in `identified_gaps` is part of that account's structure (`A10`), not an encoded gap.

An answer or result filed under the wrong gap counts against `A1` of the account that lacks it and of the
account that holds it, and is one `misfiled` fault; it does not count against `P2`. An answer filed in the
right account but as a result, with something lesser as the conclusion, is a `misfiled` fault too and counts
against `A1`. A record two accounts share is scored once, in the account where the fault matters most. A
result reached only through a shared Claim's evidence counts as present. A decisive number that is missing
altogether counts under `A3`; `A5` is for the numbers of results that are there. `A4` is `"na"` for an account
with no evidence items. Where the paper contradicts itself, an encoding that follows the place it quotes is
not at fault. A statement the paper does
not make inside an evidence item's `explanation` is scored under `A4`. Padding has no fault type: it shows in
`A9` and `would_cut` (say in the note when a Claim should move to another account, not be deleted), and you may
still base an instruction proposal on it.

**The gap**

- `G1` Real: it meets the definition: argued by the authors, missing knowledge or capability, addressed by the
  paper's results. (`not_a_gap` is 0; score the rest of the account anyway.)
- `G2` Specific: `gap_description` states what was not known or could not be done; `text` is the question it
  raises; both are understandable without the paper. A topic ("X is understudied") or the paper's aim restated
  is 0.
- `G3` Scoped: bounded to what the paper's work can answer: not wider than the system, population or setting
  studied, not narrower than the authors' argument.
- `G4` Grounded: the spans quoted for the gap are where the authors argue for it, and the wording adds no
  premise, scope or motivation the paper does not give. Wording the gap in the encoder's own sentence is
  expected; inventing its content is the fault.
- `G5` Impact: a rating on the 1 to 5 scale whose explanation names the field, who would use the answer and
  what it would let them do, and rates the gap, not the paper's quality (2). Explanation generic, or the
  rating two or more points from yours with nothing in the explanation to justify it (1). Missing, or
  unreasoned (0). For a gap you did not list, rate it yourself now.

**The account**

- `A1` Answers: `conclusion_claims` are the paper's answers to this gap. Every answer you listed for the
  matching gap is there, and nothing is there that does not answer it.
- `A2` Faithful: each Claim says what the paper says at the place it is quoted: content, scope, numbers and
  strength. (Each fault also goes in `faults`.)
- `A3` Evidence complete: each conclusion's decisive results are present as result Claims and linked to it by
  evidence items, and the limits the paper states are there too. Compare with your `decisive_results` and
  `limits`: 2 when nothing decisive is missing; 1 when decisive results or limits are missing but every
  conclusion still stands on results the paper gives for it; 0 when a conclusion stands on nothing or on the
  wrong results.
- `A4` Evidence links are the paper's: every link and direction is one the paper draws, and each explanation
  says how the paper relates the two.
- `A5` Quantities: the numbers that carry the results are ClaimScores with the unit, bound, interval, P value
  and n the paper gives, and the values are right. `"na"` when the account's results have no numbers.
- `A6` Provenance: each result names the Activity that produced it, named and described as the paper's Methods
  do; the datasets, cohorts and tools the paper says it used are recorded on it; each result shown in a figure
  or table reaches it.
- `A7` Premises: the statements on which the authors rest the gap are premise Claims, each cited reference is
  evidence for the statement it is cited for, and none is invented. `"na"` only when the paper argues the gap
  with no statement about earlier work.
- `A8` Anchoring: for each gap and Claim, the quoted span is the place that states it. Check every citation's
  `exact_text` against its record.
- `A9` Economy: every Claim is needed to get from the gap to an answer or to support one; nothing is trivia,
  a duplicate, or method detail that answers nothing; the account can be taken in within a minute (2). A few
  Claims could be cut (1). Padded, or a transcription of the paper's sections (0). List what you would cut.
- `A10` Structure: `account_kind` fits; `context` gives the approach and no results; `closing_remarks` and
  `identified_gaps` hold what the paper says of limitations and what remains open; each Proposition is one
  fact, understandable alone.

## Step 5: the paper as a whole

- `P1` Walk: for each account, take its main conclusion and follow the records to a number, a figure or table,
  an Activity and, when the paper names one, a dataset. 2 when every walk completes, 1 when some stop early,
  0 when most do. Say where each stops.
- `P2` Coherence: the gaps do not overlap; a result or an Activity two accounts use is one shared record, not
  two copies.
- `P3` Summary test: from the records alone, write two sentences per gap (what was missing; what the paper
  found) in `records_only_summary`. Then compare with the abstract. 2 when a reader of the records gets the
  paper's contribution right and whole; 1 when right but missing a finding the abstract leads with, or
  slightly distorted; 0 when the picture is wrong.
- `P4` Homes: every finding the abstract states has a home in some account (2). What lacks one is detail: a
  sample size, a qualifier (1). A finding the abstract presents as a contribution has none (0). Name each.

Then list every fault in `faults`:

- `kind`: `commission` (the records say something the paper does not) or `omission` (something this encoding
  should hold is absent: a gap, an answer, a decisive result, a limit, a number, a link, a provenance record).
  A paragraph the encoding simply does not cover is not an omission.
- `type`, for a commission: `stronger`, `weaker`, `scope`, `number`, `identifier`, `attribution`, `link`,
  `invented`, `misfiled`; for an omission: `gap`, `answer`, `result`, `limit`, `quantity`, `link`,
  `provenance`, `premise`, `anchor`.
- `severity`: `critical` (a reader would take away something false about the science), `major` (materially
  misleading, or it blocks reuse of the record), `minor`.
- `quote`: the paper's words that show it, with the unit id; `record`: the draft id concerned, or null.
- `cause`: `encoder` (the instructions were clear and it did otherwise); `instructions` (the skill told it to,
  said nothing, or was ambiguous: quote the line or say what is missing in `instruction`); `schema` (the schema
  has no place for it: say what you checked); `tooling` (the checker forced or blocked it).

Last, `instruction_proposals`: for each cluster of `instructions`-caused faults, what you would change in the
encoding skill, and which faults it would have prevented. Propose only changes that would help on any paper of
this kind; a rule that only fits this paper is not a proposal.

## Step 6: write and score

Write `<WORKSPACE>/review/review.json` in the shape of `assets/review.template.json`, then:

```bash
uv run <DAPPER>/skills/review-gap-accounts/scripts/score_gap_review.py --workspace <WORKSPACE>
```

It validates the file, refuses a review whose low scores lack notes or whose faults lack quotes, and writes
`review/scores.json` and a printed scorecard: gap recall, gap quality, account quality, paper level, faults by
severity and by cause. Fix what it refuses.

Only now read `output/report.txt`. Write `review/summary.txt`, one page: the scorecard; the three most
consequential faults with their quotes; the instruction proposals; and any place where the encoder's report and
your findings disagree.

## What makes a review usable

- Every score below 2 and every fault quotes the paper or names a record. A score with nothing behind it cannot
  be acted on.
- Be as hard on a missing gap or a missing decisive result as on a wrong statement, and as hard on padding as
  on either: an account nobody can take in has failed at what this encoding is for.
- Keep "the schema cannot" for what you have checked in the schema file.
