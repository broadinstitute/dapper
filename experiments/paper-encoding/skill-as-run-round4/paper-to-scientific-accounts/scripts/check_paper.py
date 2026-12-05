#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "rdflib", "linkml-runtime", "linkml", "ruamel.yaml", "openpyxl"]
# ///
"""Check a paper encoding: merge it, mint it, lint it, and measure what a script can measure.

    uv run check_paper.py --workspace runs/ets2 [--dapper /path/to/dapper] [--offline] [--unit main-03]

Reads `paper/` (written by prepare_paper.py) and the encoder's `output/`:

    output/shared.yaml           records several units use (optional)
    output/units/<unit>.yaml     one file per encoded unit: one ScientificAccount, one Paragraph, their records
    output/declined.json         [{"unit": ..., "reason": ..., "attempted": ...}]
    output/could_not_express.json
    output/provenance.yaml       records the provenance trace adds (Datasets, Files, Activities, edges); optional
    output/provenance.json       the trace's ledger: one entry per item of provenance.skeleton.json; optional

Writes `output/minted.yaml` (the whole paper as one DAPPER document), `output/id_map.json`,
`output/check.json` (findings), `output/metrics.json` and `output/provenance.skeleton.json` (every typed number
and every figure panel or table a claim points at: what a provenance trace accounts for). Exit status is 0 when
there are no errors.

What it supplies, so the encoder does not write it (with a DAPPER that has AccountCollection):
  the publication, authors, fetched file and activities; the AccountCollection of the accounts in reading
  order; each Paragraph's pointers (from the paper's markup), plus a STEP pointer for each `step_spans`
  entry the encoder quotes; for a legend, the figure or table its DISPLAY account describes; and on each
  Claim anchored to a span that points at a figure, table or supplementary item, that item in
  `was_derived_from` with the panel in `source_locator`.

What it checks:
  coverage    every unit in scope is encoded, declined with a reason, or missing
  verbatim    each Paragraph's text equals its unit's text; each snippet occurs in the paper
  identity    ids can be minted and verify
  content     DAPPER's cross-record scientific-content checks
  lint        the scientific-account lint profile over the merged document
  references  every cited PMID or DOI is the paper itself or in its reference list
  terms       every ontology term exists and is current (skipped with --offline)
  convention  no snippet beside a cited reference; references a claim's span cites are named by some record
  provenance  each ledger entry names an item of the skeleton and records that exist; a value said to be in a
              source file is read from that file and must equal the score's value
  kind        every account has an account_kind, and the kind fits the unit (a methods paragraph is a
              PROCEDURE, a legend a DISPLAY); every step of a procedure is quoted from its paragraph
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from copy import deepcopy
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
AUTHORS = "urn:paper:authors"
EXTRACTOR = "urn:paper:extractor"
EXTRACTOR_AGENT = "urn:dapper:agent:paper-to-scientific-accounts"
PUBLICATION = "urn:paper:publication"
ACTIVITY_AUTHORING = "urn:paper:activity-authoring"
ACTIVITY_EXTRACTION = "urn:paper:activity-extraction"
# Prefixes an encoding may use beyond the schema's own; written into the merged document.
EXTRA_PREFIXES = {
    "HGNC.SYMBOL": "https://identifiers.org/hgnc.symbol:",
    "HGNC": "https://identifiers.org/hgnc:",
    "dbSNP": "https://identifiers.org/dbsnp:",
    "GO": "http://purl.obolibrary.org/obo/GO_",
    "HP": "http://purl.obolibrary.org/obo/HP_",
    "CHEBI": "http://purl.obolibrary.org/obo/CHEBI_",
    "MONDO": "http://purl.obolibrary.org/obo/MONDO_",
    "OBI": "http://purl.obolibrary.org/obo/OBI_",
    "SO": "http://purl.obolibrary.org/obo/SO_",
    "PR": "http://purl.obolibrary.org/obo/PR_",
    "NCIT": "http://purl.obolibrary.org/obo/NCIT_",
    "EDAM": "http://edamontology.org/",
    "UniProtKB": "https://identifiers.org/uniprot:",
    "PDB": "https://identifiers.org/pdb:",
    "PMC": "https://identifiers.org/pmc:",
    "wikidata": "http://www.wikidata.org/entity/",
}
OLS_ONTOLOGY = {"NCBITaxon": "ncbitaxon", "UBERON": "uberon", "CL": "cl", "MONDO": "mondo", "EFO": "efo",
                "CLO": "clo", "GO": "go", "HP": "hp", "CHEBI": "chebi", "OBI": "obi", "SO": "so", "PR": "pr",
                "NCIT": "ncit", "RO": "ro", "PATO": "pato", "UO": "uo", "STATO": "stato", "IAO": "iao", "COB": "cob",
                "BFO": "bfo"}
PROSE_FIELDS = ("statement", "explanation", "context", "closing_remarks", "text", "gap_description", "description",
                "scope", "interpretation")


def normalise(text: str) -> str:
    return " ".join((text or "").split())


def find_dapper(explicit: str | None) -> Path:
    candidates = [Path(explicit)] if explicit else []
    candidates += [p for p in HERE.parents]
    for c in candidates:
        if (c / "schema" / "dapper.yaml").exists() and (c / "identity" / "dapper_identity.py").exists():
            return c.resolve()
    sys.exit("cannot find a DAPPER checkout; pass --dapper /path/to/dapper")


def load_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: the top level must be a mapping of record groups")
    return data


def records(doc: dict):
    for group, items in doc.items():
        if isinstance(items, list) and not group.endswith("_edges"):
            for r in items:
                if isinstance(r, dict):
                    yield group, r


class Check:
    def __init__(self) -> None:
        self.findings: list[dict] = []

    def add(self, severity: str, check: str, where: str, message: str) -> None:
        self.findings.append({"severity": severity, "check": check, "where": where or "", "message": message})

    def errors(self) -> int:
        return sum(1 for f in self.findings if f["severity"] == "error")


def merge(ws: Path, only: str | None, out: Check) -> tuple[dict, dict[str, str]]:
    """One document from the fixed records, shared.yaml and every unit file. Returns it and {record id: file}."""
    doc: dict = {}
    origin: dict[str, str] = {}
    seen: dict[str, dict] = {}
    files = [ws / "paper" / "fixed_records.yaml"]
    if (ws / "output" / "shared.yaml").exists():
        files.append(ws / "output" / "shared.yaml")
    if (ws / "output" / "provenance.yaml").exists():
        files.append(ws / "output" / "provenance.yaml")
    # A one-unit check still reads every unit file: a Claim may cite, or be evidence for, a record of
    # another unit. What it reports is narrowed to the one unit afterwards.
    files += sorted((ws / "output" / "units").glob("*.yaml"))
    for path in files:
        try:
            part = load_yaml(path)
        except Exception as exc:  # a broken file must not hide the others
            out.add("error", "yaml", path.name, f"cannot be read: {exc}")
            continue
        for group, items in part.items():
            if group == "prefixes":
                doc.setdefault("prefixes", {}).update(items or {})
                continue
            if not isinstance(items, list):
                out.add("error", "yaml", f"{path.name}:{group}", "a record group must be a list")
                continue
            for r in items:
                if not isinstance(r, dict):
                    out.add("error", "yaml", f"{path.name}:{group}", "each record must be a mapping")
                    continue
                if group.endswith("_edges"):
                    if r not in doc.setdefault(group, []):
                        doc[group].append(r)
                    continue
                rid = r.get("id")
                if not rid:
                    out.add("error", "id", f"{path.name}:{group}", "every record needs an id (a draft id such as "
                            "urn:draft:claim-main-03-1 is enough; the check mints the real one)")
                    continue
                if rid in seen:
                    if seen[rid] != r:
                        out.add("error", "id", rid, f"written differently in {origin[rid]} and {path.name}; "
                                "write a shared record once, in shared.yaml")
                    continue
                seen[rid] = r
                origin[rid] = path.name
                doc.setdefault(group, []).append(deepcopy(r))
    return doc, origin


def supply_defaults(doc: dict, extractor: str) -> None:
    """Fill the attribution every encoding of a paper shares, and expand the placeholders."""
    authors = [p["id"] for p in doc.get("persons") or [] if str(p.get("id", "")).startswith("urn:paper:author-")]
    for _, r in records(doc):
        if isinstance(r.get("contexts"), list) and all(isinstance(c, dict) for c in r["contexts"]):
            r["contexts"].sort(key=lambda c: str(c.get("context_type")))  # order is part of identity
    for a in doc.get("scientific_accounts") or []:
        a.setdefault("was_generated_by", ACTIVITY_EXTRACTION)
        a.setdefault("was_attributed_to", [EXTRACTOR])
        edge = {"subject": a["id"], "predicate": "prov:wasGeneratedBy", "object": a["was_generated_by"]}
        if edge not in doc.setdefault("was_generated_by_edges", []):
            doc["was_generated_by_edges"].append(edge)
    for c in doc.get("claims") or []:
        c.setdefault("was_generated_by", ACTIVITY_AUTHORING)
        c.setdefault("was_attributed_to", [AUTHORS])
    for e in doc.get("evidence_items") or []:
        # The paper's authors make each evidential use the paper states.
        e.setdefault("was_attributed_to", [AUTHORS])
        e.setdefault("was_generated_by", ACTIVITY_AUTHORING)
    for p in doc.get("paragraphs") or []:
        p.setdefault("publication", PUBLICATION)
        p.setdefault("was_attributed_to", [AUTHORS])
        p.setdefault("language", "en")

    def expand(value):
        if isinstance(value, list):
            out = []
            for v in value:
                if v == AUTHORS:
                    out.extend(authors)
                else:
                    out.append(expand(v))
            return out
        if isinstance(value, dict):
            return {k: expand(v) for k, v in value.items()}
        if value == EXTRACTOR:
            return extractor
        return value

    for group in list(doc):
        if group != "prefixes":
            doc[group] = expand(doc[group])
    doc["prefixes"] = {**EXTRA_PREFIXES, **(doc.get("prefixes") or {})}


# The account kind a unit of each kind usually is. Abstract and main-text units can be any arguing kind.
KIND_OF_UNIT = {"methods": "PROCEDURE", "figure-legend": "DISPLAY", "table-legend": "DISPLAY",
                "extended-legend": "DISPLAY"}
ARGUING = ("PREMISE", "REPORT", "APPRAISAL")


def check_kinds(ws: Path, doc: dict, out: Check) -> None:
    """Every account says what kind of account it is, and the kind fits the unit that expresses it."""
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    # by now a location reads "main-07: <section>"; the unit id is before the colon
    unit_of = {p.get("scientific_account"): units.get(str(p.get("location") or "").split(":")[0])
               for p in doc.get("paragraphs") or []}
    for a in doc.get("scientific_accounts") or []:
        unit = unit_of.get(a.get("id")) or {}
        expected = KIND_OF_UNIT.get(unit.get("kind"))
        kind = a.get("account_kind")
        if not kind:
            hint = expected or "PREMISE (earlier work), REPORT (this paper's results) or APPRAISAL (what they mean)"
            out.add("error", "kind", a.get("id"), f"account_kind is required; for {unit.get('id', 'this unit')} "
                    f"({unit.get('kind', '?')}) it is {hint}")
        elif expected and kind != expected:
            out.add("warning", "kind", a.get("id"), f"{unit.get('id')} is a {unit.get('kind')} unit, which is a "
                    f"{expected} account, not {kind}. Keep {kind} only if the unit really argues rather than "
                    "describes, and say why in report.txt")
        elif not expected and kind not in ARGUING and unit.get("kind") in ("abstract", "main"):
            out.add("warning", "kind", a.get("id"), f"{unit.get('id')} is a {unit.get('kind')} unit; a {kind} "
                    "account there is unusual")
        if unit.get("kind") == "back-matter":
            out.add("warning", "kind", a.get("id"), f"{unit.get('id')} is back matter ({unit.get('section')}); "
                    "decline it, and record any accession it gives on the Dataset it names")


def supply_step_pointers(doc: dict, out: Check) -> None:
    """Turn each `step_spans: [{activity, step, exact_text}]` the encoder quotes into a STEP TextPointer."""
    activities = {a["id"]: a for a in doc.get("activities") or [] if a.get("id")}
    for p in doc.get("paragraphs") or []:
        spans = p.pop("step_spans", None)
        if not spans:
            continue
        text = p.get("text") or ""
        for i, s in enumerate(spans):
            where = f"{p.get('id')}.step_spans[{i}]"
            if not isinstance(s, dict):
                out.add("error", "anchor", where, "each step span is {activity, step, exact_text}")
                continue
            activity, step, quote = s.get("activity"), s.get("step"), s.get("exact_text")
            if activity not in activities:
                out.add("error", "anchor", where, f"activity {activity!r} is not an Activity of this encoding")
                continue
            n_steps = len(activities[activity].get("steps") or [])
            if type(step) is not int or not 1 <= step <= n_steps:
                out.add("error", "anchor", where, f"step must be a step number of {activity}, from 1 to {n_steps}")
                continue
            if not isinstance(quote, str) or not quote:
                out.add("error", "anchor", where, "give exact_text: the words of the unit that state this step")
                continue
            first = text.find(quote)
            if first < 0:
                quote = " ".join(quote.split())
                first = text.find(quote)
            if first < 0 or text.find(quote, first + 1) >= 0:
                out.add("error", "anchor", where, f"exact_text must occur exactly once in {p.get('location')}: "
                        f"{quote[:70]!r}")
                continue
            p.setdefault("pointers", []).append({"pointer_kind": "STEP", "target": activity, "locator": str(step),
                                                 "start": first, "end": first + len(quote), "exact_text": quote})
        if p.get("pointers"):
            p["pointers"].sort(key=lambda x: (x.get("start", 0), x.get("end", 0)))


def check_procedures(doc: dict, out: Check) -> None:
    """Every step of an Activity a PROCEDURE account describes is quoted from some paragraph."""
    quoted = {(x.get("target"), x.get("locator")) for p in doc.get("paragraphs") or []
              for x in p.get("pointers") or [] if x.get("pointer_kind") == "STEP"}
    activities = {a["id"]: a for a in doc.get("activities") or [] if a.get("id")}
    for a in doc.get("scientific_accounts") or []:
        if a.get("account_kind") != "PROCEDURE":
            continue
        for target in a.get("describes") or []:
            steps = (activities.get(target) or {}).get("steps") or []
            if target in activities and not steps:
                out.add("error", "kind", a.get("id"), f"{target} has no steps: a PROCEDURE account describes an "
                        "Activity by its steps (docs/guides/procedures.md)")
            missing = [str(n) for n in range(1, len(steps) + 1) if (target, str(n)) not in quoted]
            if missing:
                out.add("warning", "anchor", a.get("id"), f"step(s) {', '.join(missing)} of {target} are not quoted "
                        "from any paragraph: add a step_spans entry for each step the unit states")


# ---- provenance: how far each number, panel and table can be followed back to data ----------------------------
LEVELS = {
    3: "the value is in a deposited source file, read and confirmed by the checker",
    2: "its input data are openly deposited and the workflow that made it is reconstructed",
    1: "some of it is traceable: data deposited (open or on application) or the workflow, not both",
    0: "traced, and nothing is traceable",
}
ACCESS = ("OPEN", "RESTRICTED")


def provenance_skeleton(doc: dict, units: dict) -> list[dict]:
    """Every item a provenance trace accounts for: each ClaimScore of a Claim, and each figure panel or table a
    Claim was derived from. Built from the records, so the trace cannot choose its own denominator."""
    claims = doc.get("claims") or []
    scores = {x["id"]: x for x in doc.get("claim_scores") or [] if x.get("id")}
    unit_of_claim = {}
    accounts = {a["id"]: a for a in doc.get("scientific_accounts") or [] if a.get("id")}
    for p in doc.get("paragraphs") or []:
        uid = str(p.get("location") or "").split(":")[0]
        for cid in (accounts.get(p.get("scientific_account")) or {}).get("component_claims") or []:
            unit_of_claim.setdefault(cid, uid)
    files = {f["id"]: f for f in doc.get("files") or [] if str(f.get("id", "")).startswith("urn:paper:item-")}
    items, seen = [], set()
    for c in claims:
        for sid in c.get("has_score") or []:
            x = scores.get(sid)
            if x and sid not in seen:
                seen.add(sid)
                items.append({"item": f"score:{sid}", "kind": "number", "claim": c["id"], "unit": unit_of_claim.get(c["id"]),
                              "value": x.get("value"), "units": x.get("unit"), "metric": x.get("metric"),
                              "shown_in": c.get("source_locator")})
        labels = [label.strip() for label in str(c.get("source_locator") or "").split(";") if label.strip()]
        for fid in c.get("was_derived_from") or []:
            f = files.get(fid)
            if not f:
                continue
            name = f.get("name") or fid
            kind = "table" if "table" in name.lower() else "panel" if "fig" in name.lower() else "supplementary"
            mine = [label for label in labels if label.startswith(name)] or [name]
            for label in mine:
                key = f"{kind}:{label}"
                if key not in seen:
                    seen.add(key)
                    items.append({"item": key, "kind": kind, "file": fid, "label": label, "claims": [c["id"]],
                                  "unit": unit_of_claim.get(c["id"])})
                else:
                    for it in items:
                        if it["item"] == key and c["id"] not in it["claims"]:
                            it["claims"].append(c["id"])
    return items


def _cell(path: Path, sheet: str | None, cell: str):
    """The value of one cell (A1 notation) of an .xlsx, .csv or .tsv file; raises when it cannot be read."""
    match = re.fullmatch(r"([A-Za-z]+)(\d+)", cell or "")
    if not match:
        raise ValueError(f"cell {cell!r} is not in A1 notation")
    col = 0
    for ch in match.group(1).upper():
        col = col * 26 + ord(ch) - 64
    row = int(match.group(2))
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl  # only a trace with spreadsheets needs it
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet not in book.sheetnames:
            raise ValueError(f"no sheet {sheet!r} (sheets: {', '.join(book.sheetnames[:12])})")
        for r in book[sheet].iter_rows(min_row=row, max_row=row, min_col=col, max_col=col, values_only=True):
            return r[0]
        return None
    if path.suffix.lower() in (".csv", ".tsv", ".txt"):
        import csv
        with path.open(newline="", encoding="utf-8", errors="replace") as fh:
            for i, r in enumerate(csv.reader(fh, delimiter="\t" if path.suffix.lower() != ".csv" else ",")):
                if i + 1 == row:
                    return r[col - 1] if col - 1 < len(r) else None
        return None
    raise ValueError(f"cannot read cells of a {path.suffix} file; give a .xlsx, .csv or .tsv")


def _same_number(found, value, qualifier) -> bool:
    """Whether a cell holds the reported number, allowing for how the paper rounded it (and a percentage
    reported from a fraction)."""
    try:
        got = float(str(found).replace(",", "").strip().rstrip("%"))
        want = float(value)
    except (TypeError, ValueError):
        return False
    text = repr(value) if isinstance(value, float) else str(value)
    decimals = len(text.split(".")[1]) if "." in text else 0
    tolerance = 0.5 * 10 ** -decimals
    if qualifier == "APPROXIMATELY":
        tolerance = max(tolerance, abs(want) * 0.1)
    if qualifier in ("GREATER_THAN", "AT_LEAST"):
        return got >= want - tolerance or got * 100 >= want - tolerance
    if qualifier in ("LESS_THAN", "AT_MOST"):
        return got <= want + tolerance or got * 100 <= want + tolerance
    return abs(got - want) <= tolerance or abs(got * 100 - want) <= tolerance


def check_provenance(ws: Path, doc: dict, skeleton: list[dict], out: Check) -> dict | None:
    """Validate output/provenance.json against the skeleton and the records; return what it shows."""
    path = ws / "output" / "provenance.json"
    if not path.exists():
        return None
    try:
        ledger = json.loads(path.read_text())
        assert isinstance(ledger, list)
    except Exception as exc:
        out.add("error", "provenance", "provenance.json", f"cannot be read as a JSON list: {exc}")
        return None
    items = {it["item"]: it for it in skeleton}
    ids = {r.get("id"): (g, r) for g, r in records(doc)}
    scores = {x["id"]: x for x in doc.get("claim_scores") or [] if x.get("id")}
    level_of: dict[str, int] = {}
    cell_locators_needed = 0
    for i, e in enumerate(ledger):
        where = f"provenance.json[{i}]"
        key = e.get("item") if isinstance(e, dict) else None
        if key not in items:
            out.add("error", "provenance", where, f"item {key!r} is not in provenance.skeleton.json; trace the items "
                    "the checker lists")
            continue
        where = f"{where} {key}"
        level = 0
        verified = False
        source = e.get("value_source")
        if source:
            rel = Path(str(source.get("path") or ""))
            file_path = (ws / rel).resolve()
            if not str(file_path).startswith(str((ws / "sources").resolve())) or not file_path.exists():
                out.add("error", "provenance", where, "value_source.path must be a file under sources/ in the workspace, "
                        "as fetched")
            elif source.get("file_record") and source["file_record"] not in ids:
                out.add("error", "provenance", where, f"value_source.file_record {source['file_record']} is no record")
            else:
                try:
                    found = _cell(file_path, source.get("sheet"), source.get("cell"))
                except Exception as exc:
                    out.add("error", "provenance", where, f"value_source cannot be read: {exc}")
                    found = None
                else:
                    if items[key]["kind"] == "number":
                        score = scores.get(key.split(":", 1)[1]) or {}
                        if _same_number(found, score.get("value"), score.get("value_qualifier")):
                            verified = True
                        else:
                            out.add("error", "provenance", where, f"{rel} {source.get('sheet') or ''}!{source.get('cell')} "
                                    f"holds {found!r}, not the score's value {score.get('value')!r}")
                    elif found is not None:
                        verified = True  # a panel's or table's data block: its first cell exists
                    else:
                        out.add("error", "provenance", where, f"{rel} {source.get('sheet') or ''}!{source.get('cell')} is empty")
            if verified:
                cell_locators_needed += 1
        data = e.get("data") or []
        open_data = restricted = False
        for d in data:
            record = d.get("record") if isinstance(d, dict) else None
            if record not in ids or ids[record][0] not in ("datasets", "files"):
                out.add("error", "provenance", where, f"data record {record!r} must be a Dataset or File of the encoding")
                continue
            if d.get("access") not in ACCESS:
                out.add("error", "provenance", where, f"data access must be one of {', '.join(ACCESS)}")
            open_data |= d.get("access") == "OPEN"
            restricted |= d.get("access") == "RESTRICTED"
        workflow = e.get("workflow") or {}
        reconstructed = False
        activity = workflow.get("activity")
        if activity:
            if activity not in ids or ids[activity][0] != "activities":
                out.add("error", "provenance", where, f"workflow.activity {activity!r} is not an Activity of the encoding")
            else:
                quoted = any(x.get("pointer_kind") == "STEP" and x.get("target") == activity
                             for p in doc.get("paragraphs") or [] for x in p.get("pointers") or [])
                code = workflow.get("code") or {}
                pinned = bool(code.get("url") and re.fullmatch(r"[0-9a-f]{7,40}", str(code.get("commit") or "")))
                if code and not pinned:
                    out.add("error", "provenance", where, "workflow.code needs the url and the commit hash it was read at")
                reconstructed = (bool(ids[activity][1].get("steps")) and quoted) or pinned
        if verified:
            level = 3
        elif open_data and reconstructed:
            level = 2
        elif open_data or restricted or reconstructed:
            level = 1
        elif not source and not data and not activity and not normalise(e.get("untraceable_reason")):
            out.add("error", "provenance", where, "an entry with nothing traced needs `untraceable_reason`: what was "
                    "looked for and not found")
        level_of[key] = level
    by_kind: dict[str, dict[str, int]] = {}
    for it in skeleton:
        row = by_kind.setdefault(it["kind"], {"items": 0, "not_attempted": 0, "L0": 0, "L1": 0, "L2": 0, "L3": 0})
        row["items"] += 1
        if it["item"] in level_of:
            row[f"L{level_of[it['item']]}"] += 1
        else:
            row["not_attempted"] += 1
    return {"levels": LEVELS, "by_kind": by_kind,
            "values_needing_a_cell_locator": cell_locators_needed,
            "note": "A value read from a spreadsheet cell has no DAPPER locator yet (ValueLocator addresses bytes "
                    "or page regions); values_needing_a_cell_locator counts them."}


def supply_paper_structure(ws: Path, doc: dict, version: str, out: Check) -> None:
    """Pointers, what legends describe, figure provenance on claims, and the collection of the accounts."""
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    names = {f["id"]: f.get("name", "") for f in doc.get("files") or []}
    claims = {c["id"]: c for c in doc.get("claims") or []}
    order = {uid: u["order"] for uid, u in units.items()}
    paragraphs = sorted(doc.get("paragraphs") or [], key=lambda p: order.get(p.get("location"), 10 ** 6))
    shown: dict[str, list[tuple[str, str]]] = {}
    for p in paragraphs:
        unit = units.get(p.get("location"))
        if not unit:
            continue
        p.setdefault("pointers", deepcopy(unit.get("pointers") or []))
        if not p["pointers"]:
            del p["pointers"]
        account = next((a for a in doc.get("scientific_accounts") or [] if a.get("id") == p.get("scientific_account")), {})
        if unit.get("item") and account.get("account_kind") == "DISPLAY" and not account.get("describes"):
            account["describes"] = [unit["item"]]
        for target in [unit.get("item")] + list(account.get("describes") or []):
            if target and target not in (p.get("describes") or []):
                p["describes"] = (p.get("describes") or []) + [target]
        for c in p.get("citations") or []:
            if c.get("target_id") not in claims or type(c.get("start")) is not int or type(c.get("end")) is not int:
                continue
            for pointer in p.get("pointers") or []:
                if pointer.get("pointer_kind") in ("FIGURE", "TABLE", "SUPPLEMENT") and pointer.get("target") \
                        and c["start"] <= pointer["start"] and pointer["end"] <= c["end"]:
                    name, locator = names.get(pointer["target"], ""), (pointer.get("locator") or "").strip()
                    if pointer["pointer_kind"] == "FIGURE":
                        # "Fig. 2" + panel "b"; a locator that is not panel letters is not appended
                        label = name + locator if re.fullmatch(r"[a-z](?:\s?[–,-]\s?[a-z])*", locator) else name
                    else:
                        label = locator or name
                    entry = (pointer["target"], label.strip())
                    if entry not in shown.setdefault(c["target_id"], []):
                        shown[c["target_id"]].append(entry)
    for cid, entries in shown.items():
        claim = claims[cid]
        derived = list(claim.get("was_derived_from") or [])
        for target, _ in entries:
            if target not in derived:
                derived.append(target)
        claim["was_derived_from"] = derived
        labels = "; ".join(dict.fromkeys(label for _, label in entries if label))
        if labels:
            claim.setdefault("source_locator", labels)
    # A locator a person can read: the unit id, then where in the paper it sits.
    for p in paragraphs:
        unit = units.get(p.get("location"))
        if unit:
            where = unit.get("label") or unit.get("section") or ""
            p["location"] = f"{unit['id']}: {where}" if where else unit["id"]
    # The accounts of the paper, in reading order.
    members = list(dict.fromkeys(p["scientific_account"] for p in paragraphs if p.get("scientific_account")))
    members += [a["id"] for a in doc.get("scientific_accounts") or [] if a["id"] not in members]
    if members:
        doc["account_collections"] = [{
            "id": "urn:paper:collection", "name": f"{meta['title']}, encoded",
            "description": coverage_statement(meta, units, paragraphs),
            "collection_key": meta["pmcid"].lower(), "version": version, "publication": PUBLICATION,
            "members": members, "n_members": len(members),
            "was_generated_by": ACTIVITY_EXTRACTION, "was_attributed_to": [EXTRACTOR],
            "was_derived_from": ["urn:paper:file-xml"]}]
        doc.setdefault("was_generated_by_edges", []).append(
            {"subject": "urn:paper:collection", "predicate": "prov:wasGeneratedBy", "object": ACTIVITY_EXTRACTION})


def coverage_statement(meta: dict, units: dict, paragraphs: list[dict]) -> str:
    """What part of the paper the collection holds, so a reader knows what an absent record means."""
    encoded = {str(p.get("location") or "").split(":")[0] for p in paragraphs}
    kinds = ("abstract", "main", "figure-legend", "table-legend", "extended-legend", "methods")
    parts = []
    for kind in kinds:
        total = sum(1 for u in units.values() if u["kind"] == kind)
        done = sum(1 for uid, u in units.items() if u["kind"] == kind and uid in encoded)
        if total:
            parts.append(f"{done} of {total} {kind} units")
    whole = all(p.split(" of ")[0] == p.split(" of ")[1].split(" ")[0] for p in parts)
    return (f"ScientificAccounts for {meta['pmcid']} in reading order: " + ", ".join(parts) + ". "
            + ("Every unit of the paper's text is encoded." if whole else
               "A unit that is not encoded has no records here; their absence says nothing about the paper."))


def check_conventions(doc: dict, out: Check) -> None:
    """Faults a script can see that the schema allows."""
    own = {PUBLICATION} | {p.get(k) for p in doc.get("publications") or [] if p.get("id") == PUBLICATION
                           for k in ("doi",)} | {f"PMID:{p.get('pmid')}" for p in doc.get("publications") or []
                                                 if p.get("id") == PUBLICATION}
    for e in doc.get("evidence_items") or []:
        reference = e.get("reference")
        if e.get("snippet") and reference and reference not in own:
            out.add("error", "convention", e.get("id"),
                    "a snippet beside a cited reference reads as a quotation from the cited work, which was "
                    "not read. Drop the snippet: the citing sentence is the Claim's statement and its span")
    # A reference cited inside a claim's span should be named by some record, not only pointed at.
    blob = json.dumps({g: v for g, v in doc.items() if g not in ("paragraphs", "publications")}).lower()
    spellings = {}
    for pub in doc.get("publications") or []:
        # quoted, so that ref-CR1 is not found inside ref-CR10
        spellings[pub.get("id")] = [json.dumps(x).lower() for x in (
            pub.get("id"), pub.get("doi"), f"PMID:{pub['pmid']}" if pub.get("pmid") else None) if x]
    reported = set()
    for p in doc.get("paragraphs") or []:
        for c in p.get("citations") or []:
            if type(c.get("start")) is not int or type(c.get("end")) is not int:
                continue
            for pointer in p.get("pointers") or []:
                target = pointer.get("target")
                if pointer.get("pointer_kind") == "REFERENCE" and target \
                        and not any(x in blob for x in spellings.get(target, [json.dumps(target).lower()])) \
                        and c["start"] <= pointer["start"] and pointer["end"] <= c["end"] \
                        and (c.get("target_id"), target) not in reported:
                    reported.add((c.get("target_id"), target))
                    out.add("warning", "convention", c.get("target_id"),
                            f"its span cites {target} (\"{pointer.get('exact_text')}\" in {p.get('location')}) but no "
                            "record names that reference: say what it is (evidence for the claim, the source of "
                            "data or a method an Activity used)")


def prune_fixed(doc: dict) -> None:
    """Leave out reference Publications and item Files that nothing names."""
    def named(rid: str) -> bool:
        return blob.count(json.dumps(rid)) > 1  # once is its own id
    blob = json.dumps(doc)
    for group, prefix in (("publications", "urn:paper:ref-"), ("files", "urn:paper:item-")):
        doc[group] = [r for r in doc.get(group) or [] if not str(r.get("id", "")).startswith(prefix) or named(r["id"])]


def drop_model_prefixes(doc: dict, sv) -> None:
    """A document may not redeclare a prefix the model declares."""
    sv.imports_closure()
    declared = set(sv.namespaces())
    doc["prefixes"] = {k: v for k, v in doc["prefixes"].items() if k not in declared}


def complete_paragraphs(ws: Path, doc: dict, out: Check) -> None:
    """Fill what a script can fill exactly: the unit's text, and the offsets of each quoted span.

    An encoder may write a Paragraph with only `location` and `scientific_account`, and a citation with
    only `target_id` and `exact_text`. Copying 2,000 characters by hand and counting code points are
    where transcription errors come from, so neither is asked of it.
    """
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    for p in doc.get("paragraphs") or []:
        unit = units.get(p.get("location"))
        if not unit:
            continue
        p.setdefault("text", unit["text"])
        text = p["text"]
        for i, c in enumerate(p.get("citations") or []):
            if not isinstance(c, dict):
                continue
            c.setdefault("citation_metadata_revision", 1)
            quote = c.get("exact_text")
            if "start" in c and "end" in c:
                continue
            where = f"{p.get('id')}.citations[{i}]"
            if not isinstance(quote, str) or not quote:
                out.add("error", "anchor", where, "give exact_text (the words of the unit that express the "
                        "target), or start and end")
                continue
            first = text.find(quote)
            if first < 0:
                squeezed = normalise(quote)
                first = text.find(squeezed)
                if first >= 0:
                    quote = c["exact_text"] = squeezed
            if first < 0:
                out.add("error", "anchor", where, f"exact_text does not occur in {p.get('location')}: "
                        f"{quote[:70]!r}. Copy the words from the unit's text")
                continue
            if "start" in c:
                first = c["start"]
            elif text.find(quote, first + 1) >= 0:
                out.add("error", "anchor", where, f"exact_text occurs more than once in {p.get('location')}; "
                        "lengthen it until it is unique, or give start")
                continue
            c["start"], c["end"] = first, first + len(quote)


def coverage(ws: Path, doc: dict, only: str | None, out: Check) -> dict:
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    scope = json.loads((ws / "paper" / "scope.json").read_text())
    if only:
        scope = [only]
    declined_path = ws / "output" / "declined.json"
    declined = {}
    if declined_path.exists():
        try:
            for d in json.loads(declined_path.read_text()):
                declined[d.get("unit")] = d
        except Exception as exc:
            out.add("error", "declined", "declined.json", f"cannot be read: {exc}")
    accounts = {a.get("id") for a in doc.get("scientific_accounts") or []}
    by_unit: dict[str, list[dict]] = {}
    for p in doc.get("paragraphs") or []:
        by_unit.setdefault(p.get("location"), []).append(p)
    status = {}
    for uid in scope:
        paragraphs = by_unit.get(uid) or []
        if uid in declined and paragraphs:
            out.add("error", "coverage", uid, "both encoded and declined; choose one")
        if paragraphs:
            status[uid] = "encoded"
            if len(paragraphs) > 1:
                out.add("error", "coverage", uid, f"{len(paragraphs)} Paragraphs have this location; write one")
            p = paragraphs[0]
            if p.get("text") != units[uid]["text"]:
                same = normalise(p.get("text")) == normalise(units[uid]["text"])
                out.add("error", "verbatim", p.get("id"),
                        f"Paragraph.text is not the text of {uid} in paper/units.json"
                        + (" (only whitespace differs)" if same else "") + "; copy it exactly")
            if p.get("scientific_account") not in accounts:
                out.add("error", "coverage", p.get("id"), "scientific_account does not name an account in this encoding")
        elif uid in declined:
            status[uid] = "declined"
            if not normalise(declined[uid].get("reason")):
                out.add("error", "declined", uid, "a declined unit needs a reason")
        else:
            status[uid] = "missing"
            out.add("error", "coverage", uid, "neither encoded (a Paragraph with this location) nor declined")
    for uid in by_unit:
        if uid not in units:
            out.add("error", "coverage", str(uid), "Paragraph.location must be a unit id from paper/units.json")
    used = {p.get("scientific_account") for p in doc.get("paragraphs") or []}
    for a in doc.get("scientific_accounts") or []:
        if a.get("id") not in used:
            out.add("error", "coverage", a.get("id"), "no Paragraph expresses this account")
    return status


def check_quotes(ws: Path, doc: dict, out: Check) -> None:
    units = json.loads((ws / "paper" / "units.json").read_text())
    haystack = [normalise(u["text"]) for u in units]
    for e in doc.get("evidence_items") or []:
        snippet = normalise(e.get("snippet"))
        if snippet and not any(snippet in h for h in haystack):
            out.add("error", "verbatim", e.get("id"), "snippet does not occur in the paper; quote the paper's own "
                    f"words exactly: {snippet[:80]!r}")


def check_references(ws: Path, doc: dict, out: Check) -> None:
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    refs = json.loads((ws / "paper" / "references.json").read_text())
    known = {f"pmid:{meta['pmid']}".lower(), f"doi:{meta['doi']}".lower()}
    for r in refs.values():
        if r["pmid"]:
            known.add(f"pmid:{r['pmid']}".lower())
        if r["doi"]:
            known.add(f"doi:{r['doi']}".lower())
        if r["pmcid"]:
            known.add(f"pmc:{r['pmcid']}".lower())
            known.add(f"pmc:{r['pmcid'][3:]}".lower())
    local = {r.get("id") for _, r in records(doc)}
    for group, r in records(doc):
        for field in ("reference", "asserted_in", "is_described_by"):
            values = r.get(field)
            for v in values if isinstance(values, list) else [values]:
                if not isinstance(v, str) or v in local:
                    continue
                if v.split(":")[0].lower() in ("pmid", "doi", "pmc") and v.lower() not in known:
                    out.add("error", "references", r.get("id"),
                            f"{field} {v} is neither this paper nor in its reference list (paper/references.json)")


def lookup_term(curie: str, cache: dict) -> dict:
    if curie in cache:
        return cache[curie]
    prefix, _, local = curie.partition(":")
    result = {"checked": False}
    try:
        if prefix in OLS_ONTOLOGY:
            url = f"https://www.ebi.ac.uk/ols4/api/terms?obo_id={urllib.parse.quote(curie)}&size=50"
            terms = (json.load(urllib.request.urlopen(url, timeout=30)).get("_embedded") or {}).get("terms") or []
            own = [x for x in terms if x.get("is_defining_ontology")] or \
                  [x for x in terms if x.get("ontology_name") == OLS_ONTOLOGY[prefix]] or terms
            result = {"checked": True, "exists": bool(own), "label": own[0]["label"] if own else None,
                      "obsolete": bool(own and own[0].get("is_obsolete"))}
        elif prefix == "cellosaurus":
            url = f"https://api.cellosaurus.org/cell-line/CVCL_{urllib.parse.quote(local)}?fields=id&format=json"
            try:
                body = json.load(urllib.request.urlopen(url, timeout=30))
                names = body["Cellosaurus"]["cell-line-list"][0]["name-list"]
                result = {"checked": True, "exists": True, "label": names[0]["value"], "obsolete": False}
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
                result = {"checked": True, "exists": False, "label": None, "obsolete": False}
        elif prefix == "HGNC.SYMBOL":
            request = urllib.request.Request(
                f"https://rest.genenames.org/fetch/symbol/{urllib.parse.quote(local)}",
                headers={"Accept": "application/json"})
            docs = json.load(urllib.request.urlopen(request, timeout=30))["response"]["docs"]
            result = {"checked": True, "exists": bool(docs), "label": docs[0]["name"] if docs else None,
                      "obsolete": bool(docs and docs[0].get("status") != "Approved")}
        elif prefix == "dbSNP":
            url = f"https://rest.ensembl.org/variation/human/{urllib.parse.quote(local)}?content-type=application/json"
            try:
                body = json.load(urllib.request.urlopen(url, timeout=30))
                result = {"checked": True, "exists": True, "label": body.get("name"), "obsolete": False}
            except urllib.error.HTTPError as exc:
                if exc.code not in (400, 404):
                    raise
                result = {"checked": True, "exists": False, "label": None, "obsolete": False}
    except Exception as exc:  # a lookup failure is not a finding about the term
        return {"checked": False, "error": str(exc)}
    cache[curie] = result
    return result


def curies_in(record: dict) -> list[tuple[str, str]]:
    """(field, CURIE) for every entity or context term a record names."""
    found = []
    for field in ("subject_entity", "object_entity", "entity", "about_entities"):
        values = record.get(field)
        for v in values if isinstance(values, list) else [values]:
            if isinstance(v, str):
                found.append((field, v))
    for c in record.get("contexts") or []:
        if isinstance(c, dict):
            for k, v in c.items():
                if k != "context_type" and isinstance(v, str) and ":" in v:
                    found.append((f"contexts.{k}", v))
    # an Activity's technique and every term inside its steps: what was done, to what, in which role, how much
    terms = ("technique", "entity", "role", "has_attribute_type", "has_qualitative_value", "has_unit")

    def walk(value, where: str) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if k in terms and isinstance(v, str) and ":" in v and not v.startswith(("urn:", "dapper:")):
                    found.append((f"{where}.{k}", v))
                else:
                    walk(v, f"{where}.{k}" if k not in ("participants", "attributes", "has_quantitative_value") else f"{where}.{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{where}[{i + 1}]")
    if isinstance(record.get("technique"), str):
        found.append(("technique", record["technique"]))
    walk(record.get("steps") or [], "steps")
    return found


def check_terms(ws: Path, doc: dict, out: Check) -> dict:
    cache_path = ws / "output" / "terms.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    labels = {}
    for _, r in records(doc):
        for field, curie in curies_in(r):
            prefix = curie.split(":")[0]
            if prefix not in OLS_ONTOLOGY and prefix not in ("cellosaurus", "HGNC.SYMBOL", "dbSNP"):
                continue
            result = lookup_term(curie, cache)
            if not result.get("checked"):
                continue
            labels[curie] = result.get("label")
            if not result["exists"]:
                out.add("error", "terms", r.get("id"), f"{field}: {curie} does not exist; look it up instead of "
                        "recalling it")
            elif result["obsolete"]:
                out.add("error", "terms", r.get("id"), f"{field}: {curie} ({result['label']}) is obsolete")
    cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False) + "\n")
    return labels


def metrics_of(doc: dict, status: dict, origin: dict[str, str], labels: dict, units: dict) -> dict:
    count = {group: len(items) for group, items in doc.items() if isinstance(items, list)}
    claims = {c["id"]: c for c in doc.get("claims") or []}
    authoring = next((a["id"] for a in doc.get("activities") or []
                      if a.get("activity_type") == "publication_authoring"), None)
    evidence = {e["id"]: e for e in doc.get("evidence_items") or []}
    accounts = doc.get("scientific_accounts") or []
    paragraph_of = {p.get("scientific_account"): p for p in doc.get("paragraphs") or []}
    proposition_groups = ("propositions", "causal_links", "genetic_associations", "causal_estimands")
    propositions = [r for g in proposition_groups for r in doc.get(g) or []]
    structured = [p for p in propositions if p.get("subject_entity") or p.get("cause") or p.get("genotype")
                  or p.get("treatment")]
    claim_accounts: dict[str, set[str]] = {}
    for a in accounts:
        for cid in a.get("component_claims") or []:
            claim_accounts.setdefault(cid, set()).add(a["id"])
    cross_unit_evidence = 0
    for c in claims.values():
        home = claim_accounts.get(c["id"], set())
        for eid in c.get("has_evidence") or []:
            for source in (evidence.get(eid) or {}).get("source_claims") or []:
                if source in claims and not (claim_accounts.get(source, set()) & home):
                    cross_unit_evidence += 1
    per_unit = {}
    for a in accounts:
        p = paragraph_of.get(a["id"]) or {}
        uid = str(p.get("location") or "").split(":")[0]
        component = [claims[c] for c in a.get("component_claims") or [] if c in claims]
        per_unit[uid] = {
            "kind": (units.get(uid) or {}).get("kind"),
            "account_kind": a.get("account_kind"),
            "characters": len((units.get(uid) or {}).get("text", "")),
            "claims": len(component),
            "claims_with_evidence": sum(1 for c in component if c.get("has_evidence")),
            "claims_with_score": sum(1 for c in component if c.get("has_score")),
            "citations": len(p.get("citations") or []),
            "framing": len(a.get("framing") or []),
            "identified_gaps": len(a.get("identified_gaps") or []),
        }
    steps = [s for x in doc.get("activities") or [] for s in x.get("steps") or []]
    participants = [q for s in steps for q in s.get("participants") or []]
    settings = [q for s in steps for q in s.get("attributes") or []]
    procedures = {
        "accounts": sum(1 for a in accounts if a.get("account_kind") == "PROCEDURE"),
        "activities_with_steps": sum(1 for x in doc.get("activities") or [] if x.get("steps")),
        "steps": len(steps),
        "steps_with_technique_term": sum(1 for s in steps if s.get("technique")),
        "steps_running_another_activity": sum(1 for s in steps if s.get("has_part")),
        "steps_with_label_only": sum(1 for s in steps if s.get("technique_label") and not s.get("technique")),
        "participants": len(participants),
        "participants_with_identifier": sum(1 for q in participants if q.get("entity")),
        "participants_with_role": sum(1 for q in participants if q.get("role")),
        "settings": len(settings),
        "settings_typed": sum(1 for q in settings if not q.get("value_label")),
        "step_pointers": sum(1 for p in doc.get("paragraphs") or [] for x in p.get("pointers") or []
                             if x.get("pointer_kind") == "STEP"),
    }
    ev = list(evidence.values())
    kinds: dict[str, dict[str, int]] = {}
    for uid, state in status.items():
        kind = (units.get(uid) or {}).get("kind", "?")
        kinds.setdefault(kind, {"encoded": 0, "declined": 0, "missing": 0})[state] += 1
    return {
        "coverage": {"in_scope": len(status), **{s: sum(1 for v in status.values() if v == s)
                                               for s in ("encoded", "declined", "missing")}},
        "coverage_by_kind": kinds,
        "accounts_by_kind": {k: sum(1 for a in accounts if (a.get("account_kind") or "none") == k)
                             for k in sorted({a.get("account_kind") or "none" for a in accounts})},
        "procedures": procedures,
        "records": count,
        "propositions": {"total": len(propositions), "structured": len(structured),
                         "with_about_entities": sum(1 for p in propositions if p.get("about_entities")),
                         "by_kind": {k: sum(1 for p in propositions if (p.get("proposition_kind") or "none") == k)
                                     for k in sorted({p.get("proposition_kind") or "none" for p in propositions})},
                         "with_contexts": sum(1 for p in propositions if p.get("contexts")),
                         "with_relation_kind": sum(1 for p in propositions if p.get("relation_kind"))},
        "claims": {"total": len(claims), "with_evidence": sum(1 for c in claims.values() if c.get("has_evidence")),
                   "with_assertion_strength": sum(1 for c in claims.values() if c.get("assertion_strength")),
                   "with_figure_or_table": sum(1 for c in claims.values() if c.get("source_locator")),
                   "anchored": len({c.get("target_id") for p in doc.get("paragraphs") or []
                                    for c in p.get("citations") or []} & set(claims)),
                   "with_score": sum(1 for c in claims.values() if c.get("has_score")),
                   "with_direction": sum(1 for c in claims.values() if c.get("direction")),
                   "in_more_than_one_account": sum(1 for s in claim_accounts.values() if len(s) > 1),
                   "generating_activities": len({c.get("was_generated_by") for c in claims.values()}),
                   "generated_by_a_named_experiment": sum(
                       1 for c in claims.values()
                       if c.get("was_generated_by") and c.get("was_generated_by") != authoring),
                   "attributed_to": sorted({len(c.get("was_attributed_to") or []) for c in claims.values()}),
                   "in_no_account": sum(1 for c in claims if c not in claim_accounts)},
        "evidence": {"total": len(ev), "with_snippet": sum(1 for e in ev if e.get("snippet")),
                     "with_reference": sum(1 for e in ev if e.get("reference")),
                     "with_source_claims": sum(1 for e in ev if e.get("source_claims")),
                     "with_contexts": sum(1 for e in ev if e.get("contexts")),
                     "with_design": sum(1 for e in ev if e.get("evidence_design")),
                     "source_claims_from_another_unit": cross_unit_evidence},
        "scores": {"total": len(doc.get("claim_scores") or []),
                   "with_unit": sum(1 for x in doc.get("claim_scores") or [] if x.get("unit")),
                   "with_bound": sum(1 for x in doc.get("claim_scores") or [] if x.get("value_qualifier")),
                   "with_interval": sum(1 for x in doc.get("claim_scores") or [] if x.get("interval_type")),
                   "with_p_value": sum(1 for x in doc.get("claim_scores") or [] if x.get("p_value") is not None),
                   "with_sample_size": sum(1 for x in doc.get("claim_scores") or [] if x.get("sample_size"))},
        "paragraphs": {"total": len(doc.get("paragraphs") or []),
                       "pointers": sum(len(p.get("pointers") or []) for p in doc.get("paragraphs") or []),
                       "describing": sum(1 for p in doc.get("paragraphs") or [] if p.get("describes"))},
        "shared_records": sum(1 for f in origin.values() if f == "shared.yaml"),
        "terms_checked": labels,
        "per_unit": per_unit,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--dapper", help="DAPPER checkout to check against (default: the one this script is in)")
    parser.add_argument("--offline", action="store_true", help="skip ontology-term lookups")
    parser.add_argument("--unit", help="check one unit file (with shared.yaml) instead of the whole paper")
    parser.add_argument("--extractor", default=EXTRACTOR_AGENT, help="IRI of the agent the accounts are attributed to")
    parser.add_argument("--version", default="1", help="version label of this encoding of the paper (default 1)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    ws = args.workspace.resolve()
    root = find_dapper(args.dapper)
    for sub in ("identity", "tools", "lint"):
        sys.path.insert(0, str(root / sub))
    import dapper_identity as di
    import lint_provenance as lp
    from scientific_claims import check_scientific_content, index_document

    out = Check()
    doc, origin = merge(ws, args.unit, out)
    if args.unit and f"{args.unit}.yaml" not in origin.values():
        out.add("error", "coverage", args.unit, f"output/units/{args.unit}.yaml has no records")
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    sv = di.load_schema(root / "schema" / "dapper.yaml")
    modern = "AccountCollection" in sv.all_classes()  # a DAPPER with the paper-encoding classes
    complete_paragraphs(ws, doc, out)
    status = coverage(ws, doc, args.unit, out)
    if modern:
        supply_paper_structure(ws, doc, args.version, out)
        supply_step_pointers(doc, out)
        check_kinds(ws, doc, out)
        check_procedures(doc, out)
        check_conventions(doc, out)
    skeleton = provenance_skeleton(doc, units) if modern else []
    provenance = check_provenance(ws, doc, skeleton, out) if not args.unit else None
    supply_defaults(doc, args.extractor)
    prune_fixed(doc)
    check_quotes(ws, doc, out)
    check_references(ws, doc, out)
    labels = {} if args.offline else check_terms(ws, doc, out)
    drop_model_prefixes(doc, sv)
    unknown = di.unknown_node_groups(doc)
    for group, n in unknown.items():
        out.add("error", "group", group, f"{n} record(s) under a group key DAPPER does not know")
    minted = deepcopy(doc)
    mapping: dict[str, str] = {}
    try:
        mapping = di.assign_ids(minted, sv)
    except Exception as exc:
        out.add("error", "identity", "document", f"ids could not be assigned: {exc}")
        minted = None
    if minted is not None:
        back = {new: old for old, new in mapping.items()}

        def draft(where: str) -> str:
            for new, old in back.items():
                if new in where:
                    where = where.replace(new, old)
            return where

        for problem in di.verify(minted, sv):
            out.add("error", "identity", "document", draft(problem))
        for where, problem in check_scientific_content(index_document(minted)):
            out.add("error", "content", draft(where), draft(problem))
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "paper.yaml"
            target.write_text(yaml.safe_dump(minted, sort_keys=False, allow_unicode=True))
            vocab = lp.Vocabulary.build(sv, yaml.safe_load(lp.PROFILES_PATH.read_text()))
            report = lp.lint(target, vocab, sv, lp.build_validator(root / "schema" / "dapper.yaml"),
                             profile_name="account-collection" if modern else "scientific-account")
            for f in report.findings:
                # The lint profile runs the same content checks as above; report each problem once.
                if f.check == "scientific-content":
                    continue
                # 0.3.0-a1's scientific-account profile allows one account per document; a paper has many.
                if f.check == "terminal" and "ScientificAccount" in f.message and "at most 1" in f.message:
                    out.add("note", "lint:terminal", "document", "the scientific-account profile allows one "
                            "account per document; a paper encoding holds one per unit (not counted as an error)")
                    continue
                # One unit checked alone does not use every shared record; the whole-paper run decides those.
                # The fetch and the article's authoring are where the trace starts: they have no inputs to declare.
                if f.check == "activity-inputs" and any(
                        rid in draft(f.where) for rid, file in origin.items() if file == "fixed_records.yaml"):
                    continue
                # While units are still being written, a shared record may be waiting for the unit that uses it.
                if args.unit and f.check == "reachability" and any(
                        rid in draft(f.where) for rid, file in origin.items()
                        if file in ("shared.yaml", "fixed_records.yaml")):
                    continue
                # A reported experiment often names no input. A reminder, not a fault.
                if f.check == "activity-inputs":
                    out.add("note", "lint:activity-inputs", draft(f.where), draft(f.message) + ". If the paper "
                            "names a dataset, a cohort, a tool or a method paper it used, record that with a "
                            "used edge; otherwise leave it")
                    continue
                out.add(f.severity, f"lint:{f.check}", draft(f.where), draft(f.message))
        if not args.unit:  # a one-unit check must not replace the whole paper's minted document
            (ws / "output" / "minted.yaml").write_text(yaml.safe_dump(minted, sort_keys=False, allow_unicode=True,
                                                                      width=120))
            (ws / "output" / "id_map.json").write_text(json.dumps(mapping, indent=2) + "\n")
            metrics = metrics_of(minted, status, {mapping.get(k, k): v for k, v in origin.items()}, labels, units)
            if provenance is not None:
                metrics["provenance"] = provenance
            (ws / "output" / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")
            (ws / "output" / "provenance.skeleton.json").write_text(json.dumps(skeleton, indent=1, ensure_ascii=False) + "\n")
    if args.unit:
        # Keep what names a record of this unit, of shared.yaml or of no file; drop other units' business.
        mine = {rid for rid, file in origin.items() if file in (f"{args.unit}.yaml", "shared.yaml")}
        others = {rid for rid, file in origin.items() if file.endswith(".yaml") and rid not in mine
                  and file not in ("fixed_records.yaml",)}

        def concerns_unit(finding: dict) -> bool:
            where = finding["where"]
            if any(rid in where for rid in mine) or where == args.unit:
                return True
            return not any(rid in where for rid in others) and where not in units
        out.findings = [f for f in out.findings if concerns_unit(f)]
    summary = {"errors": out.errors(), "warnings": sum(1 for f in out.findings if f["severity"] == "warning"),
               "coverage": {s: sum(1 for v in status.values() if v == s) for s in ("encoded", "declined", "missing")}}
    if not args.unit:
        (ws / "output" / "check.json").write_text(json.dumps({"summary": summary, "status": status,
                                                              "findings": out.findings}, indent=2) + "\n")
    if not args.quiet:
        notes = [f for f in out.findings if f["severity"] == "note"]
        for f in [f for f in out.findings if f["severity"] != "note"] + notes[:3]:
            print(f"  {f['severity'].upper():7} [{f['check']}] {f['where']}\n           {f['message']}")
        if len(notes) > 3:
            print(f"  … and {len(notes) - 3} more note(s) in output/check.json")
        c = summary["coverage"]
        print(f"\n{c['encoded']} encoded, {c['declined']} declined, {c['missing']} missing; "
              f"{summary['errors']} error(s), {summary['warnings']} warning(s)")
    return 1 if out.errors() else 0


if __name__ == "__main__":
    sys.exit(main())
