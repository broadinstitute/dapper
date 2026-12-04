#!/usr/bin/env python3
"""Local REVEAL-claims experiment: does DAPPER 0.3.0-a1 make good Scientific Accounts?

Reproduces the reveal-claims flow (PIGEAN candidates -> INFER -> SCREEN -> one
Scientific Account per retained hypothesis) with local `claude -p` agents, so it
spends local tokens instead of hosted-API ones. Every stage writes a prompt file
and a job.json; `run` executes them. See README.md for the protocol.

    python3 harness.py fetch                       # QA claims service + UniProt -> cache/ibd (once)
    python3 harness.py init pilot --genes 20
    python3 harness.py render infer pilot && python3 harness.py run runs/pilot/01_infer
    python3 harness.py accept infer pilot
    python3 harness.py render screen pilot && python3 harness.py run runs/pilot/02_screen
    python3 harness.py accept screen pilot
    python3 harness.py render accounts pilot --replicates 2
    python3 harness.py run runs/pilot/03_accounts/*/*/r* --parallel 4
    python3 harness.py render judge pilot && python3 harness.py run runs/pilot/04_judge/* --parallel 4
    python3 harness.py score pilot
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DAPPER = ROOT.parents[1]
REVEAL_CLAIMS = Path(os.environ.get("REVEAL_CLAIMS", DAPPER.parent / "reveal-claims"))
CACHE = ROOT / "cache" / "ibd"
RUNS = ROOT / "runs"
GRAPHQL = os.environ.get("CLAIMS_GRAPHQL_URL", "https://api-qa.hugeampkpnbi.org/api/claims/v1/graphql")
PHENOTYPE = {"id": "KPN.TRAIT:0000505", "name": "Inflammatory bowel disease (IBD)"}
TRAIT_KEY = "IBD"  # getPigeanPhenotypeKey: the legacy id after the KPN id in the trait index
PLACEHOLDER = "{{INPUT_JSON}}"
RUN_AGENT = "urn:reveal-ibd:local-agent"
# HGNC.SYMBOL is a per-document prefix in 0.3.0-a1 (the claims repository's mapping); the check declares it.
EXTRA_PREFIXES = {"HGNC.SYMBOL": "https://identifiers.org/hgnc.symbol:"}
SCREEN_PROMPT = ROOT / "prompts/screen_prompt.dag.txt"
SCREEN_SCHEMA = ROOT / "prompts/screen_schema.dag.json"
# The EBI Ontology Lookup Service's public MCP server, given to SCREEN and account agents for context terms.
OLS_MCP = {"mcpServers": {"ols": {"type": "http", "url": "https://www.ebi.ac.uk/ols4/api/mcp"}}}
TERMS_CACHE = ROOT / "cache" / "terms.json"
CONTEXT_KINDS = {"organism": ("OrganismContext", "organism"), "tissue": ("TissueContext", "tissue"),
                 "cell_type": ("CellTypeContext", "cell_type"), "cell_line": ("CellLineContext", "cell_line"),
                 "trait": ("TraitContext", "trait")}
CONTEXT_FIELDS = {cls: field for cls, field in CONTEXT_KINDS.values()} | {"AncestryContext": "ancestry"}
OLS_ONTOLOGY = {"NCBITaxon": "ncbitaxon", "UBERON": "uberon", "CL": "cl", "MONDO": "mondo", "EFO": "efo",
                "CLO": "clo", "GO": "go", "HP": "hp"}

# Arms: which DAPPER checkout the account is written against and which Step 3 prompt it gets.
ARMS = {
    "0.3.0-a1": {"dapper": DAPPER, "prompt": ROOT / "prompts/validate_prompt.dag.txt",
                 "skill": ROOT / "kit/SKILL.md"},
}

# Job settings copied from reveal-claims src/app/api/investigations/route.ts.
JOBS = {
    "infer": {"tools": [], "effort": "medium", "max_budget_usd": 1, "timeout_seconds": 600},
    "screen": {"tools": ["WebSearch", "WebFetch"], "effort": "high", "max_budget_usd": 4, "timeout_seconds": 1800,
               "ols_mcp": True},
    "account": {"tools": ["Read", "Write", "Edit", "Glob", "Grep", "Bash", "WebSearch", "WebFetch"],
                "effort": "high", "max_budget_usd": 5, "timeout_seconds": 3600, "ols_mcp": True},
    "judge": {"tools": [], "effort": "high", "max_budget_usd": 2, "timeout_seconds": 900},
}


def js(value) -> str:
    """JSON.stringify: compact, key order kept, non-ASCII kept."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path):
    return json.loads(Path(path).read_text())


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_head(path: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Step 0: fetch and freeze the candidates
# ---------------------------------------------------------------------------

def post_json(url: str, body: dict, timeout=120) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def uniprot_functions(symbols: list[str]) -> tuple[dict, bytes]:
    """src/lib/uniprot.server.ts: reviewed human FUNCTION comments by gene name."""
    query = " OR ".join(f"(gene_exact:{s})" for s in symbols)
    params = urllib.parse.urlencode({"query": f"(({query})) AND (organism_id:9606) AND (reviewed:true)",
                                     "fields": "gene_names,cc_function", "format": "json", "size": "500"})
    req = urllib.request.Request(f"https://rest.uniprot.org/uniprotkb/search?{params}",
                                 headers={"accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as response:
        raw = response.read()
    wanted = {s.upper() for s in symbols}
    out: dict[str, str] = {}
    for entry in json.loads(raw).get("results") or []:
        texts = [t.get("value", "").strip() for c in entry.get("comments") or []
                 if c.get("commentType") == "FUNCTION" for t in c.get("texts") or []]
        text = " ".join(t for t in texts if t)
        if not text:
            continue
        for gene in entry.get("genes") or []:
            names = [gene.get("geneName")] + (gene.get("synonyms") or []) + \
                    (gene.get("orderedLocusNames") or []) + (gene.get("orfNames") or [])
            for n in names:
                name = (n or {}).get("value", "").strip().upper()
                if name in wanted and name not in out:
                    out[name] = text
    return out, raw


def candidates_from_rows(rows: list[dict], functions: dict) -> list[dict]:
    """normalizeRow + compactCandidates + the route's compactCandidate, in the app's order."""
    def finite(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    out = []
    for row in rows:
        symbol = (row.get("subject") or {}).get("value")
        if not isinstance(symbol, str) or None in (finite(row.get("combined")), finite(row.get("prior")),
                                                    finite(row.get("logBf"))):
            continue
        sets = []
        for s in row.get("containedIn") or []:
            sid = (s.get("subject") or {}).get("id") or ""
            name = (s.get("columns") or {}).get("gene_set_name") or sid
            if not sid or finite(s.get("beta")) is None or finite(s.get("betaUncorrected")) is None:
                continue
            library = next((d.get("value") for d in (s.get("dataset") or {}).get("dimensions") or []
                            if d.get("name") == "library"), None)
            columns = s.get("columns") or {}
            sets.append({"name": (f"{name} ({library})" if isinstance(library, str) else name)[:300],
                         "beta": s["beta"], "betaUncorrected": s["betaUncorrected"],
                         "measurementClaimId": ((s.get("claim") or {}).get("id") or sid)[:300] or None,
                         "membershipClaimId": None,
                         # Not sent by reveal-claims today: the set's id, and the resource it came from.
                         "geneSetId": sid, "library": library, "source": columns.get("source"),
                         "collectionId": columns.get("collection_id")})
        out.append({"gene": symbol[:40], "function": (functions.get(symbol.upper()) or "")[:6000] or None,
                     "combined": row["combined"], "prior": row["prior"], "logBf": row["logBf"],
                     "claimId": ((row.get("claim") or {}).get("id") or "")[:300], "geneSets": sets[:5]})
    return out


def pigean_block(candidates: list[dict]) -> dict:
    """The `pigean` object route.ts sends to every stage."""
    return {"phenotype": PHENOTYPE, "genes": [{
        "gene": {"symbol": c["gene"], "uniprot_function": c["function"], "combined_score": c["combined"],
                 "log_bf": c["logBf"], "prior": c["prior"], "claim_id": c["claimId"]},
        "gene_sets": [{"name": s["name"], "beta": s["beta"], "beta_uncorrected": s["betaUncorrected"],
                       "measurement_claim_id": s["measurementClaimId"],
                       "membership_claim_id": s["membershipClaimId"],
                       **({"gene_set_id": s["geneSetId"], "library": s["library"], "source": s["source"],
                           "collection_id": s["collectionId"]} if s.get("source") else {})}
                      for s in c["geneSets"]],
    } for c in candidates]}


def cmd_fetch(args) -> None:
    if (CACHE / "manifest.json").exists() and not args.force:
        sys.exit(f"{CACHE} is frozen; pass --force to fetch a new snapshot (it replaces the old one).")
    route = REVEAL_CLAIMS / "src/app/api/pigean-validation/route.ts"
    query = re.search(r"const CFDE_QUERY = `(.*?)`;", route.read_text(), re.S).group(1)
    variables = {"trait": TRAIT_KEY, "first": args.max_genes}
    raw = post_json(GRAPHQL, {"query": query, "variables": variables})
    result = json.loads(raw)
    if result.get("errors"):
        sys.exit(f"claims service errors: {result['errors']}")
    rows = result["data"]["rows"]["rows"]
    symbols = [r["subject"]["value"] for r in rows]
    functions, uniprot_raw = uniprot_functions(symbols)
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "claims_query.graphql").write_text(query)
    (CACHE / "claims_response.json").write_bytes(raw)
    (CACHE / "uniprot_response.json").write_bytes(uniprot_raw)
    candidates = candidates_from_rows(rows, functions)
    write_json(CACHE / "candidates.json", candidates)
    write_json(CACHE / "manifest.json", {
        "fetched_at": now(), "endpoint": GRAPHQL, "variables": variables, "phenotype": PHENOTYPE,
        "reveal_claims_commit": git_head(REVEAL_CLAIMS), "route_sha256": sha256(route.read_bytes()),
        "claims_response_sha256": sha256(raw), "uniprot_response_sha256": sha256(uniprot_raw),
        "genes": [c["gene"] for c in candidates],
        "genes_without_function": [c["gene"] for c in candidates if not c["function"]],
    })
    print(f"cached {len(candidates)} candidates in {CACHE}")


# ---------------------------------------------------------------------------
# Experiment config and stage rendering
# ---------------------------------------------------------------------------

def exp_dir(name: str) -> Path:
    return RUNS / name


def config(name: str) -> dict:
    return read_json(exp_dir(name) / "experiment.json")


def cmd_init(args) -> None:
    d = exp_dir(args.name)
    if (d / "experiment.json").exists():
        sys.exit(f"{d} exists; experiments are frozen once initialised.")
    manifest = read_json(CACHE / "manifest.json")
    candidates = read_json(CACHE / "candidates.json")[: args.genes]
    write_json(d / "candidates.json", candidates)
    write_json(d / "experiment.json", {
        "name": args.name, "created_at": now(), "genes": [c["gene"] for c in candidates],
        "research_interest": args.interest or None, "model": args.model,
        "cache_manifest": manifest, "candidates_sha256": sha256((d / "candidates.json").read_bytes()),
        "dapper_commit": git_head(DAPPER), "reveal_claims_commit": git_head(REVEAL_CLAIMS),
    })
    print(f"initialised {d} with {len(candidates)} genes")


def write_job(directory: Path, kind: str, prompt: str, model: str, output_schema: dict | None = None,
              system: str | None = None, extra: dict | None = None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "prompt.txt").write_text(prompt)
    if output_schema is not None:
        write_json(directory / "output_schema.json", output_schema)
    if system:
        (directory / "system.md").write_text(system)
    write_json(directory / "job.json", {"kind": kind, **JOBS[kind], "model": model,
                                        "prompt_chars": len(prompt), **(extra or {})})
    if len(prompt) > 95_000:
        print(f"warning: {directory} prompt is {len(prompt):,} characters (the app refuses > 95,000)")


def load_stage(name: str) -> tuple[str, dict]:
    prompt = (REVEAL_CLAIMS / f"src/prompts_v3/{name}_prompt.txt").read_text()
    schema = read_json(REVEAL_CLAIMS / f"src/prompts_v3/{name}_schema.json")
    return prompt, schema


def screen_output_schema(schema: dict, lead_ids: list[str]) -> dict:
    """route.ts screenOutputSchema."""
    s = deepcopy(schema)
    decisions = s["properties"]["decisions"]
    decisions["minItems"] = decisions["maxItems"] = len(lead_ids)
    props = decisions["items"]["properties"]
    props["lead_id"]["enum"] = lead_ids
    props["output_ids"]["items"]["enum"] = lead_ids
    sel = s["properties"]["selections"]["items"]["properties"]
    sel["id"]["enum"] = lead_ids
    sel["parent_id"]["enum"] = lead_ids
    return s


def cmd_render(args) -> None:
    cfg = config(args.name)
    d = exp_dir(args.name)
    candidates = read_json(d / "candidates.json")
    interest = cfg["research_interest"]
    if args.stage == "infer":
        prompt, schema = load_stage("infer")
        body = {"pigean": pigean_block(candidates), "research_interest": interest}
        write_job(d / "01_infer", "infer", prompt.replace(PLACEHOLDER, js(body)), cfg["model"], schema)
    elif args.stage == "screen":
        handoff = read_json(d / "01_infer/handoff.json")
        keep = set(handoff["genes"])
        prompt, schema = SCREEN_PROMPT.read_text(), read_json(SCREEN_SCHEMA)
        body = {"pigean": pigean_block([c for c in candidates if c["gene"].upper() in keep]),
                "research_interest": interest, "infer_selections": handoff["selections"]}
        write_job(d / "02_screen", "screen", prompt.replace(PLACEHOLDER, js(body)), cfg["model"],
                  screen_output_schema(schema, handoff["selection_ids"]))
    elif args.stage == "accounts":
        render_accounts(args, cfg, d, candidates)
    elif args.stage == "judge":
        render_judges(args, cfg, d)


_terms_lock = __import__("threading").Lock()


def lookup_term(curie: str) -> dict:
    """Does this ontology term exist, and is it current? Cached in cache/terms.json.

    OBO-style prefixes go to OLS (the defining ontology's entry), cellosaurus to the
    Cellosaurus API, dbSNP to Ensembl REST (with the variant's alleles), KPN.TRAIT to the
    KPN trait index. Other prefixes are not checked.
    """
    with _terms_lock:
        cache = read_json(TERMS_CACHE) if TERMS_CACHE.exists() else {}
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
        elif prefix == "dbSNP":
            url = f"https://rest.ensembl.org/variation/human/{urllib.parse.quote(local)}?content-type=application/json"
            try:
                body = json.load(urllib.request.urlopen(url, timeout=30))
                alleles = sorted({a for m in body.get("mappings") or [] for a in (m.get("allele_string") or "").split("/") if a})
                result = {"checked": True, "exists": True, "label": body.get("name"), "obsolete": False,
                          "alleles": alleles}
            except urllib.error.HTTPError as exc:
                if exc.code not in (400, 404):
                    raise
                result = {"checked": True, "exists": False, "label": None, "obsolete": False}
        elif prefix == "KPN.TRAIT":
            index = CACHE / "kpn_traits.json"
            if not index.exists():
                index.write_bytes(urllib.request.urlopen(
                    "https://broadinstitute.github.io/kpn-data-models/kpn.trait/index.json", timeout=60).read())
            names = {x["id"]: x["name"] for x in read_json(index)}
            result = {"checked": True, "exists": curie in names, "label": names.get(curie), "obsolete": False}
    except Exception as exc:  # a lookup failure is not a finding about the term
        return {"checked": False, "error": str(exc)}
    with _terms_lock:
        cache = read_json(TERMS_CACHE) if TERMS_CACHE.exists() else {}
        cache[curie] = result
        tmp = TERMS_CACHE.with_suffix(f".{os.getpid()}.tmp")
        write_json(tmp, cache)
        tmp.replace(TERMS_CACHE)
    return result


def term_problem(curie) -> str | None:
    if not isinstance(curie, str) or ":" not in curie:
        return f"{curie!r} is not a CURIE"
    r = lookup_term(curie)
    if not r.get("checked"):
        return None
    if not r["exists"]:
        return f"{curie} does not exist; look it up instead of recalling it"
    if r["obsolete"]:
        return f"{curie} ({r['label']}) is obsolete; use its replacement"
    return None


COMPLEMENT = str.maketrans("ACGT", "TGCA")


def genotype_problems(v: dict) -> list[str]:
    """A GenotypeVariable names a real variant, and its alleles are among the variant's alleles."""
    entity = v.get("entity") or ""
    problem = term_problem(entity)
    if problem:
        return [problem]
    known = set(lookup_term(entity).get("alleles") or [])
    problems = []
    for field in ("effect_allele", "other_allele"):
        allele = v.get(field)
        if not allele or not known or allele in known:
            continue
        if allele.translate(COMPLEMENT) in known:
            problems.append(f"{field} {allele} is on the reverse strand; {entity} has alleles {sorted(known)} "
                            "on the forward strand of GRCh38")
        else:
            problems.append(f"{field} {allele} is not an allele of {entity} ({sorted(known)})")
    return problems


def context_terms(record: dict) -> list[str]:
    return [c.get(CONTEXT_FIELDS.get(c.get("context_type"), ""), None) for c in record.get("contexts") or []
            if c.get("context_type") in CONTEXT_FIELDS and c.get("context_type") != "AncestryContext"]

# ---------------------------------------------------------------------------
# Handoff checks (src/lib/investigation-output.ts)
# ---------------------------------------------------------------------------

def stage_output(directory: Path) -> dict:
    out = directory / "output.json"
    if not out.exists():
        sys.exit(f"{out} missing: run the stage first")
    value = read_json(out)
    if not isinstance(value, dict) or set(value) != {"decisions", "selections"}:
        sys.exit(f"{out}: must be an object with exactly decisions and selections")
    from jsonschema import Draft202012Validator
    schema = read_json(directory / "output_schema.json")
    errors = [e.message for e in Draft202012Validator(schema).iter_errors(value)]
    if errors:
        sys.exit(f"{out} does not match its schema: {errors[:5]}")
    return value


def cmd_accept(args) -> None:
    d = exp_dir(args.name)
    if args.stage == "infer":
        value = stage_output(d / "01_infer")
        ids = [s["id"] for s in value["selections"]]
        if len(set(ids)) != len(ids):
            sys.exit("INFER selection ids contain duplicates")
        genes = sorted({s["gene"].strip().upper() for s in value["selections"]})
        write_json(d / "01_infer/handoff.json", {"genes": genes, "selection_ids": ids,
                                                 "selections": value["selections"]})
        print(f"INFER: {len(value['decisions'])} leads considered, {len(ids)} selected across {len(genes)} genes")
        if not ids:
            print("No leads selected: the experiment stops here (record it; do not rerun to get leads).")
    else:
        value = stage_output(d / "02_screen")
        expected = read_json(d / "01_infer/handoff.json")["selection_ids"]
        decided = [x["lead_id"] for x in value["decisions"]]
        if sorted(decided) != sorted(expected):
            sys.exit(f"SCREEN did not account for every INFER lead: {sorted(set(expected) ^ set(decided))}")
        for x in value["decisions"]:
            if x["decision"] == "drop" and x["output_ids"]:
                sys.exit(f"drop decision {x['lead_id']} has output_ids")
        retained = {x["lead_id"] for x in value["decisions"] if x["decision"] == "retain"}
        for s in value["selections"]:
            if s["id"] != s["parent_id"] or s["id"] not in retained:
                sys.exit(f"selection {s['id']} does not preserve a retained lead id")
        if {s["id"] for s in value["selections"]} != retained:
            sys.exit("SCREEN retained leads and selections differ")
        kept, notes = [], {}
        for s in sorted(value["selections"], key=lambda s: s.get("rank", 0)):
            problems = graph_problems(s)
            notes[s["id"]] = problems
            if any(p.startswith("unusable") for p in problems):
                print(f"  {s['id']}: graph unusable, no account: {problems}")
                continue
            kept.append(s)
        write_json(d / "02_screen/hypotheses.json", kept)
        write_json(d / "02_screen/graph_notes.json", notes)
        print(f"SCREEN: {len(retained)} of {len(expected)} retained; {len(kept)} with a usable graph")
        for hid, problems in notes.items():
            for problem in problems:
                print(f"  {hid}: {problem}")


SIGN = {"INCREASES": 1, "DECREASES": -1}


def composed_effects(g: dict) -> list[dict]:
    """The sign the graph implies from each source variable to each sink, path by path.

    A path's sign is the product of its links' directions (CHANGES leaves it unsigned). The net is the
    shared sign of every path, MIXED when paths disagree, UNSIGNED when any path is unsigned."""
    out: dict[str, list[dict]] = {}
    for l in g["links"]:
        out.setdefault(l["cause"], []).append(l)
    has_in = {l["effect"] for l in g["links"]}
    sources = [v["id"] for v in g["variables"] if v["id"] not in has_in and v["id"] in out]
    sinks = [v["id"] for v in g["variables"] if v["id"] in has_in and v["id"] not in out]
    effects = []
    for src in sources:
        paths: dict[str, list[dict]] = {}

        def walk(node, trail, sign, seen):
            for l in out.get(node, []):
                if l["effect"] in seen:
                    continue
                step = SIGN.get(l["effect_direction"])
                new = None if sign is None or step is None else sign * step
                if l["effect"] in sinks:
                    paths.setdefault(l["effect"], []).append({"links": trail + [l["id"]], "sign": new})
                walk(l["effect"], trail + [l["id"]], new, seen | {l["effect"]})
        walk(src, [], 1, {src})
        for sink, ps in paths.items():
            signs = {p["sign"] for p in ps}
            net = ("UNSIGNED" if None in signs else "MIXED" if len(signs) > 1
                   else "INCREASES" if signs == {1} else "DECREASES")
            effects.append({"from": src, "to": sink, "net": net,
                            "paths": [{"links": p["links"],
                                       "sign": {1: "INCREASES", -1: "DECREASES", None: "UNSIGNED"}[p["sign"]]}
                                      for p in ps]})
    return effects


def graph_problems(selection: dict) -> list[str]:
    """Check one SCREEN graph; drop context terms that do not resolve (recorded, never repaired)."""
    g = selection["causal_graph"]
    problems = []
    vids = [v["id"] for v in g["variables"]]
    lids = [l["id"] for l in g["links"]]
    if len(set(vids)) != len(vids) or len(set(lids)) != len(lids) or set(vids) & set(lids):
        problems.append("unusable: duplicate local ids")
    if not lids:
        problems.append("unusable: no links")
    for l in g["links"]:
        if l["cause"] not in vids or l["effect"] not in vids:
            problems.append(f"unusable: link {l['id']} names a variable that is not in the graph")
        if l["cause"] == l["effect"]:
            problems.append(f"unusable: link {l['id']} is a self-loop")
    if selection["critical_link"]["link_id"] not in lids:
        problems.append("unusable: critical_link names no link")
    used = {x for l in g["links"] for x in (l["cause"], l["effect"])}
    if set(vids) - used:
        problems.append(f"variables in no link: {sorted(set(vids) - used)}")
    def checked_contexts(contexts: list[dict], where: str) -> list[dict]:
        seen, kept = set(), []
        for c in contexts:
            problem = None if c["kind"] not in seen else "a second context of the same kind"
            problem = problem or term_problem(c["curie"])
            if problem:
                problems.append(f"{where} context {c['kind']} {c['curie']} dropped: {problem}")
                continue
            seen.add(c["kind"])
            kept.append(c)
        return kept

    g["contexts"] = checked_contexts(g["contexts"], "graph")
    names = {v["id"]: v["description"] for v in g["variables"]}
    for e in composed_effects(g):
        problems.append(f"composed effect: raising {names[e['from']]!r} {e['net'].lower()} {names[e['to']]!r} "
                        f"({len(e['paths'])} path(s)); check it against the hypothesis wording")
    for l in g["links"]:
        l["contexts"] = checked_contexts(l.get("contexts") or [], f"link {l['id']}")
    for v in g["variables"]:
        v.setdefault("effect_allele", "")
        if v["aspect"] == "GENOTYPE":
            found = genotype_problems(v) if v["entity"] and v["effect_allele"] else ["no verified rsID and effect allele"]
            if found:
                problems.append(f"variable {v['id']} kept as a plain GENOTYPE variable without entity: {found}")
                v["entity"], v["effect_allele"] = "", ""
        elif v["entity"] and v["entity"].split(":")[0] in OLS_ONTOLOGY and term_problem(v["entity"]):
            problems.append(f"variable {v['id']} entity {v['entity']} dropped: {term_problem(v['entity'])}")
            v["entity"] = ""
    return problems

# ---------------------------------------------------------------------------
# Step 3 workspaces
# ---------------------------------------------------------------------------

def dapper_modules(root: Path):
    for sub in ("identity", "tools", "lint"):
        p = str(root / sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import dapper_identity  # noqa: E402
    return dapper_identity


def minted_fixed_records(root: Path, h: dict, question: str) -> tuple[dict, dict]:
    """The proposed mechanism as fixed DAPPER records, minted, and the local-id -> DAPPER-id map.

    Variables, CausalLinks and a MechanisticModel from SCREEN's graph; the hypothesis Proposition carrying the
    model; the Question; the Hypothesis framing; a KnowledgeGap concerning the critical link."""
    di = dapper_modules(root)
    sv = di.load_schema()
    g = h["causal_graph"]
    def typed(contexts: list[dict]) -> list[dict]:
        return sorted(({"context_type": CONTEXT_KINDS[c["kind"]][0], CONTEXT_KINDS[c["kind"]][1]: c["curie"]}
                       for c in contexts), key=lambda c: c["context_type"])

    def merged(link_contexts: list[dict]) -> dict:
        """The graph's contexts, with any kind the link names replaced by the link's own."""
        own = {c["kind"]: c for c in link_contexts}
        contexts = typed([own.get(c["kind"], c) for c in g["contexts"]] +
                         [c for k, c in own.items() if k not in {x["kind"] for x in g["contexts"]}])
        return {"contexts": contexts} if contexts else {}

    ctx = {"contexts": typed(g["contexts"])} if g["contexts"] else {}
    curie = re.compile(r"^[A-Za-z][A-Za-z0-9._-]*:\S+$")
    variables, genotypes = [], []
    for v in g["variables"]:
        record = {"id": f"dapper:CausalVariable.{v['id']}", "description": v["description"]}
        if curie.match(v["entity"] or ""):
            record["entity"] = v["entity"]
        if v["aspect"]:
            record["aspect"] = v["aspect"]
        if v["aspect"] == "GENOTYPE" and record.get("entity") and v.get("effect_allele"):
            genotypes.append({**record, "effect_allele": v["effect_allele"]})
        else:
            variables.append(record)
    links = [{"id": f"dapper:CausalLink.{l['id']}", "statement": l["statement"], "relation_kind": "CAUSATION",
              "cause": f"dapper:CausalVariable.{l['cause']}", "effect": f"dapper:CausalVariable.{l['effect']}",
              "causal_relation": l["causal_relation"], "effect_direction": l["effect_direction"],
              **merged(l.get("contexts") or [])}
             for l in g["links"]]
    model = {"id": "dapper:MechanisticModel.m", "name": h["title"][:200], "description": h["hypothesis"],
             "variables": [f"dapper:CausalVariable.{v['id']}" for v in g["variables"]],
             "links": [{"link": f"dapper:CausalLink.{l['id']}", "link_type": l["link_type"]} for l in g["links"]],
             **ctx}
    if has_cycle([(l["cause"], l["effect"]) for l in g["links"]]):
        model["has_feedback"] = True
    critical = next(l for l in g["links"] if l["id"] == h["critical_link"]["link_id"])
    doc = {"causal_variables": variables, "causal_links": links, "mechanistic_models": [model],
           **({"genotype_variables": genotypes} if genotypes else {}),
           "propositions": [{"id": "dapper:Proposition.h", "statement": h["hypothesis"],
                             "explanatory_model": model["id"], **ctx}],
           "questions": [{"id": "dapper:Question.q", "text": question}],
           "hypotheses": [{"id": "dapper:Hypothesis.h", "proposition": "dapper:Proposition.h"}],
           "knowledge_gaps": [{"id": "dapper:KnowledgeGap.critical",
                               "text": f"Is it true that {critical['statement'][0].lower()}{critical['statement'][1:]}",
                               "gap_description": h["critical_link"]["why_untested"],
                               "concerns": [f"dapper:CausalLink.{critical['id']}"]}]}
    local = {r["id"]: r["id"].split(".", 1)[1] for group in doc.values() for r in group}
    mapping = di.assign_ids(doc, sv)
    return doc, {local[old]: new for old, new in mapping.items()}


def has_cycle(edges: list[tuple[str, str]]) -> bool:
    graph: dict[str, set[str]] = {}
    for a, b in edges:
        graph.setdefault(a, set()).add(b)
    state: dict[str, int] = {}

    def visit(u):
        state[u] = 1
        for v in graph.get(u, ()):
            if state.get(v) == 1 or (not state.get(v) and visit(v)):
                return True
        state[u] = 2
        return False
    return any(not state.get(u) and visit(u) for u in list(graph))


AUTHORING_CLASSES = ["ScientificAccount", "Proposition", "Claim", "EvidenceItem", "ClaimScore", "File", "Activity",
                     "Used", "CausalVariable", "CausalLink", "MechanisticModel", "MechanisticLink", "Question",
                     "Hypothesis", "KnowledgeGap", "GenotypeVariable", "GeneticAssociation", "GeneticEffectEstimate",
                     "CausalEstimand", "Intervention", "DiscriminatingExperiment", "EffectPrediction", "Context",
                     "OrganismContext", "TissueContext", "CellTypeContext", "CellLineContext", "TraitContext"]
# Provenance and packaging slots the account never writes (or the check supplies).
EXCERPT_SKIP = {"has_embedding", "has_mirror_provenance", "has_recommended_citation", "drs_representation",
                "access_level", "alternate_identifier", "controlled_access", "has_creator", "has_contributor",
                "funded_by", "is_described_by", "has_license", "asserted_in", "applies_to_subtypes"}


def schema_excerpt(root: Path) -> str:
    """The authoring classes with their induced slots and the enums they use, as compact YAML.

    Each slot is one line: range, flags, and its description the first time that description appears."""
    import yaml
    di = dapper_modules(root)
    sv = di.load_schema()
    classes, enums, described = {}, {}, set()
    for name in AUTHORING_CLASSES:
        c = sv.get_class(name)
        if c is None:
            continue
        slots = {}
        for s in sv.class_induced_slots(name):
            if s.name in EXCERPT_SKIP:
                continue
            flags = [s.range or "string"] + [f for f, on in (("required", s.required), ("list", s.multivalued)) if on]
            if s.equals_string:
                flags.append(f"always {s.equals_string}")
            line = ", ".join(flags)
            text = " ".join((s.description or "").split())
            if text and (s.name, text) not in described:
                described.add((s.name, text))
                line += f" — {text}"
            slots[s.name] = line
            if s.range and sv.get_enum(s.range):
                e = sv.get_enum(s.range)
                enums[s.range] = {k: " ".join((v.description or "").split()) for k, v in e.permissible_values.items()}
        classes[name] = {"is_a": c.is_a, "description": " ".join((c.description or "").split()), "slots": slots}
    groups = {cls: group for group, cls in di.DOC_GROUPS.items() if cls in classes}
    header = (f"# DAPPER authoring excerpt generated from {root} at {git_head(root)[:12]}.\n"
              "# Document arrays: " + ", ".join(f"{g} ({c})" for c, g in sorted(groups.items())) +
              "; edges go in was_generated_by_edges, was_derived_from_edges and used_edges.\n")
    return header + yaml.safe_dump({"classes": classes, "enums": enums}, sort_keys=False, width=110)


RUNTIME = """You are running locally as the scientific agent for one REVEAL Scientific Account job.
Your working directory is the job workspace. Follow `{skill}` (read it first, in full) for how to fetch and record
sources and how to write and check the account. The request is in `account-request.json`. Write everything you
produce under `output/`. Do not read or write outside this workspace except to fetch sources over the network.
"""


def render_accounts(args, cfg, d: Path, candidates: list[dict]) -> None:
    hypotheses = read_json(d / "02_screen/hypotheses.json")
    if args.only:
        hypotheses = [h for h in hypotheses if h["id"] in set(args.only)]
    if not hypotheses:
        print("SCREEN retained no hypotheses: there are no accounts to write (see README, 'If SCREEN keeps nothing').")
        return
    for arm in args.arms:
        spec = ARMS[arm]
        excerpt = schema_excerpt(spec["dapper"])
        for h in hypotheses:
            gene = h["gene"].strip().upper()
            body = {"pigean": pigean_block([c for c in candidates if c["gene"].upper() == gene]),
                    "research_interest": cfg["research_interest"], "selected_hypothesis": h}
            prompt = spec["prompt"].read_text().replace(PLACEHOLDER, js(body))
            question = f"What primary evidence supports or challenges this proposed mechanism: {h['hypothesis']}"[:2000]
            fixed, ids = minted_fixed_records(spec["dapper"], h, question)
            pigean = body["pigean"]
            g = h["causal_graph"]
            allowed_claims = sorted({g["gene"]["claim_id"] for g in pigean["genes"] if g["gene"]["claim_id"]} |
                                    {s["measurement_claim_id"] for g in pigean["genes"] for s in g["gene_sets"]
                                     if s["measurement_claim_id"]})
            repository_claims = {row["gene"]["claim_id"]: {"kind": "gene_trait", "gene": row["gene"]["symbol"]}
                                 for row in pigean["genes"] if row["gene"]["claim_id"]}
            for row in pigean["genes"]:
                for s in row["gene_sets"]:
                    if s["measurement_claim_id"]:
                        repository_claims[s["measurement_claim_id"]] = {
                            "kind": "gene_set_trait", "gene_set": s["name"],
                            **{k: s.get(k) for k in ("gene_set_id", "library", "source", "collection_id") if s.get(k)}}
            request = {"title": h["title"], "hypothesis": h["hypothesis"],
                       "question": question, "question_id": fixed["questions"][0]["id"],
                       "hypothesis_framing_id": fixed["hypotheses"][0]["id"],
                       "hypothesis_proposition_id": fixed["propositions"][0]["id"],
                       "model_id": fixed["mechanistic_models"][0]["id"],
                       "contexts": fixed["mechanistic_models"][0].get("contexts", []),
                       "variables": [{"screen_id": v["id"], "variable_id": ids[v["id"]], "description": v["description"],
                                      "entity": v["entity"] or None, "aspect": v["aspect"] or None,
                                      **({"effect_allele": v["effect_allele"]} if v.get("effect_allele") else {})}
                                     for v in g["variables"]],
                       "links": [{"screen_id": l["id"], "link_id": ids[l["id"]], "statement": l["statement"],
                                  "cause": ids[l["cause"]], "effect": ids[l["effect"]],
                                  "contexts": next(x for x in fixed["causal_links"]
                                                   if x["id"] == ids[l["id"]]).get("contexts", [])}
                                 for l in g["links"]],
                       "composed_effects": [{"from": ids[e["from"]], "to": ids[e["to"]], "net": e["net"],
                                             "paths": [{"links": [ids[x] for x in p["links"]], "sign": p["sign"]}
                                                       for p in e["paths"]]}
                                            for e in composed_effects(g)],
                       "critical_link_id": ids[h["critical_link"]["link_id"]],
                       "critical_gap_id": fixed["knowledge_gaps"][0]["id"],
                       "pigean": pigean, "repository_claim_ids": allowed_claims,
                       "repository_claims": repository_claims,
                       "limits": {k: JOBS["account"][k] for k in ("max_budget_usd", "timeout_seconds")}}
            for r in range(1, args.replicates + 1):
                ws = d / "03_accounts" / h["id"] / arm / f"r{r}"
                if (ws / "job.json").exists() and not args.force:
                    continue
                write_job(ws, "account", prompt, cfg["model"], system=RUNTIME.format(skill="SKILL.md"),
                          extra={"arm": arm, "hypothesis_id": h["id"], "replicate": r})
                write_json(ws / "account-request.json", request)
                write_json(ws / ".harness/fixed_records.json", fixed)
                write_json(ws / ".harness/arm.json", {"arm": arm, "dapper": str(spec["dapper"])})
                (ws / "SKILL.md").write_text(spec["skill"].read_text())
                (ws / "account").mkdir(exist_ok=True)
                (ws / "account/authoring-schema-excerpt.yaml").write_text(excerpt)
                shutil.copy(spec["dapper"] / "docs/guides/causality.md", ws / "account/causality.md")
                shutil.copy(spec["dapper"] / "examples/example_claim_provenance_trace.yaml",
                            ws / "account/example-causal-graph.yaml")
                shutil.copy(spec["dapper"] / "examples/example_genetic_discriminating_account.yaml",
                            ws / "account/example-genetics-experiment.yaml")
                (ws / "output/sources").mkdir(parents=True, exist_ok=True)
                (ws / "check_account.py").write_text(
                    "#!/usr/bin/env python3\nimport os, sys\n"
                    f"os.execv(sys.executable, [sys.executable, {str(ROOT / 'harness.py')!r}, 'check', "
                    "os.path.dirname(os.path.abspath(__file__))])\n")
            print(f"{arm} {h['id']} ({h['gene']}): {args.replicates} workspace(s), prompt {len(prompt):,} chars")


# ---------------------------------------------------------------------------
# Running agents
# ---------------------------------------------------------------------------

def run_one(job_dir: Path, model_override: str | None) -> dict:
    job = read_json(job_dir / "job.json")
    if (job_dir / "result.json").exists():
        return {"job": str(job_dir), "skipped": "already ran"}
    cmd = ["claude", "-p", (job_dir / "prompt.txt").read_text(), "--output-format", "stream-json", "--verbose",
           "--model", model_override or job["model"], "--effort", job["effort"],
           "--max-budget-usd", str(job["max_budget_usd"]), "--strict-mcp-config", "--no-session-persistence",
           "--setting-sources", "project,local", "--tools", ",".join(job["tools"])]
    allowed = list(job["tools"])
    if job.get("ols_mcp"):
        cmd += ["--mcp-config", json.dumps(OLS_MCP)]
        allowed.append("mcp__ols")
    if allowed:
        cmd += ["--allowedTools", *allowed]
    if (job_dir / "output_schema.json").exists():
        cmd += ["--json-schema", (job_dir / "output_schema.json").read_text()]
    if (job_dir / "system.md").exists():
        cmd += ["--append-system-prompt", (job_dir / "system.md").read_text()]
    started = time.time()
    with open(job_dir / "transcript.jsonl", "w") as transcript:
        try:
            proc = subprocess.run(cmd, cwd=job_dir, stdout=transcript, stderr=subprocess.PIPE, text=True,
                                  timeout=job["timeout_seconds"])
            status = "exited" if proc.returncode == 0 else f"exit {proc.returncode}: {proc.stderr[-500:]}"
        except subprocess.TimeoutExpired:
            status = "timeout"
    result = {}
    for line in (job_dir / "transcript.jsonl").read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            result = event
    summary = {"status": status, "wall_seconds": round(time.time() - started, 1),
               **{k: result.get(k) for k in ("subtype", "is_error", "num_turns", "total_cost_usd",
                                             "duration_ms", "usage", "modelUsage", "permission_denials")}}
    if result.get("structured_output") is not None:
        write_json(job_dir / "output.json", result["structured_output"])
    elif job["kind"] in ("infer", "screen", "judge") and result.get("result"):
        (job_dir / "output.raw.txt").write_text(result["result"])
    if job["kind"] == "account" and (job_dir / "output/account-1.json").exists():
        summary["final_check_errors"] = check(job_dir, quiet=True, log_call=False)
    write_json(job_dir / "result.json", summary)
    return {"job": str(job_dir), **{k: summary[k] for k in ("status", "num_turns", "total_cost_usd")}}


def cmd_run(args) -> None:
    jobs = [Path(p) for p in args.jobs if (Path(p) / "job.json").exists()]
    if not jobs:
        sys.exit("no job directories (each needs a job.json)")
    with cf.ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for outcome in pool.map(lambda j: run_one(j, args.model), jobs):
            print(json.dumps(outcome))


# ---------------------------------------------------------------------------
# The account check (what REVEAL's write/lint tools and deposit gate do, locally)
# ---------------------------------------------------------------------------

LINE = re.compile(r"line=(\d+)(?:-(\d+))?")


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_sources(ws: Path, doc: dict, request: dict, findings: list) -> None:
    files = {f.get("id"): f for f in doc.get("files") or [] if isinstance(f, dict)}
    out = (ws / "output").resolve()
    for fid, f in files.items():
        name = f.get("filename") or ""
        path = (out / name).resolve()
        if not name.startswith("sources/") or out / "sources" not in path.parents or not path.is_file():
            findings.append(("error", "source-file", fid, f"filename {name!r} is not a saved file under output/sources/"))
            continue
        for k in ("sha256", "size_in_bytes", "mime_type", "md5"):
            if k in f:
                findings.append(("error", "source-file", fid, f"do not write {k}; the check measures the file"))
        data = path.read_bytes()
        f.update(sha256=sha256(data), size_in_bytes=len(data),
                 mime_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")
    quoted: dict[str, int] = {}
    for e in doc.get("evidence_items") or []:
        eid = e.get("id")
        for cid in e.get("source_claims") or []:
            if cid not in request["repository_claim_ids"]:
                findings.append(("error", "source-claims", eid, f"{cid} is not a repository claim in account-request.json"))
        snippet = e.get("snippet")
        if not snippet:
            continue
        derived = [x for x in e.get("was_derived_from") or [] if x in files]
        if len(derived) != 1:
            findings.append(("error", "quote", eid, "a quoted EvidenceItem must derive from exactly one recorded File"))
            continue
        if not 20 <= len(snippet) <= 400:
            findings.append(("error", "quote", eid, f"snippet is {len(snippet)} characters; it must be 20 to 400"))
        path = out / files[derived[0]].get("filename", "")
        if not path.is_file():
            continue
        lines = path.read_text(errors="replace").splitlines()
        m = LINE.search(e.get("context") or "")
        scope = lines[int(m.group(1)) - 1: int(m.group(2) or m.group(1))] if m else lines
        hay, needle = normalise("\n".join(scope)), normalise(snippet)
        count = hay.count(needle)
        if count != 1:
            where = f"lines {m.group(0)[5:]}" if m else "the file"
            hint = ""
            if count == 0 and m:
                whole = normalise("\n".join(lines))
                if needle in whole:
                    idx = next((i for i in range(len(lines)) if needle[:40] in normalise(lines[i])), None)
                    hint = f"; it is in the file (near line {idx + 1})" if idx is not None else "; it is elsewhere in the file"
            findings.append(("error", "quote", eid, f"snippet occurs {count} times in {where} of {files[derived[0]]['filename']}{hint}"))
        family = files[derived[0]].get("id")
        for edge in doc.get("was_derived_from_edges") or []:
            if edge.get("subject") == family and edge.get("object") in files:
                family = edge["object"]
        quoted[family] = quoted.get(family, 0) + len(snippet)
    for family, total in quoted.items():
        if total > 4000:
            findings.append(("error", "quote", family, f"{total} characters quoted from one paper; the limit is 4,000"))


def supply_harness_records(ws: Path, doc: dict, fixed: dict, findings: list) -> dict:
    """What REVEAL supplies: the requester's records, the run Activity, attribution."""
    doc = deepcopy(doc)
    # REVEAL accepts these prefixes beyond the pinned schema's; the deposit stores them as CURIEs.
    doc["prefixes"] = {**EXTRA_PREFIXES, **(doc.get("prefixes") or {})}
    written = {r.get("id") for g in doc.values() if isinstance(g, list) for r in g if isinstance(r, dict)}
    text = json.dumps(doc)
    for group, records in fixed.items():
        for r in records:
            if r["id"] in written:
                findings.append(("error", "fixed-record", r["id"], "do not write this record; the check supplies it"))
                doc[group] = [x for x in doc.get(group) or [] if x.get("id") != r["id"]]
            # The critical gap joins the document only when the account lists it.
            if group == "knowledge_gaps" and r["id"] not in text:
                continue
            doc.setdefault(group, []).append(deepcopy(r))
    run = {"id": "urn:draft:harness-run-activity", "name": "Local agent run that authored this account",
           "activity_type": "agent_run", "software_name": "claude-code", "generated_at_time": now()}
    doc.setdefault("activities", []).append(run)
    for group in ("claims", "evidence_items", "scientific_accounts"):
        for r in doc.get(group) or []:
            if not isinstance(r, dict):
                continue
            for slot in ("was_generated_by", "was_attributed_to"):
                if slot in r and r[slot] not in (run["id"], [RUN_AGENT]):
                    findings.append(("warning", "harness-slot", r.get("id"), f"{slot} is supplied by the check; yours was replaced"))
            r["was_generated_by"] = run["id"]
            r["was_attributed_to"] = [RUN_AGENT]
    for a in doc.get("scientific_accounts") or []:
        doc.setdefault("was_generated_by_edges", []).append(
            {"subject": a.get("id"), "predicate": "prov:wasGeneratedBy", "object": run["id"]})
    return doc


def check(ws: Path, quiet: bool = False, log_call: bool = True) -> int:
    import yaml
    ws = Path(ws).resolve()
    arm = read_json(ws / ".harness/arm.json")
    root = Path(arm["dapper"])
    di = dapper_modules(root)
    import lint_provenance as lp
    from scientific_claims import check_scientific_content, index_document
    request = read_json(ws / "account-request.json")
    fixed = read_json(ws / ".harness/fixed_records.json")
    findings: list[tuple[str, str, str, str]] = []
    path = ws / "output/account-1.json"
    try:
        draft = json.loads(path.read_text())
        assert isinstance(draft, dict)
    except Exception as exc:
        findings.append(("error", "json", str(path), f"not a JSON object: {exc}"))
        return report(ws, findings, None, quiet, log_call)
    accounts = draft.get("scientific_accounts") or []
    if len(accounts) != 1:
        findings.append(("error", "account", "scientific_accounts", f"write exactly one ScientificAccount (found {len(accounts)})"))
    rivals = {h.get("id"): h for h in draft.get("hypotheses") or [] if isinstance(h, dict)}
    for a in accounts:
        framing = a.get("framing") or []
        if framing[:2] != [request["question_id"], request["hypothesis_framing_id"]]:
            findings.append(("error", "framing", a.get("id"),
                             "framing must start with [question_id, hypothesis_framing_id]"))
        for extra in framing[2:]:
            if request["hypothesis_framing_id"] not in (rivals.get(extra) or {}).get("alternative_to", []):
                findings.append(("error", "framing", a.get("id"),
                                 f"{extra}: a framing after the fixed two must be a rival Hypothesis you wrote, "
                                 "with alternative_to naming hypothesis_framing_id"))
    doc = supply_harness_records(ws, draft, fixed, findings)
    check_sources(ws, doc, request, findings)
    sv = di.load_schema()
    minted = deepcopy(doc)
    try:
        mapping = di.assign_ids(minted, sv)
    except Exception as exc:
        findings.append(("error", "identity", "document", f"ids could not be assigned: {exc}"))
        return report(ws, findings, None, quiet, log_call)
    for problem in di.verify(minted, sv):
        findings.append(("error", "identity", "document", problem))
    repository = set(request["repository_claim_ids"])

    def external(message: str) -> bool:
        """An unresolved reference to a repository claim from account-request.json (REVEAL resolves these remotely)."""
        return any(cid in message for cid in repository) and ("resolve" in message)

    for where, problem in check_scientific_content(index_document(minted)):
        if not external(problem):
            findings.append(("error", "scientific", reverse(mapping, where), problem))
    in_scope = {l["link_id"] for l in request["links"]} | {request["hypothesis_proposition_id"]} | \
        {r.get("id") for g in ("causal_links", "genetic_associations", "causal_estimands")
         for r in draft.get(g) or [] if isinstance(r, dict)} | \
        {h.get("proposition") for h in rivals.values()}
    for c in draft.get("claims") or []:
        if c.get("proposition") not in in_scope:
            findings.append(("advisory", "claim-scope", c.get("id"),
                             "this Claim assesses neither a link of the model nor the hypothesis"))
    for group in ("evidence_items", "causal_links", "propositions", "mechanistic_models", "causal_graphs",
                  "genetic_associations", "causal_estimands", "discriminating_experiments"):
        for r in draft.get(group) or []:
            for term in context_terms(r):
                problem = term_problem(term)
                if problem:
                    findings.append(("error", "ontology-term", r.get("id"), problem))
    for v in draft.get("causal_variables") or []:
        entity = v.get("entity") or ""
        if entity.split(":")[0] in OLS_ONTOLOGY and term_problem(entity):
            findings.append(("error", "ontology-term", v.get("id"), term_problem(entity)))
    for v in draft.get("genotype_variables") or []:
        for problem in genotype_problems(v):
            findings.append(("error", "variant", v.get("id"), problem))
    for e in draft.get("evidence_items") or []:
        for cid in e.get("source_claims") or []:
            source = (request.get("repository_claims") or {}).get(cid, {}).get("source")
            if source and source not in (e.get("context") or ""):
                findings.append(("error", "gene-set-source", e.get("id"),
                                 f"{cid} is a CFDE gene-set result from source {source}; name that source "
                                 "exactly in this EvidenceItem's context"))
        if not e.get("contexts"):
            findings.append(("advisory", "evidence-context", e.get("id"), "say where the evidence was obtained in contexts"))
    # A variant named in the account's text but not recorded as a GenotypeVariable.
    recorded = {v.get("entity") for g in (draft, fixed) for v in g.get("genotype_variables") or [] if isinstance(v, dict)}
    prose = " ".join(json.dumps(r.get(k, "")) for g in ("claims", "propositions", "evidence_items", "causal_links",
                                                       "scientific_accounts")
                     for r in draft.get(g) or [] if isinstance(r, dict)
                     for k in ("statement", "explanation", "context", "snippet", "assumptions", "closing_remarks"))
    for rsid in sorted(set(re.findall(r"\brs\d{3,}\b", prose + " " + request.get("hypothesis", "")))):
        if f"dbSNP:{rsid}" not in recorded:
            findings.append(("advisory", "variant-not-recorded", rsid,
                             f"{rsid} is named in the account but is not a GenotypeVariable; record it (SKILL.md, "
                             "'Genetic variants') if the account relies on it"))
    # An experiment run in another context than the propositions it tests is an analogy.
    known = {r.get("id"): r for g in (draft, fixed) for group in ("propositions", "causal_links") for r in g.get(group) or []
             if isinstance(r, dict)}
    for x in draft.get("discriminating_experiments") or []:
        here = {c.get("context_type"): c for c in x.get("contexts") or []}
        for pid in x.get("tests") or []:
            there = {c.get("context_type"): c for c in known.get(pid, {}).get("contexts") or []}
            differ = sorted(k for k in here if k in there and here[k] != there[k])
            if differ:
                findings.append(("advisory", "experiment-analogy", x.get("id"),
                                 f"the experiment's {', '.join(differ)} differ from those of {pid}; say in its "
                                 "description how the result would transfer"))
                break
    for p in draft.get("propositions") or []:
        if not all(p.get(k) for k in ("subject_entity", "relation", "object_entity")):
            findings.append(("advisory", "proposition-triple", p.get("id"), "no subject_entity/relation/object_entity triple"))
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "account.yaml"
        target.write_text(yaml.safe_dump(minted, sort_keys=False, allow_unicode=True))
        vocab = lp.Vocabulary.build(sv, yaml.safe_load(lp.PROFILES_PATH.read_text()))
        rep = lp.lint(target, vocab, sv, lp.build_validator(root / "schema/dapper.yaml"),
                      profile_name="scientific-account")
        for f in rep.findings:
            if external(f.message):
                continue
            findings.append((f.severity, f"lint:{f.check}", reverse(mapping, f.where), f.message))
    (ws / "output/minted.yaml").write_text(yaml.safe_dump(minted, sort_keys=False, allow_unicode=True))
    write_json(ws / "output/id_map.json", mapping)
    return report(ws, findings, minted, quiet, log_call)


def reverse(mapping: dict, where: str) -> str:
    for old, new in mapping.items():
        if new and new in where:
            where = where.replace(new, old)
    return where


def report(ws: Path, findings: list, minted: dict | None, quiet: bool, log_call: bool = True) -> int:
    errors = [f for f in findings if f[0] == "error"]
    write_json(ws / "output/check.json", {"checked_at": now(), "errors": len(errors),
                                          "findings": [dict(zip(("severity", "check", "where", "message"), f)) for f in findings]})
    if log_call:  # the harness's own post-run check is not one of the agent's repair rounds
        with open(ws / ".harness/check_log.jsonl", "a") as fh:
            fh.write(js({"at": now(), "errors": len(errors), "findings": len(findings)}) + "\n")
    if not quiet:
        for sev, chk, where, msg in findings:
            print(f"{sev.upper():8} [{chk}] {where}\n         {msg}")
        print(f"\n{len(errors)} error(s), {len(findings) - len(errors)} other finding(s)."
              + (" The account passes." if not errors else ""))
    return len(errors)


def cmd_check(args) -> None:
    sys.exit(1 if check(Path(args.workspace)) else 0)


# ---------------------------------------------------------------------------
# Judging and scoring
# ---------------------------------------------------------------------------

JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["link_reviews", "critical_link_handling", "fidelity", "evidence_calibration",
                 "model_report_agreement", "overclaiming", "rival_handling", "experiment_quality", "notes"],
    "properties": {
        "link_reviews": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["link_id", "verdict_justified", "analogy_handled", "basis_justified"],
            "properties": {"link_id": {"type": "string"},
                           "verdict_justified": {"enum": ["yes", "partly", "no", "not_assessed"]},
                           "analogy_handled": {"enum": ["yes", "no", "not_applicable"]},
                           "basis_justified": {"enum": ["yes", "partly", "no", "not_stated", "not_assessed"]}}}},
        "critical_link_handling": {"enum": ["claim_with_evidence", "listed_as_gap", "both", "ignored"]},
        "fidelity": {"type": "integer", "minimum": 1, "maximum": 5},
        "evidence_calibration": {"type": "integer", "minimum": 1, "maximum": 5},
        "model_report_agreement": {"type": "integer", "minimum": 1, "maximum": 5},
        "overclaiming": {"type": "integer", "minimum": 1, "maximum": 5},
        "rival_handling": {"enum": ["none", "prose_only", "modelled", "modelled_and_assessed"]},
        "experiment_quality": {"type": "integer", "minimum": 0, "maximum": 5},
        "notes": {"type": "string"},
    },
}


def render_judges(args, cfg, d: Path) -> None:
    template = (ROOT / "kit/judge_prompt.txt").read_text()
    n = 0
    for ws in sorted((d / "03_accounts").glob("*/*/r*")):
        minted = ws / "output/minted.yaml"
        if not minted.exists():
            continue
        request = read_json(ws / "account-request.json")
        blind = hashlib.sha256(str(ws).encode()).hexdigest()[:10]  # the judge never sees the arm or path
        body = {"proposed_model": {k: request.get(k) for k in ("hypothesis", "hypothesis_proposition_id", "model_id",
                                                               "links", "critical_link_id", "critical_gap_id",
                                                               "contexts")},
                "account_yaml": minted.read_text(),
                "report_markdown": (ws / "output/report.md").read_text() if (ws / "output/report.md").exists() else ""}
        jd = d / "04_judge" / blind
        write_job(jd, "judge", template.replace(PLACEHOLDER, js(body)), cfg["model"], JUDGE_SCHEMA,
                  extra={"workspace": str(ws.relative_to(d))})
        n += 1
    print(f"rendered {n} judge job(s)")


def account_metrics(ws: Path) -> dict:
    import yaml
    m: dict = {}
    minted = ws / "output/minted.yaml"
    check_json = ws / "output/check.json"
    result = ws / "result.json"
    if result.exists():
        r = read_json(result)
        m.update(status=r.get("status"), turns=r.get("num_turns"), cost_usd=r.get("total_cost_usd"),
                 wall_seconds=r.get("wall_seconds"))
    log = ws / ".harness/check_log.jsonl"
    rounds = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    m["agent_check_runs"] = len(rounds)
    m["first_check_errors"] = rounds[0]["errors"] if rounds else None
    m["rounds_to_zero"] = next((i + 1 for i, r in enumerate(rounds) if r["errors"] == 0), None)
    m["outside_workspace_refs"] = outside_refs(ws)
    if check_json.exists():
        c = read_json(check_json)
        m["gate_errors"] = c["errors"]
        m["gate_pass"] = c["errors"] == 0
        m["ontology_term_errors"] = sum(f["check"] in ("ontology-term", "variant") for f in c["findings"])
    if not minted.exists():
        return m
    doc = yaml.safe_load(minted.read_text())
    links = doc.get("causal_links") or []
    variables = doc.get("causal_variables") or []
    models = (doc.get("mechanistic_models") or []) + (doc.get("causal_graphs") or [])
    claims = doc.get("claims") or []
    evidence = doc.get("evidence_items") or []
    link_ids = {l["id"] for l in links}
    account = (doc.get("scientific_accounts") or [{}])[0]
    m.update(
        has_explanatory_model=bool(account.get("explanatory_model")),
        models=len(models), variables=len(variables), links=len(links),
        variables_with_entity=sum(bool(v.get("entity")) for v in variables),
        variables_with_aspect=sum(bool(v.get("aspect")) for v in variables),
        links_with_causal_relation=sum(bool(l.get("causal_relation")) for l in links),
        links_with_direction=sum(bool(l.get("effect_direction")) for l in links),
        entries_with_link_type=sum(bool(e.get("link_type")) for g in models for e in g.get("links") or []),
        has_feedback=any(g.get("has_feedback") for g in models),
        claims=len(claims), claims_on_links=sum(c.get("proposition") in link_ids for c in claims),
        links_with_claim=len(link_ids & {c.get("proposition") for c in claims}),
        evidence_items=len(evidence), quoted_evidence=sum(bool(e.get("snippet")) for e in evidence),
        repository_evidence=sum(bool(e.get("source_claims")) for e in evidence),
        evidence_with_design=sum(bool(e.get("evidence_design")) for e in evidence),
        files=len(doc.get("files") or []), assumptions=len(account.get("assumptions") or []),
        conclusion_claims=len(account.get("conclusion_claims") or []),
        propositions_with_triple=sum(all(p.get(k) for k in ("subject_entity", "relation", "object_entity"))
                                     for p in doc.get("propositions") or []),
    )
    request = read_json(ws / "account-request.json")
    fixed_links = [l["link_id"] for l in request["links"]]
    claimed = {c.get("proposition") for c in claims}
    by_id = {r["id"]: r for g in ("propositions", "causal_links", "genetic_associations", "causal_estimands")
             for r in doc.get(g) or []}

    def kinds(record):
        return {c.get("context_type"): c for c in record.get("contexts") or []}

    def analogy(e) -> bool:
        target = kinds(by_id.get(e.get("target_proposition"), {}))
        here = kinds(e)
        return any(k in target and here[k] != target[k] for k in here) or \
            ("CellLineContext" in here and "CellLineContext" not in target)

    analogies = sum(analogy(e) for e in evidence)
    # Does the stated evidence basis agree with what the evidence contexts show?
    ev_by_id = {e["id"]: e for e in evidence}
    basis_conflicts = 0
    for c in claims:
        carrying = [ev_by_id[x] for x in c.get("has_evidence") or [] if x in ev_by_id
                    and ev_by_id[x].get("direction") == c.get("direction") and ev_by_id[x].get("contexts")]
        basis = c.get("evidence_basis")
        if carrying and basis == "IN_CONTEXT" and all(analogy(e) for e in carrying):
            basis_conflicts += 1
        elif carrying and basis == "BY_ANALOGY" and not any(analogy(e) for e in carrying):
            basis_conflicts += 1
        elif basis == "UNTESTED" and c.get("has_evidence"):
            basis_conflicts += 1
    rivals = [h for h in doc.get("hypotheses") or [] if h.get("alternative_to")]
    # A rival is assessed through its proposition or through the links of its own model that the fixed graph lacks.
    models_by_id = {g["id"]: g for g in models}
    rival_targets = {h.get("proposition") for h in rivals} | {
        e.get("link") for h in rivals
        for e in models_by_id.get(by_id.get(h.get("proposition"), {}).get("explanatory_model"), {}).get("links") or []
    } - set(fixed_links)
    experiments = doc.get("discriminating_experiments") or []
    by_claim = {c.get("id"): c.get("proposition") for c in claims}
    critical = {request["critical_link_id"], request["hypothesis_proposition_id"]}
    gaps = set(account.get("identified_gaps") or [])
    m.update(
        fixed_links=len(fixed_links), fixed_links_assessed=sum(l in claimed for l in fixed_links),
        critical_link_assessed=request["critical_link_id"] in claimed,
        critical_gap_identified=request["critical_gap_id"] in gaps,
        own_gaps=len(gaps - {request["critical_gap_id"]}),
        hypothesis_assessed=request["hypothesis_proposition_id"] in claimed,
        derived_model=account.get("explanatory_model") not in (None, request["model_id"]),
        agent_links=len([l for l in links if l["id"] not in fixed_links]),
        evidence_with_contexts=sum(bool(e.get("contexts")) for e in evidence),
        evidence_analogies=analogies,
        directions="/".join(f"{d[0]}{sum(c.get('direction') == d for c in claims)}"
                            for d in ("SUPPORTS", "DISPUTES", "MIXED", "NEUTRAL", "UNKNOWN")),
        context_terms=sum(len(r.get("contexts") or []) for g in ("evidence_items", "causal_links")
                          for r in doc.get(g) or []),
        basis="/".join(f"{k}{sum(c.get('evidence_basis') == v for c in claims)}" for k, v in
                       (("I", "IN_CONTEXT"), ("A", "BY_ANALOGY"), ("X", "INDIRECT"), ("U", "UNTESTED"))),
        claims_without_basis=sum(not c.get("evidence_basis") for c in claims),
        basis_conflicts=basis_conflicts,
        rival_hypotheses=len(rivals),
        rivals_with_model=sum(bool(by_id.get(h.get("proposition"), {}).get("explanatory_model")) for h in rivals),
        claims_on_rivals=sum(c.get("proposition") in rival_targets for c in claims),
        experiments=len(experiments),
        experiment_estimands=sum(len(x.get("estimands") or []) for x in experiments),
        experiment_tests_critical=any(set(x.get("tests") or []) & critical or
                                      request["critical_gap_id"] in (x.get("addresses_gaps") or []) for x in experiments),
        experiment_instruments=sum(len(x.get("instruments") or []) for x in experiments),
        evidence_with_measured_variables=sum(bool(e.get("measured_variables")) for e in evidence),
        claims_on_estimands=sum(c.get("proposition") in {x["id"] for x in doc.get("causal_estimands") or []}
                                for c in claims),
        claims_on_hypothesis=sum(c.get("proposition") == request["hypothesis_proposition_id"] for c in claims),
        estimands_with_predicted_change=sum(bool(x.get("predicted_change")) for x in doc.get("causal_estimands") or []),
        conclusion_has_critical=any(by_claim.get(c) == request["critical_link_id"]
                                    for c in account.get("conclusion_claims") or []),
        conclusion_has_estimand=any(by_claim.get(c) in {x["id"] for x in doc.get("causal_estimands") or []}
                                    for c in account.get("conclusion_claims") or []),
        genotype_variables=len(doc.get("genotype_variables") or []),
        genetic_associations=len(doc.get("genetic_associations") or []),
        genetic_estimates=len(doc.get("genetic_effect_estimates") or []),
    )
    cne = ws / "output/could_not_express.json"
    try:
        m["could_not_express"] = len(read_json(cne)) if cne.exists() else None
    except Exception:
        m["could_not_express"] = "invalid"
    report_md = ws / "output/report.md"
    text = report_md.read_text() if report_md.exists() else ""
    m["outcome"] = next((o for o in ("WARRANTS EXPERIMENTAL INVESTIGATION", "REQUIRES FURTHER EVIDENCE",
                                     "NOT SUPPORTED FOR INVESTIGATION") if o in text.upper()), None)
    m["commands_seen"] = ledger_check(ws, doc)
    return m


ABS_PATH = re.compile(r"(?:/Users|/private|/home|/tmp|/var)/[^\s'\"`)]+")


def tool_calls(ws: Path):
    transcript = ws / "transcript.jsonl"
    if not transcript.exists():
        return
    for line in transcript.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                yield block.get("name"), block.get("input") or {}


def outside_refs(ws: Path) -> int:
    """Tool calls that name an absolute path outside the workspace (reading the harness, rubric, other runs...)."""
    root = str(ws.resolve())
    count = 0
    for name, args in tool_calls(ws):
        paths = ABS_PATH.findall(json.dumps(args))
        count += any(not p.startswith(root) and not p.startswith(str(ws)) for p in paths)
    return count


def ledger_check(ws: Path, doc: dict) -> str:
    """How many recorded Activity commands match a Bash call in the transcript (REVEAL's ledger check, partly)."""
    if not (ws / "transcript.jsonl").exists():
        return "no transcript"
    calls = [args.get("command", "") for name, args in tool_calls(ws) if name == "Bash"]
    parts = {p.strip() for c in calls for p in re.split(r"&&|\|\||;|\||\n", c)}
    commands = [a.get("command") for a in doc.get("activities") or [] if a.get("command")]
    return f"{sum(c.strip() in parts for c in commands)}/{len(commands)}"


def cmd_score(args) -> None:
    d = exp_dir(args.name)
    rows = []
    judges = {}
    for jd in (d / "04_judge").glob("*"):
        if (jd / "output.json").exists():
            judges[read_json(jd / "job.json")["workspace"]] = read_json(jd / "output.json")
    for ws in sorted((d / "03_accounts").glob("*/*/r*")):
        row = {"hypothesis": ws.parts[-3], "arm": ws.parts[-2], "replicate": ws.parts[-1], **account_metrics(ws)}
        j = judges.get(str(ws.relative_to(d)))
        if j:
            reviews = [r for r in j["link_reviews"] if r["verdict_justified"] != "not_assessed"]
            row.update(judge_verdicts_justified=f"{sum(r['verdict_justified'] == 'yes' for r in reviews)}/{len(reviews)}",
                       judge_analogy_missed=sum(r["analogy_handled"] == "no" for r in j["link_reviews"]),
                       judge_critical_link=j["critical_link_handling"], judge_fidelity=j["fidelity"],
                       judge_calibration=j["evidence_calibration"], judge_agreement=j["model_report_agreement"],
                       judge_overclaiming=j["overclaiming"])
        rows.append(row)
    if not rows:
        sys.exit("no account workspaces")
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(d / "scores.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    write_json(d / "scores.json", rows)
    print(f"{len(rows)} account run(s) scored -> {d / 'scores.csv'}")
    for r in rows:
        print(f"  {r['hypothesis']:<14} {r['arm']:<9} {r['replicate']:<3} pass={r.get('gate_pass')} "
              f"assessed={r.get('fixed_links_assessed')}/{r.get('fixed_links')} critical={r.get('critical_link_assessed')} "
              f"outcome={r.get('outcome')} cost={r.get('cost_usd')}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("fetch", help="query the QA claims service and UniProt; freeze the result in cache/ibd")
    p.add_argument("--max-genes", type=int, default=50)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("init", help="start an experiment from the frozen cache")
    p.add_argument("name")
    p.add_argument("--genes", type=int, default=20, help="top-N candidates sent to INFER (the app pages 10)")
    p.add_argument("--interest", default="", help="optional research interest, as typed in the app")
    p.add_argument("--model", default="opus")
    p = sub.add_parser("render", help="write the prompt and job.json for a stage")
    p.add_argument("stage", choices=["infer", "screen", "accounts", "judge"])
    p.add_argument("name")
    p.add_argument("--arms", nargs="+", default=["0.3.0-a1"], choices=sorted(ARMS))
    p.add_argument("--replicates", type=int, default=1)
    p.add_argument("--only", nargs="*", help="hypothesis ids to render (default all)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("accept", help="check a stage's output like the app does and write its handoff")
    p.add_argument("stage", choices=["infer", "screen"])
    p.add_argument("name")
    p = sub.add_parser("run", help="run job directories with claude -p")
    p.add_argument("jobs", nargs="+")
    p.add_argument("--parallel", type=int, default=1)
    p.add_argument("--model", help="override the job's model")
    p = sub.add_parser("check", help="check one account workspace (what check_account.py runs)")
    p.add_argument("workspace")
    p = sub.add_parser("score", help="tabulate every account run of an experiment")
    p.add_argument("name")
    args = ap.parse_args()
    {"fetch": cmd_fetch, "init": cmd_init, "render": cmd_render, "accept": cmd_accept, "run": cmd_run,
     "check": cmd_check, "score": cmd_score}[args.command](args)


if __name__ == "__main__":
    main()
