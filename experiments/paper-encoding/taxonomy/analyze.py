#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "numpy", "scikit-learn"]
# ///
"""Tabulate the labelled corpus: sentence functions, agreement, paragraph types, how sentences and paragraphs
connect, and what the round-2 encodings made of each kind of sentence.

    uv run experiments/paper-encoding/taxonomy/analyze.py > experiments/paper-encoding/taxonomy/analysis.md

Reads paragraphs.labelled.jsonl, agreement.pairs.jsonl and runs/r2-*/output/minted.yaml. Writes Markdown to
stdout and paragraph-types.jsonl (one line per paragraph: its type, role shares, sequence, cycles and links).
Changes nothing else.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "runs"
ENCODINGS = {"ets2": "r2-ets2", "alphafold": "r2-alphafold", "opensafely": "r2-opensafely"}

FN = ["BACKGROUND", "GAP", "AIM", "HYPOTHESIS", "METHOD", "RESULT", "INTERPRETATION", "COMPARISON", "LIMITATION",
      "OUTLOOK", "DISPLAY", "DEFINITION", "NAVIGATION", "AVAILABILITY", "ADMIN", "OTHER"]
# Sentence functions grouped by the record a sentence of that function needs.
ROLE = {"BACKGROUND": "PRIOR", "GAP": "FRAMING", "AIM": "FRAMING", "HYPOTHESIS": "FRAMING", "METHOD": "PROCEDURE",
        "RESULT": "FINDING", "INTERPRETATION": "APPRAISAL", "COMPARISON": "APPRAISAL", "LIMITATION": "APPRAISAL",
        "OUTLOOK": "APPRAISAL", "OTHER": "APPRAISAL", "DISPLAY": "DISPLAY", "DEFINITION": "DISPLAY",
        "NAVIGATION": "APPARATUS", "AVAILABILITY": "APPARATUS", "ADMIN": "APPARATUS"}
# Paragraph types are decided on these six shares (PRIOR and FRAMING together are the setup of an argument).
GROUP = {"PRIOR": "SETUP", "FRAMING": "SETUP", "PROCEDURE": "PROCEDURE", "FINDING": "FINDING",
         "APPRAISAL": "APPRAISAL", "DISPLAY": "DISPLAY", "APPARATUS": "APPARATUS"}
GROUPS = ["SETUP", "PROCEDURE", "FINDING", "APPRAISAL", "DISPLAY", "APPARATUS"]
TYPE_OF = {"SETUP": "PREMISE", "PROCEDURE": "PROCEDURE", "FINDING": "REPORT", "APPRAISAL": "APPRAISAL",
           "DISPLAY": "DISPLAY", "APPARATUS": "APPARATUS"}
TYPES = ["PREMISE", "REPORT", "PROCEDURE", "DISPLAY", "APPRAISAL", "APPARATUS"]
EVIDENTIAL = {"EVIDENCE_FOR", "CONCLUDES"}


def section_class(p: dict) -> str:
    """Where the paper put the paragraph, from its heading. Used only to compare with the type; never to assign it."""
    kind, section = p["kind"], p["section"]
    if kind == "abstract":
        return "abstract"
    if kind.endswith("legend"):
        return "legend"
    if kind == "methods":
        return "methods"
    if kind == "back-matter":
        return "back matter"
    head = section.split(" > ")[0]
    if head in ("Main", "Introduction"):
        return "introduction"
    if head in ("Discussion", "Related work"):
        return "discussion"
    return "results"


def shares(p: dict) -> dict[str, float]:
    """Share of each group in a paragraph: a sentence's first code counts 1, a further code 0.5."""
    w = Counter()
    for s in p["sentences"]:
        for i, f in enumerate(s["fn"]):
            w[GROUP[ROLE[f]]] += 1.0 if i == 0 else 0.5
    total = sum(w.values())
    return {g: w[g] / total for g in GROUPS}


def paragraph_type(sh: dict[str, float]) -> str:
    """One rule, fixed after looking at all three papers (so it is a description, not a tested classifier):
    the group holding at least half of the paragraph names its type; a paragraph with no such group is a REPORT
    when at least a fifth of it is findings, and otherwise takes its largest group."""
    top = max(GROUPS, key=lambda g: sh[g])
    if sh[top] >= 0.5:
        return TYPE_OF[top]
    if sh["FINDING"] >= 0.2:
        return "REPORT"
    return TYPE_OF[top]


