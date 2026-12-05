#!/usr/bin/env python3
"""Write what a labeller reads: each paper as numbered paragraphs and sentences, with nothing that names a
section or a unit kind, and the split of each paper into labelling chunks.

    python3 experiments/paper-encoding/taxonomy/build_label_inputs.py

Paragraph ids are opaque (`ets2/p017`, by reading order) so a label cannot be read off the id. `labelling/
key.json` maps them back. Also draws the agreement sample: about 15% of paragraphs, stratified by paper and
unit kind, with a fixed seed.
"""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "labelling"
CHUNK = 150  # sentences per labeller, about
# Paragraphs whose sentences were split again after the first labelling pass: this paper sets reference numbers
# after the full stop ("worldwide.1 There is"), which the first splitter read as one sentence. They are labelled
# as chunks of their own, by labellers who had not seen them, and the first pass's labels for them are set aside.
RESPLIT = ["opensafely/abs-01", "opensafely/main-01", "opensafely/main-02", "opensafely/main-07", "opensafely/main-08",
           "opensafely/main-09", "opensafely/main-10", "opensafely/main-20", "opensafely/methods-04",
           "opensafely/methods-05", "opensafely/methods-13", "opensafely/methods-15", "opensafely/methods-18"]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    paras = [json.loads(line) for line in (HERE / "paragraphs.jsonl").open()]
    by_paper = defaultdict(list)
    for p in paras:
        by_paper[p["paper"]].append(p)
    key, chunks, strata, added = {}, {}, defaultdict(list), []
    for paper, items in by_paper.items():
        items.sort(key=lambda p: p["order"])
        lines = [f"# {items[0]['title']} ({items[0]['journal']} {items[0]['year']})", ""]
        first = [p for p in items if not p.get("added_from_xml")]  # the back matter added later is its own chunk
        n_chunks = max(1, round(sum(p["n_sentences"] for p in first) / CHUNK))
        per = sum(p["n_sentences"] for p in first) / n_chunks
        running, current = 0, 1
        for i, p in enumerate(items, 1):
            opaque = f"{paper}/p{i:03d}"
            key[opaque] = {"pid": p["pid"], "n_sentences": p["n_sentences"]}
            lines.append(f"## {opaque}")
            lines += [f"s{s['n']:02d}\t{s['text']}" for s in p["sentences"]]
            lines.append("")
            if p.get("added_from_xml"):
                added.append(opaque)
                continue
            strata[(paper, p["kind"])].append(opaque)
            if running >= per * current and current < n_chunks:
                current += 1
            chunks.setdefault(f"{paper}-{current}", []).append(opaque)
            running += p["n_sentences"]
        (OUT / f"{paper}.txt").write_text("\n".join(lines))
    rng = random.Random(20261202)
    sample = []
    for stratum in sorted(strata):
        ids = strata[stratum]
        sample += rng.sample(ids, max(1, round(len(ids) * 0.15)))
    resplit = {opaque for opaque, v in key.items() if v["pid"] in RESPLIT}
    for name in list(chunks):
        chunks[name] = [i for i in chunks[name] if i not in resplit]
    chunks["opensafely-resplit"] = sorted(resplit)
    chunks["agreement"] = sorted(i for i in sample if i not in resplit)
    chunks["agreement-resplit"] = sorted(i for i in sample if i in resplit)
    # Back matter read from the XML after the first pass (acknowledgements, contributions, availability).
    chunks["backmatter"] = added
    chunks["agreement-backmatter"] = sorted(random.Random(20261203).sample(added, max(1, round(len(added) * 0.15))))
    (OUT / "key.json").write_text(json.dumps(key, indent=1))
    (OUT / "chunks.json").write_text(json.dumps(chunks, indent=1))
    for name, ids in chunks.items():
        print(f"{name}: {len(ids)} paragraphs, {sum(key[i]['n_sentences'] for i in ids)} sentences, {ids[0]} .. {ids[-1]}")


if __name__ == "__main__":
    main()
