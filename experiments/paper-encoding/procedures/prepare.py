#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Lay out a workspace for encoding ONE methods paragraph as a PROCEDURE account.

    uv run experiments/paper-encoding/procedures/prepare.py

Reads the prepared papers under ../runs/<run>/paper/ and writes, for each trial paragraph and each of two
independent encoders, ../runs/proc-<paper>-<unit>-<a|b>/ with

    paragraph.txt   the paragraph, exactly as in the paper
    starter.yaml    records the encoder does not write: the publication, the encoding activity, the Paragraph
                    with its text and the pointers the paper's markup gives, the references it cites, and one
                    stub Activity per other methods heading of the paper, so that "as described" has
                    something to name
    available.md    the draft ids the encoder may reference, with what each is

The encoder writes encoding.yaml beside them; finish.py merges, mints, lints and looks up every identifier.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "runs"
TRIAL = [("ets2", "r2-ets2", "methods-35"), ("ets2", "r2-ets2", "methods-19"), ("opensafely", "r2-opensafely", "methods-14")]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def main() -> None:
    for paper, run, unit_id in TRIAL:
        source = RUNS / run / "paper"
        units = json.loads((source / "units.json").read_text())
        fixed = yaml.safe_load((source / "fixed_records.yaml").read_text())
        by_id = {r["id"]: (group, r) for group, rows in fixed.items() if isinstance(rows, list)
                 for r in rows if isinstance(r, dict) and "id" in r}
        unit = next(u for u in units if u["id"] == unit_id)
        heading = unit["section"].split(" > ", 1)[1]
        publication = dict(by_id["urn:paper:publication"][1])
        starter: dict = {"publications": [publication], "files": [], "activities": [], "paragraphs": []}
        starter["activities"].append({
            "id": "urn:paper:activity-encoding", "name": f"Trial encoding of one methods paragraph of {publication['name']}",
            "activity_type": "literature_extraction",
            "description": "One methods paragraph recorded as a PROCEDURE account with structured steps."})
        available = [f"# Draft ids you may reference in encoding.yaml ({paper} {unit_id})", "",
                     "`urn:paper:paragraph` is the Paragraph (do not redefine it). "
                     "`urn:paper:activity-encoding` is your own encoding run (do not describe it).", "",
                     "## Other procedures of this paper (stubs: a name only, not encoded here)", ""]
        seen = set()
        for u in units:
            if u["kind"] != "methods":
                continue
            other = u["section"].split(" > ", 1)[1]
            if other == heading or other in seen or other in ("Reporting summary", "Data presentation", "Statistical methodology"):
                continue
            seen.add(other)
            sid = f"urn:method:{slug(other)}"
            starter["activities"].append({"id": sid, "name": other.split(" > ")[-1],
                                          "description": f"Stub: the procedure this paper describes under the methods heading '{other}'. Not encoded in this trial."})
            available.append(f"- `{sid}`: the paper's methods section \"{other}\"")
        pointers = []
        cited = []
        for p in unit["pointers"]:
            pointers.append({k: p[k] for k in ("pointer_kind", "target", "locator", "start", "end", "exact_text") if p.get(k) is not None})
            target = p.get("target")
            if target in by_id and target not in cited:
                cited.append(target)
        if cited:
            available += ["", "## Works and items this paragraph points at", ""]
        for target in cited:
            group, record = by_id[target]
            starter.setdefault(group, []).append(dict(record))
            available.append(f"- `{target}`: {record.get('citation') or record.get('description') or record.get('name')}")
        starter["paragraphs"].append({
            "id": "urn:paper:paragraph", "text": unit["text"], "publication": "urn:paper:publication",
            "location": f"{unit_id}: {unit['section']}", "language": "en", "pointers": pointers})
        starter["used_edges"] = [{"subject": "urn:paper:activity-encoding", "predicate": "prov:used", "object": "urn:paper:publication"}]
        starter = {k: v for k, v in starter.items() if v}
        for who in "ab":
            out = RUNS / f"proc-{paper}-{unit_id}-{who}"
            out.mkdir(parents=True, exist_ok=True)
            (out / "paragraph.txt").write_text(unit["text"] + "\n")
            (out / "starter.yaml").write_text(yaml.safe_dump(starter, sort_keys=False, allow_unicode=True, width=200))
            (out / "available.md").write_text("\n".join(available) + "\n")
            (out / "meta.json").write_text(json.dumps({"paper": paper, "unit": unit_id, "heading": heading, "encoder": who}))
        print(f"{paper} {unit_id}: {len(unit['text'])} characters, {len(seen)} stub procedures, {len(cited)} cited items")


if __name__ == "__main__":
    main()
