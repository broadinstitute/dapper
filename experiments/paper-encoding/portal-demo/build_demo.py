#!/usr/bin/env -S uv run --script
# /// script
# dependencies = ["pyyaml"]
# ///
"""Assemble a demo DAPPER document for the paper viewer from encodings that already exist.

    uv run experiments/paper-encoding/portal-demo/build_demo.py

This is an upgrade of old output, not a fresh encoding. It takes the round-2 ETS2 encoding
(runs/r2-ets2/output/minted.yaml, made before accounts had kinds) and

  * gives each abstract and body account the kind its paragraph was typed as in the taxonomy study
    (PREMISE, REPORT or APPRAISAL; taxonomy/paragraph-types.jsonl);
  * turns the two figure-legend accounts into DISPLAY accounts of their figure. Their own claims about what
    bars and symbols mean are dropped (a legend's panels have no structure yet); a legend keeps only the spans
    that restate a claim another account holds;
  * drops the three methods accounts, which were written as one claim per sentence, and adds the two methods
    paragraphs that were encoded as PROCEDURE accounts with structured steps in the trial
    (runs/proc-ets2-methods-35-a, runs/proc-ets2-methods-19-a), pointing "sequenced as described" at the
    encoded RNA-seq procedure;
  * removes records nothing refers to any more, and mints.

Writes ets2.unlocated.yaml here. `tools/locate_in_pdf.py` then adds the places in the PDF.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent.parent
LOAD = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def main() -> None:
    doc = yaml.load((ROOT / "runs/r2-ets2/output/minted.yaml").open(), Loader=LOAD)
    types = {}
    for line in (ROOT / "taxonomy/paragraph-types.jsonl").open():
        row = json.loads(line)
        if row["paper"] == "ets2":
            types[row["pid"].split("/", 1)[1]] = row["type"]
    accounts = {a["id"]: a for a in doc["scientific_accounts"]}
    keep_paragraphs, dropped = [], []
    for p in doc["paragraphs"]:
        unit = str(p.get("location", "")).split(":")[0]
        account = accounts[p["scientific_account"]]
        if unit.startswith("methods"):
            dropped.append(account["id"])
            continue
        if unit.startswith(("fig", "ext", "table")):
            account.pop("component_claims", None); account.pop("conclusion_claims", None)
            account.pop("context", None); account.pop("framing", None)
            account["account_kind"] = "DISPLAY"
            account["describes"] = [d for d in p.pop("describes", [])]
        else:
            kind = types.get(unit)
            account["account_kind"] = kind if kind in ("PREMISE", "REPORT", "APPRAISAL") else "REPORT"
        keep_paragraphs.append(p)
    doc["paragraphs"] = keep_paragraphs
    doc["scientific_accounts"] = [a for a in doc["scientific_accounts"] if a["id"] not in dropped]
    # A legend's paragraph keeps only the spans that restate a claim some account still holds. The claims that
    # were the legend's own (what bars and symbols mean) now belong to no account and are not shown as if they did.
    held = {c for a in doc["scientific_accounts"] for c in a.get("component_claims") or []}
    for p in doc["paragraphs"]:
        if accounts[p["scientific_account"]].get("account_kind") == "DISPLAY":
            p["citations"] = [c for c in p.get("citations") or [] if c["target_id"] in held]
            if not p["citations"]:
                del p["citations"]
    collection = doc["account_collections"][0]
    collection["members"] = [m for m in collection["members"] if m not in dropped]

    # the two trial procedures
    for ws in ("proc-ets2-methods-35-a", "proc-ets2-methods-19-a"):
        extra = yaml.load((ROOT / "runs" / ws / "minted.yaml").open(), Loader=LOAD)
        for group, rows in extra.items():
            if not isinstance(rows, list):
                continue
            have = {json.dumps(r, sort_keys=True) for r in doc.get(group) or []} if group.endswith("_edges") else \
                   {r.get("id") for r in doc.get(group) or []}
            for r in rows:
                key = json.dumps(r, sort_keys=True) if group.endswith("_edges") else r.get("id")
                if key not in have:
                    doc.setdefault(group, []).append(r)
                    have.add(key)
        collection["members"] += [a["id"] for a in extra["scientific_accounts"]]
        doc.setdefault("prefixes", {}).update(extra.get("prefixes") or {})
    # "sequenced as described" names the RNA-seq procedure, which is now encoded: use it in place of its stub
    real = next(a for a in doc["activities"] if a.get("name") == "RNA-seq analysis" and a.get("steps"))
    stub = next((a for a in doc["activities"] if a.get("name") == "RNA-seq analysis" and not a.get("steps")), None)
    if stub:
        doc["activities"] = [a for a in doc["activities"] if a["id"] != stub["id"]]
        doc = json.loads(json.dumps(doc).replace(json.dumps(stub["id"]), json.dumps(real["id"])))
        collection = doc["account_collections"][0]
    collection["n_members"] = len(collection["members"])
    collection["description"] = (
        "Demo for the paper viewer. The abstract, the 19 body paragraphs and two figure legends come from the "
        "round-2 encoding, upgraded by script; two methods paragraphs come from the structured-procedure trial. "
        "The other methods paragraphs, legends and the back matter are not encoded.")

    # a document declares only the prefixes the schema does not
    model = set(yaml.safe_load((REPO / "schema/core.yaml").read_text())["prefixes"])
    doc["prefixes"] = {k: v for k, v in (doc.get("prefixes") or {}).items() if k not in model}

    # drop records nothing refers to any more
    nodes = {r["id"]: (g, r) for g, rows in doc.items() if isinstance(rows, list) and not g.endswith("_edges")
             for r in rows if isinstance(r, dict) and "id" in r}

    def refs(value):
        if isinstance(value, str):
            if value in nodes:
                yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from refs(v)
        elif isinstance(value, list):
            for v in value:
                yield from refs(v)
    reach = {c["id"] for c in doc["account_collections"]} | {p["id"] for p in doc["paragraphs"]}
    frontier = list(reach)
    edges = [e for g, rows in doc.items() if g.endswith("_edges") for e in rows]
    while frontier:
        nid = frontier.pop()
        targets = set(refs({k: v for k, v in nodes[nid][1].items() if k != "id"}))
        targets |= {e["object"] for e in edges if e.get("subject") == nid and e.get("object") in nodes}
        for t in targets - reach:
            reach.add(t)
            frontier.append(t)
    before = len(nodes)
    for g in list(doc):
        if isinstance(doc[g], list) and not g.endswith("_edges"):
            doc[g] = [r for r in doc[g] if not isinstance(r, dict) or r.get("id") in reach]
        elif g.endswith("_edges"):
            doc[g] = [e for e in doc[g] if e.get("subject") in reach and (e.get("object") in reach or e.get("object") not in nodes)]
    doc = {g: v for g, v in doc.items() if v or not isinstance(v, list)}
    out = HERE / "ets2.unlocated.yaml"
    out.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=200))
    r = subprocess.run(["uv", "run", str(REPO / "identity/dapper_identity.py"), "assign", str(out)], capture_output=True, text=True)
    print((r.stdout or r.stderr).strip().splitlines()[-1])
    final = yaml.load(out.open(), Loader=LOAD)
    kinds = {}
    for a in final["scientific_accounts"]:
        kinds[a["account_kind"]] = kinds.get(a["account_kind"], 0) + 1
    print(f"records {before} -> {sum(len(v) for g, v in final.items() if isinstance(v, list) and not g.endswith('_edges'))}; accounts by kind {kinds}; "
          f"paragraphs {len(final['paragraphs'])}; claims {len(final['claims'])}; activities with steps {sum(bool(a.get('steps')) for a in final['activities'])}")


if __name__ == "__main__":
    main()
