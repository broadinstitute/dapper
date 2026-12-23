# Encoding papers with the DAPPER skills

DAPPER ships five agent skills, for Claude Code and for Codex:

- **`paper-to-scientific-accounts`** turns one open-access paper, or your own manuscript, into DAPPER records. Each paragraph, legend or
  methods paragraph becomes a `ScientificAccount` with its Claims, numbers, evidence and references, gathered in
  one `AccountCollection`. The records are then placed in the paper's PDF and, when asked, traced back to the
  paper's source data.
- **`review-paper-accounts`** scores an encoding against the paper. Use it to check an encoding before you rely
  on it.
- **`paper-to-gap-accounts`** encodes the same paper as a short structured summary instead: one
  `ScientificAccount` for each knowledge gap the paper addresses, holding the gap (rated for how much closing it
  would matter), the Claims in which the paper answers it, the results behind each, and where those came from.
  A paper of fifty paragraphs becomes one to four accounts. Use it when you want the paper's argument, not a
  record of every paragraph.
- **`review-gap-accounts`** scores a knowledge-gap encoding: whether the gaps are the paper's, and whether each
  account holds the answers and their evidence faithfully and compactly.
- **`build-paper-portal`** turns an encoded paper into a folder of static files: a web page that shows the PDF
  beside its records, for any static host. Use it to share a result or put it in another site.

The skills compress a paper to its claims worth building on and how they were reasoned over. They do not
transcribe every sentence: plans and speculation are left out.

## What you need

