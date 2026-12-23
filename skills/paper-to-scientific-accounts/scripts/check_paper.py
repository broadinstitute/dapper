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
    output/gaps/<gap>.yaml       with --gaps, in place of units/: one file per knowledge gap the paper addresses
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

With --gaps it checks a knowledge-gap encoding (the paper-to-gap-accounts skill) instead: one arguing account
per knowledge gap the paper addresses, in `output/gaps/<gap>.yaml`, expressed by one Paragraph for each unit of
the paper it quotes. There is no unit coverage: a unit nothing quotes is simply not in the encoding. In place
of `coverage` and `kind` it checks:
  gap         every account is framed by a KnowledgeGap that carries an impact rating; the gap and every
              component Claim are quoted from the paper by a Paragraph of the account; the account names the
              Claims that answer the gap, and each can be followed to what backs it
"""
from __future__ import annotations

import argparse
import json
import os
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
GAP_EXTRACTOR_AGENT = "urn:dapper:agent:paper-to-gap-accounts"
# The scale the gap skill rates impact on; the checker supplies it, so an encoder writes only the value.
IMPACT_SCALE = (1, 5)
PUBLICATION = "urn:paper:publication"
ACTIVITY_AUTHORING = "urn:paper:activity-authoring"
ACTIVITY_EXTRACTION = "urn:paper:activity-extraction"
# Prefixes an encoding may use beyond the schema's own; written into the merged document.
EXTRA_PREFIXES = {
    "HGNC.SYMBOL": "https://identifiers.org/hgnc.symbol:",
    "HGNC": "https://identifiers.org/hgnc:",
    "dbSNP": "https://identifiers.org/dbsnp:",
    "MGI": "http://www.informatics.jax.org/accession/MGI:",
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
                "BFO": "bfo", "EUPATH": "eupath", "MmusDv": "mmusdv", "HsapDv": "hsapdv"}
PROSE_FIELDS = ("statement", "explanation", "context", "closing_remarks", "text", "gap_description", "description",
                "scope", "interpretation")


def normalise(text: str) -> str:
    return " ".join((text or "").split())


def find_dapper(explicit: str | None) -> Path:
    """The DAPPER checkout: --dapper, else $DAPPER_HOME, else the checkout this script sits in."""
    candidates = [Path(explicit).expanduser()] if explicit else []
    if os.environ.get("DAPPER_HOME"):
        candidates.append(Path(os.environ["DAPPER_HOME"]).expanduser())
    candidates += [p for p in HERE.parents]
    for c in candidates:
        if (c / "schema" / "dapper.yaml").exists() and (c / "identity" / "dapper_identity.py").exists():
            return c.resolve()
    sys.exit("cannot find a DAPPER checkout: set DAPPER_HOME to your DAPPER clone, or pass --dapper /path/to/dapper")


def skill_version(skill_dir: Path) -> str | None:
    """metadata.version from a skill's SKILL.md front matter."""
    text = (skill_dir / "SKILL.md").read_text() if (skill_dir / "SKILL.md").exists() else ""
    if not text.startswith("---"):
        return None
    front = yaml.safe_load(text.split("---", 2)[1]) or {}
    version = (front.get("metadata") or {}).get("version")
    return str(version) if version is not None else None


def check_versions(root: Path, skill_dir: Path = HERE.parent) -> None:
    """Refuse to run when the skill and the DAPPER checkout are different releases."""
    mine = skill_version(skill_dir)
    schema = yaml.safe_load((root / "schema" / "dapper.yaml").read_text()) or {}
    theirs = str(schema.get("version")) if schema.get("version") is not None else None
    if mine and theirs and mine != theirs:
        sys.exit(f"this skill is version {mine} but the DAPPER checkout at {root} is {theirs}: bring both to the "
                 f"same release (see docs/guides/paper-skills.md in DAPPER)")


class _Loader(yaml.SafeLoader):
    """Reads `5e-9` and `1.2e9` as numbers. YAML 1.1 wants a point and a signed exponent, and gives text without."""


_Loader.add_implicit_resolver("tag:yaml.org,2002:float", re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)[eE][-+]?\d+$"),
                              list("-+0123456789."))


def load_yaml(path: Path) -> dict:
    data = yaml.load(path.read_text(), Loader=_Loader) or {}  # noqa: S506 (a SafeLoader)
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


def merge(ws: Path, only: str | None, out: Check, folder: str = "units") -> tuple[dict, dict[str, str]]:
    """One document from the fixed records, shared.yaml and every unit (or gap) file. Returns it and {record id: file}."""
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
    files += sorted((ws / "output" / folder).glob("*.yaml"))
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


def check_reference_shapes(doc: dict, sv, di, out: Check) -> None:
    """A field that names another record holds that record's id. An encoder sometimes writes the record itself
    there (a ClaimScore as a mapping under a Claim's `has_score`), and every later step that looks the id up
    would fail on it. Report each such entry and take it out, so the rest of the check still runs."""
    group_of = {class_name: group for group, class_name in di.DOC_GROUPS.items()}
    for _, class_name, node in di._iter_nodes(doc):
        if not isinstance(node, dict):
            continue
        for slot, value in list(node.items()):
            if value is None or not di._is_reference_slot(sv, class_name, slot):
                continue
            entries = value if isinstance(value, list) else [value]
            wrong = [v for v in entries if not isinstance(v, str)]
            if not wrong:
                continue
            target = sv.induced_slot(slot, class_name).range
            home = f" under `{group_of[target]}:`" if target in group_of else " in the group of its class"
            what = "a record" if isinstance(wrong[0], dict) else f"{type(wrong[0]).__name__} {wrong[0]!r}"
            out.add("error", "reference", node.get("id", class_name),
                    f"`{slot}` holds {what} where an id belongs ({len(wrong)} of {len(entries)} entr"
                    f"{'y' if len(entries) == 1 else 'ies'}): write the record{home} with an `id`, and name "
                    f"that id in `{slot}`")
            kept = [v for v in entries if isinstance(v, str)]
            if isinstance(value, list):
                node[slot] = kept
            else:
                del node[slot]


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
        elif not expected and kind not in ARGUING + ("MODEL",) and unit.get("kind") in ("abstract", "main"):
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
    """Every step of an Activity a PROCEDURE or MODEL account describes is quoted from some paragraph."""
    quoted = {(x.get("target"), x.get("locator")) for p in doc.get("paragraphs") or []
              for x in p.get("pointers") or [] if x.get("pointer_kind") == "STEP"}
    activities = {a["id"]: a for a in doc.get("activities") or [] if a.get("id")}
    for a in doc.get("scientific_accounts") or []:
        if a.get("account_kind") not in ("PROCEDURE", "MODEL"):
            continue
        for target in a.get("describes") or []:
            steps = (activities.get(target) or {}).get("steps") or []
            if target in activities and not steps:
                out.add("error", "kind", a.get("id"), f"{target} has no steps: a {a['account_kind']} account describes "
                        "an Activity by its steps (docs/guides/procedures.md)")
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
# AccessLevelEnum (schema/core.yaml): what counts as open for level 2. OPEN and RESTRICTED are the round-4 ledger's
# words, read as public and controlled.
OPEN_ACCESS = ("public", "registered")
ACCESS = OPEN_ACCESS + ("controlled", "embargoed", "in_place", "mixed")
LEGACY_ACCESS = {"OPEN": "public", "RESTRICTED": "controlled"}
# SourceDataStatusEnum (schema/core.yaml): what a search for a display's data found.
SOURCE_DATA_STATUS = ("RELEASED", "NOT_OPEN", "ON_REQUEST", "NO_SOURCE_DATA")
BOUNDS = ("GREATER_THAN", "AT_LEAST", "LESS_THAN", "AT_MOST")
# A paper's own figures and tables, by the name the checker gives their Files: "Fig. 2", "Extended Data Table 1".
DISPLAY_NAME = re.compile(r"^(?:(?:Extended Data|Supplementary)\s+)?(?:Fig\.?|Figure|Table)\s*S?\d+[A-Za-z]?$", re.I)
# EDAM:format_3857, the Common Workflow Language
CWL = ("EDAM:format_3857", "http://edamontology.org/format_3857", "http://identifiers.org/edam/format_3857")


