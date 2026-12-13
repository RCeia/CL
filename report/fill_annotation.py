"""After the annotation: score the team's sheets and put the values in the report.

    .venv/Scripts/python.exe report/fill_annotation.py

1. scores data/annotation/precision_sheet.csv and recall_sheet.csv (src/p8_evaluation/extraction_metrics.py) and
   mixed_audit_sheet.csv (src/p9_questions/mixed_audit.py --score);
2. redraws the figures (report/make_figures.py), so the reliability diagram uses the team's labels;
3. writes report/human_values.tex, which final_report.tex reads in place of its red placeholders;
4. rebuilds report/final_report.pdf (report/build_pdf.py, when Tectonic is installed) and prints the page count;
5. prints the same values in plain text, for the oral discussion notes.

Each of the three checks (precision, recall, audit) is reported on its own: one whose sheet has no labels keeps
the report's sentence saying it was not finished, so the report never says a check was done that was not.

A value whose sheet still has rows without a label from both annotators (or a disagreement without `final`) stays red
in the PDF and is flagged here. Nothing in this script decides a label: the sheets are the team's.
"""
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
OUT = HERE / "human_values.tex"
SAMPLE = 200  # facts in precision_sheet.csv
MIN_HUMAN_FACTS = 100  # below this the reliability figure keeps the judge's labels (see make_figures.py)
DONE = {"agreed", "adjudicated"}  # a row both annotators labelled, or that `final` settled


def num(value: float) -> str:
    return f"{value:.2f}"


def pct(value: float, digits: int = 0) -> str:
    return f"{100 * value:.{digits}f}\\%"


def complete(status: dict[str, int]) -> bool:
    """Every labelled row is settled. Rows nobody labelled are outside the subset we annotated, not pending."""
    labelled = {name for name, count in status.items() if count and name != "missing"}
    return bool(labelled) and labelled <= DONE


def mark(text: str, done: bool) -> str:
    return text if done else f"\\pending{{{text}}}"


def plain(text: str) -> str:
    for tex, char in (("$\\kappa$", "κ"), ("$\\geq$", "≥"), ("\\%", "%"), ("\\pending{", "{")):
        text = text.replace(tex, char)
    return text


def precision_text(report: dict[str, Any]) -> tuple[str, bool] | None:
    """How well the LLM judge matches our labels on the sampled facts (the report uses our labels only for this)."""
    precision = report["precision"]
    if not precision["annotated_items"]:
        return None
    parts = []
    if precision["agreement"]["kappa"] is not None:
        parts.append(f"Cohen's $\\kappa$~\\cite{{cohen1960kappa}} {num(precision['agreement']['kappa'])} between us")
    judge = report.get("claude_vs_humans") or {}
    if judge.get("items"):
        agreement = f"the judge agrees with our labels on {pct(judge['accuracy_of_claude'])} of these facts"
        lenient, strict = judge.get("claude_accepts_we_reject", 0), judge.get("claude_rejects_we_accept", 0)
        if lenient > strict:
            agreement += (f" and, where it does not, mostly accepts a fact that the overview suggests but does not "
                          f"state explicitly ({lenient} of {lenient + strict})")
        parts.append(agreement)
    return "; ".join(parts), complete(precision["label_status"])


def judge_recall_agreement(settings: Any) -> dict[str, Any] | None:
    """Share of the recall sheet's (overview, relation) cells where the judge's values are exactly the team's."""
    from p0_commons.plot_schema import load_relations
    from p8_evaluation import extraction_metrics as em
    from p8_evaluation.compare_models import load_gold

    annotation = settings.path("annotation")
    judge_path = annotation / "claude" / "gold_claude.json"
    sheet = annotation / em.RECALL_SHEET
    if not (judge_path.is_file() and sheet.is_file()):
        return None
    judge = load_gold(judge_path)
    relations = {r.name: r for r in load_relations(settings.path("ontology"), settings.path("plot_vocabulary"),
                                                    settings["iris"]["ontology"])}
    same = total = 0
    for row in em.read_sheet(sheet):
        relation, unresolved = relations[row["relation"]], []
        first, second, final = (em.resolve_values(row.get(col), relation, unresolved)
                                for col in ("annotator_1", "annotator_2", "final"))
        team, _ = em.gold(first, second, final)
        film = judge["films"].get(str(row["movie_id"]))
        if team is None or film is None:
            continue
        cell = film[row["relation"]]
        stated = {relation.resolve(value) for value in cell["core"] + cell["acceptable"]} - {None}
        total += 1
        same += stated == team
    return {"items": total, "exact": same / total} if total else None


