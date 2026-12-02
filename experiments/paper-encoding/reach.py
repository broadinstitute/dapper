#!/usr/bin/env python3
"""Can the abstract's claims be followed to results? A mechanical count over an encoding's minted document.

    uv run --with pyyaml python experiments/paper-encoding/reach.py runs/r2-ets2 [abs-01 ...]

For each Claim in the abstract's account: does it, or any Claim reachable from it through
has_evidence -> source_claims, come from a named experiment and carry a typed score?
"""
import sys
from pathlib import Path

import yaml

run = Path(__file__).resolve().parent / sys.argv[1]
units = set(sys.argv[2:]) or {"abs-01"}
doc = yaml.safe_load((run / "output" / "minted.yaml").read_text())
claims = {c["id"]: c for c in doc["claims"]}
evidence = {e["id"]: e for e in doc.get("evidence_items") or []}
authoring = next(a["id"] for a in doc["activities"] if a.get("activity_type") == "publication_authoring")
accounts = {p["scientific_account"] for p in doc["paragraphs"] if str(p.get("location", "")).split(":")[0] in units}
start = [c for a in doc["scientific_accounts"] if a["id"] in accounts for c in a["component_claims"]]


def reachable(cid):
    seen, todo = set(), [cid]
    while todo:
        x = todo.pop()
        if x in seen or x not in claims:
            continue
        seen.add(x)
        for e in claims[x].get("has_evidence") or []:
            todo.extend(evidence.get(e, {}).get("source_claims") or [])
    return seen


def grounded(cid):
    c = claims[cid]
    return c.get("was_generated_by") != authoring, bool(c.get("has_score"))


rows = []
for cid in start:
    reach = reachable(cid)
    exp = any(grounded(x)[0] for x in reach)
    num = any(grounded(x)[1] for x in reach)
    rows.append((exp, num, len(reach) - 1, bool(claims[cid].get("has_evidence"))))
n = len(rows)
print(f"{sys.argv[1]} {sorted(units)}: {n} claims; with any evidence {sum(r[3] for r in rows)}; "
      f"reach an experiment {sum(r[0] for r in rows)}; reach a number {sum(r[1] for r in rows)}; "
      f"reach both {sum(r[0] and r[1] for r in rows)}; link to another claim {sum(r[2] > 0 for r in rows)}")