def provenance_skeleton(doc: dict, units: dict) -> list[dict]:
    """Every item a provenance trace accounts for: each ClaimScore of a Claim, and each figure panel or table a
    Claim was derived from. Built from the records, so the trace cannot choose its own denominator. A Claim
    derived from a Panel record names the panel; one derived from a figure's File names its panels in
    `source_locator` ("Fig. 2b; Fig. 2c"). Every figure and table of the paper is also an item (kind `display`),
    whether or not a Claim uses it: a trace says where its data are, or that it found none."""
    claims = doc.get("claims") or []
    scores = {x["id"]: x for x in doc.get("claim_scores") or [] if x.get("id")}
    unit_of_claim = {}
    accounts = {a["id"]: a for a in doc.get("scientific_accounts") or [] if a.get("id")}
    for p in doc.get("paragraphs") or []:
        uid = str(p.get("location") or "").split(":")[0]
        for cid in (accounts.get(p.get("scientific_account")) or {}).get("component_claims") or []:
            unit_of_claim.setdefault(cid, uid)
    files = {f["id"]: f for f in doc.get("files") or [] if str(f.get("id", "")).startswith("urn:paper:item-")}
    panels = {x["id"]: x for x in doc.get("panels") or [] if x.get("id")}
    items, seen = [], set()

    def add(key: str, item: dict, claim: str) -> None:
        if key not in seen:
            seen.add(key)
            items.append({"item": key, **item, "claims": [claim], "unit": unit_of_claim.get(claim)})
            return
        for it in items:
            if it["item"] == key and claim not in it["claims"]:
                it["claims"].append(claim)

    for c in claims:
        for sid in c.get("has_score") or []:
            x = scores.get(sid)
            if x and sid not in seen:
                seen.add(sid)
                items.append({"item": f"score:{sid}", "kind": "number", "claim": c["id"], "unit": unit_of_claim.get(c["id"]),
                              "value": x.get("value"), "units": x.get("unit"), "metric": x.get("metric"),
                              "statistics": {k: x[k] for k in ("p_value", "sample_size", "interval_lower", "interval_upper")
                                             if x.get(k) is not None} or None,
                              "shown_in": c.get("source_locator")})
        labels = [label.strip() for label in str(c.get("source_locator") or "").split(";") if label.strip()]
        covered = set()  # labels a Panel record of this Claim already stands for
        for fid in c.get("was_derived_from") or []:
            panel = panels.get(fid)
            if panel:
                figure = files.get(panel.get("part_of")) or {}
                label = f"{figure.get('name') or panel.get('part_of')}{panel.get('panel_label', '')}"
                covered.add(label.replace(" ", ""))
                add(f"panel:{fid}", {"kind": "panel", "panel": fid, "file": panel.get("part_of"), "label": label}, c["id"])
        for fid in c.get("was_derived_from") or []:
            f = files.get(fid)
            if not f or fid in panels:
                continue
            name = f.get("name") or fid
            kind = "table" if "table" in name.lower() else "panel" if "fig" in name.lower() else "supplementary"
            mine = [label for label in labels if label.startswith(name)]
            if mine and all(label.replace(" ", "") in covered for label in mine):
                continue
            for label in [label for label in mine if label.replace(" ", "") not in covered] or [name]:
                if label == name and DISPLAY_NAME.match(name):
                    continue  # the whole figure or table: its `display` item accounts for it
                add(f"{kind}:{label}", {"kind": kind, "file": fid, "label": label}, c["id"])
    users: dict[str, list[str]] = {}
    for c in claims:
        for fid in c.get("was_derived_from") or []:
            target = (panels.get(fid) or {}).get("part_of") or fid
            users.setdefault(target, []).append(c["id"])
    for fid, f in files.items():
        name = str(f.get("name") or "")
        if DISPLAY_NAME.match(name):
            items.append({"item": f"display:{fid}", "kind": "display", "file": fid, "label": name,
                          "display": "table" if "table" in name.lower() else "figure",
                          "claims": sorted(set(users.get(fid, []))), "unit": None})
    return items


def _same_number(found, value, qualifier, approximate: bool = False) -> bool:
    """Whether a located value is the reported number, allowing for how the paper rounded it (and a percentage
    reported from a fraction). An approximate bound ("less than around 30") allows 10% beyond the bound."""
    try:
        got = float(str(found).replace(",", "").replace("−", "-").strip().rstrip("%"))
        want = float(value)
    except (TypeError, ValueError):
        return False
    text = repr(value) if isinstance(value, float) else str(value)
    decimals = len(text.split(".")[1]) if "." in text else 0
    tolerance = 0.5 * 10 ** -decimals
    if qualifier == "APPROXIMATELY" or (approximate and qualifier in BOUNDS):
        tolerance = max(tolerance, abs(want) * 0.1)
    if qualifier in ("GREATER_THAN", "AT_LEAST"):
        return got >= want - tolerance or got * 100 >= want - tolerance
    if qualifier in ("LESS_THAN", "AT_MOST"):
        return got <= want + tolerance or got * 100 <= want + tolerance
    return abs(got - want) <= tolerance or abs(got * 100 - want) <= tolerance


def _score_numbers(score: dict) -> list[tuple[str, object, str | None]]:
    """The numbers a located value may be: a score's value when it has one, and only then; for a score with no
    point estimate, its statistics. A P value reported as a bound is matched as the number printed, not as any
    number within the bound, except a printed zero ("0.0000") whose precision puts it below the bound."""
    if score.get("value") is not None:
        qualifier = score.get("value_qualifier")
        if score.get("value_approximate") and qualifier in BOUNDS:
            qualifier = (qualifier, True)
        return [("value", score["value"], qualifier)]
    out = []
    for key in ("interval_lower", "interval_upper", "sample_size"):
        if score.get(key) is not None:
            out.append((key, score[key], None))
    if score.get("p_value") is not None:
        bound = score.get("p_value_qualifier") in ("LESS_THAN", "AT_MOST")
        out.append(("p_value", score["p_value"], "PRINTED_ZERO_BELOW" if bound else None))
    return out