def cycles(p: dict) -> int:
    """Runs of RESULT sentences that follow something other than a result or its interpretation: a rough count
    of the separate pieces of work a paragraph reports."""
    n, in_run = 0, False
    for s in p["sentences"]:
        f = s["fn"][0]
        if f == "RESULT" or "RESULT" in s["fn"][1:]:
            if not in_run:
                n += 1
            in_run = True
        elif f not in ("INTERPRETATION", "COMPARISON", "DEFINITION", "NAVIGATION"):
            in_run = False
    return n


def kappa(pairs: list[tuple[str, str]]) -> float:
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in ca) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def pct(a: float, b: float) -> str:
    return f"{100 * a / b:.0f}%" if b else "–"


def main() -> None:
    P = [json.loads(line) for line in (HERE / "paragraphs.labelled.jsonl").open()]
    for p in P:
        p["shares"] = shares(p)
        p["type"] = paragraph_type(p["shares"])
        p["where"] = section_class(p)
        p["cycles"] = cycles(p)
    S = [dict(s, pid=p["pid"], paper=p["paper"], kind=p["kind"], ptype=p["type"]) for p in P for s in p["sentences"]]
    papers = ["ets2", "alphafold", "opensafely"]
    print("# Sentence and paragraph taxonomy: tables\n")
    print("Generated by `analyze.py` from `paragraphs.labelled.jsonl`. Counts are of sentences by their first "
          "code unless a table says otherwise.\n")

    print("## 1. Corpus\n")
    print(table(["paper", "paragraphs", "sentences"] + sorted({p["where"] for p in P}),
                [[x, sum(p["paper"] == x for p in P), sum(s["paper"] == x for s in S)]
                 + [sum(p["paper"] == x and p["where"] == w for p in P) for w in sorted({p["where"] for p in P})]
                 for x in papers]))

    print("## 2. What sentences do\n")
    rows = []
    for f in FN:
        any_ = sum(f in s["fn"] for s in S)
        rows.append([f, ROLE[f]] + [sum(s["paper"] == x and s["fn"][0] == f for s in S) for x in papers]
                    + [sum(s["fn"][0] == f for s in S), pct(sum(s["fn"][0] == f for s in S), len(S)), any_])
    print(table(["function", "role"] + papers + ["all", "share", "as any code"], rows))
    multi = sum(len(s["fn"]) > 1 for s in S)
    print(f"{multi} of {len(S)} sentences ({pct(multi, len(S))}) carry more than one code. "
          f"`OTHER`: " + ", ".join(f"{x} {sum(s['paper'] == x and 'OTHER' in s['fn'] for s in S)}" for x in papers) + ".\n")
    pairs = Counter(tuple(s["fn"][:2]) for s in S if len(s["fn"]) > 1)
    print("Most frequent two-code sentences: " + "; ".join(f"{a}+{b} {n}" for (a, b), n in pairs.most_common(8)) + ".\n")
    graded = [s for s in S if s["strength"] != "-"]
    print("Strength of the " + str(len(graded)) + " graded sentences: "
          + ", ".join(f"{k} {v}" for k, v in Counter(s["strength"] for s in graded).most_common()) + ". By function: "
          + "; ".join(f"{f} " + "/".join(str(sum(s['fn'][0] == f and s['strength'] == g for s in graded)) for g in "ASP")
                      for f in ("BACKGROUND", "RESULT", "INTERPRETATION", "LIMITATION", "OUTLOOK", "HYPOTHESIS"))
          + " (asserted/suggested/speculated).\n")

    print("## 3. Do two labellers agree?\n")
    A = [json.loads(line) for line in (HERE / "agreement.pairs.jsonl").open()]
    if A:
        first = [(r["a"]["fn"][0], r["b"]["fn"][0]) for r in A]
        role = [(ROLE[a], ROLE[b]) for a, b in first]
        group = [(GROUP[a], GROUP[b]) for a, b in role]
        overlap = sum(bool(set(r["a"]["fn"]) & set(r["b"]["fn"])) for r in A)
        rel = [(r["a"]["rel"], r["b"]["rel"]) for r in A]
        coarse = [tuple("EVIDENTIAL" if x in EVIDENTIAL else x for x in pair) for pair in rel]
        same_rel = [r for r in A if r["a"]["rel"] == r["b"]["rel"] and r["a"]["rel"] != "NONE"]
        xpar = [(r["a"]["xpar"], r["b"]["xpar"]) for r in A]
        both = [(r["a"]["strength"], r["b"]["strength"]) for r in A if r["a"]["strength"] != "-" and r["b"]["strength"] != "-"]
        rows = [["function, first code (16 codes)", pct(sum(a == b for a, b in first), len(A)), f"{kappa(first):.2f}"],
                ["function, any code shared", pct(overlap, len(A)), "–"],
                ["role (7 groups)", pct(sum(a == b for a, b in role), len(A)), f"{kappa(role):.2f}"],
                ["paragraph-typing group (6)", pct(sum(a == b for a, b in group), len(A)), f"{kappa(group):.2f}"],
                ["relation to an earlier sentence (9 codes)", pct(sum(a == b for a, b in rel), len(A)), f"{kappa(rel):.2f}"],
                ["relation, evidential codes merged", pct(sum(a == b for a, b in coarse), len(A)), f"{kappa(coarse):.2f}"],
                ["same target, where the relation agrees", pct(sum(r["a"]["to"] == r["b"]["to"] for r in same_rel), len(same_rel)), "–"],
                ["leans on another paragraph (3 codes)", pct(sum(a == b for a, b in xpar), len(A)), f"{kappa(xpar):.2f}"],
                ["strength, where both graded", pct(sum(a == b for a, b in both), len(both)), f"{kappa(both):.2f}"]]
        print(f"{len(A)} sentences in {len({r['sid'].rsplit('/', 1)[0] for r in A})} paragraphs (about 15% of each "
              "paper and unit kind) were labelled a second time by a labeller who saw nothing of the first pass.\n")
        print(table(["field", "same label", "Cohen's kappa"], rows))
        conf = Counter(tuple(sorted(pair)) for pair in first if pair[0] != pair[1])
        print("Most frequent disagreements on the first code: "
              + "; ".join(f"{a}/{b} {n}" for (a, b), n in conf.most_common(8)) + ".\n")
        by_fn = []
        for f in FN:
            a_n, b_n = sum(a == f for a, _ in first), sum(b == f for _, b in first)
            hit = sum(a == f and b == f for a, b in first)
            if a_n + b_n >= 6:
                by_fn.append([f, a_n, b_n, hit, f"{2 * hit / (a_n + b_n):.2f}"])
        print(table(["function", "labeller 1", "labeller 2", "both", "agreement (F1)"], by_fn))
        # paragraph type from each labeller's labels, for the doubly labelled paragraphs
        second = defaultdict(list)
        for r in A:
            second[r["sid"].rsplit("/", 1)[0]].append({"fn": r["b"]["fn"]})
        ptype = [(p["type"], paragraph_type(shares({"sentences": second[p["pid"]]}))) for p in P
                 if p["pid"] in second and len(second[p["pid"]]) == p["n_sentences"]]
        print(f"Paragraph type computed from each labeller's sentences: same for {sum(a == b for a, b in ptype)} of "
              f"{len(ptype)} paragraphs (kappa {kappa(ptype):.2f}).\n")

    print("## 4. Function by where the paper put the sentence\n")
    wheres = ["abstract", "introduction", "results", "discussion", "methods", "legend", "back matter"]
    where_of = {p["pid"]: p["where"] for p in P}
    print(table(["function"] + wheres, [[f] + [sum(s["fn"][0] == f and where_of[s["pid"]] == w for s in S) for w in wheres]
                                           for f in FN]))
    print(table(["role"] + wheres, [[r] + [pct(sum(ROLE[s["fn"][0]] == r and where_of[s["pid"]] == w for s in S),
                                                 sum(where_of[s["pid"]] == w for s in S)) for w in wheres]
                                       for r in ["PRIOR", "FRAMING", "PROCEDURE", "FINDING", "APPRAISAL", "DISPLAY", "APPARATUS"]]))
    refs = lambda s: any(x["kind"] == "REFERENCE" for x in s["pointers"])
    figs = lambda s: any(x["kind"] in ("FIGURE", "TABLE", "SUPPLEMENT") for x in s["pointers"])
    print(table(["function", "sentences", "with a reference", "with a figure, table or supplement pointer"],
                [[f, n, pct(sum(s["fn"][0] == f and refs(s) for s in S), n), pct(sum(s["fn"][0] == f and figs(s) for s in S), n)]
                 for f in FN if (n := sum(s["fn"][0] == f for s in S))]))

    print("## 5. Paragraph types\n")
    print("A paragraph's type comes from its sentences only (rule in `paragraph_type`): the group holding at "
          "least half of it names the type; with no such group it is a REPORT when at least a fifth of it is "
          "findings.\n")
    print(table(["type"] + papers + ["all", "median share of its own group", "sentences per paragraph (median)"],
                [[t] + [sum(p["type"] == t and p["paper"] == x for p in P) for x in papers]
                 + [sum(p["type"] == t for p in P),
                    f"{sorted(max(p['shares'].values()) for p in P if p['type'] == t)[sum(p['type'] == t for p in P) // 2]:.2f}",
                    sorted(p["n_sentences"] for p in P if p["type"] == t)[sum(p["type"] == t for p in P) // 2]]
                 for t in TYPES]))
    pure = sum(max(p["shares"].values()) >= 0.75 for p in P)
    mixed = [p for p in P if max(p["shares"].values()) < 0.5]
    print(f"{pure} of {len(P)} paragraphs ({pct(pure, len(P))}) are at least three-quarters one group. "
          f"{len(mixed)} have no group reaching half: " + ", ".join(f"{t} {sum(p['type'] == t for p in mixed)}" for t in TYPES if any(p["type"] == t for p in mixed))
          + "; by place: " + ", ".join(f"{w} {sum(p['where'] == w for p in mixed)}" for w in wheres if any(p["where"] == w for p in mixed)) + ".\n")
    print("### Type against where the paper put the paragraph\n")
    print(table(["placed in"] + TYPES + ["modal type holds"],
                [[w] + [sum(p["where"] == w and p["type"] == t for p in P) for t in TYPES]
                 + [pct(max(sum(p["where"] == w and p["type"] == t for p in P) for t in TYPES), sum(p["where"] == w for p in P))]
                 for w in wheres]))
    for x in papers:
        print(f"{x}: " + "; ".join(
            f"{w} → " + ", ".join(f"{t} {n}" for t in TYPES if (n := sum(p['paper'] == x and p['where'] == w and p['type'] == t for p in P)))
            for w in ("introduction", "results", "discussion") if any(p["paper"] == x and p["where"] == w for p in P)) + ".\n")
    print("### Mean make-up of each type (share of sentence weight)\n")
    print(table(["type"] + GROUPS, [[t] + [f"{sum(p['shares'][g] for p in P if p['type'] == t) / max(1, sum(p['type'] == t for p in P)):.2f}"
                                           for g in GROUPS] for t in TYPES]))
    print("### Cross-check: an unsupervised grouping of the same paragraphs\n")
    try:
        import numpy as np
        from sklearn.cluster import AgglomerativeClustering
        from sklearn.metrics import adjusted_rand_score, silhouette_score
        X = np.array([[sum((1.0 if i == 0 else 0.5) for s in p["sentences"] for i, f in enumerate(s["fn"]) if f == code)
                       for code in FN] for p in P])
        X = X / X.sum(axis=1, keepdims=True)
        rows = []
        for k in (4, 5, 6, 7, 8):
            lab = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(X)
            rows.append([k, f"{silhouette_score(X, lab):.2f}", f"{adjusted_rand_score([p['type'] for p in P], lab):.2f}"])
        print("Ward clustering of the 16 function shares, never shown the rule or the headings.\n")
        print(table(["clusters", "silhouette", "agreement with the six types (adjusted Rand)"], rows))
    except ImportError:
        print("(scikit-learn not available; run with `uv run`.)\n")

    print("## 6. Order inside a paragraph\n")
    short = {"PRIOR": "prior", "FRAMING": "framing", "PROCEDURE": "procedure", "FINDING": "finding",
             "APPRAISAL": "appraisal", "DISPLAY": "display", "APPARATUS": "apparatus"}
    for t in TYPES:
        seqs = Counter()
        for p in P:
            if p["type"] != t:
                continue
            roles = [ROLE[s["fn"][0]] for s in p["sentences"]]
            collapsed = [r for i, r in enumerate(roles) if i == 0 or r != roles[i - 1]]
            seqs[" → ".join(short[r] for r in collapsed)] += 1
        n = sum(seqs.values())
        print(f"**{t}** ({n}): " + "; ".join(f"{k} ({v})" for k, v in seqs.most_common(4)) + f"; {len(seqs)} distinct orders.\n")
    reports = [p for p in P if p["type"] == "REPORT"]
    print("Separate pieces of work in a REPORT paragraph (runs of result sentences that follow a method, aim or "
          "background sentence): " + ", ".join(f"{k} run(s): {v}" for k, v in sorted(Counter(p["cycles"] for p in reports).items()))
          + ". By paper, mean runs per REPORT: " + ", ".join(
              f"{x} {sum(p['cycles'] for p in reports if p['paper'] == x) / max(1, sum(p['paper'] == x for p in reports)):.1f}"
              for x in papers) + ".\n")
    order = {"FRAMING": 0, "PRIOR": 0, "PROCEDURE": 1, "FINDING": 2, "APPRAISAL": 3}
    canon = 0
    for p in reports:
        seq = [order[ROLE[s["fn"][0]]] for s in p["sentences"] if ROLE[s["fn"][0]] in order]
        canon += seq == sorted(seq)
    print(f"{canon} of {len(reports)} REPORT paragraphs run once through setup → procedure → finding → appraisal "
          "with no step back; the rest loop.\n")
    trans = Counter()
    for p in P:
        roles = [ROLE[s["fn"][0]] for s in p["sentences"]]
        trans.update(zip(roles, roles[1:]))
    R = ["PRIOR", "FRAMING", "PROCEDURE", "FINDING", "APPRAISAL", "DISPLAY", "APPARATUS"]
    print("Next-sentence role, as a share of each row:\n")
    print(table(["from \\ to"] + R + ["n"],
                [[a] + [pct(trans[(a, b)], sum(trans[(a, c)] for c in R)) for b in R] + [sum(trans[(a, c)] for c in R)] for a in R]))

    print("## 7. How sentences connect inside a paragraph\n")
    linked = [s for s in S if s["n"] > 1]
    rels = ["NEXT", "ELABORATES", "RESPONDS_TO", "RESULT_OF", "CONCLUDES", "EVIDENCE_FOR", "CONTRASTS", "RESTATES", "NONE"]
    print(table(["relation"] + TYPES + ["all", "share"],
                [[r] + [sum(s["rel"] == r and s["ptype"] == t for s in linked) for t in TYPES]
                 + [sum(s["rel"] == r for s in linked), pct(sum(s["rel"] == r for s in linked), len(linked))] for r in rels]))
    ev = sum(s["rel"] in EVIDENTIAL for s in linked)
    connected = sum(s["rel"] != "NONE" for s in linked)
    print(f"Of {connected} sentences tied to an earlier one, {ev} ({pct(ev, connected)}) are tied by evidence or "
          f"inference (`EVIDENCE_FOR`, `CONCLUDES`). Outside PROCEDURE, DISPLAY and APPARATUS paragraphs: "
          + (lambda xs: f"{sum(s['rel'] in EVIDENTIAL for s in xs)} of {sum(s['rel'] != 'NONE' for s in xs)} "
             f"({pct(sum(s['rel'] in EVIDENTIAL for s in xs), sum(s['rel'] != 'NONE' for s in xs))})")(
              [s for s in linked if s["ptype"] in ("PREMISE", "REPORT", "APPRAISAL")]) + ".\n")
    by_sid = {(s["pid"], s["n"]): s for s in S}
    what = Counter()
    for s in linked:
        for t in s["to"]:
            what[(s["rel"], by_sid[(s["pid"], t)]["fn"][0], s["fn"][0])] += 1
    print("What each relation joins (earlier sentence → this sentence), most frequent:\n")
    print(table(["relation", "pairs (count)"],
                [[r, "; ".join(f"{a} → {b} ({n})" for (rel, a, b), n in what.most_common() if rel == r)[:260]]
                 for r in rels if r != "NONE"]))

    arguing = ("PREMISE", "REPORT", "APPRAISAL")

    def home(rel: str, earlier: str, this: str) -> str:
        """Where DAPPER can hold the tie today, if one account held exactly the sentences tied together."""
        if rel == "RESULT_OF":
            return "Claim.was_generated_by (result to its Activity)"
        if rel in EVIDENTIAL:
            return "EvidenceItem (grounds to conclusion)"
        if rel == "RESPONDS_TO" and earlier in ("GAP", "AIM", "HYPOTHESIS"):
            return "ScientificAccount.framing (work to the question it takes up)"
        if rel == "NEXT":
            return "order only (sequence or list)"
        if rel == "RESPONDS_TO":
            return "none: one statement prompts the next step"
        return "none: " + {"ELABORATES": "detail, example or specification", "CONTRASTS": "contrast or concession",
                           "RESTATES": "restatement"}[rel]
    homes = Counter()
    for s in linked:
        if s["ptype"] in arguing and s["rel"] != "NONE":
            earlier = by_sid[(s["pid"], s["to"][0])]["fn"][0]
            homes[home(s["rel"], earlier, s["fn"][0])] += 1
    total = sum(homes.values())
    print("Ties in PREMISE, REPORT and APPRAISAL paragraphs, by where DAPPER could hold them:\n")
    print(table(["home", "ties", "share"], [[k, v, pct(v, total)] for k, v in homes.most_common()]))
    n_arg = sum(s["ptype"] in arguing for s in S)
    print(f"Arguing paragraphs (PREMISE, REPORT, APPRAISAL): {sum(p['type'] in arguing for p in P)} of {len(P)} paragraphs "
          f"({pct(sum(p['type'] in arguing for p in P), len(P))}) and {n_arg} of {len(S)} sentences ({pct(n_arg, len(S))}). "
          f"Describing paragraphs (PROCEDURE, DISPLAY, APPARATUS): {sum(p['type'] not in arguing for p in P)} paragraphs, "
          f"{len(S) - n_arg} sentences; {pct(sum(s['rel'] in ('NEXT', 'ELABORATES') for s in linked if s['ptype'] not in arguing), sum(s['rel'] != 'NONE' for s in linked if s['ptype'] not in arguing))} "
          "of their ties are `NEXT` or `ELABORATES`.\n")

    print("## 8. How paragraphs connect\n")
    print(table(["leans on another paragraph"] + TYPES + ["all"],
                [[x] + [sum(s["xpar"] == x and s["ptype"] == t for s in S) for t in TYPES] + [sum(s["xpar"] == x for s in S)]
                 for x in ("USES", "RESTATES", "NONE")]))
    print(table(["placed in", "sentences", "restating another part of the paper"],
                [[w, sum(where_of[s["pid"]] == w for s in S),
                  pct(sum(where_of[s["pid"]] == w and s["xpar"] == "RESTATES" for s in S), sum(where_of[s["pid"]] == w for s in S))]
                 for w in wheres]))
    # mechanical links from the paper's own markup
    rows = []
    for t in TYPES:
        ps = [p for p in P if p["type"] == t]
        k = lambda kinds: sum(any(x["kind"] in kinds for s in p["sentences"] for x in s["pointers"]) for p in ps)
        rows.append([t, len(ps), k({"FIGURE", "TABLE"}), k({"SECTION"}), k({"SUPPLEMENT"}), k({"REFERENCE"})])
    restating = [p for p in P if sum(s_["xpar"] == "RESTATES" for s_ in p["sentences"]) * 2 >= p["n_sentences"]]
    print(f"{len(restating)} paragraphs are at least half restatement: by place, "
          + ", ".join(f"{w} {n}" for w in wheres if (n := sum(p['where'] == w for p in restating)))
          + "; by type, " + ", ".join(f"{t} {n}" for t in TYPES if (n := sum(p['type'] == t for p in restating))) + ".\n")
    legend = {(p["paper"], p["item"]): p for p in P if p.get("item")}
    edges = set()
    for p in P:
        for s_ in p["sentences"]:
            for x in s_["pointers"]:
                target = legend.get((p["paper"], x.get("target")))
                if target and target["pid"] != p["pid"]:
                    edges.add((p["pid"], target["pid"]))
    by_pid = {p["pid"]: p for p in P}
    into = Counter(b for _, b in edges)
    out_types = Counter(by_pid[a]["type"] for a, _ in edges)
    print(f"From the markup alone: {len(edges)} links from a paragraph to the legend of a figure or table it points "
          f"at; by the type of the paragraph that points: " + ", ".join(f"{t} {out_types[t]}" for t in TYPES if out_types[t]) + ". "
          f"{sum(1 for p in legend.values() if p['pid'] in into)} of {len(legend)} legends are pointed at, by a median of "
          f"{sorted(into.values())[len(into) // 2] if into else 0} paragraphs each (most: {max(into.values()) if into else 0}). "
          f"REPORT paragraphs that point at one or more legends: {sum(1 for p in P if p['type'] == 'REPORT' and any(a == p['pid'] for a, _ in edges))} "
          f"of {sum(p['type'] == 'REPORT' for p in P)}.\n")
    print("Paragraphs with at least one pointer of each kind in the paper's markup:\n")
    print(table(["type", "paragraphs", "to a figure or table", "to a section", "to the supplement", "to a reference"], rows))

    print("## 9. What the round-2 encodings made of each kind of sentence\n")
    made = defaultdict(lambda: Counter())
    acct_rows = defaultdict(lambda: Counter())
    n_encoded = Counter()
    strength_pairs = []
    multi = defaultdict(lambda: [0, 0])
    for x, run in ENCODINGS.items():
        doc = yaml.load((RUNS / run / "output" / "minted.yaml").open(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        cls = {r["id"]: (group, r) for group, rows_ in doc.items() if isinstance(rows_, list)
               for r in rows_ if isinstance(r, dict) and "id" in r}
        accounts = {a["id"]: a for a in doc["scientific_accounts"]}
        id_map = json.loads((RUNS / run / "output" / "id_map.json").read_text())
        # the paper's authoring, fetch and encoding activities: not pieces of the paper's own work
        fixed = {minted for draft, minted in id_map.items() if draft.startswith("urn:paper:activity-")}
        for para in doc["paragraphs"]:
            unit = str(para.get("location", "")).split(":")[0]
            p = next((q for q in P if q["pid"] == f"{x}/{unit}"), None)
            if p is None or para["text"] != p["text"]:
                continue
            n_encoded[p["type"]] += 1
            account = accounts[para["scientific_account"]]
            anchored = {c["target_id"] for c in para.get("citations") or []}
            framing = account.get("framing") or []
            own = [f for f in framing if f in anchored]
            acct_rows[p["type"]]["accounts"] += 1
            acct_rows[p["type"]]["framing worded in this paragraph"] += bool(own)
            acct_rows[p["type"]]["framing only borrowed"] += bool(framing) and not own
            acct_rows[p["type"]]["accounts with two or more framings"] += len(framing) > 1
            claims = [cls[c][1] for c in account.get("component_claims") or [] if c in cls]
            acct_rows[p["type"]]["claims"] += len(claims)
            acct_rows[p["type"]]["claims anchored here"] += sum(c["id"] in anchored for c in claims)
            # Activities behind the Claims anchored inside sentences labelled RESULT, the paper's own bookkeeping
            # activities left out: how many separate pieces of work the encoder itself named for this paragraph.
            by_id = {c["id"]: c for c in claims}
            acts = set()
            for s_ in p["sentences"]:
                if s_["fn"][0] != "RESULT":
                    continue
                for c in para.get("citations") or []:
                    if c["start"] < s_["end"] and c["end"] > s_["start"] and c["target_id"] in by_id:
                        acts.add(by_id[c["target_id"]].get("was_generated_by"))
            acts -= fixed | {None}
            acct_rows[p["type"]]["distinct activities behind its result sentences"] += len(acts)
            acct_rows[p["type"]]["accounts whose result sentences come from two or more activities"] += len(acts) > 1
            if p["type"] == "REPORT":
                multi[x][0] += len(acts) > 1
                multi[x][1] += 1
            acct_rows[p["type"]]["result runs (section 6)"] += p["cycles"]
            acct_rows[p["type"]]["with conclusion_claims"] += bool(account.get("conclusion_claims"))
            acct_rows[p["type"]]["with describes"] += bool(para.get("describes"))
            for s in p["sentences"]:
                f = s["fn"][0]
                made[f]["sentences"] += 1
                hits = [c for c in para.get("citations") or [] if c["start"] < s["end"] and c["end"] > s["start"]]
                kinds = Counter()
                for c in hits:
                    group, rec = cls.get(c["target_id"], ("?", {}))
                    if group == "claims":
                        prop = cls.get(rec.get("proposition"), ("?", {}))[1]
                        kinds["claim:" + str(prop.get("proposition_kind", "unset"))] += 1
                        kinds["score"] += bool(rec.get("has_score") or rec.get("score") or rec.get("scores"))
                        kinds["evidence"] += bool(rec.get("has_evidence"))
                        if s["strength"] != "-" and rec.get("assertion_strength"):
                            strength_pairs.append((s["strength"], rec["assertion_strength"][:2]))
                    else:
                        kinds[group] += 1
                made[f]["anchored to a record"] += bool(hits)
                for k in ("claim:RESULT", "claim:BIOLOGICAL_INTERPRETATION", "claim:METHOD", "claim:unset", "claim:UNSPECIFIED"):
                    made[f][k] += bool(kinds[k])
                made[f]["framing record"] += bool(kinds["questions"] or kinds["knowledge_gaps"] or kinds["hypotheses"])
                made[f]["with a score"] += bool(kinds["score"])
                made[f]["with evidence"] += bool(kinds["evidence"])
    cols = ["anchored to a record", "claim:RESULT", "claim:BIOLOGICAL_INTERPRETATION", "claim:METHOD", "claim:unset",
            "framing record", "with a score", "with evidence"]
    print("Sentences of the units encoded in round 2 (ETS2 25 units, AlphaFold 22, OpenSAFELY 15), and what the "
          "encoder anchored to a span inside each. A sentence can count in several columns.\n")
    print(table(["function", "sentences"] + [c.replace("claim:", "claim of kind ") for c in cols],
                [[f, made[f]["sentences"]] + [pct(made[f][c], made[f]["sentences"]) for c in cols] for f in FN if made[f]["sentences"]]))
    keys = ["accounts", "framing worded in this paragraph", "framing only borrowed", "accounts with two or more framings",
            "with conclusion_claims", "with describes",
            "claims", "claims anchored here", "distinct activities behind its result sentences",
            "accounts whose result sentences come from two or more activities", "result runs (section 6)"]
    print("The account each encoded paragraph was given, by paragraph type (round 2 required a framing):\n")
    print(table(["paragraph type"] + keys, [[t] + [acct_rows[t][k] for k in keys] for t in TYPES if acct_rows[t]["accounts"]]))
    print("REPORT accounts whose result sentences come from two or more activities, by paper: "
          + ", ".join(f"{x} {a} of {b}" for x, (a, b) in multi.items()) + ". REPORT paragraphs with two or more result runs "
          "(section 6), by paper, all paragraphs: "
          + ", ".join(f"{x} {sum(p['paper'] == x and p['type'] == 'REPORT' and p['cycles'] > 1 for p in P)} of "
                      f"{sum(p['paper'] == x and p['type'] == 'REPORT' for p in P)}" for x in papers) + ".\n")
    if strength_pairs:
        norm = {"A": "AS", "S": "SU", "P": "SP"}
        same = sum(norm[a] == b for a, b in strength_pairs)
        print(f"Labelled strength against the encoder's `assertion_strength` on the same sentence: same for {same} of "
              f"{len(strength_pairs)} anchored claims.\n")
    # checklist-2 review scores by paragraph type
    rows = []
    by_type = defaultdict(list)
    for x, run in ENCODINGS.items():
        path = RUNS / run / "review-c2" / "scores.json"
        if path.exists():
            for u in json.loads(path.read_text())["units"]:
                p = next((q for q in P if q["pid"] == f"{x}/{u['unit']}"), None)
                if p and u.get("status") == "encoded":
                    by_type[p["type"]].append(u)
    mean = lambda xs: f"{sum(xs) / len(xs):.2f}" if xs else "–"
    for t in TYPES:
        us = by_type[t]
        if us:
            rows.append([t, len(us), mean([u["recall_any"] for u in us]), mean([u["recall_typed"] for u in us])]
                        + [mean([u[d] for u in us if u.get(d) is not None]) for d in "SEQAR"])
    print("Reviewed units of round 2 (checklist 2), grouped by paragraph type:\n")
    print(table(["paragraph type", "units", "recall", "typed recall", "S", "E", "Q", "A", "R"], rows))

    with (HERE / "paragraph-types.jsonl").open("w") as fh:
        for p in P:
            fh.write(json.dumps({
                "pid": p["pid"], "paper": p["paper"], "kind": p["kind"], "section": p["section"], "placed_in": p["where"],
                "type": p["type"], "shares": {g: round(v, 3) for g, v in p["shares"].items()},
                "functions": [s["fn"][0] for s in p["sentences"]], "result_runs": p["cycles"],
                "restating_share": round(sum(s["xpar"] == "RESTATES" for s in p["sentences"]) / p["n_sentences"], 3),
                "gist": p["gist"]}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
