#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Turn a knowledge-gap review (review/review.json) into scores, so no reviewer computes a mean by hand.

    uv run score_gap_review.py --workspace <WORKSPACE> [--review <path>]

Validates the review against the shape of assets/review.template.json, refuses one whose low scores have no
note or whose faults have no quote, and writes review/scores.json beside it. Sections are on a 0 to 100 scale:

  gap_recall   the reviewer's own gaps, each matched (2), partly (1) or missing (0) in the encoding
  gap_quality  criteria G1-G5 over the encoded gaps
  accounts     criteria A1-A10 over the encoded gaps' accounts
  paper        criteria P1-P4
  overall      the mean of the four

Faults are counted by kind, severity and cause; they do not change the sections (the criteria already reflect
them), so a reader sees both.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

GAP = ["G1", "G2", "G3", "G4", "G5"]
ACCOUNT = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]
PAPER = ["P1", "P2", "P3", "P4"]
VERDICTS = ("gap", "not_a_gap", "duplicate")
KINDS = {"commission": ("stronger", "weaker", "scope", "number", "identifier", "attribution", "link", "invented",
                        "misfiled"),
         "omission": ("gap", "answer", "result", "limit", "quantity", "link", "provenance", "premise", "anchor")}
SEVERITIES = ("critical", "major", "minor")
CAUSES = ("encoder", "instructions", "schema", "tooling")


def percent(scores: list) -> float | None:
    """Mean of the scored criteria as a percentage of the maximum; None when every one is na."""
    numbers = [s for s in scores if s != "na"]
    return round(100 * sum(numbers) / (2 * len(numbers)), 1) if numbers else None


def validate(review: dict) -> list[str]:
    problems = []

    def criteria(where: str, given, names: list[str], notes) -> None:
        if not isinstance(given, dict):
            problems.append(f"{where}: criteria must be a mapping")
            return
        for name in names:
            if name not in given:
                problems.append(f"{where}: {name} is not scored")
            elif given[name] not in (0, 1, 2, "na") or isinstance(given[name], bool):
                problems.append(f"{where}: {name} must be 0, 1, 2 or \"na\", not {given[name]!r}")
            elif given[name] in (0, 1) and not str((notes or {}).get(name) or "").strip():
                problems.append(f"{where}: {name} is {given[name]} with no note; quote the paper or name a record")
        for name in given:
            if name not in names:
                problems.append(f"{where}: unknown criterion {name}")

    for key in ("reviewer_gaps", "gaps", "faults"):
        if not isinstance(review.get(key), list):
            problems.append(f"{key} must be a list")
    if problems:
        return problems
    if not review["reviewer_gaps"]:
        problems.append("reviewer_gaps is empty: list the gaps you found before opening the encoding")
    for i, g in enumerate(review["reviewer_gaps"]):
        where = f"reviewer_gaps[{i}]"
        if not str(g.get("missing_knowledge") or "").strip():
            problems.append(f"{where}: missing_knowledge is empty")
        if g.get("match") not in (0, 1, 2) or isinstance(g.get("match"), bool):
            problems.append(f"{where}: match must be 0, 1 or 2")
        elif g["match"] < 2 and not str(g.get("note") or "").strip():
            problems.append(f"{where}: match is {g['match']} with no note")
        if g.get("match") in (1, 2) and not g.get("matched_by"):
            problems.append(f"{where}: name the encoded gap in matched_by")
    for i, g in enumerate(review["gaps"]):
        where = f"gaps[{i}] ({g.get('gap')})"
        if g.get("verdict") not in VERDICTS:
            problems.append(f"{where}: verdict must be one of {', '.join(VERDICTS)}")
        criteria(where, g.get("criteria"), GAP + ACCOUNT, g.get("notes"))
    criteria("paper_criteria", review.get("paper_criteria"), PAPER, review.get("paper_notes"))
    if not review.get("records_only_summary"):
        problems.append("records_only_summary is empty: P3 is scored from it")
    for i, f in enumerate(review["faults"]):
        where = f"faults[{i}]"
        if f.get("kind") not in KINDS:
            problems.append(f"{where}: kind must be commission or omission")
        elif f.get("type") not in KINDS[f["kind"]]:
            problems.append(f"{where}: type for a {f['kind']} must be one of {', '.join(KINDS[f['kind']])}")
        if f.get("severity") not in SEVERITIES:
            problems.append(f"{where}: severity must be one of {', '.join(SEVERITIES)}")
        if f.get("cause") not in CAUSES:
            problems.append(f"{where}: cause must be one of {', '.join(CAUSES)}")
        elif f["cause"] == "instructions" and not str(f.get("instruction") or "").strip():
            problems.append(f"{where}: cause is instructions; quote the line or say what is missing in instruction")
        if not str(f.get("quote") or "").strip():
            problems.append(f"{where}: no quote; give the paper's words with the unit id")
        if not str(f.get("what") or "").strip():
            problems.append(f"{where}: say what is wrong in what")
    return problems