def _read_source(ws: Path, source: dict, ids: dict, number: bool, where: str, out: Check):
    """Read what a ledger's value_source points at, under sources/. For a number it names a ValueLocator record
    (a byte span of a text file, or a cell of a workbook) and returns (value_text, True) when the file holds it
    there; the round-4 form {sheet, cell} is still read, with a warning. For a panel or table it names the
    file, and the sheet of a workbook, that hold the plotted or tabulated data: (text, True) when the sheet, the
    table's first cell or the cell given holds something; a file that is not a table needs the cell."""
    import locate_in_data as lid  # tools/, on the path
    rel = Path(str(source.get("path") or ""))
    file_path = (ws / rel).resolve()
    if not str(file_path).startswith(str((ws / "sources").resolve())) or not file_path.exists():
        out.add("error", "provenance", where, "value_source.path must be a file under sources/ in the workspace, as fetched")
        return None, False
    if source.get("file_record") and source["file_record"] not in ids:
        out.add("error", "provenance", where, f"value_source.file_record {source['file_record']} is no record")
        return None, False
    workbook = file_path.suffix.lower() in lid.WORKBOOK_SUFFIXES
    locator_id = source.get("locator")
    if locator_id:
        group, locator = ids.get(locator_id, (None, None))
        if group != "value_locators":
            out.add("error", "provenance", where, f"value_source.locator {locator_id!r} is not a ValueLocator of the trace")
            return None, False
        try:
            problem = lid.check(locator, file_path)
        except Exception as exc:
            problem = f"cannot be read: {exc}"
        if problem:
            out.add("error", "provenance", where, f"{locator_id}: {problem}, not {locator.get('value_text')!r}")
            return None, False
        return locator.get("value_text"), True
    if number:
        out.add("warning", "provenance", where, "a number's value_source names a ValueLocator (tools/locate_in_data.py) "
                "in value_source.locator; sheet and cell alone are the round-4 form")
    try:
        if source.get("cell"):
            found = lid.read_cell(file_path, source.get("sheet"), source["cell"]) if workbook else lid.locate(
                file_path, cell=source["cell"], delimiter=None if file_path.suffix.lower() in lid.TEXT_SUFFIXES
                else "\t")["value_text"]
        elif number:
            out.add("error", "provenance", where, "a number's value_source names a ValueLocator")
            return None, False
        elif workbook:
            import openpyxl
            book = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            if source.get("sheet") not in book.sheetnames:
                raise ValueError(f"no sheet {source.get('sheet')!r} (sheets: {', '.join(book.sheetnames[:12])})")
            found = next((v for row in book[source["sheet"]].iter_rows(values_only=True) for v in row
                          if v not in (None, "")), None)
        elif file_path.suffix.lower() in lid.TEXT_SUFFIXES:
            found = lid.locate(file_path, cell="A1")["value_text"]  # a table: its first cell holds something
        else:
            out.add("error", "provenance", where, "a panel's or table's value_source is a workbook (with its sheet) or "
                    "a .csv or .tsv file; for another file give the cell that starts its data")
            return None, False
    except Exception as exc:
        out.add("error", "provenance", where, f"value_source cannot be read: {exc}")
        return None, False
    if found in (None, ""):
        out.add("error", "provenance", where, f"{rel} {source.get('sheet') or ''}!{source.get('cell') or ''} holds nothing")
        return None, False
    return found, True


def _matches(found, value, qualifier) -> bool:
    if qualifier == "PRINTED_ZERO_BELOW":
        # "P < 0.001" read where the output prints 0.0000: a zero at d decimals is below 0.5e-d, which is below
        # the bound. Any other printed number must be the bound itself.
        text = str(found).strip()
        if re.fullmatch(r"0\.0+", text) and 0.5 * 10 ** -(len(text) - 2) < float(value):
            return True
        return _same_number(found, value, None)
    if isinstance(qualifier, tuple):
        return _same_number(found, value, qualifier[0], approximate=qualifier[1])
    return _same_number(found, value, qualifier)


def _bytes_of(ws: Path, record: dict | None) -> Path | None:
    """The fetched bytes of a File record under sources/: its location or filename, relative to the workspace or
    to sources/, or the one file of that name under sources/."""
    if not record:
        return None
    root = (ws / "sources").resolve()
    for key in ("location", "filename"):
        value = record.get(key)
        if not value or "://" in str(value):
            continue
        for candidate in (ws / str(value), ws / "sources" / str(value)):
            candidate = candidate.resolve()
            if str(candidate).startswith(str(root)) and candidate.is_file():
                return candidate
    if record.get("filename"):
        hits = [p for p in root.rglob(str(record["filename"])) if p.is_file()]
        if len(hits) == 1:
            return hits[0]
    return None


def _read_derivation(ws: Path, derivation_id: str, ids: dict, where: str, out: Check):
    """Recompute a ValueDerivation of the trace from its files: (result, True), or (None, False) with an error."""
    import locate_in_data as lid  # tools/, on the path
    group, derivation = ids.get(derivation_id, (None, None))
    if group != "value_derivations":
        out.add("error", "provenance", where, f"value_source.derivation {derivation_id!r} is not a ValueDerivation of "
                "the trace")
        return None, False
    locators = {r_id: r for r_id, (g, r) in ids.items() if g == "value_locators"}

    def path_of(file_id):
        group, record = ids.get(file_id, (None, None))
        return _bytes_of(ws, record) if group == "files" else None

    derivations = {r_id: r for r_id, (g, r) in ids.items() if g == "value_derivations"}
    result, problem = lid.check_derivation(derivation, locators, path_of, derivations)
    if problem:
        out.add("error", "provenance", where, f"{derivation_id}: {problem}")
        return None, False
    return result, True


