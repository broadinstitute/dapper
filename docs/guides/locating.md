# Locating records in a PDF

**Status:** Experimental, added to 0.3.0-a1.

A DAPPER file can sit beside the PDF of the paper it was made from and say, for every paragraph, claim, framing
and step, where on the pages it was read. The paper viewer (`portal/paper.html`, published beside this site as
`paper.html`) opens the two files and draws that.

## What can and cannot be recorded

A PDF's text is held in compressed streams, so a byte range of the file cannot be read as words. In the PDF of
one of the three papers studied, a word that appears on its first page occurs 0 times in the raw bytes. The
byte-span contract a ValueLocator has for a result table cannot hold on a PDF.

What can be recorded, and checked again by anyone with the file, is three things:

| What | Record |
|---|---|
| Which file | a File with its `sha256`, size, media type and the `location` it can be fetched from; a `has_file` edge from the Publication; an Activity for the download when the tool performed it |
| Which words | `ValueLocator.value_text`: the paragraph's text |
| Where they are drawn | `ValueLocator.regions`: page and rectangles; `ValueLocator.spans`: the same for each span of the paragraph that a citation or pointer names |

A ValueLocator therefore addresses its value in exactly one of two ways: a byte span (`byte_start`,
`byte_length`), for a file whose bytes are its text, or page regions, for a paged document. The checks refuse a
locator with both or with neither.

## The shape

```yaml
publications:
  - id: dapper:Publication.eLlU…
has_file_edges:
  - {subject: dapper:Publication.eLlU…, predicate: "dapper:hasFile", object: dapper:File.ksdo…}
files:
  - id: dapper:File.ksdo…
    filename: s41586-024-07501-1.pdf
    sha256: 8929ec950705286d470b6d1cab92a00352b683cafff6d4d469632cead077d727
    mime_type: application/pdf
    location: https://www.nature.com/articles/s41586-024-07501-1.pdf
paragraphs:
  - id: dapper:Paragraph.Qx7…
    text: "TPP macrophages were generated as described previously. On day 4 of culture, …"
    value_locators: [dapper:ValueLocator.mv_H…]
    pointers:
      - {pointer_kind: STEP, target: dapper:Activity.j3uu…, locator: "2", start: 56, end: 140, exact_text: "On day 4 of culture, …"}
value_locators:
  - id: dapper:ValueLocator.mv_H…
    file: dapper:File.ksdo…
    value_text: "TPP macrophages were generated as described previously. On day 4 of culture, …"
    regions:                                   # the paragraph
      - {page: 15, x0: 39.69, y0: 464.34, x1: 294.89, y1: 472.59}
      - {page: 15, x0: 39.69, y0: 453.59, x1: 294.74, y1: 461.84}
    spans:                                     # each citation and pointer of the paragraph, by its offsets
      - start: 56
        end: 140
        regions:
          - {page: 15, x0: 261.94, y0: 464.34, x1: 294.89, y1: 472.59}
          - {page: 15, x0: 39.69, y0: 453.59, x1: 294.74, y1: 461.84}
          - {page: 15, x0: 39.69, y0: 442.84, x1: 81.65, y1: 451.09}
```

One locator per Paragraph is enough. A Claim, a framing or a step is stated in a span of a paragraph
(`citations`, `pointers`), and the paragraph's locator lists that span's regions under the same offsets. An
account's place is its paragraphs'. So a viewer needs one walk:

Publication → its File → the AccountCollection → accounts in order → the Paragraphs of each → the paragraph's
ValueLocator → regions and spans.

## Coordinates

Regions are in the PDF's own default user space: points (1/72 inch), origin at the lower-left corner the page
defines, y upward, before any page rotation, pages counted from 1. PDF.js converts such a rectangle to screen
pixels with `viewport.convertToViewportRectangle`. That round trip was checked in a browser on the paper's
595 × 791 pages and on a 400 × 200 test page (its seven 612 × 792 pages are scanned and have no text to locate). Pages with a rotation, or a crop box that differs from the media box, have not been tested; the tool
refuses them and writes nothing.

## Identity

`regions`, `spans` and `not_located` are not part of a ValueLocator's id. They are what an extractor measured,
and another extractor, or another version of one, gives slightly different rectangles for the same words. The
locator's identity is the File and the words.

`Paragraph.value_locators` is not part of the Paragraph's id either. Locating a paragraph in a file says
nothing new about the paragraph, so a paper that has been deposited keeps every id it had, and one paragraph
can be located in several files (the publisher's PDF, a preprint's) with one locator each.

## Locating and checking

