"""After the annotation: score the team's sheets and put the values in the report.

    .venv/Scripts/python.exe report/fill_annotation.py

1. scores data/annotation/precision_sheet.csv and recall_sheet.csv (src/p8_evaluation/extraction_metrics.py) and
   mixed_audit_sheet.csv (src/p9_questions/mixed_audit.py --score);
2. redraws the figures (report/make_figures.py), so the reliability diagram uses the team's labels;
3. writes report/human_values.tex, which final_report.tex reads in place of its red placeholders;
4. rebuilds report/final_report.pdf (report/build_pdf.py, when Tectonic is installed) and prints the page count;
5. prints the same values in plain text, for slides 5 and 13 and for report/apresentacao.md.

A value whose sheet still has rows without a label from both annotators (or a disagreement without `final`) stays red
in the PDF and is flagged here. Nothing in this script decides a label: the sheets are the team's.
"""
import sys
from datetime import date
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
OUT = HERE / "human_values.tex"
DONE = {"agreed", "adjudicated"}  # a row both annotators labelled, or that `final` settled


def num(value: float) -> str:
    return f"{value:.2f}"


def pct(value: float, digits: int = 0) -> str:
    return f"{100 * value:.{digits}f}\\%"


def complete(status: dict[str, int]) -> bool:
    return bool(status) and set(status) <= DONE


def mark(text: str, done: bool) -> str:
    return text if done else f"\\pending{{{text}}}"


def plain(text: str) -> str:
    for tex, char in (("$\\kappa$", "κ"), ("$\\geq$", "≥"), ("\\%", "%"), ("\\pending{", "{")):
        text = text.replace(tex, char)
    return text


def extraction_text(report: dict[str, Any]) -> tuple[str, bool] | None:
    precision, recall = report["precision"], report.get("recall")
    if not precision["annotated_items"]:
        return None
    parts = [f"precision {num(precision['precision_weighted'])} (each agreement level weighted by its share of all facts)"]
    if recall and recall["annotated_cells"]:
        majority = next(row for row in recall["by_min_confidence"] if row["min_confidence"] > 0.5)
        if majority["recall"] is not None:
            parts.append(f"recall {num(majority['recall'])} at $\\geq$3/5")
    parts.append(f"ECE {num(precision['ece'])}")
    kappas = []
    if precision["agreement"]["kappa"] is not None:
        kappas.append(f"{num(precision['agreement']['kappa'])} on the facts")
    if recall and recall["agreement_per_value"]["kappa"] is not None:
        kappas.append(f"{num(recall['agreement_per_value']['kappa'])} on the overview values")
    if kappas:
        parts.append("$\\kappa$ " + " and ".join(kappas))
    text = ", ".join(parts)
    claude = report.get("claude_vs_humans") or {}
    if claude.get("items"):
        text += f"; the reference annotation agrees with the team on {pct(claude['accuracy_of_claude'])} of these facts"
    done = complete(precision["label_status"]) and (recall is None or complete(recall["label_status"]))
    return text, done


def system_order(systems: dict[str, dict[str, Any]], key: str) -> list[str]:
    runs = {name.split("_")[0]: values for name, values in systems.items() if "_base_" not in name}
    return sorted(runs, key=lambda system: -runs[system][key])


def audit_text(report: dict[str, Any]) -> tuple[str, bool] | None:
    agree = report["claude_vs_team"]
    if not agree["items"]:
        return None
    parts = []
    if report["annotators"]["kappa"] is not None:
        parts.append(f"$\\kappa$ {num(report['annotators']['kappa'])} between annotators")
    agreement = f"the reference annotation agrees with the team on {pct(agree['observed_agreement'])} of the pairs"
    if agree["kappa"] is not None:
        agreement += f" ($\\kappa$ {num(agree['kappa'])})"
    parts.append(agreement)
    checked = report["questions_checked"]
    if checked:
        parts.append(f"it gives the same answers as the team's labels on {report['questions_exact']} of {checked} questions")
        s3 = report["systems"].get("S3_enriched_mixed")
        if s3:
            parts.append(f"on these questions S3 scores {pct(s3['f1_team_gold'], 1)} F1 under the team's gold against "
                         f"{pct(s3['f1_claude_gold'], 1)} under the reference gold")
        reference, team = system_order(report["systems"], "f1_claude_gold"), system_order(report["systems"], "f1_team_gold")
        if reference and team == reference:
            parts[-1] += ", and the order of the systems does not change"
        elif reference:
            parts[-1] += f", and the order of the systems becomes {', '.join(team)}"
    return "; ".join(parts), complete(report["label_status"])


def write_tex(extraction: tuple[str, bool] | None, audit: tuple[str, bool] | None, facts: int) -> list[str]:
    lines = [f"% Written by report/fill_annotation.py on {date.today().isoformat()} from the team's annotation sheets;",
             "% run the script again instead of editing this file."]
    if extraction:
        text, done = extraction
        lines += [f"\\renewcommand{{\\ReliabilitySource}}{{{mark(f'team annotation of {facts} facts', done)}}}",
                  "\\renewcommand{\\ReliabilityNote}{; Figure~\\ref{fig:reliability} uses the team's labels}",
                  f"\\renewcommand{{\\HumanExtraction}}{{{mark(text, done)}}}"]
    if audit:
        text, done = audit
        lines.append(f"\\renewcommand{{\\HumanAudit}}{{{mark(text, done)}}}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def main() -> None:
    sys.path.insert(0, str(HERE))
    import build_pdf
    import make_figures
    from p0_commons.config import load_settings, setup_logging
    from p8_evaluation import extraction_metrics
    from p9_questions import mixed_audit

    setup_logging()
    settings = load_settings()
    extraction_report = extraction_metrics.run(settings)
    audit_report = mixed_audit.score(settings)
    make_figures.main()
    extraction, audit = extraction_text(extraction_report), audit_text(audit_report)
    write_tex(extraction, audit, extraction_report["precision"]["annotated_items"])
    print(f"\nwrote {OUT.relative_to(HERE.parent)}; on Overleaf, upload it with final_report.tex and figures/")
    try:
        build_pdf.main()
    except SystemExit as stop:
        print(f"PDF not rebuilt: {stop}")
    print()
    for name, value, where in (("Extraction", extraction, "slide 5 and apresentacao.md (Human annotation)"),
                               ("Audit", audit, "slide 13 and apresentacao.md (Limits: audit)")):
        if value is None:
            print(f"{name}: no labels yet; the report keeps the red placeholder")
            continue
        text, done = value
        print(f"{name} -> {where}:\n  {plain(text)}")
        if not done:
            print("  (sheet not complete: rows without both labels or with an unresolved disagreement; stays red)")


if __name__ == "__main__":
    main()