def check_pipelines(ws: Path, doc: dict, out: Check) -> dict:
    """Each Activity that ran a Pipeline: the Pipeline and its definition file exist in the workspace, and for a
    CWL definition every `port` an edge names is one of the workflow's inputs (for what the Activity used) or
    outputs (for what it generated). The definition is read, never run."""
    ids = {r.get("id"): (g, r) for g, r in records(doc)}
    summary = {"pipelines": 0, "by_origin": {}, "activities": 0, "ports_checked": 0}
    for pipeline in doc.get("pipelines") or []:
        summary["pipelines"] += 1
        origin = pipeline.get("origin") or "?"
        summary["by_origin"][origin] = summary["by_origin"].get(origin, 0) + 1
    for activity in doc.get("activities") or []:
        pid = activity.get("pipeline")
        if not pid:
            continue
        where = activity.get("id")
        summary["activities"] += 1
        group, pipeline = ids.get(pid, (None, None))
        if group != "pipelines":
            out.add("error", "pipeline", where, f"pipeline {pid!r} is not a Pipeline record")
            continue
        group, definition = ids.get(pipeline.get("definition"), (None, None))
        if group != "files":
            out.add("error", "pipeline", pid, f"definition {pipeline.get('definition')!r} is not a File record")
            continue
        path = None
        for key in ("location", "filename"):
            value = definition.get(key)
            if value and "://" not in str(value):
                candidate = (ws / str(value)).resolve()
                if str(candidate).startswith(str(ws.resolve())) and candidate.is_file():
                    path = candidate
                    break
        if path is None:
            out.add("error", "pipeline", pid, "the definition File's location must be the definition file's path in "
                    "the workspace (output/pipelines/<name>.cwl, or under sources/ for the authors' own)")
            continue
        if definition.get("sha256"):
            import hashlib
            if hashlib.sha256(path.read_bytes()).hexdigest() != definition["sha256"]:
                out.add("error", "pipeline", pid, f"{path.name} is not the bytes the definition File's sha256 names")
        used = [(e.get("object"), e.get("port")) for e in doc.get("used_edges") or []
                if e.get("subject") == activity.get("id") and e.get("port")]
        made = [(e.get("subject"), e.get("port")) for e in doc.get("was_generated_by_edges") or []
                if e.get("object") == activity.get("id") and e.get("port")]
        if pipeline.get("workflow_language") not in CWL:
            if used or made:
                out.add("warning", "pipeline", pid, "ports are checked against CWL definitions only")
            continue
        try:
            cwl = yaml.safe_load(path.read_text())
        except Exception as exc:
            out.add("error", "pipeline", pid, f"{path.name} is not YAML: {exc}")
            continue
        if isinstance(cwl, dict) and "$graph" in cwl:
            graph = cwl["$graph"]
            cwl = next((x for x in graph if str(x.get("id", "")).lstrip("#") == "main"), graph[0] if graph else {})

        def port_ids(section) -> set[str]:
            value = (cwl or {}).get(section) or {}
            names = value.keys() if isinstance(value, dict) else [x.get("id") for x in value if isinstance(x, dict)]
            return {str(n).split("#")[-1].split("/")[-1] for n in names if n}

        if not isinstance(cwl, dict) or cwl.get("class") not in ("Workflow", "CommandLineTool", "ExpressionTool"):
            out.add("error", "pipeline", pid, f"{path.name} is not a CWL Workflow or CommandLineTool")
            continue
        inputs, outputs = port_ids("inputs"), port_ids("outputs")
        for entity, port in used:
            summary["ports_checked"] += 1
            if port not in inputs:
                out.add("error", "pipeline", where, f"{entity} fills port {port!r}, which is not an input of "
                        f"{path.name} ({', '.join(sorted(inputs)) or 'none'})")
        for entity, port in made:
            summary["ports_checked"] += 1
            if port not in outputs:
                out.add("error", "pipeline", where, f"{entity} is port {port!r}, which is not an output of "
                        f"{path.name} ({', '.join(sorted(outputs)) or 'none'})")
    return summary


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
    read_by = {"byte span": 0, "workbook cell": 0, "sheet and cell (round-4 form)": 0, "computed from cells": 0,
               "data file of a panel or table": 0}
    source_data: dict[str, dict[str, int]] = {}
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
        number = items[key]["kind"] == "number"
        if source and source.get("derivation"):
            if not number:
                out.add("error", "provenance", where, "a derivation computes a number; a panel or table names its file")
                found, read = None, False
            else:
                found, read = _read_derivation(ws, source["derivation"], ids, where, out)
            if read:
                score = scores.get(key.split(":", 1)[1]) or {}
                numbers = _score_numbers(score)
                if any(_matches(found, v, q) for _, v, q in numbers):
                    verified = True
                    if source["derivation"] not in (score.get("value_derivations") or []):
                        score.setdefault("value_derivations", []).append(source["derivation"])
                    read_by["computed from cells"] += 1
                else:
                    out.add("error", "provenance", where, f"the derivation gives {found!r}, none of the score's "
                            f"numbers ({', '.join(f'{k} {v}' for k, v, _ in numbers) or 'it reports none'})")
        elif source:
            found, read = _read_source(ws, source, ids, number, where, out)
            if read and number:
                score = scores.get(key.split(":", 1)[1]) or {}
                numbers = _score_numbers(score)
                if any(_matches(found, v, q) for _, v, q in numbers):
                    verified = True
                    # what the trace read becomes part of the record: the score names its locator, not part of its id
                    if source.get("locator") and source["locator"] not in (score.get("value_locators") or []):
                        score.setdefault("value_locators", []).append(source["locator"])
                    loc = (ids.get(source.get("locator")) or (None, {}))[1]
                    read_by["byte span" if loc.get("byte_start") is not None else "workbook cell" if loc.get("cell")
                            else "sheet and cell (round-4 form)"] += 1
                else:
                    out.add("error", "provenance", where, f"the located value {found!r} is none of the score's numbers "
                            f"({', '.join(f'{k} {v}' for k, v, _ in numbers) or 'it reports none'})")
            elif read:
                verified = True
                read_by["data file of a panel or table"] += 1
                # a Panel record keeps where its data are (not part of its id)
                panel = (ids.get(items[key].get("panel")) or (None, None))[1]
                if panel is not None and source.get("file_record"):
                    if source["file_record"] not in (panel.get("source_data") or []):
                        panel.setdefault("source_data", []).append(source["file_record"])
                    if source.get("sheet"):
                        panel["source_data_sheet"] = source["sheet"]
        if not number:
            status = _source_data_status(e, items[key], ids, verified, where, out)
            if status:
                row = source_data.setdefault(items[key]["kind"], {s: 0 for s in SOURCE_DATA_STATUS})
                row[status] += 1
        data = e.get("data") or []
        open_data = restricted = False
        for d in data:
            record = d.get("record") if isinstance(d, dict) else None
            if record not in ids or ids[record][0] not in ("datasets", "files"):
                out.add("error", "provenance", where, f"data record {record!r} must be a Dataset or File of the encoding")
                continue
            # a Dataset says its own access; a File (no access_level) takes the ledger's
            access = ids[record][1].get("access_level") or LEGACY_ACCESS.get(d.get("access"), d.get("access"))
            if access not in ACCESS:
                out.add("error", "provenance", where, f"the access of {record} must be one of {', '.join(ACCESS)}: "
                        "set access_level on the Dataset, or `access` here for a File")
                continue
            open_data |= access in OPEN_ACCESS
            restricted |= access not in OPEN_ACCESS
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
                # the authors' own workflow file, read at a commit, is pinned code; a reconstruction is not
                pipeline = (ids.get(ids[activity][1].get("pipeline")) or (None, {}))[1]
                authored = (pipeline.get("origin") == "AUTHORS" and bool(pipeline.get("repo_url"))
                            and bool(re.fullmatch(r"[0-9a-f]{7,40}", str(pipeline.get("code_version") or ""))))
                reconstructed = (bool(ids[activity][1].get("steps")) and quoted) or pinned or authored
        if verified:
            level = 3
        elif open_data and not restricted and reconstructed:
            level = 2  # every input open: one open input beside controlled ones does not make the item rebuildable
        elif open_data or restricted or reconstructed:
            level = 1
        elif not source and not data and not activity and not normalise(e.get("untraceable_reason")) \
                and not normalise(e.get("source_data_searched")):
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
    displays = [it for it in skeleton if it["kind"] == "display"]
    unlabelled = [it["label"] for it in displays if it["item"] not in level_of]
    if level_of and unlabelled:
        out.add("warning", "provenance", "provenance.json", f"{len(unlabelled)} figure(s) or table(s) of the paper have "
                f"no entry, so no source-data finding: {', '.join(unlabelled[:8])}{' ...' if len(unlabelled) > 8 else ''}")
    return {"levels": LEVELS, "by_kind": by_kind, "level_3_read_by": read_by, "source_data": source_data}


