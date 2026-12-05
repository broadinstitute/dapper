#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Merge, mint, lint and look up one encoded methods paragraph.

    uv run experiments/paper-encoding/procedures/finish.py <workspace> [--offline]

Reads starter.yaml (written by prepare.py) and encoding.yaml (written by the encoder). The encoder's file has

    activities:           new Activities with their `steps` (and Datasets, Publications or Files they name,
    datasets: ...         in their own groups)
    scientific_accounts:  exactly one, `account_kind: PROCEDURE`, `describes` listing the Activities
    step_pointers:        [{target: <activity id>, locator: "<step number>", exact_text: "<span of the paragraph>"}]

This script adds what is mechanical: each step pointer's offsets (the span must occur exactly once in the
paragraph), the account's attribution and generating activity, and the Paragraph's link to the account. It
drops stub procedures and cited works nothing references, mints ids with the DAPPER checkout's own tool, lints
with the `scientific-account` profile, and asks the Ontology Lookup Service for the label and definition of
every ontology term used, because the linter cannot tell a real term from a well-formed wrong one.

Writes merged.yaml, minted.yaml, resolved.json (term -> label, definition, ontology, obsolete), metrics.json
and report.txt. Exits 1 when anything is wrong.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

DAPPER = Path(__file__).resolve().parents[3]
ALLOWED = {"activities", "datasets", "publications", "files", "scientific_accounts", "step_pointers", "prefixes"}
TERM = re.compile(r"^[A-Za-z][A-Za-z0-9_.]*:[A-Za-z0-9_.\-]+$")
TERM_FIELDS = ("technique", "entity", "role", "has_attribute_type", "has_qualitative_value", "has_unit")


def lookup(curie: str) -> dict:
    """Label and definition of one ontology term from OLS, preferring the ontology that defines it."""
    url = "https://www.ebi.ac.uk/ols4/api/terms?obo_id=" + urllib.parse.quote(curie)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "term-check", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as response:
            items = json.load(response).get("_embedded", {}).get("terms") or []
    except Exception as exc:  # noqa: BLE001
        return {"found": None, "error": str(exc)}
    if not items:
        return {"found": False}
    prefix = curie.split(":")[0].lower()
    item = next((x for x in items if x.get("is_defining_ontology")), None) \
        or next((x for x in items if x.get("ontology_name") == prefix), items[0])
    return {"found": True, "label": item.get("label"), "ontology": item.get("ontology_name"),
            "obsolete": bool(item.get("is_obsolete")),
            "definition": " ".join(" ".join(item.get("description") or []).split())[:400]}


def walk_terms(activity: dict):
    """(where, field, value) for every identifier-valued field of an Activity's steps."""
    if activity.get("technique"):
        yield "activity", "technique", activity["technique"]
    for i, step in enumerate(activity.get("steps") or [], 1):
        if step.get("technique"):
            yield f"step {i}", "technique", step["technique"]
        for p in step.get("participants") or []:
            for f in ("entity", "role"):
                if p.get(f):
                    yield f"step {i}", f, p[f]
            unit = (p.get("has_quantitative_value") or {}).get("has_unit")
            if unit:
                yield f"step {i}", "has_unit", unit
        for a in step.get("attributes") or []:
            for f in ("has_attribute_type", "has_qualitative_value"):
                if a.get(f):
                    yield f"step {i}", f, a[f]
            unit = (a.get("has_quantitative_value") or {}).get("has_unit")
            if unit:
                yield f"step {i}", "has_unit", unit


