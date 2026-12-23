---
name: build-paper-portal
description: Build a self-contained web page for one paper that has been encoded as DAPPER records - the paper's PDF beside its accounts, claims, evidence and steps, each highlighted where it was read - as a folder of static files that any static host serves (an S3 bucket, GitHub Pages, a folder of a web server, a dashboard's public folder), with nothing to upload or open by hand. Use this whenever someone wants to share, serve, host, publish, deploy, embed or "make a portal / site / dashboard / viewer" for an encoded paper, wants the paper PDF shown next to its DAPPER file or claims on a web page, wants to put the paper viewer in an iframe or another site, or reports that a browser blocked a PDF embedded in a page.
metadata:
  version: 0.3.5-a3
---

# Build a static portal for an encoded paper

You turn one encoded paper into a folder that a browser can show from any static host: the PDF on the left, the
DAPPER records on the right, every account, claim, framing and step marked on the page where it was read. The
folder holds the page, the libraries, the PDF and the DAPPER file. Nobody uploads or opens anything, and no
server code runs.

DAPPER's paper viewer comes in two forms. They are the same page.

| Form | What it is | When |
|---|---|---|
| Interactive | `<DAPPER>/portal/paper.html`, one file. The reader opens a PDF and a DAPPER file in it. | Looking at a result on your own machine. |
| Bundle | A folder built by `<DAPPER>/tools/paper_site.py` with one paper in it. It opens that paper by itself. | Anything served, shared or embedded. This skill. |

Do not write your own PDF renderer, and do not embed the PDF with `<iframe src="paper.pdf">`, `<embed>` or
`<object>`: Chrome refuses to start its PDF viewer inside a sandboxed frame, and the browser's viewer cannot
mark the records anyway. The bundle draws the PDF itself with PDF.js, which it carries.

`<DAPPER>` is the DAPPER checkout: `$DAPPER_HOME` when it is set (a skill installed with `npx skills add` is a
copy and needs it), otherwise the checkout that holds this skill, two folders above this folder or, when the
folder is a link, above where it points (`realpath`). It must hold `tools/paper_site.py`. Where the package is
installed instead (`dapper-model`), `dapper paper_site …` is the same command and takes the same arguments.

## 1. Find the paper's two files

You need the DAPPER file and the PDF its records were placed on.

- **A workspace of the `paper-to-scientific-accounts` skill** has both: `output/located.yaml` and the PDF in
  `sources/`. Give the tool the workspace and it finds them.
- **Any other pair** is given by name: `--pdf <FILE>.pdf --dapper <FILE>.yaml` (or `.json`).

If the workspace has `output/minted.yaml` but no `output/located.yaml`, the encoding has not been placed on the
PDF yet. Place it first; you need the PDF the paper was read from (for a paper read from PubMed Central, the
publisher's PDF of the version of record):

```bash
uv run <DAPPER>/tools/locate_in_pdf.py <WORKSPACE>/output/minted.yaml <WORKSPACE>/sources/<FILE>.pdf [--url <PDF URL>] --out <WORKSPACE>/output/located.yaml
```

If that stops because fewer than 80% of the sentences were found, the PDF is another rendition of the text. Tell
the user and ask for the right PDF. Only when they would rather have a page with no highlights than wait, bundle
the unplaced file by name (`--pdf … --dapper <WORKSPACE>/output/minted.yaml`); the tool warns that nothing is
marked.

## 2. Build

```bash
uv run <DAPPER>/tools/paper_site.py <WORKSPACE> --out <SITE>
uv run <DAPPER>/tools/paper_site.py --pdf <FILE>.pdf --dapper <FILE>.yaml --out <SITE> [--sharing open|local]
```

Run it from any folder: the tool finds DAPPER by its own place and writes only into `<SITE>`.

`<SITE>` is a folder the user can open and keep: inside their workspace or project (`<WORKSPACE>/site` is a good
default), or the place in their site's source where static files live (`public/papers/<key>/`). Do not choose
the system's temporary folder; if the user names one, build there and tell them it can be cleared. It must be
new, empty, or an earlier bundle; the tool leaves any other folder alone, so give each paper a folder of its own
and never the root of a site. After the encoding changes, build into the same folder again.

`--sharing` says whether the paper is openly licensed, for a pair given by name (a workspace already records
it): `open` when the user says it is (CC BY and the like, "open access"), `local` when they say it is not.
Leave it out when nobody has said; the tool then treats the paper as not openly licensed and prints
`LICENCE NOT STATED`. Section 5 says what follows from it.

The tool stops, writing nothing, when the PDF is not the file the records were placed on (it compares the
SHA-256 the DAPPER file records): the highlights would be in the wrong place. Use that PDF, or place the records
on this one with `locate_in_pdf.py`.

What `<SITE>` holds:

| File | What it is |
|---|---|
| `index.html` | the page: about 60 lines of ordinary HTML |
| `viewer.css`, `viewer.js` | its style and its code |
| `lib/` | five files: PDF.js and its worker, js-yaml, the resolver, the PDF.js licence |
| `bundle.js` | names the two files below and the paper's title |
| `paper.pdf`, `dapper.yaml` | the paper and its DAPPER file |
| `data.js` | the same two files again, as text |

`data.js` is why the page also works where a browser will not let a page fetch the files beside it: opened from
disk by double-click, or shown in a sandboxed frame of another site. It costs about 1.3 times the size of the
two files: a paper with a 47 MB PDF makes a folder of 117 MB with it and 51 MB without. Keep it unless the user
says the folder is served the ordinary way (its own address, or a frame that is not sandboxed) and size matters,
or the host refuses a file that large (GitHub refuses files over 100 MB); then pass `--no-fallback`. Tell the
user the folder's size either way.

Two other outputs:

- `--one-file` writes a single `index.html` that carries the page, the libraries, the PDF and the DAPPER file.
  Use it when the destination takes one HTML file and nothing else. It is large and mostly unreadable, so the
  folder is the default.
- `--viewer` writes the interactive viewer as the same ordinary files, with no paper in it, for a host where
  readers open their own files (or name them: `?pdf=<url>&dapper=<url>`).

## 3. Check it in a browser before you hand it over

Serve the folder on this machine and look at it. If port 8765 is taken, use another; do not stop a server you
did not start.

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory <SITE>
```

Open `http://127.0.0.1:8765/`. With a browser tool, check each of these; without one, tell the user what to
look for and give them the command. Wait for the badge before judging: a large PDF takes a moment.

1. The header shows the paper's title and a green **PDF verified** badge.
2. The PDF's pages are drawn, and encoded paragraphs are washed in a pale colour (one colour per kind of
   account: report, premise, procedure and so on).
