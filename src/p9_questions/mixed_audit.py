"""Audit of the mixed-question gold: the team labels every candidate film of a sample of questions from its overview
alone; the gold answers are then recomputed from the team's labels and compared with the Claude annotation.

    python src/p9_questions/mixed_audit.py            # writes data/annotation/mixed_audit_sheet.csv and its key
    python src/p9_questions/mixed_audit.py --score    # writes reports/benchmark/mixed_audit.{json,md}

A candidate film is one the question's plot constraint is checked on: the films reached before the plot filter (for
"actors who worked with X", every film of those actors). One sheet row per (film, plot statement), shared by the
questions that need it. The Claude label of each row stays in mixed_audit_key.json, outside the sheet, so the
annotation is blind; labels are 1 (the overview supports the statement) or 0, in annotator_1, annotator_2 or final.
"""
import argparse
import csv
import logging
import random
from collections import defaultdict
from statistics import mean
from typing import Any, Callable

from p0_commons.config import Settings, load_settings, read_json, setup_logging, write_json
from p0_commons.kg_view import GraphView, load_view, movie_id_of
from p8_evaluation.compare_models import load_gold
from p8_evaluation.extraction_metrics import cohen_kappa, gold, parse_label, read_sheet
from p9_questions.mixed_questions import GoldPlot

logger = logging.getLogger(__name__)

SHEET = "mixed_audit_sheet.csv"
KEY = "mixed_audit_key.json"


def words(relation: str) -> str:
    return "".join(f" {c.lower()}" if c.isupper() else c for c in relation)


def candidate_films(view: GraphView, topic: str, steps: list[dict[str, Any]]) -> set[str]:
    """The films the plot filter is checked on."""
    nodes = {topic: 1.0}
    for step in steps:
        if step["op"] == "filter":
            if step.get("via"):
                return {film for person in nodes for film in view.out[step["via"]].get(person, ())}
            return set(nodes)
        nodes = view.follow(nodes, step["relation"])
    return set()


def answers_with(view: GraphView, topic: str, steps: list[dict[str, Any]], passes: Callable[[str], bool]) -> set[str]:
    """The answers of a gold walk when a film passes the plot filter exactly when `passes(film)`."""
    nodes = {topic}
    for step in steps:
        if step["op"] == "follow":
            nodes = set(view.follow({n: 1.0 for n in nodes}, step["relation"]))
        else:
            nodes = {n for n in nodes
                     if any(passes(film) for film in (view.out[step["via"]].get(n, ()) if step.get("via") else (n,)))}
    return nodes - {topic}


def sample(settings: Settings) -> list[dict[str, Any]]:
    config = settings["benchmark"]
    questions = read_json(settings.path("benchmark") / "mixed_questions.json")["questions"]
    picked = random.Random(config["seed"]).sample(questions, min(config["mixed_audit_sample"], len(questions)))
    return sorted(picked, key=lambda q: q["id"])


def write_sheet(settings: Settings) -> int:
    path = settings.path("annotation") / SHEET
    if path.is_file():
        logger.info("%s exists; not overwritten", path.name)
        return 0
    view = load_view(settings, "base")
    plot = GoldPlot(load_gold(settings.root / settings["benchmark"]["mixed_plot_gold"]), settings)
    items: dict[tuple[str, str, str], dict[str, Any]] = {}
    for question in sample(settings):
        constraint = question["plot_constraint"]
        topic = question["topic_entities"][0]["iri"]
        for film in sorted(candidate_films(view, topic, question["gold_steps"]), key=view.label):
            key = (film, constraint["relation"], constraint["value"])
            item = items.setdefault(key, {"film": film, "relation": constraint["relation"], "value": constraint["value"],
                                          "claude": constraint["value"] in plot.facts.get(film, {}).get(constraint["relation"], ()),
                                          "questions": []})
            item["questions"].append(question["id"])
    rows, key_items = [], {}
    order = sorted(items.values(), key=lambda i: (view.label(i["film"]), i["relation"], i["value"]))
    for number, item in enumerate(order, start=1):
        details = read_json(settings.path("raw_tmdb") / "movies" / f"{movie_id_of(item['film'])}.json")
        name = f"A{number:03d}"
        rows.append({"item": name, "movie_id": movie_id_of(item["film"]), "title": details["title"],
                     "year": (details.get("release_date") or "")[:4], "overview": details.get("overview", ""),
                     "relation": item["relation"], "statement": f"{words(item['relation'])}: {item['value']}",
                     "annotator_1": "", "annotator_2": "", "final": "", "notes": ""})
        key_items[name] = item
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    write_json(settings.path("annotation") / KEY, {"questions": [q["id"] for q in sample(settings)], "items": key_items})
    logger.info("Wrote %s: %d rows for %d questions", path.name, len(rows), len(sample(settings)))
    return len(rows)