def main() -> int:
    ws = Path(sys.argv[1]).resolve()
    offline = "--offline" in sys.argv
    problems: list[str] = []
    starter = yaml.safe_load((ws / "starter.yaml").read_text())
    path = ws / "encoding.yaml"
    if not path.exists():
        print(f"{path} does not exist")
        return 1
    try:
        encoding = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as exc:
        print(f"encoding.yaml is not valid YAML: {exc}")
        return 1
    for key in set(encoding) - ALLOWED:
        problems.append(f"encoding.yaml: unexpected top-level key {key!r} (allowed: {', '.join(sorted(ALLOWED))})")
    accounts = encoding.get("scientific_accounts") or []
    if len(accounts) != 1:
        problems.append(f"encoding.yaml: exactly one scientific account is expected, found {len(accounts)}")
    paragraph = starter["paragraphs"][0]
    text = paragraph["text"]
    doc = {k: list(v) for k, v in starter.items()}
    for group in ("activities", "datasets", "publications", "files", "scientific_accounts"):
        doc[group] = (doc.get(group) or []) + [r for r in encoding.get(group) or [] if isinstance(r, dict)]
    if encoding.get("prefixes"):
        doc["prefixes"] = encoding["prefixes"]
    ids = [r.get("id") for rows in doc.values() if isinstance(rows, list) for r in rows if isinstance(r, dict)]
    for dup in sorted({i for i in ids if i and ids.count(i) > 1}):
        problems.append(f"{dup} is defined twice (the starter's records must not be redefined)")
    for account in accounts:
        account.setdefault("was_generated_by", "urn:paper:activity-encoding")
        account.setdefault("was_attributed_to", ["urn:paper:authors"])
        paragraph["scientific_account"] = account.get("id")
        doc.setdefault("was_generated_by_edges", []).append(
            {"subject": account.get("id"), "predicate": "prov:wasGeneratedBy", "object": "urn:paper:activity-encoding"})
    for i, pointer in enumerate(encoding.get("step_pointers") or []):
        span = pointer.get("exact_text")
        if not isinstance(span, str) or text.count(span) != 1:
            problems.append(f"step_pointers[{i}]: exact_text must be a span that occurs exactly once in the paragraph "
                            f"(occurs {text.count(span) if isinstance(span, str) else 0} times): {span!r}")
            continue
        start = text.index(span)
        paragraph.setdefault("pointers", []).append({"pointer_kind": "STEP", "target": pointer.get("target"),
                                                     "locator": str(pointer.get("locator")), "start": start,
                                                     "end": start + len(span), "exact_text": span})
    # drop stub procedures and cited works that nothing references
    blob = json.dumps({k: v for k, v in doc.items() if k != "activities"}) + json.dumps(
        [a for a in doc["activities"] if not str(a.get("id", "")).startswith("urn:method:")])
    doc["activities"] = [a for a in doc["activities"]
                         if not str(a.get("id", "")).startswith("urn:method:") or f'"{a["id"]}"' in blob]
    doc = {k: v for k, v in doc.items() if v}
    (ws / "merged.yaml").write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=200))
    minted = ws / "minted.yaml"
    minted.write_text((ws / "merged.yaml").read_text())
    r = subprocess.run(["uv", "run", str(DAPPER / "identity" / "dapper_identity.py"), "assign", str(minted)],
                       capture_output=True, text=True)
    if r.returncode:
        problems.append("minting failed: " + (r.stderr or r.stdout).strip().splitlines()[-1][:400])
    r = subprocess.run(["uv", "run", str(DAPPER / "lint" / "lint_provenance.py"), str(minted), "--profile", "scientific-account"],
                       capture_output=True, text=True)
    lint_lines = r.stdout.splitlines()
    for i, line in enumerate(lint_lines):
        if line.lstrip().startswith("ERROR"):
            problems.append("lint: " + " ".join((line + " " + (lint_lines[i + 1] if i + 1 < len(lint_lines) else "")).split())[:420])

    # every identifier in the steps: is it a real term, and what does it mean?
    mine = [a for a in encoding.get("activities") or [] if isinstance(a, dict)]
    own = {r.get("id") for rows in doc.values() if isinstance(rows, list) for r in rows if isinstance(r, dict)}
    resolved: dict[str, dict] = {}
    for activity in mine:
        for where, field, value in walk_terms(activity):
            if not isinstance(value, str) or value in own or value.startswith(("urn:", "dapper:")):
                continue
            if not TERM.match(value):
                problems.append(f"{activity.get('id')} {where}: {field} {value!r} is neither a record of this document nor a CURIE")
                continue
            if value not in resolved:
                resolved[value] = {"used_as": []} if offline else {**lookup(value), "used_as": []}
            resolved[value]["used_as"].append(f"{where} {field}")
    for term, info in resolved.items():
        if info.get("found") is False:
            problems.append(f"{term} ({', '.join(info['used_as'][:2])}) is not a term the Ontology Lookup Service knows")
        elif info.get("obsolete"):
            problems.append(f"{term} ({info.get('label')}) is obsolete")
        elif info.get("found") is None and not offline:
            problems.append(f"{term}: lookup failed ({info.get('error')}); run again")
    (ws / "resolved.json").write_text(json.dumps(resolved, indent=1, ensure_ascii=False))

    steps = [s for a in mine for s in a.get("steps") or []]
    participants = [p for s in steps for p in s.get("participants") or []]
    attributes = [a for s in steps for a in s.get("attributes") or []]
    quantities = [q for x in participants + attributes if isinstance(q := x.get("has_quantitative_value"), dict)]
    metrics = {
        "activities": len(mine), "steps": len(steps),
        "steps_with_technique_term": sum(bool(s.get("technique")) for s in steps),
        "steps_with_technique_label": sum(bool(s.get("technique_label")) for s in steps),
        "steps_running_another_activity": sum(bool(s.get("has_part")) for s in steps),
        "participants": len(participants),
        "participants_with_identifier": sum(bool(p.get("entity")) for p in participants),
        "participants_with_label_only": sum(bool(p.get("entity_label")) for p in participants),
        "participants_with_role": sum(bool(p.get("role")) for p in participants),
        "settings": len(attributes),
        "settings_kind_from_ontology": sum(bool(a.get("has_attribute_type")) for a in attributes),
        "settings_kind_from_dapper": {k: sum(a.get("setting") == k for a in attributes)
                                      for k in sorted({a["setting"] for a in attributes if a.get("setting")})},
        "settings_value_number": sum(a.get("has_quantitative_value") is not None for a in attributes),
        "settings_value_term_or_record": sum(bool(a.get("has_qualitative_value")) for a in attributes),
        "settings_value_label_only": sum(bool(a.get("value_label")) for a in attributes),
        "quantities": len(quantities),
        "quantities_with_uo_unit": sum(bool(q.get("has_unit")) for q in quantities),
        "quantities_with_unit_label": sum(bool(q.get("unit_label")) for q in quantities),
        "distinct_terms": len(resolved), "step_pointers": len(encoding.get("step_pointers") or []),
        "problems": len(problems)}
    (ws / "metrics.json").write_text(json.dumps(metrics, indent=1))
    lines = [f"{ws.name}: {metrics['activities']} activities, {metrics['steps']} steps, {metrics['participants']} participants, "
             f"{metrics['settings']} settings, {len(resolved)} distinct terms", ""]
    lines += ["Terms used, with the label the Ontology Lookup Service gives each (check each means what you intend):"]
    lines += [f"  {t}  =  {i.get('label') or '?'}  [{i.get('ontology') or '?'}]  ({'; '.join(sorted(set(i['used_as'])))})"
              for t, i in sorted(resolved.items())]
    lines += ["", f"{len(problems)} problem(s)" + (":" if problems else ".")] + ["  - " + p for p in problems]
    (ws / "report.txt").write_text("\n".join(lines) + "\n")
    with (ws / "finish.log").open("a") as log:  # one line per run: how many rounds an encoding took
        import datetime
        log.write(f"{datetime.datetime.now().isoformat(timespec='seconds')}\tproblems={len(problems)}\tterms={len(resolved)}\n")
    print("\n".join(lines))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
