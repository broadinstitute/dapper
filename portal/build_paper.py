#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build the paper viewer: one self-contained paper.html.

    uv run portal/build_paper.py
    uv run portal/build_paper.py --check   # fail if paper.html is stale

The viewer shows a paper's PDF beside the DAPPER records made from it and highlights, on the page, where each
account, claim, framing and step was read. Like the provenance portal it inlines everything it needs (PDF.js and
its worker, js-yaml, the resolver), so it works off disk and behind any static host. It embeds no data: the
PDF and the DAPPER file are opened in the page, or named in the address (`?pdf=<url>&dapper=<url>`).

Sources: paper_template.html (the page), paper_resolver.js (DAPPER document -> what to draw; also run under
Node by tests/paper.test.cjs), lib/pdf.min.js and lib/pdf.worker.min.js (PDF.js 3.11.174, Apache-2.0, licence
in lib/pdfjs-LICENSE.txt), lib/js-yaml.min.js.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "paper.html"
PARTS = {"/*__PDFJS__*/": HERE / "lib" / "pdf.min.js", "/*__PDFWORKER__*/": HERE / "lib" / "pdf.worker.min.js",
         "/*__JSYAML__*/": HERE / "lib" / "js-yaml.min.js", "/*__RESOLVER__*/": HERE / "paper_resolver.js"}


def build() -> str:
    page = (HERE / "paper_template.html").read_text()
    for marker, path in PARTS.items():
        assert page.count(marker) == 1, marker
        # A literal </script> inside inlined code would end the element; <\/script is the same JavaScript.
        page = page.replace(marker, path.read_text().replace("</script", "<\\/script"))
    return page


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