def score(review: dict) -> dict:
    gaps = review["gaps"]
    per_gap = []
    for g in gaps:
        c = g["criteria"]
        per_gap.append({"gap": g.get("gap"), "verdict": g.get("verdict"),
                        "gap_quality": percent([c[n] for n in GAP]), "account": percent([c[n] for n in ACCOUNT]),
                        "would_cut": len(g.get("would_cut") or [])})
    sections = {
        "gap_recall": percent([g["match"] for g in review["reviewer_gaps"]]),
        "gap_quality": percent([g["criteria"][n] for g in gaps for n in GAP]),
        "accounts": percent([g["criteria"][n] for g in gaps for n in ACCOUNT]),
        "paper": percent([review["paper_criteria"][n] for n in PAPER]),
    }
    scored = [v for v in sections.values() if v is not None]
    faults = review["faults"]
    return {
        "sections": sections,
        "overall": round(sum(scored) / len(scored), 1) if scored else None,
        "criteria": {n: percent([g["criteria"][n] for g in gaps]) for n in GAP + ACCOUNT}
                    | {n: percent([review["paper_criteria"][n]]) for n in PAPER},
        "gaps": {"reviewer": len(review["reviewer_gaps"]), "encoded": len(gaps),
                 "not_a_gap": sum(1 for g in gaps if g.get("verdict") == "not_a_gap"),
                 "duplicate": sum(1 for g in gaps if g.get("verdict") == "duplicate")},
        "per_gap": per_gap,
        "faults": {
            "total": len(faults),
            "by_kind": {k: sum(1 for f in faults if f["kind"] == k) for k in KINDS},
            "by_severity": {s: sum(1 for f in faults if f["severity"] == s) for s in SEVERITIES},
            "by_cause": {c: sum(1 for f in faults if f["cause"] == c) for c in CAUSES},
        },
        "mechanical": review.get("mechanical") or {},
        "instruction_proposals": len(review.get("instruction_proposals") or []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--review", type=Path, help="the review file (default: <workspace>/review/review.json)")
    args = parser.parse_args()
    path = args.review or args.workspace / "review" / "review.json"
    try:
        review = json.loads(path.read_text())
    except Exception as exc:
        print(f"cannot read {path}: {exc}", file=sys.stderr)
        return 2
    problems = validate(review)
    if problems:
        print(f"{len(problems)} problem(s) in {path}:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    scores = score(review)
    (path.parent / "scores.json").write_text(json.dumps(scores, indent=2) + "\n")
    s, f = scores["sections"], scores["faults"]
    show = lambda v: "  na" if v is None else f"{v:5.1f}"
    lines = [f"Knowledge-gap review of {review.get('paper', '?')}",
             f"  overall      {show(scores['overall'])}",
             f"  gap recall   {show(s['gap_recall'])}   ({scores['gaps']['reviewer']} reviewer gap(s), "
             f"{scores['gaps']['encoded']} encoded, {scores['gaps']['not_a_gap']} not a gap, "
             f"{scores['gaps']['duplicate']} duplicate)",
             f"  gap quality  {show(s['gap_quality'])}   " + " ".join(f"{n} {show(scores['criteria'][n]).strip()}" for n in GAP),
             f"  accounts     {show(s['accounts'])}   " + " ".join(f"{n} {show(scores['criteria'][n]).strip()}" for n in ACCOUNT),
             f"  paper        {show(s['paper'])}   " + " ".join(f"{n} {show(scores['criteria'][n]).strip()}" for n in PAPER),
             f"  faults       {f['total']}: " + ", ".join(f"{v} {k}" for k, v in f["by_severity"].items())
             + "; by cause: " + ", ".join(f"{v} {k}" for k, v in f["by_cause"].items()),
             f"  mechanical   {scores['mechanical'].get('errors', '?')} error(s), "
             f"{scores['mechanical'].get('warnings', '?')} warning(s)"]
    text = "\n".join(lines) + "\n"
    (path.parent / "scorecard.txt").write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
