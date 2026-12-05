#!/usr/bin/env python3
"""Check one labeller's output against the codebook and its chunk.

    python3 experiments/paper-encoding/taxonomy/check_labels.py <chunk name> <labels.jsonl>

Every sentence of every paragraph in the chunk must have exactly one line, every paragraph one gist line, and
every code must be one the codebook defines. Prints what is wrong and exits 1, or prints "ok".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FN = {"BACKGROUND", "GAP", "AIM", "HYPOTHESIS", "METHOD", "RESULT", "INTERPRETATION", "COMPARISON", "LIMITATION",
      "OUTLOOK", "DISPLAY", "DEFINITION", "NAVIGATION", "AVAILABILITY", "ADMIN", "OTHER"}
GRADED = {"BACKGROUND", "HYPOTHESIS", "RESULT", "INTERPRETATION", "COMPARISON", "LIMITATION", "OUTLOOK"}
REL = {"EVIDENCE_FOR", "CONCLUDES", "ELABORATES", "CONTRASTS", "RESPONDS_TO", "RESULT_OF", "NEXT", "RESTATES", "NONE"}
XPAR = {"USES", "RESTATES", "NONE"}


def check(chunk: str, path: Path) -> list[str]:
    key = json.loads((HERE / "labelling" / "key.json").read_text())
    ids = json.loads((HERE / "labelling" / "chunks.json").read_text())[chunk]
    want = {f"{p}/s{n:02d}" for p in ids for n in range(1, key[p]["n_sentences"] + 1)}
    problems, seen, gists = [], set(), set()
    for i, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"line {i}: not JSON ({exc})")
            continue
        if "pid" in row and "sid" not in row:
            if row["pid"] not in ids:
                problems.append(f"line {i}: {row['pid']} is not a paragraph of this chunk")
            if not str(row.get("gist", "")).strip() or len(str(row["gist"]).split()) > 15:
                problems.append(f"line {i}: gist must be 1 to 15 words")
            gists.add(row["pid"])
            continue
        sid = row.get("sid")
        if sid not in want:
            problems.append(f"line {i}: {sid!r} is not a sentence of this chunk")
            continue
        if sid in seen:
            problems.append(f"line {i}: {sid} labelled twice")
        seen.add(sid)
        n = int(sid.rsplit("/s", 1)[1])
        fn = row.get("fn")
        if not isinstance(fn, list) or not 1 <= len(fn) <= 3 or set(fn) - FN or len(set(fn)) != len(fn):
            problems.append(f"{sid}: fn must be 1 to 3 distinct codes from the codebook, got {fn!r}")
            continue
        expected = {"A", "S", "P"} if fn[0] in GRADED else {"-"}
        if row.get("strength") not in expected:
            problems.append(f"{sid}: strength must be one of {sorted(expected)} when the first code is {fn[0]}")
        rel, to = row.get("rel"), row.get("to")
        if rel not in REL:
            problems.append(f"{sid}: rel {rel!r} is not in the codebook")
        elif not isinstance(to, list) or any(not isinstance(t, int) or not 1 <= t < n for t in to):
            problems.append(f"{sid}: `to` must list earlier sentence numbers of the same paragraph")
        elif (rel == "NONE") != (not to):
            problems.append(f"{sid}: `to` is empty exactly when rel is NONE")
        if row.get("xpar") not in XPAR:
            problems.append(f"{sid}: xpar {row.get('xpar')!r} is not in the codebook")
        if fn[0] == "OTHER" and not str(row.get("note", "")).strip():
            problems.append(f"{sid}: OTHER needs a note saying what the sentence does")
    problems += [f"{sid}: no label" for sid in sorted(want - seen)]
    problems += [f"{pid}: no gist" for pid in ids if pid not in gists]
    return problems


if __name__ == "__main__":
    found = check(sys.argv[1], Path(sys.argv[2]))
    print("\n".join(found[:60]) if found else "ok")
    if len(found) > 60:
        print(f"... and {len(found) - 60} more")
    sys.exit(1 if found else 0)