def recall_text(report: dict[str, Any], judge: dict[str, Any] | None, cite: bool) -> tuple[str, bool] | None:
    recall = report.get("recall")
    if not recall or not recall["annotated_cells"]:
        return None
    parts = []
    if recall["agreement_per_value"]["kappa"] is not None:
        name = "Cohen's $\\kappa$~\\cite{cohen1960kappa}" if cite else "$\\kappa$"
        parts.append(f"{name} {num(recall['agreement_per_value']['kappa'])} between us on the values")
    majority = next(row for row in recall["by_min_confidence"] if row["min_confidence"] > 0.5)
    if majority["recall"] is not None:
        parts.append(f"recall {num(majority['recall'])} for facts at $\\geq$3/5")
    text = ", ".join(parts)
    if judge and judge["items"]:
        text += f"; the LLM judge gives exactly our values in {pct(judge['exact'])} of the {judge['items']} cells"
    return text, complete(recall["label_status"])


def system_order(systems: dict[str, dict[str, Any]], key: str) -> list[str]:
    runs = {name.split("_")[0]: values for name, values in systems.items() if "_base_" not in name}
    return sorted(runs, key=lambda system: -runs[system][key])


def audit_text(report: dict[str, Any]) -> tuple[str, bool] | None:
    """How well the LLM judge matches our labels on the audit pairs (the plot part of the mixed gold)."""
    agree = report["claude_vs_team"]
    if not agree["items"]:
        return None
    parts = []
    if report["annotators"]["kappa"] is not None:
        parts.append(f"$\\kappa$ {num(report['annotators']['kappa'])} between us")
    agreement = f"the judge agrees with us on {pct(agree['observed_agreement'])} of the pairs"
    accepts, rejects = agree.get("claude_accepts_we_reject", 0), agree.get("claude_rejects_we_accept", 0)
    if accepts and not rejects:
        agreement += (f" and, where it does not, always accepts a statement that the overview does not make "
                      f"explicit ({accepts} of {accepts})")
    elif accepts > rejects:
        agreement += (f" and, where it does not, mostly accepts a statement that the overview does not make "
                      f"explicit ({accepts} of {accepts + rejects})")
    parts.append(agreement)
    return "; ".join(parts), complete(report["label_status"])


def judge_summary(precision_report: dict[str, Any], judge_recall: dict[str, Any] | None,
                  audit_report: dict[str, Any], parts_done: dict[str, bool]) -> str | None:
    """The judge's agreement with the team, for the limits paragraph; only for the checks that were labelled."""
    phrases, done = [], True
    judge = precision_report.get("claude_vs_humans") or {}
    if "precision" in parts_done and judge.get("items"):
        phrases.append(f"agrees with us on {pct(judge['accuracy_of_claude'])} of the extracted facts")
        done &= parts_done["precision"]
    if "recall" in parts_done and judge_recall and judge_recall["items"]:
        phrases.append(f"gives exactly our values in {pct(judge_recall['exact'])} of the overview cells")
        done &= parts_done["recall"]
    if "audit" in parts_done and audit_report["claude_vs_team"]["items"]:
        share = f"{pct(audit_report['claude_vs_team']['observed_agreement'])} of the audit pairs"
        phrases.append(share if phrases and phrases[-1].startswith("agrees with us on") else f"agrees with us on {share}")
        done &= parts_done["audit"]
    if not phrases:
        return None
    joined = phrases[0] if len(phrases) == 1 else ", ".join(phrases[:-1]) + " and " + phrases[-1]
    return mark("on the samples we labelled ourselves, the judge " + joined, done)


NOT_PRECISION = "Our own labelling of 200 sampled facts, for precision, was not finished."


def precision_sentence(facts: int) -> str:
    if facts >= SAMPLE:
        return f"We each labelled a sample of {SAMPLE} extracted facts against their overviews: \\HumanPrecision."
    return (f"To see how well the LLM-as-a-judge strategy works, we each labelled, without seeing the other's labels, "
            f"{facts} of the extracted facts (of the {SAMPLE} planned; {facts // 5} per agreement level) against their overviews: "
            f"\\HumanPrecision.")


