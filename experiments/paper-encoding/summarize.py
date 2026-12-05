#!/usr/bin/env python3
"""Tabulate the experiment: reviewed scores and mechanical metrics for every run.

    python3 experiments/paper-encoding/summarize.py            # from the DAPPER checkout

Reads runs/<run>/<review dir>/scores.json (written by score_review.py) and runs/<run>/output/metrics.json
(written by check_paper.py). Prints Markdown tables; changes nothing.
"""
from __future__ import annotations

import json
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "runs"
# (label, run, review directory)
REVIEWS = [
    ("ETS2, 0.3.0-a1 as it stood", "r1-ets2", "review-c2"),
    ("ETS2, amended schema and skill", "r2-ets2", "review-c2"),
    ("AlphaFold, 0.3.0-a1 as it stood", "r1-alphafold", "review-c2"),
    ("AlphaFold, amended schema and skill", "r2-alphafold", "review-c2"),
    ("OpenSAFELY (held out), amended", "r2-opensafely", "review-c2"),
    ("ETS2, amended: second reviewer", "r2-ets2", "review-c2b"),
    ("ETS2 baseline, checklist 1, 13 units", "r1-ets2", "review"),
    ("AlphaFold baseline, checklist 1, 13 units", "r1-alphafold", "review"),
]
TYPES = ("framing", "assertion", "method", "qualifier", "quantity", "pointer", "link")


def load(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def f(value, digits=2) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def main() -> None:
    print("## Reviewed scores (all units in the sample, declined units included)\n")
    print("| Run | units | items | recall | typed recall | S | E | Q | A | R | C | B | crit/major/minor |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    loaded = []
    for label, run, review in REVIEWS:
        s = load(RUNS / run / review / "scores.json")
        if not s:
            continue
        loaded.append((label, s))
        a, p, c = s["all_units_in_scope"], s["paper_level"], s["all_units_in_scope"]["commission"]
        print(f"| {label} | {a['units']} | {a['items']} | {f(a['recall_any'])} | {f(a['recall_typed'])} | "
              + " | ".join(f(a.get(d)) for d in "SEQAR") + f" | {f(p.get('C'))} | {f(p.get('B'))} | "
              f"{c['critical']}/{c['major']}/{c['minor']} |")
    print("\n## Typed recall by kind of content\n")
    print("| Run | " + " | ".join(TYPES) + " |")
    print("|---|" + "---|" * len(TYPES))
    for label, s in loaded:
        by = s["all_units_in_scope"].get("by_type") or {}
        print(f"| {label} | " + " | ".join(
            f"{by[t]['recall_typed']:.2f} ({by[t]['items']})" if t in by else "–" for t in TYPES) + " |")
    print("\n## Recall by unit kind (anything carried / typed)\n")
    kinds = sorted({k for _, s in loaded for k in s["by_kind"]})
    print("| Run | " + " | ".join(kinds) + " |")
    print("|---|" + "---|" * len(kinds))
    for label, s in loaded:
        print(f"| {label} | " + " | ".join(
            f"{f(s['by_kind'][k]['recall_any'])} / {f(s['by_kind'][k]['recall_typed'])}" if k in s["by_kind"] else "–"
            for k in kinds) + " |")
    print("\n## Items not in a typed place, by cause\n")
    print("| Run | schema | encoder | tooling | convention |")
    print("|---|---|---|---|---|")
    for label, s in loaded:
        by = s["all_units_in_scope"].get("untyped_by_cause") or {}
        print(f"| {label} | " + " | ".join(str(by.get(c, "–")) for c in ("schema", "encoder", "tooling", "convention")) + " |")

    print("\n## Mechanical metrics (whole encoding)\n")
    rows = [("units encoded / declined", lambda m: f"{m['coverage']['encoded']} / {m['coverage']['declined']}"),
            ("propositions", lambda m: m["propositions"]["total"]),
            ("  with about_entities or structure", lambda m: m["propositions"].get("with_about_entities", 0) + m["propositions"]["structured"]),
            ("  with typed contexts", lambda m: m["propositions"]["with_contexts"]),
            ("claims", lambda m: m["claims"]["total"]),
            ("  with assertion_strength", lambda m: m["claims"].get("with_assertion_strength", 0)),
            ("  with a typed score", lambda m: m["claims"]["with_score"]),
            ("  with a figure or table locator", lambda m: m["claims"].get("with_figure_or_table", 0)),
            ("  from a named experiment", lambda m: m["claims"].get("generated_by_a_named_experiment", "–")),
            ("  in more than one account", lambda m: m["claims"]["in_more_than_one_account"]),
            ("evidence items", lambda m: m["evidence"]["total"]),
            ("  using a Claim of another unit", lambda m: m["evidence"]["source_claims_from_another_unit"]),
            ("text pointers on paragraphs", lambda m: (m.get("paragraphs") or {}).get("pointers", 0)),
            ("paragraphs describing an Activity or figure", lambda m: (m.get("paragraphs") or {}).get("describing", 0))]
    runs = [r for r in ("r1-ets2", "r2-ets2", "r1-alphafold", "r2-alphafold", "r2-opensafely")
            if (RUNS / r / "output" / "metrics.json").exists()]
    metrics = {r: load(RUNS / r / "output" / "metrics.json") for r in runs}
    print("| | " + " | ".join(runs) + " |")
    print("|---|" + "---|" * len(runs))
    for label, get in rows:
        cells = []
        for r in runs:
            try:
                cells.append(str(get(metrics[r])))
            except (KeyError, TypeError):
                cells.append("–")
        print(f"| {label} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
