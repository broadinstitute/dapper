"""tools/paper_site.py writes the paper viewer, with one paper in it, as a folder any static host can serve.

The page is portal/paper_template.html again, split into ordinary files by portal/build_paper.py (`site()`), with
the paper's PDF and DAPPER file beside it and a bundle.js that names them. These tests build bundles from the
manuscript fixture test_manuscripts.py encodes, and read what was written. What a browser does with it (the page
at an address with no final slash, under a strict Content-Security-Policy, in a sandboxed frame, opened from
disk) cannot be shown here; docs/guides/locating.md says what was tried.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import REPO_ROOT
import test_manuscripts as manuscripts
import test_paper_skill as paper_skill

SITE = REPO_ROOT / "tools" / "paper_site.py"
TYPESET = REPO_ROOT / "tests" / "fixtures" / "manuscript" / "typeset.pdf"
PAGE = {"index.html", "viewer.css", "viewer.js", "lib/pdf.min.js", "lib/pdf.worker.min.js", "lib/js-yaml.min.js",
        "lib/paper_resolver.js", "lib/pdfjs-LICENSE.txt"}
PAPER = {"bundle.js", "paper.pdf", "dapper.yaml", "data.js"}


def site(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SITE), *map(str, args)], capture_output=True, text=True)


def held(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def bundle_of(folder: Path) -> dict:
    return json.loads(re.search(r"window\.DAPPER_BUNDLE = (\{.*\});", (folder / "bundle.js").read_text(), re.S).group(1))


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    """A manuscript, encoded, checked and placed on its PDF: what the paper skill leaves behind."""
    ws = tmp_path_factory.mktemp("paper") / "ws"
    done = manuscripts.prepare(ws)
    assert done.returncode == 0, done.stdout + done.stderr
    files = paper_skill.encoding()
    files["main-02"] = files.pop("main-01")
    files["main-02"]["paragraphs"][0]["location"] = "main-02"
    paper_skill.write(ws, files)
    (ws / "output" / "declined.json").write_text(json.dumps(
        [{"unit": u, "reason": "not part of this test", "attempted": False} for u in ("abs-01", "main-01")]))
    code, _, printed = paper_skill.check(ws)
    assert code == 0, printed
    done = subprocess.run([sys.executable, str(manuscripts.LOCATE), str(ws / "output" / "minted.yaml"),
                           str(ws / "sources" / "draft.pdf"), "--out", str(ws / "output" / "located.yaml")],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return ws


@pytest.fixture(scope="module")
def bundle(workspace, tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "site"
    done = site(workspace, "--out", out)
    assert done.returncode == 0, done.stdout + done.stderr
    return out, done.stdout


def test_a_workspace_becomes_a_folder_that_holds_the_page_and_the_paper(workspace, bundle):
    out, printed = bundle
    assert held(out) == PAGE | PAPER
    assert (out / "paper.pdf").read_bytes() == (workspace / "sources" / "draft.pdf").read_bytes()
    assert (out / "dapper.yaml").read_bytes() == (workspace / "output" / "located.yaml").read_bytes()
    named = bundle_of(out)
    assert named == {"pdf": "paper.pdf", "dapper": "dapper.yaml", "data": "data.js", "title": "Gene X and insulin release",
                     "names": {"pdf": "draft.pdf", "dapper": "draft.dapper.yaml"}}
    assert "Gene X and insulin release" in printed and "PDF checked" in printed and "WARNING" not in printed


def test_the_page_is_ordinary_html_that_loads_only_files_of_the_folder(bundle):
    out, _ = bundle
    page = (out / "index.html").read_text()
    assert len(page) < 6000 and max(map(len, page.splitlines())) < 200, "the page is short and has no minified line"
    assert "<title>Gene X and insulin release</title>" in page
    loaded = re.findall(r'<script src="([^"]+)"></script>', page)
    assert loaded == ["lib/pdf.min.js", "lib/js-yaml.min.js", "lib/paper_resolver.js", "bundle.js", "viewer.js"]
    assert re.findall(r'<link rel="stylesheet" href="([^"]+)">', page) == ["viewer.css"]
    for name in [*loaded, "viewer.css", "lib/pdf.worker.min.js"]:
        assert (out / name).is_file(), name
    # one script is written in the page: the line that finds the folder when its address has no final slash
    inline = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(inline) == 1 and "<base href=" in inline[0] and "<style" not in page
    for text in (page, (out / "viewer.js").read_text(), (out / "viewer.css").read_text()):
        assert not re.search(r"""(src|href)=["']https?:""", text) and "/*__" not in text and "<!--__" not in text
    assert "isEvalSupported: false" in (out / "viewer.js").read_text()
    # a Content-Security-Policy allows that one script by its hash; the skill and the guide give the hash
    allowed = "sha256-" + base64.b64encode(hashlib.sha256(inline[0].encode()).digest()).decode()
    for told in ("skills/build-paper-portal/SKILL.md", "docs/guides/locating.md"):
        assert f"'{allowed}'" in (REPO_ROOT / told).read_text(), f"{told} gives another hash than {allowed}"


