---
name: paper-to-gap-accounts
description: Encode a paper into DAPPER as a short structured summary built around the knowledge gaps it addresses - one ScientificAccount per gap, holding the gap (rated for how much closing it matters), the Claims in which the paper answers it, the evidence behind each, how that evidence was produced, and where each is stated in the paper's PDF. Use this whenever someone wants the main claims, the contribution or the "what gap does this paper fill" of a paper as DAPPER records; asks for a structured summary, a claim-level digest or the knowledge gaps of a methods, resource or research paper; or says a paragraph-by-paragraph encoding is too fine-grained to reason over. For a record of every paragraph, legend and methods step, use paper-to-scientific-accounts instead.
metadata:
  version: 0.3.5-a3
---

# Encode a paper by the knowledge gaps it addresses

You turn one paper into a handful of DAPPER `ScientificAccount`s, one for each knowledge gap the paper addresses.
Each account says what was missing, how the paper answers it, what that answer rests on, how the evidence was
produced, and where in the PDF each of these is stated. It is a structured summary of the paper's argument, not a
record of every sentence: a paper of fifty paragraphs usually becomes one to four accounts and a few dozen
Claims. Nobody can answer questions while you work; decide and finish. Before it is final, the encoding is
reviewed once by a second agent and you revise it (section 8).

A reader of the records, without the paper, should be able to say for each gap: what was not known or could not
be done, what the paper found or built, how strongly it says so, and what backs it. A program should be able to
walk from a gap to its answers, from each answer to the results and numbers behind it, and from each result to
the experiment, the data and the figure, and cite any of them by id.

The other paper skill, `paper-to-scientific-accounts`, records every paragraph, legend and methods step. Use this
one when the reader wants the argument. They use the same workspace layout, checker and tools, so a paper can be
encoded both ways.

`<DAPPER>` below is the DAPPER checkout: `$DAPPER_HOME` when it is set (a skill installed with `npx skills add`
is a copy and needs it), otherwise the checkout that holds this skill, two folders above this folder. This
skill's version (`metadata.version` above) must match `<DAPPER>/schema/dapper.yaml`. Before the first run, read
`<DAPPER>/skills/paper-to-scientific-accounts/references/patterns.md` (the record patterns, with YAML). You need
its opening list of fields the checker requires and patterns 1 to 5; the other patterns are for records this
skill does not write. Where a pattern and this skill differ (pattern 4 writes `gap_kind` and no `impact`),
follow this skill. Look a field up in `<DAPPER>/schema/` when unsure: a field that is not there does not exist.

## What counts as a knowledge gap

A knowledge gap is something specific that was not known, or could not be done, before the paper, that the
authors argue was missing, and that the paper's own results supply at least in part. Three things make it one:

1. **The authors argue for it.** They set it up, usually in the introduction and again in the discussion: what
   earlier work established, where it stops, why that matters. Take their argument as they make it and give
   them the benefit of the doubt. They need not use the words "gap" or "unknown", and they need not cite a
   reference for every premise.
2. **It is missing knowledge or a missing capability, stated specifically.** Say what could not be answered or
   done. "X is understudied", "data on X are scarce" and "X is underrepresented" describe the state of a field;
   they are premises. The gap is the knowledge whose absence they report: which proteins a cell type makes and
   in what amounts; whether a mechanism seen in mice operates in a human tissue; how to estimate a quantity
   when the data the usual estimator needs cannot be had.
3. **The paper addresses it.** At least one result of the paper answers it, fully or in part. Something the
   paper only mentions as unknown, or leaves for future work, is not a gap this paper addresses.

A test: finish the sentence "Before this paper, nobody knew (or could) ___; the paper now shows (or provides)
___." If you cannot fill the second blank from the paper's results, it is not one of its gaps. If the first
blank only restates the second ("nobody had built this tool"), you have the paper's aim, not the gap: ask what
the tool lets people know or do that they could not.

How it looks in three kinds of paper:

- **A methods paper** presents a method because earlier methods cannot handle some problem. The gap is that
  problem, with the conditions under which nothing worked: which inputs, which settings, which requirement no
  existing method meets at once. The paper's list of what its method does that others do not is the usual place
  the authors state it.
- **A resource paper** presents data, a reference or a tool because something could not be looked up or done
  without it. The gap is that missing knowledge about the thing the resource covers, not the fact that the
  resource did not exist.
- **A research paper** asks a question about a system. The gap is what was not known about it.

Scope each gap to what this paper's work can answer. A paper often motivates its work with a wide class
(all vertebrates, a family of diseases, every tissue) and studies one member. The gap is about that member,
the species, disease, population or system the paper actually studied; the wider statement is a premise, or
part of why the gap matters.

How many: often one to four, and one is a fine answer; a resource paper with several parts, each argued for
and each with its own results, may have more. Two gaps are distinct when different results answer
them and a reader could care about one and not the other. Put the gap the paper is mostly about first.

Not gaps: the paper's aim restated as a question; a limitation of this study; future work; a question the paper
raises and does not answer (if the paper says it remains open after its results, it is an `identified_gaps`
entry of the account it comes out of, see pass 3).

## Where each finding of the paper goes

An account is a summary: a few answers, what each rests on, and nothing else. Each finding the paper reports is
one of five things. Decide which before you write its records.

1. **An answer.** It says what a gap's `text` asks for. It is a conclusion Claim of that gap, wherever in
   the paper it is stated. What the abstract or the introduction names as a contribution of the paper is an answer, not only a result
   or a caveat; that includes a check or a bound the paper offers for its own method, with the verdict the
   paper reaches when it applies it.
2. **A result behind an answer.** The paper uses it to support, fill in, qualify or bound an answer: the
   numbers behind a summary statement, a validation, a replication, a comparison, a limit. It is a result
   Claim, linked by an evidence item to each conclusion the paper rests on it. When conclusions of two gaps
   rest on one result (a replication vouches for a method and confirms what the method found), it is one
   shared record with an evidence item to each.
