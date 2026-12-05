# Tying records to places in the paper's file: findings and a proposal (2026-12-02)

**Update, later on 2026-12-02.** The owner chose the PDF as the canonical file. The page-region layer of this
proposal is now built (`docs/guides/locating.md`, `tools/locate_in_pdf.py`, `portal/paper.html`); the
text-rendering layer was left out, and the extraction skill is unchanged. The text below is as first written.

Nothing here is applied to the schema or the skill. The measurements can be re-run with `xml_probe.py` and
`pdf_probe.py` in this folder (the PDFs are not kept; they were fetched from the publisher's `.pdf` URL for
each DOI).

## The goal

A DAPPER file sits beside the paper's PDF. It says how to fetch that PDF again, and every paragraph, account,
claim and step in it can be traced to a place in that file, precisely enough to highlight it.

## What was measured

| Question | Result |
|---|---|
| Can a byte range of the PDF be read as text? | No. In the ETS2 PDF (47 MB, 438 compressed streams) the word "autoimmune" occurs 0 times in the raw bytes. A ValueLocator's contract, "re-read these bytes and compare", cannot hold on a PDF |
| Can a sentence be given as one byte range of the JATS XML the skill fetches today? | Yes, always. But for 57% (ETS2), 42% (AlphaFold) and 26% (OpenSAFELY) of sentences those bytes include markup, so they do not read as the sentence |
| Can a sentence be found in the PDF's text layer? | ETS2 681 of 710 (96%), AlphaFold 300 of 309 (97%), each on one page. Most misses are link labels that are not in the PDF, and sentences split by a figure or a page break |
| Can the spans that claims are anchored to be found, and found once? | ETS2 452 of 462 (98%), 451 exactly once. AlphaFold 209 of 213 (98%), all exactly once. Median span 93–97 characters |
| Can a whole paragraph be found as one run? | Often not: 14 of 19 body paragraphs and 0 of 5 figure legends in ETS2. A highlight for a paragraph or an account has to be the union of its sentences |
| Is the text extraction repeatable? | Yes on the same machine: extracting each PDF twice gave identical text. Not tested across versions of the extractor |
| Is the XML the same text as the PDF? | Not always. For OpenSAFELY only 47 of 232 sentences (20%) of the PubMed Central XML are in the journal's PDF, because that XML is the authors' manuscript and the PDF is the typeset article |
| Can the PDF be fetched again as the same bytes? | The ETS2 PDF from the publisher's URL had the same SHA-256 twice, minutes apart. That is one paper and no elapsed time. Europe PMC's PDF endpoint returned 403 and PubMed Central's open-access service was not found at the address tried |

Matching ignored whitespace, hyphens, dashes and quotation marks, because a PDF breaks lines and hyphenates.

## What DAPPER has today

- `ValueLocator`: a File, a byte range, the bytes as text, and a free-text selector. Used only by evidence that
  reads a value from a result file. It is the W3C Web Annotation `DataPositionSelector` plus a quote, though no
  mapping is recorded.
- `Paragraph.text` and, inside it, spans by character offset with the exact words (`citations`, `pointers`).
  These are W3C's `TextPositionSelector` and `TextQuoteSelector`.
- The skill records the fetched XML as a File with its SHA-256 and URL, and the fetch as an Activity with its
  command. So "how to get the source again" is recorded, for the XML and not the PDF.
- Missing: a Paragraph does not say which File its text came from, and a Publication does not say which Files
  are copies of it (`HasFile` runs from a Dataset only).

## Proposal

**1. Decide which file is canonical, and take the text from that file.** The OpenSAFELY result is the reason
this comes first: an encoding made from one rendition cannot be laid over another. If the PDF is what sits
beside the DAPPER file, the paragraphs' text has to come from that PDF, or from XML that has been checked
against it. The skill would measure the match and refuse, or switch to PDF-only extraction, below a threshold.

**2. Locate in three layers, and say what each one proves.**

| Layer | What it is | What it proves | Status |
|---|---|---|---|
| The quote | the exact words of the paragraph and of each span | a reader, or any PDF viewer's search, can find the place. It needs no agreement on an extractor | exists (`Paragraph.text`, `exact_text`); found once for 98% of claim spans |
| A place in a text rendering | a byte range in a text file derived from the PDF by a named extractor at a pinned version | the bytes can be re-read and compared, which is the existing ValueLocator contract. It proves the record matches the rendering; the tie to the PDF is the derivation (the PDF's SHA-256, the extractor and its version), not the bytes | needs one link: Paragraph to ValueLocator |
| A place on the page | a page number and one or more rectangles | where to draw the highlight. It is a cache: it can be recomputed from the quote and is only as stable as the extractor | needs a field for a list of rectangles and a stated coordinate convention |

A byte range that is only the paragraphs' own text written out to a file would prove nothing, so the rendering
has to be the extractor's output for the whole PDF, with the paragraph found inside it.

**3. Schema changes, each small.**

- **Publication to File.** Say which Files are renditions of a Publication. schema.org's `encoding` (a media
  object that encodes a creative work) is the term; DAPPER's `HasFile` edge could take a Publication as its
  subject. The File already carries the URL, SHA-256, size and media type, and the fetch Activity the command.
- **Paragraph to its place.** `Paragraph` gains a reference to a `ValueLocator`: the paragraph's bytes in the
  text rendering. Nothing else needs a locator of its own. A claim, a framing or a step is a span of the
  paragraph by offset, so its place in the file is the paragraph's place plus the span, and an account's place
  is its paragraphs'. A ValueLocator per claim would add several hundred records per paper for no new
  information.
- **Rectangles on a ValueLocator.** A list of page-and-box entries beside the free-text `selector`. W3C's PDF
  fragment selector (`page=10&viewrect=…`) is one rectangle, and a sentence that wraps a line or a column
  needs several; GROBID's `page,x,y,width,height` list is an existing convention for exactly this. The
  origin (top-left or bottom-left), the unit (points) and whether pages count from 0 or 1 must be fixed in the
  schema, or a viewer will draw in the wrong place.
- **Mappings.** Record `ValueLocator` as W3C `DataPositionSelector`, and the span fields as
  `TextPositionSelector` and `TextQuoteSelector`.
- **A verifier.** A tool that re-reads every locator's bytes and, given the PDF, re-runs the extractor and
  checks that each quote is where the rectangles say. Today only a unit test does the first half.

**4. Skill changes.**

- Fetch the PDF as well as the XML; record it as a File with the fetch Activity.
- Extract the PDF's text and word boxes with one pinned extractor; record that as an Activity and the text as
  a File derived from the PDF.
- Align every unit and span to the PDF text; write the paragraph locators and rectangles; report the share
  located and stop when the XML and PDF are different renditions.
- Check: verify bytes, verify quotes, and count a paragraph or span that cannot be located as a finding.
- Output: `paper.pdf` and `paper.dapper.yaml` side by side.

## What can be done today without any schema change

A ValueLocator into the XML: exact and verifiable for every sentence, markup included. It serves a machine
check. It does not serve a highlight on the PDF, and it is the wrong file when the XML is another rendition.

## Open questions

1. Which file is canonical when the XML and the PDF differ: the PDF beside the DAPPER file, always?
2. Is "verifiable against a text rendering made by a pinned extractor, plus the quote found in the PDF"
   acceptable where raw PDF bytes cannot be used?
3. How stable is a publisher's PDF over months? Untested. If it changes, the SHA-256 will say so, and the quote
   layer still works.
4. Scanned PDFs with no text layer, and papers with no XML, were not tried.