def test_the_folder_is_the_same_viewer_as_paper_html(bundle):
    out, _ = bundle
    one_file = (REPO_ROOT / "portal" / "paper.html").read_text()
    assert (out / "viewer.css").read_text() in one_file
    assert (out / "viewer.js").read_text().replace("</script", "<\\/script") in one_file
    for name in ("pdf.min.js", "pdf.worker.min.js", "js-yaml.min.js"):
        assert (out / "lib" / name).read_bytes() == (REPO_ROOT / "portal" / "lib" / name).read_bytes()
    assert (out / "lib" / "paper_resolver.js").read_bytes() == (REPO_ROOT / "portal" / "paper_resolver.js").read_bytes()
    assert "bundle.js" not in one_file and "<!--__BUNDLE__-->" not in one_file


def test_data_js_holds_the_two_files_again_for_a_page_that_may_not_fetch(workspace, bundle):
    out, _ = bundle
    text = (out / "data.js").read_text()
    data = json.loads(text[len("window.DAPPER_BUNDLE_DATA = "):].rstrip().rstrip(";"))
    assert base64.b64decode(data["pdf"]) == (workspace / "sources" / "draft.pdf").read_bytes()
    assert base64.b64decode(data["dapper"]) == (workspace / "output" / "located.yaml").read_bytes()


def test_a_paper_that_is_not_openly_licensed_is_built_and_marked_not_for_public_release(workspace, bundle, tmp_path):
    out, printed = bundle  # the manuscript's workspace says sharing: local
    assert "NOT FOR PUBLIC RELEASE" in printed and "a host only they can reach" in printed
    assert '<meta name="robots" content="noindex">' in (out / "index.html").read_text()
    done = site(workspace, "--out", tmp_path / "open", "--sharing", "open")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "NOT FOR PUBLIC RELEASE" not in done.stdout and "noindex" not in (tmp_path / "open" / "index.html").read_text()
    unstated = site("--pdf", workspace / "sources" / "draft.pdf", "--dapper", workspace / "output" / "located.yaml",
                    "--out", tmp_path / "unstated")
    assert unstated.returncode == 0 and "LICENCE NOT STATED" in unstated.stdout
    assert "noindex" in (tmp_path / "unstated" / "index.html").read_text()


def test_another_pdf_than_the_one_the_records_were_placed_on_is_refused(workspace, tmp_path):
    done = site("--pdf", TYPESET, "--dapper", workspace / "output" / "located.yaml", "--out", tmp_path / "site")
    assert done.returncode == 2 and "is not the file the records were placed on" in done.stdout
    assert not (tmp_path / "site").exists()


