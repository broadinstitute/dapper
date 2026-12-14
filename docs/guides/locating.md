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

A ValueLocator therefore addresses its value in exactly one of three ways: a byte span (`byte_start`,
`byte_length`), for a file whose bytes are its text; a cell (`sheet`, `cell`), for a spreadsheet workbook, whose
bytes are zipped; or page regions, for a paged document. The checks refuse a locator with more than one or with
none.

## Values in data files

A number a paper reports is often in a released table, a source-data workbook or a log, and often inside a
formatted cell ("1.59 (1.53-1.65)") or a line of output. `tools/locate_in_data.py` writes the locator:

| Where the number is | Locator |
|---|---|
| a cell of a CSV or TSV file, whole or part | a byte span of the number itself; `selector: cell=ROW,COL` (RFC 7111, counted from 1, the header being row 1; for TSV by analogy), `media_type: text/csv` |
| a line of a log or other text | a byte span of the number; `selector: line=N-1,N` (RFC 5147 counts the boundaries between lines from 0, so `line=325,326` is line 326) |
| a cell of a workbook (.xlsx) | `sheet` and `cell` in A1 notation ('C12'); `text_start` and `text_end` when the number is part of the cell's text |

A workbook cell's `value_text` is what the workbook stores, not what the sheet displays: a stored 0.888 shown as
"88.8%" is `0.888`. No IETF or W3C syntax addresses a cell of a zipped workbook; A1 notation is how spreadsheet
formulas write a cell reference. A ClaimScore lists the locators of its numbers in `value_locators`,
which are not part of its id.

A number the paper computes from several values (a total, a mean, a difference) is a `ValueDerivation`: the
`operation`, the values in order (`operands`, ValueLocators) and blocks of cells (`ranges`, each a `CellRange`
in A1 notation with how many values it held), and the `result`. The operations are STATO's statistics where STATO
has one (sum, mean, median, count, minimum, maximum, difference, ratio), and product and percentage, which it
does not. The derivation's id is the operation and its operands; the result follows from them and is not part of
it. An operand may itself be a ValueDerivation (a percentage of a total that is a sum), recomputed first; a
derivation that depends on itself is refused. A ClaimScore lists its derivations in `value_derivations`, also
outside its id. The tool computes the result
when it writes a derivation, and recomputes it when it checks one.

```bash
uv run tools/locate_in_data.py results/table2.csv --cell D9 --part 1.59
uv run tools/locate_in_data.py source_data.xlsx --sheet "Fig. 2c" --cell D14
uv run tools/locate_in_data.py source_data.xlsx --sheet "Fig. 2c" --range B2:B9 --derive MEAN
uv run tools/locate_in_data.py table1.csv --cell C4 --cell C5 --derive SUM
uv run tools/locate_in_data.py table1.csv --derive PERCENTAGE --derived urn:draft:der-sum=1851868 --cell C2
uv run tools/locate_in_data.py --verify paper.yaml --root sources/
```

## Source data of figures and tables

A figure, a panel or a table either names the data it was drawn from or says why none is named. `File` and
`Panel` carry `source_data` (the Files), `source_data_sheet`, `source_data_status` and `source_data_searched`:

| `source_data_status` | Meaning |
|---|---|
| `RELEASED` | the data are open and named in `source_data` |
| `NOT_OPEN` | the data exist under controlled access, or are analysed where held and never released |
| `ON_REQUEST` | the paper says the data are available from the authors on request |
| `NO_SOURCE_DATA` | no source data were found: `source_data_searched` lists where the trace looked |

None of these is part of the File's or the Panel's id. NCIT:C67329 Source Data Not Available is a broad
mapping of `NOT_OPEN` and `NO_SOURCE_DATA`: it does not say which.

## Pipelines