def score(settings: Settings) -> dict[str, Any]:
    from p10_qa.qa_metrics import load_runs, question_scores

    view = load_view(settings, "base")
    key = read_json(settings.path("annotation") / KEY)
    rows = {row["item"]: row for row in read_sheet(settings.path("annotation") / SHEET)}
    human: dict[tuple[str, str, str], bool] = {}
    pairs_annotators, pairs_claude = [], []
    statuses: dict[str, int] = defaultdict(int)
    for name, item in key["items"].items():
        row = rows.get(name, {})
        first, second, final = (parse_label(row.get(column)) for column in ("annotator_1", "annotator_2", "final"))
        if first is not None and second is not None:
            pairs_annotators.append((first, second))
        label, status = gold(first, second, final)
        statuses[status] += 1
        if label is None:
            continue
        human[(item["film"], item["relation"], item["value"])] = label
        pairs_claude.append((label, item["claude"]))
    questions = {q["id"]: q for q in read_json(settings.path("benchmark") / "mixed_questions.json")["questions"]}
    per_question, complete = [], []
    for qid in key["questions"]:
        question = questions[qid]
        constraint, topic = question["plot_constraint"], question["topic_entities"][0]["iri"]
        films = candidate_films(view, topic, question["gold_steps"])
        if any((film, constraint["relation"], constraint["value"]) not in human for film in films):
            continue
        answers = answers_with(view, topic, question["gold_steps"], lambda f: human[(f, constraint["relation"], constraint["value"])])
        claude = {a["iri"] for a in question["answers"]}
        overlap = len(answers & claude)
        f1 = 1.0 if not answers and not claude else (2 * overlap / (len(answers) + len(claude)))
        per_question.append({"id": qid, "exact": answers == claude, "f1": round(f1, 4), "human_answers": len(answers),
                             "claude_answers": len(claude)})
        complete.append((question, answers))
    tp = sum(1 for h, c in pairs_claude if h and c)
    claude_yes, human_yes = sum(c for _, c in pairs_claude), sum(h for h, _ in pairs_claude)
    report: dict[str, Any] = {
        "rows": len(key["items"]),
        "label_status": dict(statuses),
        "annotators": cohen_kappa(pairs_annotators),
        "claude_vs_team": {**cohen_kappa(pairs_claude),
                           "claude_precision": round(tp / claude_yes, 4) if claude_yes else None,
                           "claude_recall": round(tp / human_yes, 4) if human_yes else None,
                           "claude_accepts_we_reject": sum(1 for h, c in pairs_claude if c and not h),
                           "claude_rejects_we_accept": sum(1 for h, c in pairs_claude if h and not c)},
        "questions_checked": len(per_question),
        "questions_exact": sum(q["exact"] for q in per_question),
        # a question whose plot filter no candidate passes under our labels has no answer at all, so every system
        # scores 0 on it; the systems are also compared on the questions that keep an answer
        "questions_without_answer": sum(q["human_answers"] == 0 for q in per_question),
        "mean_f1_claude_gold_vs_team_gold": round(mean(q["f1"] for q in per_question), 4) if per_question else None,
        "per_question": per_question,
        "systems": {},
    }
    if complete:  # does the system ranking change when the team's gold replaces Claude's on these questions?
        enriched = load_view(settings, "enriched")
        for name, records in sorted(load_runs(settings.path("qa_runs")).items()):
            if not name.endswith("_mixed"):
                continue
            claude_f1, team_f1, answerable = [], [], []
            for question, answers in complete:
                record = records.get(question["id"])
                if record is None:
                    continue
                claude_f1.append(question_scores(record, question, enriched)["f1"])
                team = {**question, "answers": [{"iri": a, "label": view.label(a)} for a in answers]}
                team_f1.append(question_scores(record, team, enriched)["f1"])
                if answers:
                    answerable.append((claude_f1[-1], team_f1[-1]))
            if claude_f1:
                report["systems"][name] = {"questions": len(claude_f1), "f1_claude_gold": round(mean(claude_f1), 4),
                                           "f1_team_gold": round(mean(team_f1), 4), "answerable": len(answerable)}
                if answerable:
                    report["systems"][name].update(
                        f1_claude_gold_answerable=round(mean(c for c, _ in answerable), 4),
                        f1_team_gold_answerable=round(mean(h for _, h in answerable), 4))
    out = settings.path("reports_benchmark")
    write_json(out / "mixed_audit.json", report)
    (out / "mixed_audit.md").write_text(markdown(report), encoding="utf-8")
    logger.info("Audit: %d/%d rows labelled, %d questions checked, %d exact", len(human), len(key["items"]),
                report["questions_checked"], report["questions_exact"])
    return report


def markdown(report: dict[str, Any]) -> str:
    pct = lambda x: "—" if x is None else f"{100 * x:.1f}%"
    agree = report["claude_vs_team"]
    lines = ["# Auditoria das respostas certas das perguntas mistas", "",
             f"Linhas: {report['rows']}; estado das etiquetas: {report['label_status']}.", "",
             f"- Claude contra a equipa (por filme): concordância {pct(agree['observed_agreement'])}, κ {agree['kappa']}, "
             f"precisão do Claude {pct(agree['claude_precision'])}, recall do Claude {pct(agree['claude_recall'])} ({agree['items']} linhas).",
             f"- Entre os dois anotadores: κ {report['annotators']['kappa']} ({report['annotators']['items']} linhas).",
             f"- Perguntas com todos os candidatos anotados: {report['questions_checked']}; respostas iguais às do Claude: "
             f"{report['questions_exact']}; F1 médio das respostas do Claude contra as da equipa: {pct(report['mean_f1_claude_gold_vs_team_gold'])}.", ""]
    if report["systems"]:
        lines += ["| Corrida | Perguntas | F1 (respostas do Claude) | F1 (respostas da equipa) |", "|---|---|---|---|"]
        lines += [f"| {name} | {s['questions']} | {pct(s['f1_claude_gold'])} | {pct(s['f1_team_gold'])} |" for name, s in report["systems"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit sheet for the mixed-question gold, and its scoring.")
    parser.add_argument("--score", action="store_true", help="score the filled sheet instead of writing it")
    args = parser.parse_args()
    setup_logging()
    settings = load_settings()
    score(settings) if args.score else write_sheet(settings)


if __name__ == "__main__":
    main()
