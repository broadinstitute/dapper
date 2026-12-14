#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Write the paper viewer as a folder of ordinary files that any static host can serve, with one paper in it.

    uv run tools/paper_site.py WORKSPACE --out SITE                       # a paper-skill workspace
    uv run tools/paper_site.py --pdf PAPER.pdf --dapper LOCATED.yaml --out SITE [--sharing open|local]
    uv run tools/paper_site.py --viewer --out SITE                        # the viewer alone: files are opened in it

SITE then holds everything the page needs and nothing is uploaded or opened by hand:

    index.html                 the page (short, readable HTML)
    viewer.css, viewer.js      its style and its code
    lib/                       PDF.js and its worker, js-yaml, the resolver, the PDF.js licence
    bundle.js                  names the two files below, and the paper's title
    paper.pdf                  the paper
    dapper.yaml (or .json)     the DAPPER file made from it, with its records placed on the pages
    data.js                    the same two files again, as text (see below)

Upload the folder as it is: an S3 bucket, GitHub Pages, a folder of any web server. It needs no server code and
fetches nothing from another site. The page reads paper.pdf and dapper.yaml from beside itself. Where a browser
will not let it (the folder opened from disk, or the page shown in a sandboxed frame of another site), it reads
them from data.js instead, which a page may always load; `--no-fallback` leaves data.js out and saves about
1.3 times the size of the two files. `--one-file` writes a single index.html that carries everything, for a
place that takes one file; it is large and mostly not readable.

WORKSPACE is a folder made by the paper-to-scientific-accounts skill: its `output/located.yaml` and the PDF of
`sources/` whose checksum that file records. Whether the paper is openly licensed is read from
`paper/meta.json` (`sharing`); with --pdf and --dapper, say it with --sharing.

The PDF must be the file the records were placed on (tools/locate_in_pdf.py records its SHA-256): with another
file the highlights would be in the wrong place, so nothing is written. A DAPPER file with no record placed on a
page is bundled with a warning: the page lists its records and marks nothing.

SITE must be new, empty, or an earlier bundle (its index.html says this tool wrote it); a folder that holds
anything else is left alone.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import importlib.util
import json
import re
import sys
from pathlib import Path

import yaml

PORTAL = Path(__file__).resolve().parent.parent / "portal"
PAPER_FILES = ("bundle.js", "data.js", "paper.pdf", "dapper.yaml", "dapper.json")
# Written into every index.html, and looked for before a folder that already holds files is written over.
MARK = '<meta name="generator" content="DAPPER tools/paper_site.py">'