def _source_data_status(e: dict, item: dict, ids: dict, verified: bool, where: str, out: Check) -> str | None:
    """What the search for a display's or panel's data found, recorded on its File or Panel (not their ids)."""
    status = e.get("source_data_status")
    searched = normalise(e.get("source_data_searched"))
    if status and status not in SOURCE_DATA_STATUS:
        out.add("error", "provenance", where, f"source_data_status must be one of {', '.join(SOURCE_DATA_STATUS)}")
        return None
    if verified:
        if status and status != "RELEASED":
            out.add("error", "provenance", where, f"the data were read in a released file, so the status is RELEASED, "
                    f"not {status}")
        status = "RELEASED"
    elif status == "RELEASED":
        out.add("error", "provenance", where, "RELEASED needs a value_source the checker can read (the file, and the "
                "sheet of a workbook)")
        return None
    elif status and not searched:
        out.add("error", "provenance", where, f"{status} needs source_data_searched: where the search looked")
        return None
    elif not status:
        if item["kind"] == "display":
            out.add("error", "provenance", where, "a figure or table names its data (value_source) or says why there "
                    "are none a reader can get (source_data_status, with source_data_searched)")
        return None
    target = None
    if item["kind"] == "display" or (item["kind"] in ("supplementary", "table") and not item.get("panel")):
        # a whole figure or table, or a supplementary item: the status is the File's
        target = (ids.get(item["file"]) or (None, None))[1]
    else:
        target = (ids.get(item.get("panel")) or (None, None))[1]
        record = e.get("panel_record")
        if target is None and record:
            group, panel = ids.get(record, (None, None))
            figure = (ids.get((panel or {}).get("part_of")) or (None, {}))[1]
            label = f"{figure.get('name') or ''}{(panel or {}).get('panel_label', '')}".replace(" ", "")
            if group != "panels" or label != str(item.get("label", "")).replace(" ", ""):
                out.add("error", "provenance", where, f"panel_record {record!r} must be a Panel of {item.get('label')!r}")
            else:
                target = panel
    if target is not None:
        target["source_data_status"] = status
        if searched and status != "RELEASED":
            target["source_data_searched"] = e.get("source_data_searched").strip()
        source = e.get("value_source") or {}
        if verified and source.get("file_record") and source["file_record"] not in (target.get("source_data") or []):
            target.setdefault("source_data", []).append(source["file_record"])
            if source.get("sheet"):
                target["source_data_sheet"] = source["sheet"]
    return status


def supply_paper_structure(ws: Path, doc: dict, version: str, out: Check, gaps: bool = False) -> None:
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
                        # "Fig. 2" + panel "b" or "B"; a locator that is not panel letters is not appended
                        label = name + locator if re.fullmatch(r"[a-zA-Z](?:\s?[–,-]\s?[a-zA-Z])*", locator) else name
                    else:
                        label = locator or name
                    entry = (pointer["target"], label.strip())
                    if entry not in shown.setdefault(c["target_id"], []):
                        shown[c["target_id"]].append(entry)
    panel_records = {x.get("id"): x for x in doc.get("panels") or [] if x.get("id")}
    for cid, entries in shown.items():
        claim = claims[cid]
        derived = list(claim.get("was_derived_from") or [])
        # labels a Panel the Claim already derives from stands for ("Fig. 2" + "b"): the figure's File is not added
        covered = {(x.get("part_of"), (names.get(x.get("part_of"), "") + str(x.get("panel_label", ""))).replace(" ", ""))
                   for x in (panel_records.get(d) for d in derived) if x}
        for target, label in entries:
            if (target, label.replace(" ", "")) in covered:
                continue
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
        key = meta.get("key") or meta["pmcid"].lower()
        doc["account_collections"] = [{
            "id": "urn:paper:collection",
            "name": f"{meta['title']}, " + ("its knowledge gaps encoded" if gaps else "encoded"),
            "description": gap_statement(meta, doc, paragraphs) if gaps else coverage_statement(meta, units, paragraphs),
            # a gap encoding is not a version of the paragraph-by-paragraph encoding of the same paper
            "collection_key": f"{key}-gaps" if gaps else key, "version": version, "publication": PUBLICATION,
            "members": members, "n_members": len(members),
            "was_generated_by": ACTIVITY_EXTRACTION, "was_attributed_to": [EXTRACTOR],
            "was_derived_from": ["urn:paper:file-xml"]}]
        doc.setdefault("was_generated_by_edges", []).append(
            {"subject": "urn:paper:collection", "predicate": "prov:wasGeneratedBy", "object": ACTIVITY_EXTRACTION})


def gap_statement(meta: dict, doc: dict, paragraphs: list[dict]) -> str:
    """What a gap encoding holds, so a reader knows it is a structured summary and not the whole paper."""
    paper = meta.get("pmcid") or f"the manuscript {meta['title']!r}"
    n = len(doc.get("scientific_accounts") or [])
    quoted = len({str(p.get("location") or "").split(":")[0] for p in paragraphs})
    return (f"ScientificAccounts for {paper}, one for each knowledge gap the paper addresses ({n}): the gap, the "
            f"Claims in which the paper answers it, the evidence behind them and where each is stated ({quoted} "
            "units of the paper are quoted). Not an encoding of every paragraph: what the paper says outside "
            "these gaps has no records here, and their absence says nothing about the paper.")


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
    paper = meta["pmcid"] or f"the manuscript {meta['title']!r}"
    return (f"ScientificAccounts for {paper} in reading order: " + ", ".join(parts) + ". "
            + ("Every unit of the paper's text is encoded." if whole else
               "A unit that is not encoded has no records here; their absence says nothing about the paper."))


SUPPLEMENTARY_KINDS = {"fig": "Fig.", "table": "Table", "note": "Note", "data": "Data", "video": "Video",
                       "movie": "Movie", "file": "File"}
SUPPLEMENTARY_MENTION = re.compile(
    r"\bSupp(?:l(?:ementa(?:ry|l))?)?\.?\s+(Fig(?:ure)?s?|Tables?|Notes?|Data(?:\s?sets?)?|Videos?|Movies?|Files?)\b\.?\s*"
    r"|\b(Fig(?:ure)?s?|Tables?)\.?\s*(?=S\d)", re.I)
_SUPPLEMENTARY_NUMBER = re.compile(r"S?(\d+)(?:[A-Za-z](?![A-Za-z]))?")
_SUPPLEMENTARY_PANELS = re.compile(r"(?:\s*(?:,|and|[–—-])\s*[A-Za-z](?![A-Za-z0-9]))*")
_SUPPLEMENTARY_CLOSED = re.compile(r"S?\d+[A-Za-z]?\s*(?:[),.;:\]]|$|and\b|&|[–—-])")
_SUPPLEMENTARY_NEXT = re.compile(r"\s*(,|;|and|&|to|[–—-])\s*(?=S?\d)")


