"""The knowledge-gap review's scorer (skills/review-gap-accounts/scripts/score_gap_review.py)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from conftest import REPO_ROOT

SKILL = REPO_ROOT / "skills" / "review-gap-accounts"
SCORE = SKILL / "scripts" / "score_gap_review.py"


def run(tmp_path: Path, review: dict) -> subprocess.CompletedProcess:
    (tmp_path / "review").mkdir(exist_ok=True)
    (tmp_path / "review" / "review.json").write_text(json.dumps(review))
    return subprocess.run([sys.executable, str(SCORE), "--workspace", str(tmp_path)], capture_output=True, text=True)


def template() -> dict:
    return json.loads((SKILL / "assets" / "review.template.json").read_text())


def test_the_template_is_a_valid_review_and_is_scored(tmp_path):
    r = run(tmp_path, template())
    assert r.returncode == 0, r.stderr
    scores = json.loads((tmp_path / "review" / "scores.json").read_text())
    assert scores["sections"] == {"gap_recall": 100.0, "gap_quality": 90.0, "accounts": 90.0, "paper": 87.5}
    assert scores["overall"] == 91.9
    assert scores["faults"]["by_severity"] == {"critical": 0, "major": 1, "minor": 0}
    assert "gap recall" in (tmp_path / "review" / "scorecard.txt").read_text()


def test_a_criterion_that_does_not_apply_is_left_out_of_the_mean(tmp_path):
    review = template()
    review["gaps"][0]["criteria"]["A5"] = "na"
    assert run(tmp_path, review).returncode == 0
    scores = json.loads((tmp_path / "review" / "scores.json").read_text())
    assert scores["criteria"]["A5"] is None and scores["sections"]["accounts"] == 88.9


def test_a_low_score_without_a_note_and_a_fault_without_a_quote_are_refused(tmp_path):
    review = template()
    del review["gaps"][0]["notes"]["A3"]
    review["faults"][0]["quote"] = ""
    review["reviewer_gaps"][0].update(match=1, note="")
    r = run(tmp_path, review)
    assert r.returncode == 1
    for told in ("A3 is 1 with no note", "faults[0]: no quote", "match is 1 with no note"):
        assert told in r.stderr, r.stderr


def test_a_fault_laid_to_the_instructions_says_which(tmp_path):
    review = template()
    review["faults"][0].update(cause="instructions", instruction="")
    r = run(tmp_path, review)
    assert r.returncode == 1 and "quote the line or say what is missing" in r.stderr