def viewer():
    """portal/build_paper.py: it holds the page and splits it into files."""
    spec = importlib.util.spec_from_file_location("build_paper", PORTAL / "build_paper.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stop(message: str) -> SystemExit:
    print(message)
    return SystemExit(2)


def items(value) -> list:
    return value if isinstance(value, list) else []


def placed_on(doc: dict) -> tuple[dict | None, str]:
    """The File the document's records are placed on, and the paper's title. The viewer chooses the same File."""
    collection = (items(doc.get("account_collections")) or [{}])[0]
    publication_id = collection.get("publication") or (items(doc.get("paragraphs")) or [{}])[0].get("publication")
    publication = next((p for p in items(doc.get("publications")) if p.get("id") == publication_id), {})
    located = list(dict.fromkeys(v.get("file") for v in items(doc.get("value_locators"))
                                 if (v.get("regions") or v.get("spans")) and v.get("file")))
    has = [e.get("object") for e in items(doc.get("has_file_edges")) if e.get("subject") == publication_id]
    file_id = next((f for f in located if f in has), located[0] if located else None)
    record = next((f for f in items(doc.get("files")) if f.get("id") == file_id), None)
    return record, str(publication.get("title") or publication.get("name") or "")


def read_dapper(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text()) if path.suffix == ".json" else yaml.safe_load(path.read_text())
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise stop(f"{path} could not be read as a DAPPER file: {error}")
    if not isinstance(doc, dict):
        raise stop(f"{path} is not a DAPPER document")
    return doc


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def from_workspace(ws: Path) -> tuple[Path, Path, str, str]:
    """The DAPPER file, the PDF, the sharing and the paper's key of a paper-skill workspace."""
    located = ws / "output" / "located.yaml"
    if not located.is_file():
        minted = ws / "output" / "minted.yaml"
        if not minted.is_file():
            raise stop(f"{ws} is not an encoded paper: it has neither output/located.yaml nor output/minted.yaml.")
        raise stop(f"{ws} has no output/located.yaml: the encoding has not been placed on the paper's PDF.\n"
                   f"Place it first (section 7 of the paper skill):\n"
                   f"  uv run tools/locate_in_pdf.py {minted} <PAPER>.pdf --out {located}\n"
                   f"or bundle the unplaced file with --pdf <PAPER>.pdf --dapper {minted}; nothing will be marked.")
    meta = {}
    if (ws / "paper" / "meta.json").is_file():
        meta = json.loads((ws / "paper" / "meta.json").read_text())
    record, _ = placed_on(read_dapper(located))
    pdfs = sorted((ws / "sources").glob("*.pdf"))
    wanted = (record or {}).get("sha256")
    pdf = next((p for p in pdfs if wanted and sha256(p) == wanted), None)
    if pdf is None:
        named = (record or {}).get("filename") or "the PDF"
        looked = ", ".join(p.name for p in pdfs) or "no PDF"
        raise stop(f"{ws}/sources holds {looked}; none is the file output/located.yaml was placed on "
                   f"({named}, SHA-256 {str(wanted)[:12]}…). Put that PDF in sources/, or name it with --pdf.")
    return located, pdf, "open" if meta.get("sharing") == "open" else "local", str(meta.get("key") or pdf.stem)


def prepare_folder(out: Path, keep: set[str], known: set[str]) -> None:
    """Refuse a folder that holds anything this tool did not write; clear what an earlier bundle left behind."""
    if out.exists() and not out.is_dir():
        raise stop(f"{out} is a file; --out names a folder.")
    present = [p for p in out.rglob("*") if p.is_file() and p.name != ".DS_Store"] if out.is_dir() else []
    foreign = sorted(p.relative_to(out).as_posix() for p in present if p.relative_to(out).as_posix() not in known)
    if foreign:
        raise stop(f"{out} holds files this tool did not write ({', '.join(foreign[:5])}"
                   f"{', …' if len(foreign) > 5 else ''}). Give a new or empty folder; nothing was written.")
    # a file of the same name is not proof: someone's own index.html or data.js must not be written over
    index = out / "index.html"
    if present and not (index.is_file() and MARK in index.read_text(errors="replace")[:4000]):
        raise stop(f"{out} is not empty and its index.html does not say this tool wrote it "
                   f"({', '.join(sorted(p.relative_to(out).as_posix() for p in present)[:5])}). "
                   f"Give a new or empty folder; nothing was written.")
    for path in present:
        if path.relative_to(out).as_posix() not in keep:
            path.unlink()


def size(count: int) -> str:
    return f"{count / 1e6:.1f} MB" if count >= 1e5 else f"{max(1, round(count / 1e3))} KB"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("workspace", nargs="?", type=Path, help="a paper-skill workspace (output/located.yaml, sources/)")
    ap.add_argument("--pdf", type=Path, help="the paper's PDF, when not bundling a workspace")
    ap.add_argument("--dapper", type=Path, help="the DAPPER file made from it (.yaml or .json)")
    ap.add_argument("--out", type=Path, required=True, help="the folder to write")
    ap.add_argument("--sharing", choices=("open", "local"), help="open: the paper is openly licensed (CC BY and "
                    "the like). local: it is not, or you do not know. Read from a workspace when one is given.")
    ap.add_argument("--viewer", action="store_true", help="write the viewer alone, with no paper in it")
    ap.add_argument("--no-fallback", action="store_true", help="leave data.js out")
    ap.add_argument("--one-file", action="store_true", help="write a single index.html that carries everything")
    args = ap.parse_args()
    build = viewer()
    out = args.out
    known = set(build.site()) | set(PAPER_FILES)

    if args.viewer:
        if args.workspace or args.pdf or args.dapper or args.one_file:
            raise stop("--viewer writes the viewer with no paper in it: give no workspace, --pdf, --dapper or "
                       "--one-file (portal/paper.html is the viewer as one file).")
        files = {name: text.encode() for name, text in build.site().items()}
        prepare_folder(out, set(files), known)
        write(out, files)
        print(f"wrote {out}: the paper viewer as ordinary files ({size(sum(map(len, files.values())))}). "
              f"A PDF and its DAPPER file are opened in the page, or named in its address "
              f"(?pdf=<url>&dapper=<url>).")
        print(preview(out))
        return 0

    if args.workspace and (args.pdf or args.dapper):
        raise stop("Give a workspace, or --pdf with --dapper, not both.")
    if args.workspace:
        dapper, pdf, sharing, key = from_workspace(args.workspace)
        sharing = args.sharing or sharing
    elif args.pdf and args.dapper:
        dapper, pdf, sharing, key = args.dapper, args.pdf, args.sharing, args.pdf.stem
    else:
        raise stop("Give a workspace, or --pdf with --dapper, or --viewer. See --help.")
    for path in (pdf, dapper):
        if not path.is_file():
            raise stop(f"{path} is not a file.")
    if pdf.read_bytes()[:5] != b"%PDF-":
        raise stop(f"{pdf} is not a PDF.")
    record, title = placed_on(read_dapper(dapper))
    digest = sha256(pdf)
    if record and record.get("sha256") and record["sha256"] != digest:
        raise stop(f"{pdf} is not the file the records were placed on: {dapper} records SHA-256 "
                   f"{record['sha256'][:12]}… ({record.get('filename') or 'no name'}), this file is {digest[:12]}…. "
                   f"The highlights would be in the wrong place, so nothing was written. Use that PDF, or place "
                   f"the records on this one with tools/locate_in_pdf.py.")

    served = {"pdf": "paper.pdf", "dapper": "dapper.json" if dapper.suffix == ".json" else "dapper.yaml"}
    payload = {"pdf": pdf.read_bytes(), "dapper": dapper.read_bytes()}
    bundle = {**served, "names": {"pdf": f"{key}.pdf", "dapper": f"{key}.dapper{Path(served['dapper']).suffix}"},
              "title": title or key}
    data = "window.DAPPER_BUNDLE_DATA = " + json.dumps(
        {k: base64.b64encode(v).decode() for k, v in payload.items()}) + ";\n"

    def page(text: str) -> str:
        head = "" if sharing == "open" else '<meta name="robots" content="noindex">\n'  # not for a search engine
        text, n = re.subn(r"<title>.*?</title>\n", lambda _: f"<title>{html.escape(title or key)}</title>\n{head}",
                          text, count=1)
        assert n == 1, "the page has no <title>"
        return text

    if args.one_file:
        files = {"index.html": page(build.build(
            "window.DAPPER_BUNDLE = " + json.dumps(bundle) + ";\n" + data)).encode()}
    else:
        if not args.no_fallback:
            bundle["data"] = "data.js"
        files = {name: text.encode() for name, text in build.site(bundle=True).items()}
        files["index.html"] = page(files["index.html"].decode()).encode()
        files["bundle.js"] = ("// Written by DAPPER's tools/paper_site.py: the paper this page opens.\n"
                              "window.DAPPER_BUNDLE = " + json.dumps(bundle, indent=2) + ";\n").encode()
        files[served["pdf"]], files[served["dapper"]] = payload["pdf"], payload["dapper"]
        if not args.no_fallback:
            files["data.js"] = data.encode()
    prepare_folder(out, set(files), known)
    write(out, files)

    print(f"wrote {out}: {title or key}")
    print(f"  {len(files)} file{'s' if len(files) > 1 else ''}, {size(sum(map(len, files.values())))} in all "
          f"(the PDF {size(len(payload['pdf']))}, the DAPPER file {size(len(payload['dapper']))})")
    if record and record.get("sha256"):
        print(f"  PDF checked: it is the file the records were placed on (SHA-256 {digest[:12]}…).")
    else:
        print("  WARNING: no record of this DAPPER file is placed on a page, so the page lists the records and "
              "marks nothing on the PDF. Place them with tools/locate_in_pdf.py and build again.")
    if "data.js" in files and len(files["data.js"]) > 10e6:
        print(f"  data.js is {size(len(files['data.js']))}: the PDF and the DAPPER file again, read only where the "
              f"page may not fetch them (the folder opened from disk, a sandboxed frame). --no-fallback leaves it out.")
    print(preview(out))
    print("Host: upload the folder as it is to any static host (an S3 bucket, GitHub Pages, a web server's "
          "folder). Its address should end in / or /index.html.")
    if sharing == "local":
        print("NOT FOR PUBLIC RELEASE: this paper is not openly licensed. The folder holds its PDF and quotes its "
              "text. Keep it wherever you and your collaborators work, including a host only they can reach; do "
              "not put it at an address the public can read without the rights holder's permission.")
    elif sharing is None:
        print("LICENCE NOT STATED (--sharing open|local): unless the paper is openly licensed, the folder is not "
              "for public release. It holds the paper's PDF and quotes its text; a host only you and your "
              "collaborators can reach is fine.")
    return 0


def marked(page: str) -> str:
    page, n = re.subn(r"(<title>.*?</title>\n)", lambda m: m.group(1) + MARK + "\n", page, count=1)
    assert n == 1, "the page has no <title>"
    return page


def write(out: Path, files: dict[str, bytes]) -> None:
    files = {**files, "index.html": marked(files["index.html"].decode()).encode()}
    for name, content in files.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def preview(out: Path) -> str:
    return (f"Preview: python3 -m http.server 8765 --bind 127.0.0.1 --directory {out}   "
            f"then open http://127.0.0.1:8765/ (stop it with Ctrl-C)")


if __name__ == "__main__":
    sys.exit(main())