def supplementary_items(text) -> list[tuple[str, int]]:
    """The numbered supplementary items a text names, as (kind, number): "Supplementary Figs. 5–7 and Table S2"
    gives fig 5, 6, 7 and table 2. A panel letter is dropped; an item with no number is not listed."""
    found: list[tuple[str, int]] = []
    text = str(text or "")
    for m in SUPPLEMENTARY_MENTION.finditer(text):
        word = (m.group(1) or m.group(2)).lower().replace(" ", "")
        kind = next(k for k in SUPPLEMENTARY_KINDS if word.startswith(k))
        several = word.endswith("s")  # "Figs. 3 and 4"; "Fig. 3 and 4 of them" is one item
        at, last = m.end(), None
        while True:
            number = _SUPPLEMENTARY_NUMBER.match(text, at)
            if not number:
                break
            n = int(number.group(1))
            if last is not None and 0 < n - last <= 50:
                found.extend((kind, i) for i in range(last + 1, n))
            found.append((kind, n))
            at = number.end()
            # "3a-c" and "6a, b": panel letters after the number are skipped
            at = _SUPPLEMENTARY_PANELS.match(text, at).end()
            more = _SUPPLEMENTARY_NEXT.match(text, at)
            if not more or not (several or more.group(1) in "–—-"
                                or (kind == "data" and _SUPPLEMENTARY_CLOSED.match(text, more.end()))):
                break  # "Data 1 and 2)" is two items; "Data 3 and 12 genes" is one
            last = n if more.group(1) in ("to", "–", "—", "-") else None
            at = more.end()
    return list(dict.fromkeys(found))


def _number(value) -> float | None:
    """A reported number, or None for what is absent or is not one (a string, a boolean, a list)."""
    return float(value) if type(value) in (int, float) and value == value else None


def check_scores(doc: dict, out: Check) -> None:
    """Scores whose own fields disagree: a value outside its interval, and a p-value with no test named."""
    owner = {s: c.get("id") for c in doc.get("claims") or [] for s in c.get("has_score") or [] if isinstance(s, str)}
    untested: dict[str, list[str]] = {}
    for x in doc.get("claim_scores") or []:
        value, low, high = (_number(x.get(k)) for k in ("value", "interval_lower", "interval_upper"))
        if low is not None and high is not None and low > high:
            out.add("warning", "score", x.get("id"), f"interval_lower ({x['interval_lower']}) is above interval_upper "
                    f"({x['interval_upper']}): give the two ends in order")
        elif value is not None and low is not None and high is not None and not low <= value <= high:
            out.add("warning", "score", x.get("id"), f"its value ({x['value']}) lies outside its interval "
                    f"({x['interval_lower']} to {x['interval_upper']}). An interval belongs on the score of the "
                    "number it surrounds: when the paper gives the interval of a difference or an effect and this "
                    "value is a test statistic or another number, record the difference as a score of its own "
                    "(with its value if the paper gives it, and with the interval alone if it does not) and take "
                    "the interval off this one. If the paper prints these numbers together, leave them and say "
                    "so in the report")
        if x.get("p_value") is not None and not x.get("statistical_test"):
            untested.setdefault(owner.get(x.get("id")) or x.get("id"), []).append(str(x.get("id")))
    for where, ids in untested.items():
        out.add("warning", "score", where, f"{len(ids)} score(s) give a p_value and no statistical_test "
                f"({', '.join(ids)}): name the test as the paper names it, in the sentence, the figure legend or "
                "the Methods paragraph of the analysis. When the paper names none, the warning stays; say so in "
                "the report")


def check_supplementary_locators(doc: dict, out: Check) -> None:
    """A Claim whose quoted span names a numbered supplementary item that its source_locator does not."""
    names = {f.get("id"): f.get("name") for f in doc.get("files") or []}
    named: dict[str, list[tuple[str, int]]] = {}
    for p in doc.get("paragraphs") or []:
        text = p.get("text")
        if not isinstance(text, str):
            continue
        for c in p.get("citations") or []:
            if type(c.get("start")) is int and type(c.get("end")) is int and isinstance(c.get("target_id"), str):
                named.setdefault(c["target_id"], []).extend(supplementary_items(text[c["start"]:c["end"]]))
    for c in doc.get("claims") or []:
        wanted = list(dict.fromkeys(named.get(c.get("id")) or []))
        if not wanted:
            continue
        locator = c.get("source_locator")
        derived = [d for d in c.get("was_derived_from") or [] if isinstance(d, str)]
        given = "; ".join([str(x) for x in (locator if isinstance(locator, list) else [locator]) if x]
                          + [str(names.get(d) or "") for d in derived])
        have = set(supplementary_items(given))
        missing = [f"Supplementary {SUPPLEMENTARY_KINDS[k]} {n}" for k, n in wanted if (k, n) not in have]
        if missing:
            out.add("warning", "locator", c.get("id"), f"its quoted span names {', '.join(missing)}, which its "
                    "source_locator does not: write source_locator with every figure, table and supplementary "
                    "item the span gives for this result, as the paper prints them (\"Fig. 2b; Supplementary "
                    "Fig. 3\"). When the item shows something other than what this Claim states, leave it out "
                    "and say so in the report")


def check_conventions(doc: dict, out: Check) -> None:
    """Faults a script can see that the schema allows."""
    for c in doc.get("claims") or []:
        if c.get("assertion_strength") == "SPECULATED":
            out.add("error", "convention", c.get("id"), "the encoding leaves speculation and plans out: a hedged "
                    "conclusion the paper draws from its results is SUGGESTED, with its hedge word kept in the "
                    "statement; drop anything else")
    for x in doc.get("claim_scores") or []:
        if x.get("value_approximate") and x.get("value_qualifier") not in BOUNDS:
            out.add("error", "convention", x.get("id"), "value_approximate marks an approximate bound (\"less than "
                    "around 30\"): give it with GREATER_THAN, AT_LEAST, LESS_THAN or AT_MOST; \"around 30\" alone is "
                    "APPROXIMATELY")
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
                if type(c["start"]) is not int or text[c["start"]:c["start"] + len(quote)] != quote:
                    out.add("error", "anchor", where, f"exact_text is not at start {c['start']} of {p.get('location')}; "
                            f"it first occurs at {first}")
                    continue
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


