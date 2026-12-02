# Sentence codebook, version 1 (frozen 2026-12-02)

Drafted from 23 paragraphs of two of the three papers (ETS2 and AlphaFold). The third paper (OpenSAFELY) was
not looked at while drafting, so how often its sentences need `OTHER` is a test of whether the codes cover a
paper they were not written from.

You label **what each sentence does in the paper**, not what it is about. Read the paper top to bottom first:
whether a sentence reports this paper's own result or something already known often depends on what came
before. Judge from the words on the page. Do not guess what section a paragraph came from and do not let a
guess decide a label.

Each sentence gets five fields.

## 1. `fn`: what the sentence does (one to three codes, the main clause's code first)

Give one code when the whole sentence does one thing. Give two or three only when different clauses clearly do
different things ("To test whether X (AIM), we did Y (METHOD)"). The first code is the one the sentence could
least do without.

| Code | The sentence… | Typical wording |
|---|---|---|
| `BACKGROUND` | states something about the world, a field, or an existing method, resource or dataset, as known before or apart from this work. It may or may not carry a reference. | "PU.1 is a pioneer factor in myeloid cells19", "The CASP assessment is carried out biennially…" |
| `GAP` | says what is unknown, unresolved, lacking, difficult or needed in existing knowledge or methods. | "fewer than 10 have been mechanistically resolved", "was unclear", "is unknown" |
| `AIM` | says what this paper, or this experiment or analysis, sets out to find out, test or do, without yet saying what was found. | "To determine whether…", "we asked whether", "Here we investigate…" |
| `HYPOTHESIS` | puts forward a conjecture, marked as one, to be tested or offered as the authors' explanation. | "we hypothesized that", "we reasoned that", "we predicted" |
| `METHOD` | says what the authors did, used or built, or how their system or analysis works: procedure, materials, cohort, data used, design, parameters, software, how a quantity was computed, the statistical test. A reason given for a design choice stays `METHOD`. | "cells were collected on day 6", "we use random masking on the input", "5 million matched null SNP sets" |
| `RESULT` | reports what this work observed, measured, counted, estimated or produced, in numbers or in words, including a negative result. | "strong allele-specific binding was detected", "a median accuracy of 0.96 Å", "this did not resolve the association" |
| `INTERPRETATION` | says what the authors infer from results: a conclusion, explanation, mechanism, generalisation or statement of significance. | "Collectively, this suggests that…", "thereby", "we identify an essential role" |
| `COMPARISON` | relates a result or method of this work to another work's: agreement, disagreement, improvement, difference. Both sides must be in the sentence. | "consistent with previous reports12", "whereas the next best method had 2.8 Å" |
| `LIMITATION` | states a weakness, caveat or boundary of this work's data, method or conclusions. | "we cannot exclude", "accuracy decreases substantially when…", "a limitation is" |
| `OUTLOOK` | says what should or could be done next, or what this work makes possible: future work, an application, a recommendation, an expectation. | "warrants further study", "This opens up the possibility of…", "We expect that…" |
| `DISPLAY` | says what a figure, panel, table or supplementary item shows, or how to read it: what is plotted, colours, axes, error bars, the n behind a panel, symbols. | "b, Cytokine secretion after ETS2 disruption.", "Data are mean ± s.e.m.", "Arrows show the information flow" |
| `DEFINITION` | defines a term, abbreviation, symbol or metric and does nothing else. | "RLU, relative light units." |
| `NAVIGATION` | is about the text: says where in this paper or its supplement something is, or announces what comes next. | "A description of the most important ideas is provided below.", "Details are in the Supplementary Information." |
| `AVAILABILITY` | says where data, code or materials are deposited or how to obtain them. | "accessible at GEO: GSE229472", "Source data are provided with this paper." |
| `ADMIN` | ethics approval, consent, funding, acknowledgements, author contributions, competing interests, licence, publisher's notes, reporting summaries. | "Ethical approval was provided by…", "This work was supported by…" |
| `OTHER` | none of the above. Say what it does in `note`. | |