- [Claude Code](https://docs.claude.com/en/docs/claude-code), or [Codex](https://github.com/openai/codex) with
  the skills installed through `npx skills` (below).
- `git`.
- [`uv`](https://docs.astral.sh/uv/). Every script declares its own Python dependencies, and `uv run` installs
  them; you do not set up an environment.
- Network access to Europe PMC (the full text), the EBI Ontology Lookup Service (term lookups), the publisher's
  site (the PDF and supplementary files) and GitHub (the authors' code, read without signing in).
- A browser, for the optional visual check of where the records sit in the PDF.

## Install

1. Clone DAPPER and check out the 0.3.5-a3 pre-release:

   ```bash
   git clone git@github.com:broadinstitute/dapper.git ~/src/dapper
   cd ~/src/dapper
   git checkout 0.3.5-a3
   ```

2. Link the skills into your personal Claude Code skills folder. Link them rather than copy them: the
   skills' scripts find the DAPPER checkout by following the link, and `git pull` then updates the skills too.

   ```bash
   mkdir -p ~/.claude/skills
   ln -s ~/src/dapper/skills/paper-to-scientific-accounts ~/.claude/skills/paper-to-scientific-accounts
   ln -s ~/src/dapper/skills/review-paper-accounts ~/.claude/skills/review-paper-accounts
   ln -s ~/src/dapper/skills/paper-to-gap-accounts ~/.claude/skills/paper-to-gap-accounts
   ln -s ~/src/dapper/skills/review-gap-accounts ~/.claude/skills/review-gap-accounts
   ln -s ~/src/dapper/skills/build-paper-portal ~/.claude/skills/build-paper-portal
   ```

3. Check that the scripts run (the first run downloads their dependencies):

   ```bash
   uv run ~/src/dapper/skills/paper-to-scientific-accounts/scripts/prepare_paper.py --help
   uv run ~/src/dapper/skills/paper-to-scientific-accounts/scripts/check_paper.py --help
   ```

4. Start Claude Code in any folder and type `/`. The skills should be listed as `/paper-to-scientific-accounts`,
   `/review-paper-accounts`, `/paper-to-gap-accounts`, `/review-gap-accounts` and `/build-paper-portal`.

### Or install with `npx skills`

The [`skills`](https://github.com/vercel-labs/skills) command-line tool (Node.js 22.20 or later) installs skills
from a GitHub repository. It copies the skill folders, so the copies cannot find the DAPPER checkout by
themselves: you still clone DAPPER, and you tell the skills where it is with `DAPPER_HOME`.

1. Clone DAPPER and check out 0.3.5-a3, as in step 1 above.
2. Set `DAPPER_HOME` in your shell profile (`~/.zshrc` or `~/.bashrc`), then open a new terminal:

   ```bash
   export DAPPER_HOME=~/src/dapper
   ```

3. Install the skills at the same release as the clone, for Claude Code or for Codex:

   ```bash
   npx skills add broadinstitute/dapper@0.3.5-a3 \
     --skill paper-to-scientific-accounts --skill review-paper-accounts --skill paper-to-gap-accounts \
     --skill review-gap-accounts --skill build-paper-portal -g -a claude-code
   npx skills add broadinstitute/dapper@0.3.5-a3 \
     --skill paper-to-scientific-accounts --skill review-paper-accounts --skill paper-to-gap-accounts \
     --skill review-gap-accounts --skill build-paper-portal -g -a codex
   ```

   `-g` installs them for every project; `-a claude-code` or `-a codex` picks the agent (give both lines to
   install for both). `@0.3.5-a3` pins the release tag, the same one the clone is on.

4. Check as in step 3 above. In Claude Code, type `/` and look for `/paper-to-scientific-accounts`. In Codex,
   type `/skills` to list them; name one in a prompt with `$paper-to-scientific-accounts`. Start Codex from a
   terminal where `DAPPER_HOME` is set, since the skills' scripts read it.

Each skill carries its release in its front matter (`metadata.version`, for example `0.3.5-a3`), the same as
`schema/dapper.yaml` in the clone. The checker compares the two and stops with `this skill is version … but the
DAPPER checkout … is …` when they differ, so an old skill is never run against a newer schema, or the other way
round.

## Choose a paper

A paper in PubMed Central is read from the publisher's XML. You need its PMCID (for example `PMC11168933`).

Any paper you can get can be encoded, whatever its licence. But the encoding quotes every paragraph verbatim, so
only a paper under CC BY may be released publicly. For any other (a subscription paper, a CC BY-NC or
no-derivatives licence, an unpublished manuscript) the agent tells you so, encodes it in your workspace, and marks
it not for public release (`"sharing": "local"` in `paper/meta.json`): do not deposit it in a public claims
repository or collection, push it to a public repository, or publish its files or portal, since that would likely
breach the publisher's copyright and the terms of your access.

That limit is on public release only. The encoding is your working material, like an annotated copy of the paper:
keep the workspace wherever you work, including a project, drive or private repository you share with your lab or
collaborators, and the agent puts it there when you ask. Who can open that project, and whether they have access
to the paper, is yours to decide; the agent does not check it. For a public release the agent goes ahead when you
tell it you have the right to (the publisher's or the authors' permission, or you are the authors).

Any other paper is read from its PDF: a published article PubMed Central does not hold (give its PMID or DOI too,
and its details come from PubMed and Crossref), a preprint, or your own manuscript. Journal layouts in two columns
and drafts in one are both read. If it is a Word or Google Docs file, export it to PDF first and keep that PDF:
the encoding is read from it, and its records are placed on its pages, so seeing how the claims map to the paper
needs that same file. The script lists the paragraphs it may have misread (a paragraph split by a figure, a
figure's labels read as text) in `paper/reading.json`. If a reading looks unusable it refuses; the agent then
reruns it with `--relaxed`, which encodes the best reading it has, and says so in its report.

By default the scope is the abstract, the main text, the main figure legends and every methods paragraph.
Ask for more or less when you start: extended-data legends, a sample of methods paragraphs spread across the
Methods section (`--methods 6`), no methods (`--methods none`), or a list of units.

## Encode

Keep each paper in its own workspace folder outside the DAPPER checkout, for example `~/dapper-papers/<PMCID>`,
or a folder of a project you share with your lab. Name the folder when you ask: the agent writes the encoding
there, never in a temporary directory, and ends by giving the folder's path. Start Claude Code (or Codex) there
and ask:

> Encode PMC11168933 with the paper-to-scientific-accounts skill, in this folder. Do sections 1 to 7. The
> published PDF is at sources/<file>.pdf.

For a paper not in PubMed Central, put its PDF in the folder and ask:

> Encode PMID 43149787 from its PDF, paper.pdf, with the paper-to-scientific-accounts skill, in this folder. Do
> sections 1 to 7, and place the records on paper.pdf.

For your own manuscript:

> Encode my manuscript draft.pdf with the paper-to-scientific-accounts skill, in this folder. The authors are
> Ada Lovelace; Alan Turing. Do sections 1 to 7, and place the records on draft.pdf.

In Codex, write `$paper-to-scientific-accounts` in place of "the paper-to-scientific-accounts skill".

The agent fetches the paper, writes the records unit by unit, and runs the checker until a whole-paper run reports
no errors and no missing units. It then places every record in the PDF. If the publisher's site blocks
downloads, save the PDF of the published article into the workspace's `sources/` folder first and say where it
is, as above. It must be the version of record, not a preprint or author manuscript: the placement stops when
fewer than 80% of the sentences match.

An encoding of 15 to 25 paragraphs took our agents 30 to 65 minutes and 120,000 to 360,000 tokens. One of 36
paragraphs, split among seven helper agents, took 76 minutes. Those encodings sampled the methods; a research
paper often has 20 to 30 methods paragraphs, so encoding them all can take about twice as long.

**Provenance (optional).** Section 8 traces the paper's numbers, figure panels and tables back to the released
data and code. It takes about as long again. Ask for it separately, on a copy of the finished workspace:

> Do section 8 of the paper-to-scientific-accounts skill on this workspace.

**Review (optional).** In a fresh Claude Code session, so the reviewer has not seen the encoding being made:

> Review the encoding in this folder with the review-paper-accounts skill. Review these units: abs-01,
> main-01, main-04, …

## Encode only the knowledge gaps

For a summary of the paper's argument, ask for the gap skill. It uses the same workspace layout, so a paper
already prepared for the paragraph skill needs no second download:

> Encode PMC11168933 with the paper-to-gap-accounts skill, in this folder. The published PDF is at
> sources/<file>.pdf.

The agent reads the whole paper, names the knowledge gaps it addresses, and writes one account per gap under
`output/gaps/`. Each gap carries the agent's own rating, from 1 to 5, of how much closing it would matter to the
field, with its reasoning; everything else in the records is the paper's. The checker runs with `--gaps`:

```bash
uv run ~/src/dapper/skills/paper-to-scientific-accounts/scripts/check_paper.py --workspace <WORKSPACE> --gaps
```

The result is its own collection (key `<paper>-gaps`), not a version of the paragraph-by-paragraph encoding. Keep
the two in separate workspace folders.

**The encoding is reviewed and revised once before it is final.** When its own checks pass, the agent starts a
second agent that follows `review-gap-accounts` without knowing what the first one chose. The first agent then
checks each fault against the paper, fixes it or says why not, cuts what the review calls padding, and runs the
checker again. The review and the encoding as it was are kept in `review-before-revision/`, and
`output/report.txt` lists what changed.

- **It costs about as much again as the encoding**, most of it the review. To leave it out, say so: "… with the
  paper-to-gap-accounts skill, without the review step."
- **Where the agent cannot start a second agent**, it stops when the encoding is ready and tells you. Run the
  review in a fresh session, then ask the first session to revise:

  > Review the knowledge-gap encoding in this folder with the review-gap-accounts skill.

- **To choose the reviewer's model**, name it in the request ("… and have Opus review it"). Otherwise the agent
  picks the most capable model it can tell apart, and falls back to its own. In the trials a Sonnet agent
  encoded and an Opus agent reviewed.
- **To score the final encoding**, ask for a review again in a fresh session. It does not read the earlier
  review.
- **What one round does.** In the trials the revision removed nearly every fault its reviewer reported, and a
  fresh grader then found about as many that the reviewer had not seen. Expect a reviewed encoding to be free
  of what one careful reader finds, not of everything.
- **Warnings that stay.** The checker warns about a p-value with no test named, a score outside its interval
  and a supplementary item missing from a result's locator. When the paper does not give what a warning asks
  for, the agent leaves it and names it in `output/report.txt`.

## What to send back

When the checker's last line reads `… 0 error(s) …`, zip the workspace without `sources/`, which holds only
downloads that can be fetched again:

```bash
cd ~/dapper-papers
zip -r PMC11168933.zip PMC11168933 -x 'PMC11168933/sources/*'
```

The files that matter:

| File | What it is |
|---|---|
| `output/minted.yaml` | the encoding as one DAPPER document, with ids minted |
| `output/located.yaml` | the same, placed in the PDF (when section 7 ran) |
| `output/shared.yaml`, `output/units/*.yaml` (`output/gaps/*.yaml` for a knowledge-gap encoding) | what the agent wrote, before minting |
| `output/report.txt` | what would not fit, and the decisions the agent made |
| `output/metrics.json`, `output/check.json` | counts and the checker's result |
| `paper/` | the units of the paper the encoding was made from |

## Look at the result

Open `~/src/dapper/portal/paper.html` in a browser, then open the paper's PDF and `output/located.yaml` in it.
Each account is highlighted where it was read in the PDF.

## Share it as a web page

To give someone the paper and its records at an address, with nothing for them to open, ask the agent:

> Build a portal for the encoding in this folder with the build-paper-portal skill.

or run the tool yourself:

```bash
uv run ~/src/dapper/tools/paper_site.py <WORKSPACE> --out <WORKSPACE>/site
python3 -m http.server 8765 --bind 127.0.0.1 --directory <WORKSPACE>/site    # then open http://127.0.0.1:8765/
```

`site/` holds the page, its libraries, the PDF and the DAPPER file. Upload the folder as it is to any static
host (an S3 bucket, GitHub Pages, a folder of a web server), or frame it in another page. It also opens from
disk by double-click. For a paper that is not openly licensed the folder is built all the same; it holds the
paper's PDF, so keep it where only you and your collaborators can reach it unless you have the right to post it.
[The viewer](locating.md#the-viewer) says what is in the folder and where it has been tried.

## Update

Releases are listed at <https://github.com/broadinstitute/dapper/releases>. Move the clone to the new release's
tag (the clone is on a tag, not a branch, so `git pull` alone does not move it):

```bash
cd ~/src/dapper && git fetch --tags && git checkout <TAG>
```

The skill checks for a new release each time it prepares a paper, and the agent asks you whether to upgrade
(set `DAPPER_NO_UPDATE_CHECK=1` to turn the check off). A workspace remembers the release it was prepared with;
an older workspace is checked as it is, and the agent fixes what the new release reports rather than preparing the
paper again.

With the link install, the links in `~/.claude/skills/` follow the checkout, so there is nothing else to do.
With `npx skills`, also run the `npx skills add` command of step 3 again with the new tag, so the skills and the
clone are the same release. `npx skills list -g` shows what is installed.

## When something goes wrong

| Message | What to do |
|---|---|
| `cannot find a DAPPER checkout: set DAPPER_HOME …` | the skill folder is a copy (`npx skills`, or copied by hand): set `DAPPER_HOME` to the clone, or link the skill as in step 2 |
| `this skill is version … but the DAPPER checkout … is …` | the skill and the clone are different releases: bring them to the same one (Update, above) |
| `NOT FOR PUBLIC RELEASE: this paper is not openly licensed` | encode it and keep the encoding where you work, including a project you share with collaborators; do not deposit or publish it where the public can read it |
| The agent will not put the encoding in a project you share with your lab | its skill predates this wording (it read `LOCAL ONLY` as "keep it private"). Update the skill it runs to 0.3.4 (Update, above), then tell the agent which folder to write to |
| `Under the threshold of 80%: this PDF is probably another rendition…` | the PDF is not the version of record, or the full text in PMC is the author manuscript; the encoding is still good, only the placement is skipped |
| `uv: command not found` | install `uv` (above) |

The agents read downloaded files as data. They never run a paper's scripts, notebooks or workflows, and they read
code repositories without signing in.