def check_gap_accounts(ws: Path, doc: dict, out: Check) -> dict:
    """A knowledge-gap encoding: each account is framed by a rated gap, quoted from the paper, and answers it.

    Returns {account id: "encoded"}; a gap encoding has no units to cover.
    """
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    accounts = {a.get("id"): a for a in doc.get("scientific_accounts") or []}
    gaps = {g.get("id"): g for g in doc.get("knowledge_gaps") or []}
    claims = {c.get("id"): c for c in doc.get("claims") or []}
    evidence = {e.get("id"): e for e in doc.get("evidence_items") or []}
    propositions = {r.get("id"): r for r in doc.get("propositions") or []}
    quoted: dict[str, set[str]] = {}   # account -> ids its Paragraphs quote
    seen: set[tuple] = set()
    for p in doc.get("paragraphs") or []:
        pid, uid, aid = p.get("id"), p.get("location"), p.get("scientific_account")
        if uid not in units:
            out.add("error", "gap", str(pid), "Paragraph.location must be a unit id from paper/units.json")
            continue
        if p.get("text") != units[uid]["text"]:
            out.add("error", "verbatim", str(pid), f"Paragraph.text is not the text of {uid} in paper/units.json; "
                    "leave text out and the check supplies it")
        if aid not in accounts:
            out.add("error", "gap", str(pid), "scientific_account does not name an account in this encoding")
            continue
        if (aid, uid) in seen:
            out.add("error", "gap", str(pid), f"a second Paragraph of {aid} at {uid}; one Paragraph per account "
                    "and unit, holding every span of that unit the account quotes")
        seen.add((aid, uid))
        if not p.get("citations"):
            out.add("error", "gap", str(pid), f"quotes nothing: a Paragraph is here only to quote the words of "
                    f"{uid} that state a gap or a Claim of its account")
        quoted.setdefault(aid, set()).update(c.get("target_id") for c in p.get("citations") or []
                                             if isinstance(c, dict))
    low, high = IMPACT_SCALE
    framing = {f for a in accounts.values() for f in a.get("framing") or []}
    for gid, g in gaps.items():
        ratings = g.get("impact")
        if not isinstance(ratings, list) or not ratings:
            if gid in framing:  # a gap an account only identifies as still open may go unrated
                out.add("error", "gap", str(gid), f"rate the gap: impact: [{{rating_value: {low}-{high}, "
                        "rating_explanation: the field, who would use the answer and what it lets them do}]")
            continue
        for r in ratings:
            if not isinstance(r, dict):
                continue
            r.setdefault("worst_rating", low)
            r.setdefault("best_rating", high)
            r.setdefault("rated_by", EXTRACTOR)
            value = r.get("rating_value")
            if type(value) not in (int, float) or not r["worst_rating"] <= value <= r["best_rating"]:
                out.add("error", "gap", str(gid), f"impact rating_value must be a number from {r['worst_rating']} "
                        f"to {r['best_rating']}, not {value!r}")
    framed = set()
    status = {}
    for aid, a in accounts.items():
        status[aid] = "encoded"
        if a.get("account_kind") not in ARGUING:
            out.add("error", "gap", str(aid), f"account_kind {a.get('account_kind')!r}: a gap account argues. "
                    "REPORT when the paper's own work addresses the gap, APPRAISAL when it addresses it by "
                    "argument from other work")
        own = [f for f in a.get("framing") or [] if isinstance(f, str) and f in gaps]
        framed.update(own)
        if own and not a.get("name"):
            # what a reader sees in a list of the paper's accounts: the question, not the account's kind
            a["name"] = "Knowledge gap: " + " ".join(str(gaps[own[0]].get("text") or "").split())
        if not own:
            out.add("error", "gap", str(aid), "framing names no KnowledgeGap: a gap account is the account of "
                    "one knowledge gap the paper addresses")
        if aid not in quoted:
            out.add("error", "gap", str(aid), "no Paragraph expresses this account: write one Paragraph for each "
                    "unit of the paper it quotes")
            continue
        for gid in own:
            if gid not in quoted[aid]:
                out.add("error", "gap", str(aid), f"{gid} is quoted nowhere: cite, from a Paragraph of this "
                        "account, the words that state the gap or that it is inferred from")
        component = [c for c in a.get("component_claims") or [] if c in claims]
        for cid in component:
            if cid not in quoted[aid]:
                out.add("error", "gap", str(aid), f"{cid} is quoted nowhere: cite, from a Paragraph of this "
                        "account, the words of the paper that state it")
        conclusions = [c for c in a.get("conclusion_claims") or [] if c in claims]
        if not conclusions:
            out.add("error", "gap", str(aid), "conclusion_claims is empty: name the Claims in which the paper "
                    "answers this gap")
        for cid in conclusions:
            c = claims[cid]
            items = [evidence[e] for e in c.get("has_evidence") or [] if e in evidence]
            rests = [s for e in items for s in e.get("source_claims") or []]
            if not rests and not c.get("was_generated_by"):
                out.add("error", "gap", str(cid), "an answer to the gap must be followable to what backs it: add "
                        "evidence items whose source_claims are the result Claims it rests on, or, when it is "
                        "itself a result, name the Activity that produced it in was_generated_by")
            for s in rests:
                if s in claims and s not in component:
                    out.add("warning", "gap", str(cid), f"rests on {s}, which is not among the account's "
                            "component_claims: list it, so the account holds its own evidence")
        backing = {s for cid in component for e in claims[cid].get("has_evidence") or [] if e in evidence
                   for s in evidence[e].get("source_claims") or []}
        for cid in component:
            c = claims[cid]
            kind = (propositions.get(c.get("proposition")) or {}).get("proposition_kind")
            cited = any((evidence.get(e) or {}).get("reference") for e in c.get("has_evidence") or [])
            rests = any((evidence.get(e) or {}).get("source_claims") for e in c.get("has_evidence") or [])
            # A premise (a statement about earlier work) and a conclusion drawn from other Claims have no
            # experiment of their own; a result that something rests on does.
            if kind == "RESULT" and cid in backing and not c.get("was_generated_by") and not cited and not rests:
                out.add("warning", "gap", str(cid), "a result that an answer rests on, with no was_generated_by: "
                        "name the experiment or analysis (an Activity, named as the paper names it) that "
                        "produced it, or, if it is a result of earlier work, give the reference as evidence")
            if c.get("was_generated_by") and cid not in conclusions and cid not in backing:
                out.add("warning", "gap", str(cid), "a result of this paper that is neither one of the account's "
                        "conclusion_claims nor evidence for any Claim of the account: if the paper says it bears "
                        "on an answer, add the evidence item; if it answers the gap itself, list it in "
                        "conclusion_claims; otherwise leave it out")
    for gid in gaps:
        identified = any(gid in (a.get("identified_gaps") or []) for a in accounts.values())
        if gid not in framed and not identified:
            out.add("error", "gap", str(gid), "no account is framed by this gap and none identifies it")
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
    known = {f"{kind}:{meta[kind]}".lower() for kind in ("pmid", "doi") if meta.get(kind)}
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
        elif prefix == "MGI":
            result = lookup_mgi(local)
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


def lookup_mgi(local: str) -> dict:
    """An MGI id: a gene from the Alliance of Genome Resources, which answers an id it does not hold with 400;
    anything else (an allele, a transgene, a strain) from MGI's own accession page, titled "Error Page" for an
    id MGI does not have."""
    try:
        gene = json.load(urllib.request.urlopen(
            f"https://www.alliancegenome.org/api/gene/MGI:{urllib.parse.quote(local)}", timeout=30))["gene"]
        return {"checked": True, "exists": True, "label": gene["geneSymbol"]["displayText"],
                "obsolete": bool(gene.get("obsolete"))}
    except urllib.error.HTTPError as exc:
        if exc.code != 400:
            raise
    page = urllib.request.urlopen(f"https://www.informatics.jax.org/accession/MGI:{urllib.parse.quote(local)}",
                                  timeout=30).read().decode("utf-8", "replace")
    title = re.search(r"<title>\s*([^<]*?)\s*</title>", page)
    title = title.group(1) if title else ""
    if title == "Error Page":
        return {"checked": True, "exists": False, "label": None, "obsolete": False}
    if " Detail" in title:
        return {"checked": True, "exists": True, "label": title.split(" MGI ")[0].split(" Detail")[0].strip(),
                "obsolete": False}
    return {"checked": False}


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
            if prefix not in OLS_ONTOLOGY and prefix not in ("cellosaurus", "HGNC.SYMBOL", "MGI", "dbSNP"):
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


