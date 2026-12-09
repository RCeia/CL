"""report/fill_annotation.py: the text that replaces the report's red placeholders once the sheets are labelled."""
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("fill_annotation", Path(__file__).resolve().parents[1] / "report" / "fill_annotation.py")
fill = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fill)


def extraction_report(status: dict[str, int], annotated: int = 200) -> dict:
    return {
        "precision": {"annotated_items": annotated, "precision_weighted": 0.6234, "ece": 0.2051, "label_status": status,
                      "agreement": {"kappa": 0.7111}},
        "recall": {"annotated_cells": 450, "label_status": {"agreed": 450},
                   "by_min_confidence": [{"min_confidence": 0.2, "recall": 0.7}, {"min_confidence": 0.6, "recall": 0.4812}],
                   "agreement_per_value": {"kappa": 0.65}},
        "claude_vs_humans": {"items": 200, "accuracy_of_claude": 0.85, "kappa": 0.6},
    }


def audit_report(status: dict[str, int], team_s3: float = 0.7) -> dict:
    return {
        "rows": 187, "label_status": status,
        "annotators": {"kappa": 0.8}, "claude_vs_team": {"items": 187, "observed_agreement": 0.9, "kappa": 0.75},
        "questions_checked": 30, "questions_exact": 24,
        "systems": {"S3_enriched_mixed": {"f1_claude_gold": 0.68, "f1_team_gold": team_s3},
                    "S1_enriched_mixed": {"f1_claude_gold": 0.36, "f1_team_gold": 0.40},
                    "S1_base_mixed": {"f1_claude_gold": 0.9, "f1_team_gold": 0.0},
                    "B1_none_mixed": {"f1_claude_gold": 0.34, "f1_team_gold": 0.30}},
    }


def test_extraction_values_and_completeness():
    text, done = fill.extraction_text(extraction_report({"agreed": 180, "adjudicated": 20}))
    assert done
    assert "precision 0.62" in text and "recall 0.48 at $\\geq$3/5" in text and "ECE 0.21" in text
    assert "$\\kappa$ 0.71 on the facts and 0.65 on the overview values" in text and "85\\%" in text
    _, done = fill.extraction_text(extraction_report({"agreed": 150, "single": 50}))
    assert not done  # one annotator only: no kappa for those rows, so the value stays red
    assert fill.extraction_text(extraction_report({"missing": 200}, annotated=0)) is None


def test_audit_text_reports_system_order():
    text, done = fill.audit_text(audit_report({"agreed": 187}))
    assert done and "$\\kappa$ 0.80 between annotators" in text and "24 of 30 questions" in text
    assert "S3 scores 70.0\\% F1 under the team's gold against 68.0\\%" in text
    assert text.endswith("the order of the systems does not change")  # base-graph runs are left out of the order
    text, _ = fill.audit_text(audit_report({"agreed": 187}, team_s3=0.2))
    assert text.endswith("becomes S1, B1, S3")
    _, done = fill.audit_text(audit_report({"agreed": 180, "disagreement": 7}))
    assert not done


def test_tex_marks_incomplete_values_red(tmp_path, monkeypatch):
    monkeypatch.setattr(fill, "OUT", tmp_path / "human_values.tex")
    lines = fill.write_tex(("precision 0.62", False), ("$\\kappa$ 0.80", True), 150)
    tex = "\n".join(lines)
    assert "\\renewcommand{\\HumanExtraction}{\\pending{precision 0.62}}" in tex
    assert "\\renewcommand{\\ReliabilitySource}{\\pending{team annotation of 150 facts}}" in tex
    assert "\\renewcommand{\\HumanAudit}{$\\kappa$ 0.80}" in tex
    assert fill.plain("$\\kappa$ 0.80, 85\\%, $\\geq$3/5") == "κ 0.80, 85%, ≥3/5"