NOT_RECALL = "Our own annotation of 50 complete overviews, for recall, was not finished."


def write_tex(precision: tuple[str, bool] | None, recall: tuple[str, bool] | None, audit: tuple[str, bool] | None,
              facts: int, judge_line: str | None, audit_counts: tuple[int, int] = (187, 30)) -> list[str]:
    lines = [f"% Written by report/fill_annotation.py from the team's annotation sheets;",
             "% run the script again instead of editing this file. A check whose sheet has no labels keeps the",
             "% report's default sentence, which says it was not finished."]
    if precision:
        text, done = precision
        if facts >= MIN_HUMAN_FACTS:
            lines += [f"\\renewcommand{{\\ReliabilitySource}}{{{mark(f'our labels on {facts} facts', done)}}}",
                      "\\renewcommand{\\ReliabilityNote}{; Figure~\\ref{fig:reliability} uses our own labels}"]
        lines.append(f"\\renewcommand{{\\HumanPrecision}}{{{mark(text, done)}}}")
    if recall:
        lines.append(f"\\renewcommand{{\\HumanRecall}}{{{mark(*recall)}}}")
    if precision or recall:
        sentences = [precision_sentence(facts) if precision else NOT_PRECISION,
                     "We also annotated all nine relations of 50 complete overviews: \\HumanRecall."
                     if recall else NOT_RECALL]
        lines.append("\\renewcommand{\\ExtractionCheck}{" + " ".join(sentences) + "}")
    if audit:
        text, done = audit
        lines += [f"\\renewcommand{{\\HumanAudit}}{{{mark(text, done)}}}",
                  f"\\renewcommand{{\\AuditCheck}}{{As for the extracted facts (Section~\\ref{{sec:extraction}}), we checked by hand the plot answers of the "
                  f"mixed questions: we each labelled, without seeing the other's labels, the {audit_counts[0]} candidate "
                  f"(film, plot statement) pairs of {audit_counts[1]} of them: \\HumanAudit.}}"]
    if judge_line:
        where = ("Sections~\\ref{sec:extraction} and~\\ref{sec:errors}" if audit
                 else "Section~\\ref{sec:extraction}")
        lines.append("\\renewcommand{\\AnnotationStatus}{" + judge_line + f" ({where})}}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def main() -> None:
    sys.path.insert(0, str(HERE))
    import build_pdf
    import make_figures
    from p0_commons.config import load_settings, setup_logging
    from p8_evaluation import extraction_metrics
    from p9_questions import mixed_audit

    sys.stdout.reconfigure(encoding="utf-8")
    setup_logging()
    settings = load_settings()
    extraction_report = extraction_metrics.run(settings)
    audit_report = mixed_audit.score(settings)
    judge_recall = judge_recall_agreement(settings)
    make_figures.main()
    precision = precision_text(extraction_report)
    recall = recall_text(extraction_report, judge_recall, cite=precision is None)
    audit = audit_text(audit_report)
    parts_done = {name: value[1] for name, value in (("precision", precision), ("recall", recall), ("audit", audit))
                  if value}
    judge_line = judge_summary(extraction_report, judge_recall, audit_report, parts_done)
    labelled_pairs = sum(count for status, count in audit_report["label_status"].items() if status != "missing")
    write_tex(precision, recall, audit, extraction_report["precision"]["annotated_items"], judge_line,
              (labelled_pairs, audit_report["questions_checked"]))
    print(f"\nwrote {OUT.relative_to(HERE.parent)}; on Overleaf, upload it with final_report.tex and figures/")
    try:
        build_pdf.main()
    except SystemExit as stop:
        print(f"PDF not rebuilt: {stop}")
    print()
    for name, value in (("Precision (200 facts)", precision), ("Recall (50 overviews)", recall),
                        ("Audit (30 mixed questions)", audit)):
        if value is None:
            print(f"{name}: no labels yet; the report says this check was not finished")
            continue
        text, done = value
        print(f"{name}:\n  {plain(text)}")
        if not done:
            print("  (sheet not complete: rows without both labels or with an unresolved disagreement; stays red)")


if __name__ == "__main__":
    main()