def gap_metrics(doc: dict) -> list[dict]:
    """Per gap account: how big it is and how much of it is connected. One row a reader can take in at a glance."""
    claims = {c["id"]: c for c in doc.get("claims") or []}
    evidence = {e["id"]: e for e in doc.get("evidence_items") or []}
    gaps = {g["id"]: g for g in doc.get("knowledge_gaps") or []}
    rows = []
    for a in doc.get("scientific_accounts") or []:
        component = [claims[c] for c in a.get("component_claims") or [] if c in claims]
        items = [evidence[e] for c in component for e in c.get("has_evidence") or [] if e in evidence]
        paragraphs = [p for p in doc.get("paragraphs") or [] if p.get("scientific_account") == a["id"]]
        gap = next((gaps[f] for f in a.get("framing") or [] if f in gaps), {})
        rows.append({
            "account": a["id"], "account_kind": a.get("account_kind"), "gap": gap.get("text"),
            "impact": [r.get("rating_value") for r in gap.get("impact") or []],
            "claims": len(component), "conclusion_claims": len(a.get("conclusion_claims") or []),
            "claims_about_earlier_work": sum(1 for c in component if any(
                (evidence.get(e) or {}).get("reference") for e in c.get("has_evidence") or [])),
            "claims_with_score": sum(1 for c in component if c.get("has_score")),
            "claims_with_figure_or_table": sum(1 for c in component if c.get("source_locator")),
            "evidence_links_between_claims": sum(1 for e in items if e.get("source_claims")),
            "identified_gaps": len(a.get("identified_gaps") or []),
            "units_quoted": len(paragraphs), "spans_quoted": sum(len(p.get("citations") or []) for p in paragraphs)})
    return rows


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
    parser.add_argument("--dapper", help="DAPPER checkout to check against (default: $DAPPER_HOME, else the one this script is in)")
    parser.add_argument("--offline", action="store_true", help="skip ontology-term lookups")
    parser.add_argument("--unit", help="check one unit file (with shared.yaml) instead of the whole paper; "
                        "with --gaps, one gap file of output/gaps/ (its name without .yaml)")
    parser.add_argument("--gaps", action="store_true", help="check a knowledge-gap encoding (output/gaps/*.yaml: "
                        "one account per gap the paper addresses) instead of a paragraph-by-paragraph one")
    parser.add_argument("--extractor", help="IRI of the agent the accounts are attributed to (default: the skill's)")
    parser.add_argument("--version", default="1", help="version label of this encoding of the paper (default 1)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    ws = args.workspace.resolve()
    root = find_dapper(args.dapper)
    check_versions(root)
    for sub in ("identity", "tools", "lint"):
        sys.path.insert(0, str(root / sub))
    import dapper_identity as di
    import lint_provenance as lp
    from scientific_claims import check_scientific_content, index_document

    out = Check()
    folder = "gaps" if args.gaps else "units"
    if not args.gaps and (ws / "output" / "gaps").is_dir() and not (ws / "output" / "units").is_dir():
        parser.error("this workspace holds a knowledge-gap encoding (output/gaps/); check it with --gaps")
    args.extractor = args.extractor or (GAP_EXTRACTOR_AGENT if args.gaps else EXTRACTOR_AGENT)
    doc, origin = merge(ws, args.unit, out, folder)
    if args.unit and f"{args.unit}.yaml" not in origin.values():
        out.add("error", "coverage", args.unit, f"output/{folder}/{args.unit}.yaml has no records")
    units = {u["id"]: u for u in json.loads((ws / "paper" / "units.json").read_text())}
    sv = di.load_schema(root / "schema" / "dapper.yaml")
    modern = "AccountCollection" in sv.all_classes()  # a DAPPER with the paper-encoding classes
    check_reference_shapes(doc, sv, di, out)
    complete_paragraphs(ws, doc, out)
    status = check_gap_accounts(ws, doc, out) if args.gaps else coverage(ws, doc, args.unit, out)
    if modern:
        supply_paper_structure(ws, doc, args.version, out, gaps=args.gaps)
        supply_step_pointers(doc, out)
        if not args.gaps:
            check_kinds(ws, doc, out)
        check_procedures(doc, out)
        check_conventions(doc, out)
        check_scores(doc, out)
        check_supplementary_locators(doc, out)
    skeleton = provenance_skeleton(doc, units) if modern else []
    provenance = check_provenance(ws, doc, skeleton, out) if not args.unit else None
    pipelines = check_pipelines(ws, doc, out) if modern else None
    if provenance is not None and pipelines and pipelines["pipelines"]:
        provenance["pipelines"] = pipelines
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
            metrics = metrics_of(minted, {} if args.gaps else status,
                                 {mapping.get(k, k): v for k, v in origin.items()}, labels, units)
            if args.gaps:
                del metrics["coverage"], metrics["coverage_by_kind"], metrics["per_unit"]
                metrics["gaps"] = gap_metrics(minted)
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
    # "local": not openly licensed, or unpublished. Not for public release (prepare_paper.py says why). It does
    # not limit where the user keeps the workspace or which collaborators they share it with.
    # A workspace prepared before 0.3.3 has no "sharing": a PubMed Central paper was then always CC BY, and a
    # manuscript always unpublished.
    meta = json.loads((ws / "paper" / "meta.json").read_text())
    summary["sharing"] = meta.get("sharing") or ("local" if meta.get("source") == "manuscript" else "open")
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
        if args.gaps:
            what = (f"output/gaps/{args.unit}.yaml, read with the other {max(c['encoded'] - 1, 0)} gap file(s)"
                    if args.unit else f"{c['encoded']} gap account(s)")
            print(f"\n{what}; {summary['errors']} error(s), {summary['warnings']} warning(s)")
        else:
            print(f"\n{c['encoded']} encoded, {c['declined']} declined, {c['missing']} missing; "
                  f"{summary['errors']} error(s), {summary['warnings']} warning(s)")
        prepared, mine = meta.get("dapper_version"), skill_version(HERE.parent)
        if prepared and mine and prepared != mine:
            print(f"NOTE: this workspace was prepared with DAPPER {prepared}; you are checking it with {mine}. Errors in "
                  f"fields that changed between them are fixed in the unit files (docs/releases/ in DAPPER says what "
                  f"changed). Do not prepare the paper again: unit ids of a paper read from its PDF can change.")
        if summary["sharing"] == "local":
            print("NOT FOR PUBLIC RELEASE: this paper is not openly licensed (or is unpublished). The encoding may be "
                  "kept wherever the user works and shared with their collaborators; do not deposit or publish it "
                  "where the public can read it without the rights holder's permission.")
    return 1 if out.errors() else 0


if __name__ == "__main__":
    sys.exit(main())