A Pipeline is a workflow-language file and nothing else: a master script or build file is recorded as the
Activities it runs, each with its script and commit. When a workflow file (CWL, Nextflow, Snakemake, a Galaxy
workflow) made a result, the provenance names the run
and its ends and leaves the intermediates to the workflow. A `Pipeline` (`bioschemas:ComputationalWorkflow`)
names its `definition` File, `workflow_language` (an EDAM format: format_3857 CWL, format_4048 Nextflow,
format_4049 Snakemake, format_3985 Galaxy), `origin` (`AUTHORS`, or `RECONSTRUCTED` for one written from the
paper and its code), and optionally `repo_url` and `code_version`. An Activity that ran it names it in `pipeline`
(schema:instrument, as Workflow Run RO-Crate's CreateAction names its workflow), its inputs are `Used` edges and
its outputs `WasGeneratedBy` edges, and each edge's `port` names the workflow input or output the entity fills
(Workflow Run RO-Crate's exampleOfWork).

```yaml
pipelines:
- id: urn:draft:pipe-fig2
  name: Figure 2 from the released table
  definition: urn:draft:file-fig2-cwl
  workflow_language: EDAM:format_3857
  origin: RECONSTRUCTED
  repo_url: https://github.com/example/analysis
  code_version: 3f2a9c1
activities:
- {id: urn:draft:act-fig2-run, label: Figure 2 drawn from Table S3, pipeline: urn:draft:pipe-fig2}
used_edges:
- {subject: urn:draft:act-fig2-run, object: urn:paper:item-S3, port: table}
was_generated_by_edges:
- {subject: urn:draft:panel-2a, object: urn:draft:act-fig2-run, port: figure}
```

A reconstructed pipeline is a reading of the paper, not the authors' record of what they ran.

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

The viewer comes in two forms, built from the same sources (`portal/paper_template.html`,
`portal/paper_resolver.js`, `portal/lib/`).

**Interactive: `portal/paper.html`.** One self-contained page (PDF.js, js-yaml and the resolver are inlined; it
fetches nothing). Open a PDF and its DAPPER file in it, or name them in the address on a host that serves them:
`paper.html?pdf=<url>&dapper=<url>`. Because the libraries are inlined, the file is 1.5 MB of mostly minified
code; read the sources, not this file.

**A bundle: a folder with one paper in it.** `tools/paper_site.py` writes the same page as ordinary files, with
the paper's PDF and DAPPER file beside it. The page opens them itself, so nothing is uploaded or opened by hand,
and the folder can be served by any static host:

```bash
uv run tools/paper_site.py <WORKSPACE> --out <SITE>                         # a paper-skill workspace
uv run tools/paper_site.py --pdf PAPER.pdf --dapper LOCATED.yaml --out <SITE>
uv run tools/paper_site.py --viewer --out <SITE>                            # the interactive viewer as ordinary files
```

| In `<SITE>` | What it is |
|---|---|
| `index.html` | the page: about 60 lines of HTML |
| `viewer.css`, `viewer.js` | its style and code |
| `lib/` | PDF.js and its worker, js-yaml, the resolver |
| `bundle.js` | names the two files below, and the paper's title |
| `paper.pdf`, `dapper.yaml` | the paper and the DAPPER file made from it |
| `data.js` | the same two files again, as text (`--no-fallback` leaves it out) |

The tool refuses a PDF that is not the file the records were placed on (by its SHA-256), and warns when no
record is placed at all. It writes only into a new or empty folder, or over an earlier bundle. `data.js` is about
1.3 times the size of the two files (66 MB for a 47 MB PDF). `--one-file` writes everything into a single `index.html` instead, for a place that
takes one file. The `build-paper-portal` skill walks an agent through building, checking and hosting one.

A bundle was tried in Chromium (the engine of Chrome and Edge) in each of these ways, and drew the PDF with its
highlights in all of them:

| How it is reached | What happens |
|---|---|
| Served at `…/site/` or `…/site/index.html` | The page fetches `paper.pdf` and `dapper.yaml`. |
| Served at `…/site`, without the final slash and without a redirect | Works. A line in the page points its files back into the folder, after the browser has first asked for each one folder up (404s in the host's log). |
| Under a strict Content-Security-Policy (`default-src 'none'; script-src 'self'; style-src 'self'; …`) | Works when the address ends in `/`. The page's one inline line, which corrects for a missing slash, is reported as blocked unless the policy allows its hash (`'sha256-Y82ZoFGUH2NCIxTxRUdONZU7nUfbdw80CtsuS31A3g4='`). |
| In `<iframe sandbox="allow-scripts">` on another page | The frame may not fetch the files, so the page reads them from `data.js` and fetches nothing. Without `data.js` it says so. |
| Opened from disk (`file://`) | The same: read from `data.js`. |

Do not put a paper's PDF in a page with `<iframe src="paper.pdf">` or `<embed>`: Chrome will not start its PDF
viewer in a sandboxed frame. The bundle draws the PDF with PDF.js, which it carries.

In both forms:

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
| A cell of a CSV file, a line of text | Web Annotation's fragment selector, with the fragment syntax it names: RFC 7111 for text/csv, RFC 5147 for text/plain |
| A part of a cell's text | Web Annotation's refinement of one selector by another (`oa:refinedBy`), here a text position |
| A number computed from others | PROV-O `prov:Derivation` (close); OBI:0200000 data transformation (related); the operations are STATO statistics (sum 0000669, mean 0000573, median 0000574, count 0000047 close, minimum 0000150, maximum 0000151, difference 0000613, ratio 0000184). Product and percentage are DAPPER's: STATO has neither |
| A block of cells | A1 notation, as spreadsheet formulas write a range; RFC 7111 `cell=` for CSV |
| Where a figure's data are | schema.org `isBasedOn` and `prov:wasDerivedFrom` (close) for `source_data`; NCIT:C67329 Source Data Not Available (broad) for the statuses that say none is open. The four statuses are DAPPER's |
| A workflow | Bioschemas ComputationalWorkflow 1.0 (the class), schema.org `programmingLanguage` with an EDAM format, `prov:Plan` (close) |
| A run of a workflow | Workflow Run RO-Crate 0.6: the CreateAction's `instrument` (`Activity.pipeline`), and `exampleOfWork` for the parameter a file fills (`port`). `AUTHORS` and `RECONSTRUCTED` are DAPPER's |

## Not done

- A ValueDerivation recomputes arithmetic over values it can read; it cannot recompute a model fit, a test or
  any number a script computes from rows the paper does not show.
- Only CWL pipeline definitions are read by the checker (their input and output names); a Nextflow, Snakemake
  or Galaxy definition is recorded and hashed but its ports are not checked.
- Rotated pages and cropped pages are refused, not handled.
- Scanned PDFs with no text layer cannot be located.
- Whether a publisher serves the same bytes for a PDF over months was not measured; two downloads minutes
  apart matched. If the bytes change, the SHA-256 shows it and the regions must be measured again.
- The viewer shows ontology terms as identifiers (`OBI:0000274`); a DAPPER file carries no labels for them.
- Opening the page from disk (`file://`) was tested in Chrome only; Firefox and Safari were not tried.
