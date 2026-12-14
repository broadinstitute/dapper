#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build the paper viewer: one self-contained paper.html.

    uv run portal/build_paper.py
    uv run portal/build_paper.py --check   # fail if paper.html is stale

The viewer shows a paper's PDF beside the DAPPER records made from it and highlights, on the page, where each
account, claim, framing and step was read. paper.html inlines everything it needs (PDF.js and its worker,
js-yaml, the resolver), so it is one file that works off disk and behind any static host; that is also why it is
1.5 MB of mostly minified library and reads badly. It embeds no data: the PDF and the DAPPER file are opened in
the page, or named in the address (`?pdf=<url>&dapper=<url>`).

The same page can be written as ordinary files (`site()`): a short index.html, viewer.css, viewer.js and the
libraries under lib/. tools/paper_site.py does that, alone or with one paper's PDF and DAPPER file beside the
page, which then opens them itself.

Sources: paper_template.html (the page), paper_resolver.js (DAPPER document -> what to draw; also run under
Node by tests/paper.test.cjs), lib/pdf.min.js and lib/pdf.worker.min.js (PDF.js 3.11.174, Apache-2.0, licence
in lib/pdfjs-LICENSE.txt), lib/js-yaml.min.js.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "paper.html"
PARTS = {"/*__PDFJS__*/": HERE / "lib" / "pdf.min.js", "/*__PDFWORKER__*/": HERE / "lib" / "pdf.worker.min.js",
         "/*__JSYAML__*/": HERE / "lib" / "js-yaml.min.js", "/*__RESOLVER__*/": HERE / "paper_resolver.js"}
BUNDLE = "<!--__BUNDLE__-->\n"  # where a page with a paper beside it (or in it) is told so
WORKER = '<script type="text/plain" id="pdf-worker">/*__PDFWORKER__*/</script>\n'
# A folder served without the "/" at the end of its address (/papers/x showing /papers/x/index.html) would look
# for its files one folder up. This one line, the only script in the page itself, points them back.
BASE = ("<script>if(!/(\\/|\\.html?)$/i.test(location.pathname))"
        "document.write('<base href=\"'+location.pathname+'/\">')</script>\n")


def inline(code: str) -> str:
    """A literal </script> inside inlined code would end the element; <\\/script is the same JavaScript."""
    return code.replace("</script", "<\\/script")


def template() -> str:
    page = (HERE / "paper_template.html").read_text()
    for marker in (*PARTS, BUNDLE, WORKER):
        assert page.count(marker) == 1, marker
    return page


def build(bundle: str = "") -> str:
    """The page as one file. `bundle` is the script that names a paper carried in the page (tools/paper_site.py)."""
    page = template().replace(BUNDLE, f"<script>{inline(bundle)}</script>\n" if bundle else "")
    for marker, path in PARTS.items():
        page = page.replace(marker, inline(path.read_text()))
    return page


def site(bundle: bool = False) -> dict[str, str]:
    """The page as ordinary files, by the path each is served at: index.html, viewer.css, viewer.js and lib/.

    With `bundle`, index.html also loads bundle.js, which the caller writes: it names the paper beside the page.
    """
    page = template()
    style = re.search(r"<style>\n(.*?)</style>\n", page, re.S)
    app = re.search(r"<script>\n('use strict';\n.*?)</script>\n</body>", page, re.S)
    assert style and app and page.count("<style>") == 1, "paper_template.html: one <style>, and the app script last"
    page = page.replace(app.group(0), '<script src="viewer.js"></script>\n</body>')
    page = page.replace(style.group(0), BASE + '<link rel="stylesheet" href="viewer.css">\n')
    page = page.replace(WORKER, "")
    page = page.replace(BUNDLE, '<script src="bundle.js"></script>\n' if bundle else "")
    files = {"viewer.css": style.group(1), "viewer.js": app.group(1), "lib/pdfjs-LICENSE.txt":
             (HERE / "lib" / "pdfjs-LICENSE.txt").read_text()}
    for marker, path in PARTS.items():
        served = "lib/" + path.name
        files[served] = path.read_text()
        if marker != "/*__PDFWORKER__*/":  # the worker is started from its file, not loaded by the page
            page = page.replace(f"<script>{marker}</script>", f'<script src="{served}"></script>')
    assert "/*__" not in page, "a marker of paper_template.html was not replaced"
    return {"index.html": page, **files}


def main() -> int:
    page = build()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != page:
            print("portal/paper.html is stale; run `uv run portal/build_paper.py`")
            return 1
        print("paper.html is up to date")
        return 0
    OUT.write_text(page)
    print(f"wrote {OUT} ({len(page) // 1024} KB, self-contained)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
