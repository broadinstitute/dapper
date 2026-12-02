#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Compare two independent encodings of one methods paragraph, by what they chose and nothing else.

    uv run experiments/paper-encoding/procedures/compare.py <workspace a> <workspace b>

Reads each workspace's encoding.yaml and resolved.json. Reports, for techniques, entities, entity-with-role
pairs, setting kinds and quantities, how many each encoder has, how many they share and the Jaccard index,
with the labels of what only one of them chose.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml


def facts(ws: Path) -> tuple[dict[str, set], dict]:
    enc = yaml.safe_load((ws / "encoding.yaml").read_text())
    labels = json.loads((ws / "resolved.json").read_text()) if (ws / "resolved.json").exists() else {}
    out = {k: set() for k in ("technique", "entity", "entity_with_role", "setting_kind", "quantity", "runs_other_procedure")}
    n_steps = 0
    for a in enc.get("activities") or []:
        if a.get("technique"):
            out["technique"].add(a["technique"])
        for s in a.get("steps") or []:
            n_steps += 1
            if s.get("technique"):
                out["technique"].add(s["technique"])
            if s.get("has_part"):
                out["runs_other_procedure"].add(s["has_part"])
            for p in s.get("participants") or []:
                if p.get("entity"):
                    out["entity"].add(p["entity"])
                    out["entity_with_role"].add((p["entity"], p.get("role") or "-"))
                q = p.get("has_quantitative_value") or {}
                if q:
                    out["quantity"].add((p.get("entity") or p.get("entity_label"), q.get("has_numeric_value"), q.get("has_unit") or q.get("unit_label")))
            for t in s.get("attributes") or []:
                kind = t.get("has_attribute_type") or t.get("setting")
                out["setting_kind"].add(kind)
                q = t.get("has_quantitative_value") or {}
                if q:
                    out["quantity"].add((kind, q.get("has_numeric_value"), q.get("has_unit") or q.get("unit_label")))
    return out, {"labels": labels, "steps": n_steps, "activities": len(enc.get("activities") or [])}


def main() -> None:
    a_ws, b_ws = Path(sys.argv[1]), Path(sys.argv[2])
    (a, am), (b, bm) = facts(a_ws), facts(b_ws)
    labels = {**am["labels"], **bm["labels"]}
    name = lambda x: f"{x} ({labels[x].get('label')})" if isinstance(x, str) and x in labels else str(x)
    result = {"a": a_ws.name, "b": b_ws.name, "steps": [am["steps"], bm["steps"]], "activities": [am["activities"], bm["activities"]]}
    for key in a:
        both, either = a[key] & b[key], a[key] | b[key]
        result[key] = {"a": len(a[key]), "b": len(b[key]), "shared": len(both),
                       "jaccard": round(len(both) / len(either), 2) if either else None,
                       "shared_items": sorted(name(x) if not isinstance(x, tuple) else " / ".join(name(y) for y in x) for x in both),
                       "only_a": sorted(name(x) if not isinstance(x, tuple) else " / ".join(name(y) for y in x) for x in a[key] - b[key]),
                       "only_b": sorted(name(x) if not isinstance(x, tuple) else " / ".join(name(y) for y in x) for x in b[key] - a[key])}
    # The same comparison on the looked-up labels, lower-cased: two encoders who chose the same concept from two
    # ontologies ("sequence trimming" in OBI and in EDAM) agree here and not above.
    label = lambda x: (labels.get(x, {}).get("label") or x).lower() if isinstance(x, str) else str(x)
    for key in ("technique", "entity", "setting_kind"):
        la, lb = {label(x) for x in a[key]}, {label(x) for x in b[key]}
        result[key]["by_label"] = {"shared": len(la & lb), "either": len(la | lb),
                                   "jaccard": round(len(la & lb) / len(la | lb), 2) if la | lb else None}
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
