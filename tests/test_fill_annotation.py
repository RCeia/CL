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


def test_precision_and_recall_are_separate_checks():
    report = extraction_report({"agreed": 180, "adjudicated": 20})
    text, done = fill.precision_text(report)
    assert done
    assert "\\cite{cohen1960kappa} 0.71 between us" in text and "the judge agrees with our labels on 85\\%" in text
    assert "precision" not in text and "ECE" not in text  # our labels are used only to check the judge
    _, done = fill.precision_text(extraction_report({"agreed": 150, "single": 50}))
    assert not done  # one annotator only: no kappa for those rows, so the value stays red
    assert fill.precision_text(extraction_report({"missing": 200}, annotated=0)) is None

    text, done = fill.recall_text(report, {"items": 450, "exact": 0.72}, cite=False)
    assert done and "recall 0.48 for facts at $\\geq$3/5" in text and "$\\kappa$ 0.65 between us on the values" in text
    assert "exactly our values in 72\\% of the 450 cells" in text and "\\cite" not in text
    no_recall = dict(report, recall={"annotated_cells": 0})
    assert fill.recall_text(no_recall, None, cite=True) is None


def test_audit_text_reports_only_the_judge_check():
    text, done = fill.audit_text(audit_report({"agreed": 187}))
    assert done and "$\\kappa$ 0.80 between us" in text and "the judge agrees with us on" in text
    assert "F1" not in text and "order of the systems" not in text  # our labels are used only to check the judge
    _, done = fill.audit_text(audit_report({"agreed": 180, "disagreement": 7}))
    assert not done


def test_tex_says_only_what_was_done(tmp_path, monkeypatch):
    monkeypatch.setattr(fill, "OUT", tmp_path / "human_values.tex")
    # precision labelled but incomplete, recall not started, audit complete
    judge = fill.judge_summary(extraction_report({"agreed": 100}), None, audit_report({"agreed": 187}),
                               {"precision": False, "audit": True})
    tex = "\n".join(fill.write_tex(("precision 0.62", False), None, ("$\\kappa$ 0.80", True), 150, judge))
    assert "\\renewcommand{\\HumanPrecision}{\\pending{precision 0.62}}" in tex
    assert "\\renewcommand{\\ReliabilitySource}{\\pending{our labels on 150 facts}}" in tex
    assert fill.NOT_RECALL in tex and "\\HumanRecall}" not in tex
    assert "\\renewcommand{\\HumanAudit}{$\\kappa$ 0.80}" in tex
    assert "\\pending{on the samples we labelled ourselves, the judge agrees with us on 85\\% of the extracted facts " \
           "and 90\\% of the audit pairs}" in tex
    # nothing labelled: no file content beyond the header, so the report keeps its 'not finished' sentences
    assert fill.judge_summary(extraction_report({"missing": 200}, annotated=0), None, {"claude_vs_team": {"items": 0}}, {}) is None
    assert fill.plain("$\\kappa$ 0.80, 85\\%, $\\geq$3/5") == "κ 0.80, 85%, ≥3/5"


def test_a_labelled_subset_counts_as_done_and_says_its_size():
    assert fill.complete({"missing": 140, "agreed": 50, "adjudicated": 10})
    assert not fill.complete({"missing": 140, "agreed": 50, "disagreement": 10})
    assert not fill.complete({"missing": 200})
    assert "without seeing the other's labels, 60 of the extracted facts (of the 200 planned; 12 per agreement level)" in fill.precision_sentence(60)
    assert "a sample of 200" in fill.precision_sentence(200)