Rules for the cases that are easy to get two ways:

- **Whose is it?** A finding of this paper is `RESULT` or `INTERPRETATION`. The same kind of statement
  presented as already known is `BACKGROUND`, with or without a reference.
- **`RESULT` or `INTERPRETATION`?** What was seen or measured is `RESULT`. What it means, or what it shows
  about how things work, is `INTERPRETATION`. "X was reduced in edited cells" is `RESULT`; "X requires ETS2"
  is `INTERPRETATION`. A sentence that states a general finding with no data in it is `INTERPRETATION`.
- **A sentence announcing what the paper does** ("Here we show how functional genomics could address this
  challenge") is `AIM` if it states no finding. If it states the headline finding, label the finding.
- **How a known technique works** is `BACKGROUND`. How the authors applied it is `METHOD`.
- **A limitation of the field** is `GAP`. A limitation of this work is `LIMITATION`.
- **An unknown the authors raise at the end** ("Whether … is unknown, but warrants further study") is
  `GAP` and `OUTLOOK`.
- **A legend's title sentence** is labelled by what it says: a finding (`RESULT` or `INTERPRETATION`), or a
  description of what is shown (`DISPLAY`).
- **A pointer in brackets** ("(Fig. 2b)", "see Methods") does not add a code. Only a sentence whose main job
  is to send the reader somewhere is `NAVIGATION`.

## 2. `strength`: how firmly it is put

For a sentence whose first code is `BACKGROUND`, `HYPOTHESIS`, `RESULT`, `INTERPRETATION`, `COMPARISON`,
`LIMITATION` or `OUTLOOK`:

- `A` asserted: stated flatly ("we show", "X was reduced", "is").
- `S` suggested: "suggests", "consistent with", "likely", "appears", "indicates", "is thought to".
- `P` speculated: "may", "might", "could", "possible", "we hypothesize", "we expect".

For every other first code, `-`.

## 3. `rel` and `to`: why the sentence is here, given the earlier sentences of the same paragraph

Pick the one relation that best says how this sentence connects to an **earlier sentence of the same
paragraph**, and give that sentence's number (or numbers) in `to`. A paragraph's first sentence is always
`NONE` with `to: []`.

| Code | This sentence… |
|---|---|
| `EVIDENCE_FOR` | gives evidence or a reason for what the target states. |
| `CONCLUDES` | is inferred from, or sums up, the target or targets. |
| `ELABORATES` | adds detail, an example, a number, a definition or a specification to the target. |
| `CONTRASTS` | opposes, qualifies or concedes against the target ("however", "but", "conversely", "unfortunately"). |
| `RESPONDS_TO` | takes up a need, question, problem, hypothesis or setback that the target raises: says what was done or asked because of it. |
| `RESULT_OF` | reports what came out of the step or method the target describes. |
| `NEXT` | is the next step, or the next item, in a sequence or list the target belongs to ("then", "second", "also", the next panel of a legend). |
| `RESTATES` | says again what the target says. |
| `NONE` | starts a new thread: no earlier sentence of this paragraph explains why it is here. |

When two fit, prefer the more specific one over `NEXT`, and `NEXT` over `NONE`.

## 4. `xpar`: does it lean on another paragraph of this paper?

- `USES`: takes something established elsewhere in the paper as its starting point, premise or material
  ("Given the central role of ETS2 in inflammatory macrophages, we…", "cells were generated as described").
- `RESTATES`: says in brief what the paper reports in detail elsewhere, or repeats an earlier statement (most
  sentences of an abstract; "In summary, we have identified…").
- `NONE`: neither.

A bracketed pointer to a figure, table, reference or section is not by itself `USES`.

## 5. `note`

Empty unless the first code is `OTHER`, or you were torn between two codes: then name the other code and say
why in a few words.

## For each paragraph: `gist`

One line, at most 15 words, saying what the paragraph **does** in the paper in your own words (for example
"reports one experiment and what it showed"). Do not name a section.