3. **A demonstration.** The paper presents the analysis as a use of its method or resource (a demonstration,
   an application, a proof of concept, a confirmation of utility) and nowhere says what was or was not known
   about the thing the analysis finds. Write one conclusion Claim, in the main gap's account, from the sentence
   in which the paper says what its demonstrations show (the resource supports studies of this kind; the
   method works on real data). Those two say what such a sentence is about; they are not wording to rewrite it
   into. The conclusion's Proposition keeps every finding the paper's sentence states: when the sentence says
   the analyses reveal a difference between two groups, the Proposition says so, and does not become "the
   resource supports such analyses". When the sentence states two findings, write a conclusion for each, both
   quoted at that sentence, so that each Proposition is still one fact. File each demonstration as a result
   Claim, with its Activity, behind the conclusion it shows; the paper's sentence is the link. When the
   abstract states the demonstration's finding, the
   abstract's sentence can be that conclusion. Where the paper has no such sentence anywhere, leave the
   demonstration out and name it in the report. What a demonstration found is never a conclusion by itself,
   and no gap's `text`, `gap_description` or `scope` names it. First check the gaps you keep: when one of them
   asks for the kind of thing the analysis finds, its findings are answers of that gap (kind 1), not
   demonstrations.
4. **A demonstration that is also a gap.** The paper also says, in some sentence, what was or was not known
   about the very thing the analysis finds (few such sites had been identified for these conditions; this
   quantity had never been measured in this system), or that the kind of data it rests on could not be had
   before. Quote that sentence as the gap's anchor, and give the authors the benefit of the doubt on how
   strongly they put it. A statement that a whole region or field needs more studies does not do this (it is
   a premise), nor does context given only after a result to interpret it, nor your own sense that the finding
   is new. These decide only whether the application is a gap at all. Once it is one, everything the analysis
   finds about the system is its answer, including a finding the paper calls expected. File each of its
   results by the question it answers. A comparison of the new with the old on
   the same data (more detections, better accuracy, a more informative downstream analysis) is evidence for
   the method or resource gap. What the analysis finds about the system studied (which genes, sites, cell
   types or mechanisms, with the authors' hedged readings recorded as `SUGGESTED`) answers the application's
   gap. Word that gap by what the analysis looks for (which sites, and which genes, tissues or pathways they
   point to), so that someone who has not read the results could ask it; do not put the category the answer
   fell in into the question. When the analysis yields a catalogue and the paper says what the
   catalogue contains (which tissues, which pathways, which mechanism), that content is the answer and the
   counts back it; when a count is all the paper reports, the count is the answer.
5. **Left out.** Everything else: detail that answers no gap and that the paper does not use to back or bound
   an answer, however carefully it was measured. Name the results subsections you leave out in the report,
   each with its reason. Never join unrelated analyses into a gap, or widen a gap, to give a finding a home.

A part of the work that the paper presents as a contribution in its own right, not as a demonstration, is
judged by the three tests of a gap, with the benefit of the doubt.

Three checks on the outcome:

- **The abstract.** The abstract is the authors' own list of what the paper contributes. Each finding it
  states is one of kinds 1 to 4; none is left out. A sentence that says where the data or code can be had is
  not a finding: its home is the Dataset record (pass 4). When the abstract states a finding that the results
  report differently or not at all, record what the results do give, quoted from the results, in the account
  the abstract's finding would belong to; say in that account's `closing_remarks` and in the report what the
  abstract states and how it differs. Do not record the abstract's version as a Claim. When what the results
  give is a demonstration, it goes behind the demonstration conclusion like any other (kind 3); a sentence
  that reads one demonstration's output is part of that result, not a conclusion.
- **Wording and conclusions match, both ways.** Whatever a gap's `text`, `gap_description` and `scope` name
  (each kind of thing to be catalogued, each condition, each property a method must have) is answered by a
  conclusion Claim of its account: if the account answers less, add the missing answer or narrow the wording.
  And every conclusion answers something the wording asks. Two kinds of conclusion need no words of their own
  in it: the one the demonstrations stand behind (kind 3), and, for a method or a resource, what the paper
  proves, checks or measures about it (its error, its calibration, a bound, its speed, a comparison with what
  existed on the same data). The wording of such a gap names the missing capability or knowledge and the
  requirements nothing met before; it does not list the paper's analyses, and it never says that a property of
  the new method or resource was unknown before the paper. When a conclusion answers something the wording does not ask, and the
  paper says what was known or assumed about it before, apart from the result itself (in the introduction, in
  the discussion's framing, as a premise with its own citation), widen the wording to ask it. An earlier view
  the paper gives only beside the result, to interpret it, is a premise Claim behind that conclusion and
  leaves the wording alone. When the paper says neither, the conclusion belongs to another gap, behind an
  answer as a result, or out. Something the paper
  says was already well studied is not missing, however much the paper adds to it; that statement covers
  only the analyses it names, not everything reported beside them. Settle the wording last,
  after the conclusions, and keep it as short as they allow. `gap_description` describes the gap itself; the
  wider state of the field that motivates it is a premise.
- **Not a transcription.** A conclusion is in an account because it answers the gap's question, not because
  the paper has a paragraph on it. For each conclusion, say which part of the question it answers. One that
  answers none is a result behind an answer, a demonstration, or out.

## The records of one gap

```text
KnowledgeGap  (text, gap_description, scope, impact)
   ^ framing
ScientificAccount  (account_kind, context, component_claims, conclusion_claims, closing_remarks)
   |- premise Claims      what earlier work established and where it stops; a reference as evidence where cited
   |- result Claims       this paper's results that bear on the gap: numbers as ClaimScores, the Activity that
   |                      produced each, the figure or table that shows it
   '- conclusion Claims   the paper's answer to the gap; each has EvidenceItems whose source_claims are the
                          result Claims it rests on
Paragraph (one per unit of the paper the account quotes): the exact words that state the gap and each Claim
```

`component_claims` lists all three sorts in that order; `conclusion_claims` names the conclusion Claims again.

## 1. Prepare

The workspace and the paper's units come from the other skill's script, used the same way (its SKILL.md,
section 1, has the options, the route for a paper that is not in PubMed Central, and the licence rules, which
apply here unchanged):

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/prepare_paper.py <PMCID> --workspace <WORKSPACE>
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/prepare_paper.py --manuscript <FILE>.pdf --workspace <WORKSPACE> [--doi <DOI>]
```

`<WORKSPACE>` is a folder the user can open, never a temporary directory. If `<WORKSPACE>/paper/units.json` is
already there, the paper is prepared: do not prepare it again. `paper/units.json` holds every unit of the paper
in reading order (`id` such as `abs-01`, `main-07`, `fig-02`, `methods-17`; `kind`; `section`; exact `text`).
`paper/references.json` is the reference list. `paper/meta.json` says whether the encoding may be released
publicly (`sharing`); when it is `local`, tell the user at the start and in your final message that the encoding
quotes the paper and is not for public release.

You write:

- `output/gaps/<name>.yaml`, one file per gap (`gap-01.yaml`, ...): its KnowledgeGap, its account, the
  Propositions, Claims, scores and evidence items only it uses, and its Paragraphs.
- `output/shared.yaml`: the Activities, Datasets and Panels, and any Claim (with its Proposition, scores and
  evidence) that more than one gap uses. Write a shared record once; never copy it.
- `output/report.txt` (section 7).

Give every record a draft id, unique in the encoding (`urn:draft:gap-01`, `urn:draft:claim-01-3`). The checker
mints the real ids. Never write a `dapper:` id. The checker supplies the publication (`urn:paper:publication`),
a Publication for each reference (`urn:paper:ref-<key>`, the key as `references.json` writes it), a File for
each figure, table and supplementary item (`urn:paper:item-<id>`), each Paragraph's `text`, and who asserted
what: Claims are attributed to the paper's authors, accounts and impact ratings to you.

The groups each file may hold, as top-level keys (each a list of records):

```yaml
# output/gaps/gap-01.yaml
knowledge_gaps: [...]        # the gap; any gap its account lists in identified_gaps
propositions: [...]
claim_scores: [...]
claims: [...]
evidence_items: [...]
scientific_accounts: [...]   # one
paragraphs: [...]            # one per unit this account quotes

# output/shared.yaml
activities: [...]
datasets: [...]
used_edges: [...]
propositions: [...]          # with claim_scores, claims, evidence_items: only those two or more gaps use
```

Write each record in block style, one field per line, and quote every statement and every `exact_text`
(`"..."`): a ": ", a " #" or, inside a one-line `{...}` record, a comma in an unquoted value breaks the file or
turns part of a sentence into a field. A number may be written in exponent form (`5.86e-9`).

## 2. Pass 1: read the whole paper and name its gaps

Read every unit of `paper/units.json` before writing anything, methods and legends included. As you read the
results, keep a working list: one line for each distinct analysis, with its main finding. A paragraph that
brings in another comparison, dataset or method starts a new line, even under a heading it shares. You will decide for every line which of the five kinds above it is.
Then list the candidate gaps. For each candidate note, in your own working notes: the missing knowledge, in a sentence; the
units where the authors argue for it (often the introduction's last paragraphs, the abstract's first sentences,
the discussion's opening); and the results that answer it. Apply the definition above. Merge candidates the
same results answer; drop those the paper does not answer; narrow those worded more widely than the work. You
will list every candidate and what became of it in `report.txt`.

For each gap you keep, write the `KnowledgeGap`:

- `text`: the question the gap raises, self-contained, as someone in the field would ask it.
- `gap_description`: what was not known or could not be done before this paper, as a statement, specific to the
  system, population, data or setting the paper works on. When you word it yourself from the authors' argument,
  stay within that argument: no premise, scope or motivation the paper does not give.
- `scope`: the setting that bounds it, in words (the population, the kind of data, the trait).
- `about_entities`: identifiers of the entities it is about, when there are any (section 6). Omit otherwise.
- `impact`: your rating of how much closing this gap matters (below).
- Quote it (pass 5) at the sentence where the authors argue it, not only at the sentence that states the aim.
- Leave `gap_kind` out: its values are for gaps about a biological system, and omission means not classified.

### Rate each gap's impact

`impact` is your own judgement, recorded as yours: how much it would matter to the relevant field if this gap
were closed. It is the one place in the encoding where you say something the paper does not. Rate the gap, not
the paper: a modest paper can chip at a gap that matters a great deal, and a fine paper can close a small one.

```yaml
impact:
  - rating_value: 4
    rating_explanation: "For structural biology of membrane transporters: the open state has no structure, so drug design against this family works from homology models; a structure would let every group working on the family dock against the real pocket."
```

The scale is 1 to 5. Write these two fields only: the checker adds `worst_rating: 1`, `best_rating: 5` and
`rated_by` (you).

| `rating_value` | Closing the gap would |
|---|---|
| 5 | change what most of the field does or assumes: many groups are blocked on it, or nearly everyone working in the area would use the answer |
| 4 | open or unblock a substantial line of work: a class of studies becomes possible, for a large subfield, population or disease |
| 3 | be a solid advance for one subfield, population or system: those working on it would use the answer, others would not notice |
| 2 | refine or extend what is already largely known or possible |
| 1 | change little |

`rating_explanation` names the field or area you are judging for, who would use the answer, and what it would
let them do or know, in one or two sentences. Start from the authors' own case for why the gap matters, then
weigh it: how many people work on the problem, how badly the missing piece blocks them, whether other routes to
the answer exist. Use the whole scale. Most gaps of sound papers are a 3; give a 5 rarely, and say why.

## 3. Pass 2: the Claims that answer each gap

For each gap, find where the paper says what it found or built in answer to it: the abstract, the "here we
show" paragraph of the introduction, the results that state the finding outright, the discussion's summary.
These are the **conclusion Claims**. Write one Proposition and one Claim for each distinct answer, taken from
the paper's fullest statement of it: often one to four per gap, more when the gap has several parts. Each must
answer its own gap's `text`: a conclusion that answers another gap's question belongs in that gap's account.

A result that answers the gap outright is the conclusion Claim, with its numbers and its Activity. Do not write
a second Claim above it that restates it in rounder words: when the abstract gives a result approximately and
the results section gives it exactly, that is one Claim, quoted at the exact statement.

Keep the account as small as its content allows. Several checks of one property of a method or resource are
one conclusion, with each check a result behind it. A sentence of the discussion that sums up conclusions the
account already holds is a second place to quote them, not another conclusion. A comparison the paper reports
group by group (per trait, per dataset) with one reading is one result Claim that carries each group's values
as scores; split it only where the paper reads the groups differently.

Then go through your working list of the results and give each line its kind. A comparison, a breakdown or
an example is an answer when the gap's wording asks for it (what a catalogue contains, how the thing studied
differs from others). A breakdown, annotation or classification of the whole of something the paper
catalogues (where its items fall, which classes they belong to, what share is functional) is content of that
catalogue: file it in the account whose gap asks for the catalogue. A finding about named items of the
catalogue, which the paper reads for what they do or what follows from them (in a catalogue of variants, a
named gene or allele and the disease or drug response it bears on; in a catalogue of materials, a named
compound and the property it shows), is not such a breakdown. It is an answer of the kept gap whose wording
asks about items of that kind; where two gaps could hold it, it goes with the findings the abstract groups it
with. When no kept gap asks about items of that kind, it is a result behind an answer the paper rests on it, or
it is left out and named in the report. Do not widen the catalogue gap's wording to hold it, unless the
sentence in which the authors argue that gap says that this knowledge was missing. A subsection having its own
heading never makes it the answer
to a gap the authors do not argue. It is a result
behind an answer when the paper uses it to vouch for the answer, the method or the resource: a validation, a
benchmark, a check of coverage, a total. For each conclusion that is a count, ask whether the gap asks what is
counted; if it does, the content is the conclusion, with its leading values as scores, and the count backs
it. Say in the report which analyses you left out and why, each
checked against every kept gap's wording first.

- `Proposition.statement` is the content, unhedged and understandable without the paper: resolve "this
  method", "the panel", "these loci". `Claim.statement` is the paper's own wording, hedge included. Remove the
  hedge word only: every population, sample, database and condition the sentence names stays, and where the
  hedge is about scope ("specific to X, and possibly Y") state what the evidence shows ("not found in A, B or
  C"), not the narrower reading.
- One fact per Proposition. "Improved accuracy on benchmarks A, B and C" is one statement only if the paper
  gives it as one finding; give the three numbers as three scores, or as three result Claims that support it.
- `proposition_kind`: `RESULT` for an observation or an analysis output; `BIOLOGICAL_INTERPRETATION` for what
  results are taken to mean about the system; `METHOD` for what a method or resource is and does (its defining
  properties, stated as fact). In a methods or resource paper, the answer to the gap is often a `METHOD`
  Proposition ("the aligner places reads across tandem repeats without a reference for the repeat") together
  with `RESULT` Propositions showing that it works. A premise is `RESULT` when it reports what earlier work
  found, and `METHOD` when it says what earlier methods or resources do or lack.
- `assertion_strength` on every Claim, from the wording: `ASSERTED` ("we show", "is", no hedge) or `SUGGESTED`
  ("suggests", "indicates", "may", "is expected to", with the hedge word kept in the statement). Do not write
  plans, future work or speculation the paper does not draw from its results.
- `scope` and typed `contexts` for the population, organism, tissue, trait or condition the paper states, and
  no more.

Then write the **premise Claims**: the few statements, usually one to four, on which the authors rest the gap
(what earlier work did, where it stops). They are the authors' Claims. Where the paper cites a reference for
one, add an EvidenceItem with `target_proposition`, `direction: SUPPORTS`, `reference: urn:paper:ref-<key>` and
an `explanation` of what the paper says the cited work showed; one item per reference, and no `snippet`. Where
it cites none, or the reference is missing from `references.json` (the extracted list can be incomplete: say so
in the report), the Claim stands as the authors' assertion. Word a premise as the paper words it; do not join
two of its sentences into a causal statement it does not make.

When the entry `references.json` gives for a number is plainly not the work the sentence cites (extracted
lists can be misnumbered or cut short), record no link to it and say so in the report; the checker's warning
about that citation then stands. Never record a link you believe is wrong to quiet a warning.

Where the paper cites a reference inside a result or conclusion of its own, for the background its reading
rests on (what a gene is known to do, an established mechanism), write that background fact as a premise
Claim that carries the reference, and link the premise to the conclusion as the paper does. Put the reference
on the conclusion's own Proposition only when that Proposition states the very fact the work is cited for: a
cited work never supports a statement about a system it did not study.

The exception is a reference cited as an example of a class (a run of reference numbers after "existing
methods" or "earlier studies"): it supports only a premise that says the class exists or what the paper says it does, never a statement
about this paper's own method or results. When the paper says nothing of what the cited work showed, the `explanation` is "cited
as an example of <the class>". A sentence of the form "unlike existing methods, ours does X" holds a premise
(existing methods do not do X), which takes the references, and a conclusion (ours does X), which does not.

## 4. Pass 3: the evidence for each answer

For each conclusion Claim, find the results in the paper that back it and write them as **result Claims**:

- The decisive results only: the ones the paper itself leans on when it states the conclusion, or that a
  sceptical reader would ask for first. Typically two to five per conclusion. A result that does not bear on
  any gap is not written at all.
- Every number that carries a result is a `ClaimScore` on its Claim (`has_score`): `value`, `unit`, `metric`,
  `score_kind`, an `interpretation`, and what the paper gives of `value_qualifier`, interval, `p_value`,
  `statistical_test`, `sample_size`. Pattern 1 has the fields; the checker refuses a score with no statistic.
  An interval goes on the score of the number it surrounds. When the paper gives a test statistic, a P value
  and the confidence interval of the difference, the interval is on a score for the difference (with no
  `value` when the paper does not print the difference), not on the score of the test statistic. Name the
  `statistical_test` of every `p_value`, from the sentence, the figure legend or the Methods paragraph of the
  analysis.
- Link each result to the conclusion it backs with an `EvidenceItem`: `source_claims` (the result Claim),
  `target_proposition` (the conclusion's Proposition), `direction` (`SUPPORTS`, or `DISPUTES` for a result that
  cuts against it), `explanation` (how the paper says the result bears on the conclusion) and `context`. List
  the item in the conclusion Claim's `has_evidence`. Record the links the paper draws: in words ("therefore",
  "consistent with"), or by summarising its own results as a finding. Do not add links of your own: when the
  paper does not say that a result bears on a conclusion, there is no item, and an `explanation` says only
  what the paper says about the two. A result that only your own reasoning connects to an answer is either an
  answer itself (a conclusion Claim) or does not belong in the account: standing next to the answer in the
  text is not a link. A check, replication or validation that the paper runs on a result's own output and
  reports in the same passage is the paper's link: record it behind the conclusion that result backs, and say
  in the `explanation` what was checked. A part of the very thing the conclusion states (its breakdown, one of the examples it
  sums up) is linked as that, and the `explanation` says so. Give a link the direction the paper gives it: a
  result the paper sets "in contrast" to another does not support it.

  Before you write an evidence item, find the paper's words that connect the two, and put what they say in the
  `explanation`. If all you can say is that the two are about the same thing, or stand in the same paragraph,
  there is no item. Three cases, for a paper on Gene X in beta cells:

  | The paper writes | Evidence item? |
  |---|---|
  | "Silencing Gene X lowered insulin release by 40%, indicating that Gene X acts in secretion." | Yes. "Indicating" is the paper's link from the result to the conclusion. |
  | In the next sentence: "212 genes changed expression in the silenced cells." Nothing more is said of them. | No. The count stands beside the conclusion and the paper rests nothing on it. It is an answer if the gap's wording asks which genes respond; otherwise it is left out. |
  | In a later section: "A Gene X variant is carried by 12% of the cohort." | No. A number from one analysis is not evidence for the finding of another because both concern Gene X. |

- Every result Claim is a conclusion or backs one. A conclusion that says what a method or resource is (a
  `METHOD` Proposition) needs no result under it: name the Activity that built it in `was_generated_by`. So
  does a conclusion that is itself a result with its numbers. An account needs at least one Claim that is not
  a conclusion (a premise or a result).
- A result the paper states as a comparison (new against standard, treated against control, before against
  after) carries both values as ClaimScores, each with a `metric` that names its side ("peaks detected,
  standard pipeline"; "peaks detected, new pipeline"), and the difference or ratio as a third when the paper
  gives one. Give the exact statistics the paper gives, each estimate with its standard error or interval,
  not a rounded summary of several.
- Results that go against the answer belong here too. Use `DISPUTES` only for a result the paper sets against
  the conclusion: a failed replication, a comparison the method lost, an estimate in the other direction. A
  caveat that bounds the answer (an assumption it rests on, a condition under which it fails) goes in
  `closing_remarks`; when the paper gives a result for it, that result is a Claim
  linked with `SUPPORTS` or `NEUTRAL` to the conclusion it bounds, its `context` naming the condition.
  Leaving these out makes the account claim more than the paper.
- When the paper gives different values for one quantity in different places (abstract and results, main text
  and Methods), record the value at the place you quote, and say in `closing_remarks` and in the report that
  the other place differs, naming both units. Do not choose between them or reconcile them.

What the checker will refuse in a score or a context: a `COUNT` that is not a whole number ("2.3 million" is
`value: 2300000` with `value_qualifier: APPROXIMATELY`); a `value_qualifier` other than `APPROXIMATELY`,
`GREATER_THAN`, `AT_LEAST`, `LESS_THAN`, `AT_MOST` (omit it for an exact value); a typed context whose value is
not in the schema's list. When the paper's population or setting is finer than a typed context allows
(ancestry takes a short list of continental groups), leave the typed context out and say it in `scope`. A
standard deviation goes in the score's `interpretation`; a standard error has its own field.

Then the account:

- `account_kind`: `REPORT` when the paper's own work addresses the gap (nearly always); `APPRAISAL` when it
  addresses it only by argument from other work.
- `framing: [<the gap>]`; `context`: the approach in a sentence or two (what was built or measured, on what),
  with no results.
- `component_claims`: premise Claims, then result Claims, then conclusion Claims. `conclusion_claims`: the
  conclusion Claims.
- `closing_remarks`: limitations and caveats the paper states about this answer, in a sentence or two. When the
  answer is a catalogue or a count, name also the filters, thresholds and excluded regions or samples from the
  Methods that bound what it could contain, even when the paper gives them as procedure and not as a
  limitation. Say only what the paper says: do not explain or reconcile anything yourself.
- `identified_gaps`: a KnowledgeGap for what the paper says remains unknown about this gap after its results,
  if it says so. It needs `text` and `gap_description` like any gap; an impact rating on it is optional.

Keep the account small enough to read in a minute. A Claim earns its place only if removing it would break the
walk from the gap to an answer, or leave an answer unsupported.

## 5. Pass 4: where each result came from

For each result Claim, record what produced it:

- **The experiment or analysis**: one `Activity` in `shared.yaml` per assay, cohort analysis, simulation,
  benchmark or derivation the results come from, with a `name` as the paper's Methods name it and a
  `description` of one or two sentences (what was done, on what, with which tool), taken from the Methods.
  When the Methods say nothing of an analysis the Results report, name the Activity in the Results' words and
  let the description say only what the paper states and that the Methods give no procedure.
  Each result Claim names its Activity in `was_generated_by`: the analysis the Methods say produced that
  result, which is not always the paper's main one. Results of one analysis share one Activity. A conclusion
  drawn from several results has no Activity of its own (its evidence items lead to theirs), and a premise
  has none.
- **What it used**: a dataset, cohort or resource the paper names is a `Dataset` (with
  `is_described_by: [urn:paper:ref-<key>]` when cited, and an accession the paper prints in
  `alternate_identifier`); connect it with a `used_edges` row from the Activity
  (`{subject: <activity>, predicate: prov:used, object: <dataset>}`). A tool or method the paper cites is a
  `used_edges` row to that reference's Publication. Pattern 5 shows both. Do this for every input the paper
  names for an Activity you wrote, wherever it names it (the Methods, the data-availability statement, a
  figure or table legend), with what the paper prints of it: the
  references that describe it, its sample size in `description`, its URL in `location`. An Activity that
  analysed data has at least one `used_edges` row; a derivation or a simulation may have none.
- **What the paper made**: in a methods or resource paper, the dataset, reference, panel or software the
  paper presents is a `Dataset` with the accession or URL its data or code availability statement prints
  (pattern 5, second example), tied to an Activity as the end of this item says. The conclusion Claims that describe
  it are generated by the same Activity. A conclusion says what the resource contains or lets people know or
  do (its content, coverage, accuracy). How it is reached (a portal, a browser, a download site, a code
  repository) is not a conclusion: it goes on the Dataset record, in `location` and `description`, and nowhere
  in a gap's wording. The data a paper presents and the code it releases are separate records: the code is a
  Dataset with `resource_type: software`, its repository in `location` and its archive DOI in
  `alternate_identifier`. An `alternate_identifier` holds only an accession or DOI of that very record. Tie
  each of these records to an Activity you have already written for a result: the code by a `used_edges` row
  from the analysis it ran, a portal or a released dataset by `was_generated_by` the Activity that produced
  what it holds. Do not write a new Activity for it: the checker refuses records that no Claim leads to.
- **The figure or table**: anchor the Claim's quoted span (pass 5) so that it includes its "(Fig. 2b)" or
  "(Table 1)"; the checker then records the figure in `was_derived_from` and the panel in `source_locator`.
  When the pointer sits outside the span, or is written another way ("Figures 2b and 2c"), write
  `was_derived_from: [urn:paper:item-<id>]` and `source_locator: "Fig. 2b"` on the Claim yourself. The ids of
  this paper's figures, tables and supplementary items are listed in `paper/fixed_records.yaml`
  (`urn:paper:item-F4`, `urn:paper:item-T1`; they differ between papers). For a result the paper sends to a
  supplementary figure or table, write `source_locator` as the paper prints it ("Supplementary Fig. 3"),
  and `was_derived_from` when that item is in the list. The checker fills in `source_locator` only when you
  wrote none, and for a paper read from its PDF it cannot fill in supplementary items: when the span names
  one, write the whole locator yourself ("Fig. 2b; Supplementary Fig. 3"). When a result's sentence has no
  pointer but a legend
  describes that result (the same quantity, comparison or count), point the Claim at that panel. Read the
  legends once for this, and for the statistics they give that the text does not (the test, its statistic,
  the interval, the group sizes), before you finish.

Do not write PROCEDURE, DISPLAY or MODEL accounts, or the steps of an Activity: this encoding says which
analysis produced a result, not how the analysis was run. (Tracing numbers into deposited source data is a
separate, optional pass: the other skill's section 8, on this workspace.)

## 6. Pass 5: quote every gap and Claim from the paper

Any unit may be quoted, Methods and legends included; `paper/scope.json` and per-unit coverage belong to the
other skill. Quote a gap at the sentence that argues it, not only at the aim.

A gap and its Claims are spread over the paper: the gap in the introduction, a result in a results paragraph or
a legend, the conclusion in the abstract or discussion. Tie each to its words with Paragraphs. For each unit
that an account quotes, write one Paragraph in that gap's file:

```yaml
paragraphs:
  - id: urn:draft:para-01-main-02
    location: main-02                       # the unit id; the checker supplies the unit's text
    scientific_account: urn:draft:account-01
    citations:
      - target_id: urn:draft:gap-01
        exact_text: "the exact words of main-02 that state the gap or a premise it is inferred from"
      - target_id: urn:draft:claim-01-1
        exact_text: "the exact clause of main-02 that states this Claim (Fig. 1a)"
```

- Every gap and every Claim in `component_claims` is quoted at least once, by a Paragraph of its own account.
  Quote a Claim at the paper's fullest statement of it; quoting a second place (the abstract's restatement) is
  optional.
- A gap you worded yourself is quoted at the sentences it was inferred from: the premise that says where
  earlier work stops, and the sentence that says what the paper sets out to do about it. Several citations may
  target the same gap.
- `exact_text` is copied from the unit's `text` in `units.json`, character for character, with whatever the
  extraction left in it (a missing space, a reference number run into a word), and must occur once in that
  unit (lengthen it if it repeats). Keep it to the clause or the adjacent sentences that state the record,
  not the whole paragraph. A `statement` is clean prose; only the quote is raw.
- A gap in an account's `identified_gaps` is a record under `knowledge_gaps` in that gap's file, named there by
  id, and quoted from the unit that says it remains open.
- Two accounts may quote the same unit: each has its own Paragraph for it. A Claim two gaps share is quoted by a
  Paragraph of each. A shared Claim may be a result in one account and a conclusion in another, and an evidence
  item may name Claims written in another file.

### Identifiers

Never recall an identifier from memory. Use one the paper prints, or look the term up and copy it:

```bash
curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=<mondo|efo|hp|cl|uberon|ncbitaxon|chebi|go>&rows=5&fieldList=obo_id,label,description"
```

A human gene is `HGNC.SYMBOL:<symbol>`; a variant `dbSNP:rs...`. Read the term's definition: it must be the
thing the paper names, as specific as the paper's words and no more; otherwise leave the identifier out and
keep the words. Put identifiers in `about_entities` and typed `contexts`; the checker verifies each. The other
skill's section 5 has the full rules.

## 7. Check, locate, report

```bash
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE> --gaps --unit gap-01   # reports on one gap file; it still reads the others, and writes no minted.yaml
uv run <DAPPER>/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE> --gaps                 # the encoding
```

It merges your files with what it supplies, mints ids, runs DAPPER's content checks and lint, and checks that
every account is framed by a rated gap, that the gap and every component Claim are quoted from the paper, that
each account names its conclusion Claims and that each conclusion can be followed to what backs it. Fix what it
reports and finish on a whole-encoding run with no errors. Read each warning: fix it when the paper gives what
it asks for, and otherwise name it in the report with the reason it stays. Three warnings are about a result's
numbers and where it is shown: a score whose `value` lies outside its interval (the interval was put on the
wrong number), a `p_value` with no `statistical_test`, and a supplementary figure or table that a Claim's
quoted span names and its `source_locator` does not. The minted document is `output/minted.yaml`;
`output/metrics.json` has a row per gap under `gaps`.

Then place the records in the paper's PDF, so a reader sees each gap and Claim highlighted at its words. For a
paper read from its PDF, use that PDF, which is in `<WORKSPACE>/sources/`. For a paper read from PubMed Central
there is no PDF in `sources/`: copy the published PDF there, or the manuscript's PDF as described below.

```bash
uv run <DAPPER>/tools/locate_in_pdf.py <WORKSPACE>/output/minted.yaml <WORKSPACE>/sources/<FILE>.pdf --out <WORKSPACE>/output/located.yaml
uv run <DAPPER>/tools/locate_in_pdf.py --verify <WORKSPACE>/output/located.yaml <WORKSPACE>/sources/<FILE>.pdf
```

It writes nothing when fewer than 80% of sentences are found (that PDF is another rendition of the text); say
so in the report and leave `minted.yaml` as the result.

PubMed Central sometimes holds the author's accepted manuscript and not the published article (its page there
says "Author manuscript"). The units then follow the manuscript's text, the published PDF is another rendition
of it, and the tool finds too few of the sentences: use the manuscript's PDF from the PubMed Central page. When
one PDF is refused and you have the other, try it before you report that nothing was located, and say in the
report which PDF the records are placed in.

`--verify` reads the PDF again and checks that the words inside every recorded region are the recorded text. It
exits 1 when any are not, and lists them. A few problems, each in a paragraph of equations or special symbols,
are how the PDF spells those characters and not records in the wrong place: keep `located.yaml` and name the
paragraphs in the report. A problem in ordinary prose, many problems, or the message that the PDF's sha256 is
not the File's means the regions were measured on another file: locate again on the right one.

To show the result, build the paper's portal with the `build-paper-portal` skill.

`output/report.txt`, under a page:

- the candidate gaps you considered, and for each whether it was kept, merged into another, narrowed or
  dropped, and why; for each gap kept, the unit and sentence where the authors say its knowledge was missing;
- the results subsections you left out, each with its reason;
- per gap: its impact rating, the number of premise, result and conclusion Claims, and the units quoted;
- anything the paper says about a gap that the records could not hold, and what you did instead;
- how much was located in the PDF;
- for a `local` paper, the line that the encoding is not for public release.

The encoding is not finished here: do "Before you finish", then section 8. Your final message, after section
8, summarises the report and gives the full path of the workspace.

## Before you finish

Read each account's records without the paper, and write for yourself two sentences: what was missing, and what
the paper found. Compare them with the abstract. If they say something the abstract would not, or miss what it
leads with, the gaps or the conclusion Claims are wrong; fix those before anything else.

Then go through the abstract finding by finding and name the account and Claim that hold each. Go through
each gap's `text`, `gap_description` and `scope` and name the conclusion that answers each thing they mention.
Read each conclusion against its own gap's question: one that nothing in the wording asks for is a result
behind an answer, a demonstration, or out. For each result that validates or replicates, name every
conclusion the paper rests on it. For each gap, name the sentence where the authors say or argue that its
knowledge was missing: a gap whose only anchor is a sentence saying the analysis shows the method or resource
is useful is not a gap. Fix what has no home, no answer or the wrong account.

Then walk each conclusion Claim: evidence item, result Claim, number, figure or table, Activity, dataset. Where
the walk stops short of something the paper gives, add the missing record. Two things are missed most often.
For each result, look in its own sentence and in the Methods paragraph of its analysis for the supplementary
figure or table the paper names, and write it as `source_locator`. For each conclusion, reread the sentences
that follow it and the legend of its figure for a limit the paper states (an effect too small to use in
practice, a test left uncorrected, a class of cases where it does worse), and put it in `closing_remarks`. Read each evidence item's
`explanation` against the paper: it must be a relation the paper states. Check the hedges last: a conclusion
recorded as `ASSERTED` that the paper only suggests is the commonest way a summary claims more than its paper.

## 8. Have the encoding reviewed, and revise it once

Your own checks do not catch what a second reader does: an evidence link the paper does not draw, a limit left
out, a result filed under the wrong gap, a source described wrongly, an account larger than it needs to be. So
the encoding is reviewed once by an agent that did not write it, and you revise it from that review. Do this
after "Before you finish", unless the user said to skip the review. It costs about as much again as the
encoding.

**Get the review from a fresh agent.** Start a new agent (a subagent, where your host has them) and tell it to
follow `<DAPPER>/skills/review-gap-accounts/SKILL.md` on this workspace, and that this skill is the
instructions the encoder followed. Run it on the model the user named for the review. When they named none,
use the most capable model your host offers; when you cannot tell which that is, use the model you are running
on. Never use a smaller one than your own. Tell it nothing else: not what you
found hard, not what you chose. It writes `review/review.json`, `review/scorecard.txt` and
`review/summary.txt`. If you cannot start another agent, stop here: tell the user the encoding is ready for
review, and that running `review-gap-accounts` on the workspace in a new session and then asking you to revise
finishes it. Never review your own encoding. You would read it as you meant it.

**Go through the whole review.** In `review/review.json` read every entry of `faults`, and for every encoded
gap its `notes` (the reason for each criterion scored below 2) and its `would_cut` (records the reviewer would
remove). For each one, reread the units it cites before you decide. The paper settles it, not the reviewer and
not your first reading:

- the review is right: fix the records, as below;
- the review is right in part: fix that part, and say in the report what you left and why;
- the review is wrong (the paper does say it, or the unit it cites does not support the fault): change nothing,
  and give the reason in the report.

`instruction_proposals` are for whoever maintains this skill. Change nothing because of them; copy them into
the report. Before you change a file, copy `output/gaps/` and `output/shared.yaml` into
`review/encoding-before-revision/`, so the encoding the review describes is kept beside it.

**Fix without making the accounts larger.** A review names what is missing more readily than what is too much,
and an encoding that adds a record for every remark ends larger and no better.

| The review says | Do |
|---|---|
| a limit the paper states is missing | Put it in the account's `closing_remarks`: one sentence, in the paper's terms and no wider than the paper states it, naming the conclusion it bounds. Reread the unit as you write it; a limit paraphrased from the review is how a new fault gets in. When the paper gives a result for the limit, section 4 says how that result is recorded. Otherwise do not write a new Claim for it. |
| a number is missing | Add a ClaimScore to the Claim that already states the result. Write a new result Claim only for a result the review calls decisive and no Claim holds. |
| an answer or a premise the gap rests on is missing | Add the Claim, quoted from the unit the review cites, and link it as section 3 and section 4 say. An answer goes under a gap whose wording asks for it; the row on a record filed under the wrong gap says what to do when none does. |
| an evidence link the paper does not draw | When the review or the paper says which conclusion the paper does rest the result on, point the evidence item there. Remove it only when the paper rests the result on no conclusion. Standing next to a conclusion in the text is not a link. |
| a record is filed under the wrong gap | Move it to the gap whose wording asks for it. When no kept gap asks for it, it is a result behind a conclusion that is asked for, or it is left out and named in the report. Change a gap's wording only when the sentence in which the authors argue that gap covers the addition, and quote that sentence for the gap. |
| a scope, a source or a method is stated wrongly | Correct the Proposition, Activity or Dataset from the unit the review cites. |
| a number or clause lies outside the Claim's quoted span | Quote the sentence that holds it as a further span of that Claim. |
| records it would cut, or an account with too many conclusions | Cut them, and merge conclusions that rest on the same results, unless a walk from a kept conclusion would then stop short. Cut as readily as you add. |

A cut or a removed link leaves things behind. Remove with it what nothing else uses: its Proposition, its
scores, its evidence items, a Paragraph that quotes nothing else, an Activity or Dataset no other record names.
A result Claim that now backs no conclusion stays as a conclusion of its own only when it answers something
its gap's wording asks. Otherwise it goes too, unless the abstract names what it found. Such a result
stays: link it to the conclusion the abstract groups it with, and say in the evidence item's `explanation`
that the grouping is the abstract's. When a quoted span cites references that no remaining record names,
shorten the quote or quote the sentence at another place. Decline a cut that the passes above require, such as
a conclusion that is the only answer to something its gap's wording asks. Nothing about the revision goes into
a record: what you cut, left out or could not reconcile is for the report.

When you are done, an account should hold no more component Claims than before, unless the review found an
answer or a decisive result that was missing. A Claim shared by two accounts counts in each. A Claim moved
from one account to another, or made a conclusion where it was a result, is not an addition; say in the report
which Claims changed role.

**One round.** Run the whole-encoding check and the locate step of section 7 again, and finish with no errors.
Do not ask for a second review to revise from: a reviewer always finds something, and the second round costs
as much as the first for less. Then move `review/` to `review-before-revision/`, since it describes the
encoding as it was. If the user wants the revised encoding scored, that is another review by another fresh
agent, with `review-before-revision/_work/my_gaps.json` copied to `review/_work/` first so the two scores rest
on the same list of gaps.

**Add to `output/report.txt`,** under a heading `Revision`: the scorecard of the review, which scores the
encoding as it was; each fault, note and proposed cut with what you did (fixed, and how; or declined, and
why); the Claims added, removed and moved; the Claim count of each account before and after; and the review's
instruction proposals. Correct the earlier parts of the report (the per-gap counts, what was left out, what
was quoted) so they describe the encoding as it is now.
