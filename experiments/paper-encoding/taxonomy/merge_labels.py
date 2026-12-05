#!/usr/bin/env python3
"""Join the labellers' output to the corpus.

    python3 experiments/paper-encoding/taxonomy/merge_labels.py

Reads paragraphs.jsonl, labelling/key.json and labels/<chunk>.jsonl. Writes

    paragraphs.labelled.jsonl   one line per paragraph: the corpus line plus `gist`, and on each sentence
                                `fn`, `strength`, `rel`, `to`, `xpar`, `note`
    sentences.jsonl             the same, flattened to one line per sentence
    agreement.pairs.jsonl       for the doubly labelled sample: both labellers' labels side by side

Every chunk is checked with check_labels.py first; a chunk that fails is an error, not a warning.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from check_labels import check

HERE = Path(__file__).resolve().parent


def read(chunk: str) -> tuple[dict, dict]:
    path = HERE / "labels" / f"{chunk}.jsonl"
    problems = check(chunk, path)
    if problems:
        sys.exit(f"{chunk}: {len(problems)} problem(s), first: {problems[0]}")
    sentences, gists = {}, {}
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            if "sid" in row:
                sentences[row["sid"]] = row
            else:
                gists[row["pid"]] = row["gist"]
    return sentences, gists


def main() -> None:
    key = json.loads((HERE / "labelling" / "key.json").read_text())
    chunks = json.loads((HERE / "labelling" / "chunks.json").read_text())
    opaque_of = {v["pid"]: k for k, v in key.items()}
    labels, gists = {}, {}
    second, second_gists = {}, {}
    for chunk in chunks:
        s, g = read(chunk)
        if chunk.startswith("agreement"):  # the independent second labelling of the sample
            second.update(s)
            second_gists.update(g)
        else:
            labels.update(s)
            gists.update(g)

    fields = ("fn", "strength", "rel", "to", "xpar", "note")
    n = 0
    with (HERE / "paragraphs.labelled.jsonl").open("w") as out_p, (HERE / "sentences.jsonl").open("w") as out_s, \
            (HERE / "agreement.pairs.jsonl").open("w") as out_a:
        for line in (HERE / "paragraphs.jsonl").open():
            p = json.loads(line)
            opaque = opaque_of[p["pid"]]
            p["labelling_id"] = opaque
            p["gist"] = gists[opaque]
            for s in p["sentences"]:
                row = labels[f"{opaque}/s{s['n']:02d}"]
                s.update({f: row.get(f, "") for f in fields})
                flat = {"sid": s["sid"], "pid": p["pid"], "paper": p["paper"], "kind": p["kind"], "section": p["section"],
                        "order": p["order"], "n": s["n"], "of": p["n_sentences"], "text": s["text"],
                        **{f: s[f] for f in fields}, "pointers": s["pointers"]}
                out_s.write(json.dumps(flat, ensure_ascii=False) + "\n")
                other = second.get(f"{opaque}/s{s['n']:02d}")
                if other:
                    out_a.write(json.dumps({"sid": s["sid"], "kind": p["kind"], "text": s["text"],
                                            "a": {f: s[f] for f in fields}, "b": {f: other.get(f, "") for f in fields}},
                                           ensure_ascii=False) + "\n")
                n += 1
            if opaque in second_gists:
                p["gist_second_labeller"] = second_gists[opaque]
            out_p.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"{n} sentences labelled; {len(second)} labelled twice")


if __name__ == "__main__":
    main()
