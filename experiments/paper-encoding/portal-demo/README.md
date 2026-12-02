# Demo for the paper viewer

`ets2.dapper.yaml` is a DAPPER document for Stankey et al., *Nature* 630, 447 (2024), with every paragraph and
span located in the paper's PDF. It is an upgrade of earlier output by script, not a fresh encoding
(`build_demo.py` says what was changed).

To see it:

1. Fetch the PDF (47 MB; not kept in the repository). The DAPPER file records this command:

       curl -fsSL -o s41586-024-07501-1.pdf https://www.nature.com/articles/s41586-024-07501-1.pdf

2. Open `portal/paper.html` in a browser, then open the PDF and `ets2.dapper.yaml` in it.

To rebuild it:

    uv run experiments/paper-encoding/portal-demo/build_demo.py
    uv run tools/locate_in_pdf.py experiments/paper-encoding/portal-demo/ets2.unlocated.yaml s41586-024-07501-1.pdf \
        --out experiments/paper-encoding/portal-demo/ets2.dapper.yaml --url https://www.nature.com/articles/s41586-024-07501-1.pdf
    uv run tools/locate_in_pdf.py --verify experiments/paper-encoding/portal-demo/ets2.dapper.yaml s41586-024-07501-1.pdf

Contents: 24 accounts (4 premise, 13 report, 3 appraisal, 2 procedure, 2 display), 450 claims, questions and
steps, of which 440 are located on the page. `build_demo.py` reads `../runs/`, which is git-ignored.