3. Clicking an account's row in the right-hand list opens it: the PDF scrolls to it, its paragraph turns a
   stronger colour, and the address gains `#dapper:ScientificAccount.…`.
4. The console has no error from this page load. A 404 for `favicon.ico` is not one. A browser that was used
   before may list errors of earlier pages; read only this page's, or check the server's log (every line 200).
5. **When the user will frame the page or open it from disk**, check the fallback too: open
   `file://<SITE>/index.html`. It must show the same as above, with no error in the console. That is the path a
   sandboxed frame takes: the page reads `data.js` and fetches nothing.

The line under the search box counts what was placed ("24 accounts with 411 records, 8 not found in the PDF").
A few records not found is ordinary: the locator records a span it could not find, and never guesses. Report
the line as it reads.

Stop the server when you are done, and remove anything your browser tool wrote into the DAPPER checkout or into
`<SITE>` (logs, screenshots).

## 4. Hosting, embedding and linking

Build and preview freely. **Upload or deploy only when the user asked for it and said where**: putting files at
an address is theirs to decide. When they have, any static host works, with the folder uploaded as it is:

```bash
aws s3 sync <SITE> s3://<BUCKET>/<PREFIX>/          # an S3 bucket or anything that speaks S3
cp -R <SITE> <THEIR SITE>/public/papers/<key>       # a static site's public folder; GitHub Pages: docs/papers/<key>
```

- **The address** should end in `/` or `/index.html`. A host that serves the folder without the final slash
  still works (the page corrects for it), but each file is first asked for one folder up, so its log fills with
  404s. Prefer the slash.
- **Several papers**: one folder per paper (`papers/<key>/`). Each is complete by itself.
- **In another page** (a dashboard, a lab site): link to the folder, or frame it:
  `<iframe src="papers/<key>/" style="width:100%;height:90vh;border:0"></iframe>`. If the frame is sandboxed it
  needs `allow-scripts`; add `allow-downloads` for the two download buttons to work.
- **A link to one record**: add `#<record id>` to the address (`…/papers/<key>/#dapper:Claim.…`). The page puts
  the open record's id in its address as the reader moves, so a copied address reopens it.
- **A Content-Security-Policy**: the page loads nothing from another site and runs, with no error, under
  `default-src 'none'; script-src 'self' 'sha256-Y82ZoFGUH2NCIxTxRUdONZU7nUfbdw80CtsuS31A3g4='; style-src 'self';
  img-src 'self' data: blob:; connect-src 'self'; worker-src 'self' blob:; font-src 'self' data:` (the policy it
  was tried under). The hash is the page's one inline script, the line that corrects for a missing slash.
  Without the hash the browser reports that line as blocked; the page still works when its address ends in `/`.

## 5. The licence: build any paper, put only open ones where the public can read

The bundle holds the paper's PDF and quotes its text. The tool reads whether the paper is openly licensed from
the workspace (`paper/meta.json`, `sharing`) or from `--sharing`, and prints `NOT FOR PUBLIC RELEASE` when it is
not, or when nobody has said.

| Where the bundle goes | A paper that is not openly licensed |
|---|---|
| The user's working space: their machine, a project or drive shared with their lab, a private repository, a host only they and their collaborators can reach (behind a login, a VPN, a private bucket) | Build it, put it there, serve it. Do not ask. |
| An address the public can read | Only when the user says they have the right (their own manuscript, a publisher's permission). Their word is enough; do not ask for proof. When they ask for a public address and have not said so, tell them what it needs and ask once. |

Never refuse to build, and never withhold the folder from the user. What the user says of a place is enough: if
they say the host is private, it is. For such a paper the page asks search engines not to index it (`noindex`);
that is a courtesy, not access control, and you say so if the user takes it for one.

## 6. What to tell the user

Give, in the final message:

- the full path of `<SITE>`, how many files and how large (the numbers the tool printed), and how much of that
  is `data.js` and what it is for when it is most of the folder;
- the paper's title, and that the PDF was checked against the DAPPER file (or the warning the tool printed);
- how many records were placed, from the line under the search box;
- how you looked at it (the checks above, which you ran and which you could not) and the preview command;
- what they asked to do with it, from section 4: the copy command for their site, the frame snippet, the
  address form. Give only what they asked about;
- where it was uploaded, if they asked for that, and the address;
- the `NOT FOR PUBLIC RELEASE` line when the tool printed it, once, as a fact about a public address and not as
  a reason to hold anything back.
