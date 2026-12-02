#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "rdflib", "linkml-runtime", "linkml", "ruamel.yaml"]
# ///
"""Check a paper encoding: merge it, mint it, lint it, and measure what a script can measure.

    uv run check_paper.py --workspace runs/ets2 [--dapper /path/to/dapper] [--offline] [--unit main-03]

Reads `paper/` (written by prepare_paper.py) and the encoder's `output/`:

    output/shared.yaml           records several units use (optional)
    output/units/<unit>.yaml     one file per encoded unit: one ScientificAccount, one Paragraph, their records
    output/declined.json         [{"unit": ..., "reason": ..., "attempted": ...}]
    output/could_not_express.json

Writes `output/minted.yaml` (the whole paper as one DAPPER document), `output/id_map.json`,
`output/check.json` (findings) and `output/metrics.json`. Exit status is 0 when there are no errors.

What it supplies, so the encoder does not write it (with a DAPPER that has AccountCollection):
  the publication, authors, fetched file and activities; the AccountCollection of the accounts in reading
  order; each Paragraph's pointers (from the paper's markup) and, for a legend, the figure it describes;
  and on each Claim anchored to a span that points at a figure, table or supplementary item, that item in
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
                "NCIT": "ncit", "RO": "ro"}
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
        if unit.get("item") and unit["item"] not in (p.get("describes") or []):
            p["describes"] = (p.get("describes") or []) + [unit["item"]]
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
            "characters": len((units.get(uid) or {}).get("text", "")),
            "claims": len(component),
            "claims_with_evidence": sum(1 for c in component if c.get("has_evidence")),
            "claims_with_score": sum(1 for c in component if c.get("has_score")),
            "citations": len(p.get("citations") or []),
            "framing": len(a.get("framing") or []),
            "identified_gaps": len(a.get("identified_gaps") or []),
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
        check_conventions(doc, out)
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
            (ws / "output" / "metrics.json").write_text(json.dumps(
                metrics_of(minted, status, {mapping.get(k, k): v for k, v in origin.items()}, labels, units),
                indent=2, ensure_ascii=False) + "\n")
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