def test_a_folder_that_holds_other_files_is_left_alone_and_an_earlier_bundle_is_replaced(workspace, tmp_path):
    taken = tmp_path / "taken"
    taken.mkdir()
    (taken / "notes.txt").write_text("mine")
    done = site(workspace, "--out", taken)
    assert done.returncode == 2 and "notes.txt" in done.stdout and held(taken) == {"notes.txt"}
    # files with the names of a bundle's are not a bundle: someone's own page is not written over
    own = tmp_path / "own"
    own.mkdir()
    (own / "index.html").write_text("<!doctype html><title>My site</title>")
    (own / "data.js").write_text("const mine = 1;")
    done = site(workspace, "--out", own)
    assert done.returncode == 2 and "does not say this tool wrote it" in done.stdout
    assert (own / "index.html").read_text() == "<!doctype html><title>My site</title>" and held(own) == {"index.html", "data.js"}
    out = tmp_path / "site"
    assert site(workspace, "--out", out).returncode == 0 and "data.js" in held(out)
    assert '<meta name="generator" content="DAPPER tools/paper_site.py">' in (out / "index.html").read_text()
    again = site(workspace, "--out", out, "--no-fallback")
    assert again.returncode == 0, again.stdout + again.stderr
    assert held(out) == (PAGE | PAPER) - {"data.js"} and "data" not in bundle_of(out)


def test_one_file_carries_the_page_the_libraries_and_the_paper(workspace, tmp_path):
    done = site(workspace, "--out", tmp_path / "one", "--one-file")
    assert done.returncode == 0, done.stdout + done.stderr
    assert held(tmp_path / "one") == {"index.html"}
    assert site(workspace, "--out", tmp_path / "one").returncode == 0, "a one-file bundle is replaced like any other"
    assert site(workspace, "--out", tmp_path / "one", "--one-file").returncode == 0 and held(tmp_path / "one") == {"index.html"}
    page = (tmp_path / "one" / "index.html").read_text()
    assert "window.DAPPER_BUNDLE = " in page and " src=" not in page.split("<body>")[0]
    assert not re.search(r"<script src=", page)
    data = json.loads(re.search(r"window\.DAPPER_BUNDLE_DATA = (\{.*?\});", page).group(1))
    assert base64.b64decode(data["pdf"]) == (workspace / "sources" / "draft.pdf").read_bytes()


def test_the_viewer_alone_is_the_page_with_no_paper_in_it(tmp_path):
    done = site("--viewer", "--out", tmp_path / "viewer")
    assert done.returncode == 0, done.stdout + done.stderr
    assert held(tmp_path / "viewer") == PAGE
    page = (tmp_path / "viewer" / "index.html").read_text()
    assert "bundle.js" not in page and "<title>DAPPER paper viewer</title>" in page and "noindex" not in page
    assert site("--viewer", "--one-file", "--out", tmp_path / "no").returncode == 2


def test_a_workspace_not_yet_placed_on_its_pdf_is_sent_to_the_locator(workspace, tmp_path):
    ws = tmp_path / "ws"
    shutil.copytree(workspace, ws)
    (ws / "output" / "located.yaml").unlink()
    done = site(ws, "--out", tmp_path / "site")
    assert done.returncode == 2 and "locate_in_pdf.py" in done.stdout and not (tmp_path / "site").exists()
    # the unplaced file can still be bundled when asked for by name: the page lists its records and marks nothing
    done = site("--pdf", ws / "sources" / "draft.pdf", "--dapper", ws / "output" / "minted.yaml", "--out", tmp_path / "site")
    assert done.returncode == 0 and "WARNING: no record of this DAPPER file is placed on a page" in done.stdout


def test_a_workspace_whose_pdf_is_missing_says_which_file_it_needs(workspace, tmp_path):
    ws = tmp_path / "ws"
    shutil.copytree(workspace, ws)
    (ws / "sources" / "draft.pdf").write_bytes(TYPESET.read_bytes())
    done = site(ws, "--out", tmp_path / "site")
    assert done.returncode == 2 and "none is the file output/located.yaml was placed on" in done.stdout


def test_the_file_the_tool_checks_is_the_one_the_viewer_shows(workspace):
    spec = importlib.util.spec_from_file_location("paper_site", SITE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    record, title = module.placed_on(yaml.safe_load((workspace / "output" / "located.yaml").read_text()))
    assert record["filename"] == "sources/draft.pdf" and title == "Gene X and insulin release"
    assert module.placed_on({}) == (None, "")


def test_the_split_script_is_valid_javascript(bundle):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    out, _ = bundle
    for name in ("viewer.js", "bundle.js", "data.js"):
        done = subprocess.run([node, "--check", str(out / name)], capture_output=True, text=True)
        assert done.returncode == 0, name + ": " + done.stderr