```sh
uv run tools/locate_in_pdf.py DOC.yaml PAPER.pdf --out LOCATED.yaml --url https://…/paper.pdf
uv run tools/locate_in_pdf.py --verify LOCATED.yaml PAPER.pdf
```

`locate_in_pdf.py` takes any DAPPER document that holds Paragraphs. It matches each paragraph to the PDF's words
sentence by sentence, ignoring whitespace, hyphens, dashes and quotation marks (a page breaks lines and
hyphenates), so a sentence that occurs twice resolves to the one beside its neighbours. It adds the File, the
location Activity, the `has_file` edge and the locators, and mints. When the PDF is not on disk and `--url` is
given it downloads the file and records that as an Activity; it records no download it did not perform.
Locating again in the same file replaces what was measured before.

- A paragraph or span that is not found is recorded with `not_located`. A span counts as found only when
  nearly all of it was.
- When fewer than 80% of sentences are found the tool stops and writes nothing. That is what a PDF of another
  rendition looks like: the typeset article against the authors' manuscript held by PubMed Central matched 20%.
- `--verify` re-extracts the PDF and checks that the words inside each recorded region read as the recorded
  text, and that the PDF's SHA-256 is the File's. A shifted rectangle and a different file both fail.

The extractor is pdfplumber on pdfminer.six (both MIT), recorded with its versions on the location Activity.

On the one paper tried end to end, 244 of 252 sentences and 530 of 543 spans were located, and all 554 located
paragraphs and spans verified.

## The viewer

`portal/paper.html` is one self-contained page (PDF.js, js-yaml and the resolver are inlined; it fetches
nothing). Open a PDF and its DAPPER file, or name them in the address on a host that serves them:
`paper.html?pdf=<url>&dapper=<url>`.

- The paper is on the left and the records on the right, by account in reading order. Each kind of account has
  a highlighter colour and an icon, and so does each type of record (claim, question, knowledge gap, hypothesis,
  step).
- The search box (`/` to focus) matches a record's statement, the sentence it was read from, its values and
  terms, and the account's kind and section; below those, it lists every other record of the file that
  matches (evidence, publications, people, datasets, experiments, propositions, paragraphs), saying in which
  field. Filters narrow by account kind, record type and status (has a
  value, hedged, from an experiment, cites other work, not found in the PDF). What matches is also marked on
  the pages.
- The records panel works like a file explorer. The top level lists the accounts by the paper's sections;
  opening one shows its framing, claims, conclusions, gaps, what it describes and its paragraphs (with every
  claim and step marked where it is stated). Every record on a page opens in turn: a claim's proposition,
  scores and evidence, the work the evidence cites, the experiment and its steps. A breadcrumb leads back up,
  as do Backspace and Escape. The address carries the open record (`paper.html#<id>`), so a link opens it.
- Opening a record, or hovering one, marks where it is in the PDF: a claim's words, an account's paragraphs, an
  experiment's steps, a cited work's every citing sentence. Clicking a sentence on the page opens what is
  stated there.
- The panel can be resized by dragging its edge (double-click resets); the width is remembered.
- While files load, a progress card says what is happening: downloading (with the bytes received), checking
  the checksum, opening the PDF, laying out its pages.
- When the PDF is opened its SHA-256 is compared with the File's, and the page says whether this is the file
  the places were measured on.
- With only the DAPPER file open, the page shows which PDF to open and where it came from.

`portal/paper_resolver.js` is the walk above as functions with no page and no PDF in them. It is tested under
Node (`tests/paper.test.cjs`) and is what a hosted viewer would call with a publication id.

## Reuse

| Element | Taken from |
|---|---|
| A place in a source | W3C Web Annotation: `ValueLocator` is a specific resource (`oa:SpecificResource`) with a source (`file`), a text quote (`value_text`, `oa:exact`) and a position |
| The byte span | Web Annotation's data position selector (`oa:start`) |
| A span of text by offsets | Web Annotation's text position selector (`oa:start`, `oa:end`) |
| A rectangle on a page | Web Annotation's PDF fragment selector holds one rectangle; a `PageRegion` list holds the several a wrapped sentence needs, as GROBID's coordinate lists do |
| A file that is a copy of a publication | schema.org `encoding`, on the existing `has_file` edge |

## Not done

- Rotated pages and cropped pages are refused, not handled.
- Scanned PDFs with no text layer cannot be located.
- Whether a publisher serves the same bytes for a PDF over months was not measured; two downloads minutes
  apart matched. If the bytes change, the SHA-256 shows it and the regions must be measured again.
- The viewer shows ontology terms as identifiers (`OBI:0000274`); a DAPPER file carries no labels for them.
- Opening the page from disk (`file://`) was tested in Chrome only; Firefox and Safari were not tried.
