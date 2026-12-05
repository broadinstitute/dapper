#!/usr/bin/env python3
"""Score one review of a structured-procedure encoding against the frozen rubric (README.md).

    python3 experiments/paper-encoding/procedures/score_review.py <review.json> [more reviews...]
"""
from __future__ import annotations

import json
import sys
from collections import Counter

KINDS = ("action", "participant", "role", "amount", "setting", "dependency", "source", "purpose", "other")
VERDICTS = ("typed", "label", "missing", "wrong")


def score(path: str) -> dict:
    review = json.load(open(path))
    items = review["items"]
    bad = [i for i in items if i.get("kind") not in KINDS or i.get("verdict") not in VERDICTS or not str(i.get("quote", "")).strip()]
    if bad:
        sys.exit(f"{path}: {len(bad)} item(s) with an unknown kind or verdict or no quote, first: {bad[0]}")
    v = Counter(i["verdict"] for i in items)
    core = [i for i in items if i["kind"] not in ("purpose", "other")]
    vc = Counter(i["verdict"] for i in core)
    by_kind = {k: dict(Counter(i["verdict"] for i in items if i["kind"] == k)) for k in KINDS if any(i["kind"] == k for i in items)}
    share = lambda a, b: round(a / b, 3) if b else None
    return {"workspace": review.get("workspace"), "items": len(items), **{x: v[x] for x in VERDICTS},
            "typed_share": share(v["typed"], len(items)),
            "typed_share_without_purpose_and_other": share(vc["typed"], len(core)),
            "wrong_share": share(v["wrong"], v["typed"] + v["wrong"]),
            "label_share": share(v["label"], len(items)), "missing_share": share(v["missing"], len(items)),
            "by_kind": by_kind, "commission": dict(Counter(c.get("severity", "minor") for c in review.get("commission") or [])),
            "does_not_fit": review.get("does_not_fit") or []}


if __name__ == "__main__":
    out = [score(p) for p in sys.argv[1:]]
    print(json.dumps(out if len(out) > 1 else out[0], indent=1, ensure_ascii=False))
