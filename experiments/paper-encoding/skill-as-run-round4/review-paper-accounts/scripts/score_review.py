#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Validate a faithfulness review and turn its entries into scores.

    uv run score_review.py --workspace runs/ets2                 # reads review/review.json
    uv run score_review.py --workspace runs/ets2 --review review-b/review.json --compare review/review.json

Writes `scores.json` beside the review and prints a scorecard. The reviewer supplies itemised
entries (content items, commission entries, criterion scores); every number here is computed, so
two reviews of one encoding, or reviews of two encodings, are compared on the same arithmetic.

Scores:
  recall_any     (typed + text + 0.5 * partial) / content items: what a reader can recover
  recall_typed   typed / content items: what a program can use
  commission     entries by severity, per unit and in total (systematic problems counted once per unit they touch)
  S E Q A R      each criterion is 2, 1, 0 or "na"; a dimension is 4 * mean(applicable) / 2, so 0 to 4
  C B            the same, for the whole paper

Declined units enter the "all units in scope" totals with the recall their items earned (usually 0)
and no dimension scores. The "encoded units" totals leave them out.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ITEM_TYPES = ("framing", "assertion", "method", "qualifier", "quantity", "pointer", "link")
CARRIED = ("typed", "text", "partial", "missing")
COMMISSION_TYPES = ("stronger", "weaker", "scope", "number", "identifier", "attribution", "link", "invented",
                    "misfiled")
SEVERITIES = ("critical", "major", "minor")
CAUSES = ("encoder", "schema", "convention")
# Why an item is not in a typed place. `tooling`: the schema has the place but the checker or linter refuses it.
ITEM_CAUSES = ("encoder", "schema", "tooling", "convention")
UNIT_CRITERIA = {
    "S": ("S1", "S2", "S3", "S4", "S5", "S6"),
    "E": ("E1", "E2", "E3", "E4", "E5", "E6"),
    "Q": ("Q1", "Q2", "Q3", "Q4", "Q5"),
    "A": ("A1", "A2", "A3", "A4"),
    "R": ("R1", "R2", "R3", "R4", "R5", "R6"),
}
PAPER_CRITERIA = {"C": ("C1", "C2", "C3", "C4"), "B": ("B1", "B2", "B3", "B4")}
WEIGHT = {"typed": 1.0, "text": 1.0, "partial": 0.5, "missing": 0.0}


def validate(review: dict, scope: list[str] | None) -> list[str]:
    problems: list[str] = []
    units = review.get("units")
    if not isinstance(units, list) or not units:
        return ["`units` must be a non-empty list"]
    seen = set()
    for u in units:
        uid = u.get("unit", "?")
        if uid in seen:
            problems.append(f"{uid}: reviewed twice")
        seen.add(uid)
        status = u.get("status")
        if status not in ("encoded", "declined"):
            problems.append(f"{uid}: status must be encoded or declined")
        items = u.get("items") or []
        if not items:
            problems.append(f"{uid}: no content items; enumerate what the unit says, for declined units too")
        for item in items:
            where = f"{uid} item {item.get('n')}"
            if item.get("type") not in ITEM_TYPES:
                problems.append(f"{where}: type must be one of {', '.join(ITEM_TYPES)}")
            if item.get("carried") not in CARRIED:
                problems.append(f"{where}: carried must be one of {', '.join(CARRIED)}")
            if not (item.get("text") or "").strip():
                problems.append(f"{where}: quote or paraphrase the unit in `text`")
            if item.get("carried") in ("typed", "text", "partial") and not (item.get("by") or "").strip():
                problems.append(f"{where}: name the record and field that carries it in `by`")
            if item.get("carried") in ("text", "partial", "missing"):
                place = (item.get("typed_place") or "").strip()
                if not place:
                    problems.append(f"{where}: give `typed_place` (the Class.field that could hold it, or none)")
                elif place == "none" and not (item.get("checked") or "").strip():
                    problems.append(f"{where}: typed_place is none; say what you checked in the schema in `checked`")
            if item.get("carried") in ("partial", "missing") and not (item.get("lost") or "").strip():
                problems.append(f"{where}: say what was lost in `lost`")
            if item.get("carried") in ("text", "partial", "missing") and str(review.get("checklist_version")) != "1":
                if item.get("cause") not in ITEM_CAUSES:
                    problems.append(f"{where}: give `cause`: {', '.join(ITEM_CAUSES)}")
                elif (item["cause"] == "schema") != ((item.get("typed_place") or "").strip() == "none"):
                    problems.append(f"{where}: cause is schema exactly when typed_place is none")
        for i, c in enumerate(u.get("commission") or [], 1):
            problems += commission_problems(c, f"{uid} commission {i}")
        criteria = u.get("criteria") or {}
        if status == "encoded":
            for dim, names in UNIT_CRITERIA.items():
                for name in names:
                    value = criteria.get(name)
                    if name == "E6" and str(review.get("checklist_version")) == "1":
                        continue  # checklist 1 judged the figure pointer inside E1
                    if name == "S6" and str(review.get("checklist_version")) in ("1", "2", "3"):
                        continue  # the account kind is judged from checklist 4
                    if value not in (0, 1, 2, "na"):
                        problems.append(f"{uid}: criterion {name} must be 0, 1, 2 or \"na\"")
                    elif value in (0, 1) and not ((u.get("notes") or {}).get(name) or "").strip():
                        problems.append(f"{uid}: criterion {name} is below 2; give a one-line note in `notes`")
        else:
            decline = u.get("decline") or {}
            if decline.get("account_warranted") not in ("yes", "no"):
                problems.append(f"{uid}: decline.account_warranted must be yes or no")
            if decline.get("content_has_place") not in ("yes", "no"):
                problems.append(f"{uid}: decline.content_has_place must be yes or no")
    if scope is not None:
        for uid in scope:
            if uid not in seen:
                problems.append(f"{uid}: in scope but not reviewed")
    for i, s in enumerate(review.get("systematic") or [], 1):
        problems += commission_problems(s, f"systematic {i}", systematic=True)
        if not s.get("units"):
            problems.append(f"systematic {i}: list the units it touches")
    paper = review.get("paper_level") or {}
    for names in PAPER_CRITERIA.values():
        for name in names:
            value = (paper.get("criteria") or {}).get(name)
            if value not in (0, 1, 2, "na"):
                problems.append(f"paper_level: criterion {name} must be 0, 1, 2 or \"na\"")
            elif value in (0, 1) and not ((paper.get("notes") or {}).get(name) or "").strip():
                problems.append(f"paper_level: criterion {name} is below 2; give a note")
    return problems


def commission_problems(c: dict, where: str, systematic: bool = False) -> list[str]:
    problems = []
    if c.get("type") not in COMMISSION_TYPES:
        problems.append(f"{where}: type must be one of {', '.join(COMMISSION_TYPES)}")
    if c.get("severity") not in SEVERITIES:
        problems.append(f"{where}: severity must be critical, major or minor")
    if c.get("cause") not in CAUSES:
        problems.append(f"{where}: cause must be encoder, schema or convention")
    if not systematic and not (c.get("record") or "").strip():
        problems.append(f"{where}: name the record")
    for field in ("unit_says", "record_says"):
        if not (c.get(field) or "").strip():
            problems.append(f"{where}: `{field}` must quote the {'unit' if field == 'unit_says' else 'record'} "
                            "(for content the unit does not contain, say so in unit_says)")
    return problems


def dimension(criteria: dict, names: tuple[str, ...]) -> float | None:
    values = [criteria.get(n) for n in names if criteria.get(n) in (0, 1, 2)]
    return round(4 * sum(values) / (2 * len(values)), 2) if values else None


def mean(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def cause_of(item: dict) -> str | None:
    if item.get("carried") == "typed":
        return None
    if item.get("cause") in ITEM_CAUSES:
        return item["cause"]
    return "schema" if (item.get("typed_place") or "").strip() == "none" else "encoder"


def score_unit(u: dict, systematic: list[dict]) -> dict:
    items = u.get("items") or []
    n = len(items)
    by_type = {}
    for t in ITEM_TYPES:
        of_type = [i for i in items if i.get("type") == t]
        if of_type:
            by_type[t] = {"items": len(of_type),
                          **{c: sum(1 for i in of_type if i.get("carried") == c) for c in CARRIED}}
    commission = {s: sum(1 for c in u.get("commission") or [] if c.get("severity") == s) for s in SEVERITIES}
    for s in systematic:
        if u.get("unit") in (s.get("units") or []) and s.get("severity") in commission:
            commission[s["severity"]] += 1
    out = {
        "unit": u.get("unit"), "kind": u.get("kind"), "status": u.get("status"), "items": n,
        "recall_any": round(sum(WEIGHT[i.get("carried", "missing")] for i in items) / n, 3) if n else None,
        "recall_typed": round(sum(1 for i in items if i.get("carried") == "typed") / n, 3) if n else None,
        "by_type": by_type, "commission": commission,
        "untyped_by_cause": {c: sum(1 for i in items if cause_of(i) == c) for c in ITEM_CAUSES},
    }
    out["schema_gap_items"] = out["untyped_by_cause"]["schema"]
    out["encoder_miss_items"] = out["untyped_by_cause"]["encoder"]
    if u.get("status") == "encoded":
        for dim, names in UNIT_CRITERIA.items():
            out[dim] = dimension(u.get("criteria") or {}, names)
        dims = [out[d] for d in UNIT_CRITERIA]
        out["overall"] = mean(dims)
    return out


def aggregate(units: list[dict]) -> dict:
    """Totals over a set of scored units. Recall is pooled over items, not averaged over units."""
    if not units:
        return {}
    items = sum(u["items"] for u in units)
    any_sum = sum((u["recall_any"] or 0) * u["items"] for u in units)
    typed_sum = sum((u["recall_typed"] or 0) * u["items"] for u in units)
    out = {"units": len(units), "items": items,
           "recall_any": round(any_sum / items, 3) if items else None,
           "recall_typed": round(typed_sum / items, 3) if items else None,
           "commission": {s: sum(u["commission"][s] for u in units) for s in SEVERITIES},
           "schema_gap_items": sum(u["schema_gap_items"] for u in units),
           "encoder_miss_items": sum(u["encoder_miss_items"] for u in units),
           "untyped_by_cause": {c: sum(u["untyped_by_cause"][c] for u in units) for c in ITEM_CAUSES}}
    by_type: dict[str, dict] = {}
    for u in units:
        for t, counts in u["by_type"].items():
            slot = by_type.setdefault(t, {"items": 0, **{c: 0 for c in CARRIED}})
            for k, v in counts.items():
                slot[k] += v
    for t, counts in by_type.items():
        counts["recall_any"] = round((counts["typed"] + counts["text"] + 0.5 * counts["partial"]) / counts["items"], 3)
        counts["recall_typed"] = round(counts["typed"] / counts["items"], 3)
    out["by_type"] = by_type
    for dim in list(UNIT_CRITERIA) + ["overall"]:
        out[dim] = mean([u.get(dim) for u in units if u["status"] == "encoded"])
    return out


def score(review: dict) -> dict:
    systematic = review.get("systematic") or []
    units = [score_unit(u, systematic) for u in review["units"]]
    encoded = [u for u in units if u["status"] == "encoded"]
    kinds = sorted({u["kind"] or "?" for u in units})
    paper = review.get("paper_level") or {}
    declined = [u for u in review["units"] if u.get("status") == "declined"]
    return {
        "checklist_version": review.get("checklist_version"),
        "paper": review.get("paper"),
        "all_units_in_scope": aggregate(units),
        "encoded_units": aggregate(encoded),
        "by_kind": {k: aggregate([u for u in units if (u["kind"] or "?") == k]) for k in kinds},
        "paper_level": {dim: dimension(paper.get("criteria") or {}, names) for dim, names in PAPER_CRITERIA.items()},
        "declined": {"units": len(declined),
                     "account_warranted": sum(1 for u in declined if (u.get("decline") or {}).get("account_warranted") == "yes"),
                     "content_has_place": sum(1 for u in declined if (u.get("decline") or {}).get("content_has_place") == "yes")},
        "systematic": [{k: s.get(k) for k in ("key", "type", "severity", "cause", "records")} | {"units": len(s.get("units") or [])}
                       for s in systematic],
        "schema_gaps": [{"gap": g.get("gap"), "units": len(g.get("units") or []), "items": g.get("items")}
                        for g in paper.get("schema_gaps") or []],
        "encoder_errors": [{"error": g.get("error"), "units": len(g.get("units") or []), "items": g.get("items")}
                           for g in paper.get("encoder_errors") or []],
        "convention_problems": [{"problem": g.get("problem") or g.get("convention") or g.get("error") or g.get("gap"),
                                 "units": len(g.get("units") or []), "items": g.get("items")}
                                for g in paper.get("convention_problems") or []],
        "mechanical_errors": len(review.get("mechanical_errors") or []),
        "units": units,
    }


def fmt(value) -> str:
    return "  –  " if value is None else f"{value:5.2f}"


def scorecard(s: dict) -> str:
    lines = [f"Faithfulness scorecard: {s.get('paper') or ''} (checklist {s.get('checklist_version')})", ""]
    header = f"{'':22}{'units':>6}{'items':>7}{'any':>7}{'typed':>7}   {'S':>5}{'E':>6}{'Q':>6}{'A':>6}{'R':>6}{'all':>6}   crit/major/minor"
    lines.append(header)

    def row(label: str, a: dict) -> str:
        if not a:
            return f"{label:22}{0:>6}"
        c = a["commission"]
        return (f"{label:22}{a['units']:>6}{a['items']:>7}{fmt(a['recall_any']):>7}{fmt(a['recall_typed']):>7}   "
                + "".join(f"{fmt(a.get(d)):>6}" for d in ("S", "E", "Q", "A", "R", "overall"))
                + f"   {c['critical']}/{c['major']}/{c['minor']}")

    lines.append(row("all units in scope", s["all_units_in_scope"]))
    lines.append(row("encoded units", s["encoded_units"]))
    for kind, a in s["by_kind"].items():
        lines.append(row(f"  {kind}", a))
    lines.append("")
    lines.append("recall by content type (all units in scope): any / typed")
    for t, counts in (s["all_units_in_scope"].get("by_type") or {}).items():
        lines.append(f"  {t:10}{counts['items']:>5} items  {counts['recall_any']:.2f} / {counts['recall_typed']:.2f}")
    p = s["paper_level"]
    lines.append("")
    lines.append(f"coherence across units C {fmt(p.get('C'))}    buildability B {fmt(p.get('B'))}    (0 to 4)")
    d = s["declined"]
    if d["units"]:
        lines.append(f"declined: {d['units']} unit(s); an account was warranted for {d['account_warranted']}; "
                     f"the schema has another place for the content of {d['content_has_place']}")
    a = s["all_units_in_scope"]
    by = a["untyped_by_cause"]
    lines.append(f"items not in a typed place, by cause: schema {by['schema']}, encoder {by['encoder']}, "
                 f"tooling {by['tooling']}, convention {by['convention']}")
    if s["schema_gaps"]:
        lines.append("")
        lines.append("schema gaps:")
        for g in s["schema_gaps"]:
            lines.append(f"  [{g['units']} unit(s), {g['items']} item(s)] {g['gap']}")
    if s["encoder_errors"]:
        lines.append("")
        lines.append("encoder errors:")
        for g in s["encoder_errors"]:
            lines.append(f"  [{g['units']} unit(s), {g['items']} item(s)] {g['error']}")
    if s.get("convention_problems"):
        lines.append("")
        lines.append("problems the encoder's instructions caused:")
        for g in s["convention_problems"]:
            lines.append(f"  [{g['units']} unit(s), {g['items']} item(s)] {g['problem']}")
    if s.get("mechanical_errors"):
        lines.append("")
        lines.append(f"the checker reported {s['mechanical_errors']} error(s) on this encoding (see mechanical_errors)")
    return "\n".join(lines)


def compare(a: dict, b: dict) -> str:
    """Agreement between two scored reviews of the same encoding."""
    ua = {u["unit"]: u for u in a["units"]}
    ub = {u["unit"]: u for u in b["units"]}
    shared = sorted(set(ua) & set(ub))
    lines = [f"Agreement over {len(shared)} unit(s) reviewed by both", ""]
    for key in ("recall_any", "recall_typed", "S", "E", "Q", "A", "R", "overall"):
        pairs = [(ua[u].get(key), ub[u].get(key)) for u in shared
                 if ua[u].get(key) is not None and ub[u].get(key) is not None]
        if not pairs:
            continue
        diff = sum(abs(x - y) for x, y in pairs) / len(pairs)
        lines.append(f"  {key:13} mean {sum(x for x, _ in pairs) / len(pairs):5.2f} vs "
                     f"{sum(y for _, y in pairs) / len(pairs):5.2f}   mean absolute difference {diff:.2f} "
                     f"over {len(pairs)} unit(s)")
    for sev in SEVERITIES:
        lines.append(f"  commission {sev:9} {sum(ua[u]['commission'][sev] for u in shared)} vs "
                     f"{sum(ub[u]['commission'][sev] for u in shared)}")
    lines.append(f"  items listed      {sum(ua[u]['items'] for u in shared)} vs {sum(ub[u]['items'] for u in shared)}")
    for dim in ("C", "B"):
        lines.append(f"  paper {dim}           {fmt(a['paper_level'].get(dim))} vs {fmt(b['paper_level'].get(dim))}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--review", default="review/review.json", help="review file, relative to the workspace")
    parser.add_argument("--compare", help="a second review of the same encoding, relative to the workspace")
    parser.add_argument("--units", help="comma-separated unit ids when only a sample of the scope was reviewed")
    args = parser.parse_args()
    ws = args.workspace.resolve()
    path = ws / args.review
    review = json.loads(path.read_text())
    scope_path = ws / "paper" / "scope.json"
    scope = json.loads(scope_path.read_text()) if scope_path.exists() else None
    if args.units:
        scope = [u.strip() for u in args.units.split(",") if u.strip()]
    problems = validate(review, scope)
    if problems:
        print(f"{path}: {len(problems)} problem(s); fix them and run again\n")
        for p in problems[:80]:
            print("  " + p)
        if len(problems) > 80:
            print(f"  … and {len(problems) - 80} more")
        return 1
    scores = score(review)
    (path.parent / "scores.json").write_text(json.dumps(scores, indent=2, ensure_ascii=False) + "\n")
    card = scorecard(scores)
    (path.parent / "scorecard.txt").write_text(card + "\n")
    print(card)
    if args.compare:
        other = json.loads((ws / args.compare).read_text())
        other_problems = validate(other, scope)
        if other_problems:
            print(f"\n{args.compare}: {len(other_problems)} problem(s); cannot compare")
            return 1
        print("\n" + compare(scores, score(other)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
