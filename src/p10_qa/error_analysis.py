"""Where do the graph systems fail on the mixed questions? Every wrong answer gets one cause.

    python src/p10_qa/error_analysis.py [--dev] [--runs DIR] [--out DIR]

The gold walk of a mixed question (`gold_steps`) is run on the enriched graph: that "oracle" is the best any system
walking this graph can do, so it separates the two sources of error:
  extraction   the system walked the right path, but the graph's plot facts are missing or wrong
  planning     the system walked another path (no plot filter, keyword instead of a plot relation, wrong plot
               relation, wrong plot value, wrong metadata path)
  selection    the right path was walked and the graph was right, but the final answers were not all kept (S3's second
               call, or S2 answering from the wrong entities)
  no topic     the topic entity was not found in the question text
Gold fields are used here only to score and explain, after the systems have answered.
Writes error_analysis.json and error_analysis.md next to the QA report.
"""
import argparse
import logging
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from p0_commons.config import Settings, load_settings, setup_logging, write_json
from p0_commons.kg_view import KEYWORD, TRAVERSAL, GraphView, plain_system, plain_view, qa_views
from p10_qa.qa_metrics import load_runs, question_scores
from p10_qa.run_qa import load_questions
from p10_qa.systems import describe, kind_matches, path_text, run_from

logger = logging.getLogger(__name__)

CAUSES = ["correct", "no topic", "extraction", "selection", "no plot filter", "keyword instead of plot",
          "wrong plot relation", "wrong plot value", "wrong metadata path", "no answer"]


def key(steps: list[dict[str, Any]], gold: list[dict[str, Any]] | None = None) -> tuple:
    """Comparable form of a walk: follows by relation, filters by relation and value (and via when the gold has one)."""
    gold_via = any(step.get("via") for step in (gold or steps) if step.get("op") == "filter")
    out = []
    for step in steps:
        if step.get("op") == "follow":
            out.append(("follow", step.get("relation")))
        elif step.get("op") == "filter":
            out.append(("filter", step.get("relation"), str(step.get("value", "")).strip().lower(), step.get("via") or "" if gold_via else ""))
        elif step.get("op") == "exclude":
            out.append(("exclude", tuple(step.get("path", []))))
    return tuple(out)


def parse_walk(text: str) -> list[dict[str, Any]]:
    steps = []
    for part in text.split(" > "):
        if part.startswith("follow "):
            steps.append({"op": "follow", "relation": part.removeprefix("follow ")})
        elif part.startswith("filter "):
            body, _, via = part.removeprefix("filter ").partition(" via ")
            relation, _, value = body.partition(" = ")
            steps.append({"op": "filter", "relation": relation, "value": value, "via": via})
    return steps


def replay_s2(view: GraphView, question: dict[str, Any], topic: str, actions: list[dict[str, Any]], max_steps: int,
              repair: bool = False) -> list[dict[str, Any]]:
    """The steps S2 actually applied, replaying its loop (dead ends undone, backtracks popped). As in S2, a filter it has
    already tried, applied or a dead end, ends the walk."""
    current: dict[str, float] = {topic: 1.0}
    history: list[tuple[dict[str, float], list[dict[str, Any]]]] = []
    applied: list[dict[str, Any]] = []
    tried: list[str] = []
    for action in actions[:max_steps]:
        kind = action.get("action")
        if kind == "answer":
            break
        if kind == "backtrack":
            if history:
                current, applied = history.pop()
            continue
        if kind == "follow" and action.get("relation") in TRAVERSAL:
            step = {"op": "follow", "relation": view.typed(current, action["relation"]) if repair else action["relation"]}
        elif kind == "filter" and action.get("relation") in view.filter_relations():
            step = {"op": "filter", "relation": action["relation"], "value": action.get("value", ""), "via": action.get("via", "")}
            if any(line.startswith(f"filter {step['relation']} = {step['value']}") for line in tried):
                break
        else:
            if kind_matches(view, current, question):
                break
            continue
        nxt = run_from(view, current, step, topic)
        tried.append(describe(step))
        if not nxt:
            continue
        history.append((current, applied))
        current, applied = nxt, [*applied, step]
    return applied


def walks_of(record: dict[str, Any], system: str, view: GraphView, question: dict[str, Any], topic: str, max_steps: int,
             repair: bool = False) -> list[list[dict[str, Any]]]:
    trace = record.get("trace", {})
    if system == "S1":
        return [trace.get("steps", [])]
    if system == "S2":
        return [replay_s2(view, question, topic, trace.get("actions", []), max_steps, repair)]
    if system in ("S3", "S3F"):
        return [parse_walk(text) for text in trace.get("chosen", [])]
    return []


def plan_error(walk: list[dict[str, Any]], gold: list[dict[str, Any]]) -> str:
    gold_filter = next(step for step in gold if step["op"] == "filter")
    filters = [step for step in walk if step.get("op") == "filter"]
    if not filters:
        return "no plot filter"
    if all(step.get("relation") == KEYWORD for step in filters):
        return "keyword instead of plot"
    if not any(step.get("relation") == gold_filter["relation"] for step in filters):
        return "wrong plot relation"
    if not any(step.get("relation") == gold_filter["relation"] and str(step.get("value", "")).lower() == gold_filter["value"].lower()
               for step in filters):
        return "wrong plot value"
    return "wrong metadata path"


def classify(system: str, record: dict[str, Any], question: dict[str, Any], view: GraphView, f1: float, oracle_f1: float,
             max_steps: int, repair: bool = False) -> tuple[str, int | None]:
    """Returns (cause, rank of the gold walk among the chosen walks or None)."""
    if f1 >= 1.0:
        return "correct", 0
    if record.get("trace", {}).get("topic", "") is None:
        return "no topic", None
    topic = question["topic_entities"][0]["iri"]
    gold = question["gold_steps"]
    walks = walks_of(record, system, view, question, topic, max_steps, repair)
    rank = next((i for i, walk in enumerate(walks) if key(walk, gold) == key(gold)), None)
    if rank is not None:
        return ("extraction" if oracle_f1 < 1.0 else "selection"), rank
    if not record["answers"] and not walks:
        return "no answer", None
    first = next((walk for walk in walks if walk), [])
    return plan_error(first, gold), None


def run(settings: Settings, runs_dir: Path | None = None, out: Path | None = None, dev: bool = False) -> dict[str, Any]:
    qa = settings["qa"]
    views = qa_views(settings)
    repair = bool(qa.get("repair"))
    qset = "mixed_dev" if dev else "mixed"
    questions = {q["id"]: q for q in load_questions(settings, qset)}
    runs = load_runs(runs_dir or settings.path("qa_runs"))
    max_steps = settings["qa"]["s2_max_steps"]
    enriched = views["enriched"]

    oracle: dict[str, dict[str, Any]] = {}
    for qid, question in questions.items():
        reached = enriched.run_steps(question["topic_entities"][0]["iri"], question["gold_steps"])
        record = {"answers": enriched.ranked(reached), "scores": reached, "unresolved": []}
        scores = question_scores(record, question, views["base"])
        gold = {a["iri"] for a in question["answers"]}
        oracle[qid] = {"f1": scores["f1"], "missing": len(gold - set(reached)), "extra": len(set(reached) - gold)}

    results: dict[str, Any] = {"question_set": qset, "oracle": {}, "systems": {}}
    rows = list(oracle.values())
    results["oracle"]["all"] = {"f1": round(sum(r["f1"] for r in rows) / len(rows), 4),
                                "questions_perfect": sum(r["f1"] >= 1.0 for r in rows),
                                "questions_missing_answers": sum(r["missing"] > 0 for r in rows),
                                "questions_extra_answers": sum(r["extra"] > 0 for r in rows)}
    by_relation: dict[str, list[float]] = defaultdict(list)
    for qid, row in oracle.items():
        by_relation[questions[qid]["plot_constraint"]["relation"]].append(row["f1"])
    results["oracle"]["by_relation"] = {rel: round(sum(v) / len(v), 4) for rel, v in sorted(by_relation.items())}

    for name, records in sorted(runs.items()):
        system, graph, run_set = name.split("_", 2)
        if run_set != qset or system not in ("S1", "S2", "S3", "S3F") or graph != "enriched":
            continue
        # each system is explained on the view and options it ran with (qa.plain_systems run without the improvements)
        plain = plain_system(settings, system)
        view = plain_view(settings, "enriched") if plain else enriched
        system_repair = repair and not plain
        causes: Counter[str] = Counter()
        cause_by: dict[str, Counter[str]] = defaultdict(Counter)
        ranks: Counter[str] = Counter()
        examples: dict[str, list[str]] = defaultdict(list)
        for qid, record in records.items():
            question = questions.get(qid)
            if question is None:
                continue
            f1 = question_scores(record, question, views["base"])["f1"]
            cause, rank = classify(system, record, question, view, f1, oracle[qid]["f1"], max_steps, system_repair)
            causes[cause] += 1
            cause_by[f"template={question['template']}"][cause] += 1
            cause_by[f"relation={question['plot_constraint']['relation']}"][cause] += 1
            if rank is not None:
                ranks[str(rank + 1)] += 1
            if cause != "correct" and len(examples[cause]) < 4:
                walks = walks_of(record, system, view, question, question["topic_entities"][0]["iri"], max_steps, system_repair)
                examples[cause].append(f"{qid}: {question['question']} | gold: {path_text(question['gold_steps'])} | "
                                       f"system: {path_text(walks[0]) if walks and walks[0] else '-'}")
        results["systems"][name] = {"questions": sum(causes.values()), "causes": {c: causes[c] for c in CAUSES if causes[c]},
                                    "gold_walk_rank": dict(sorted(ranks.items())),
                                    "by_group": {g: dict(c) for g, c in sorted(cause_by.items())}, "examples": examples}

    out = out or settings.path("reports_qa")
    write_json(out / "error_analysis.json", results)
    (out / "error_analysis.md").write_text(markdown(results), encoding="utf-8")
    return results


def markdown(results: dict[str, Any]) -> str:
    oracle = results["oracle"]["all"]
    lines = [f"# Onde falham os sistemas ({results['question_set']}, grafo enriquecido)", "",
             f"Oráculo (o caminho certo corrido no grafo enriquecido): F1 {100 * oracle['f1']:.1f}%, "
             f"{oracle['questions_perfect']} perguntas perfeitas; faltam respostas em {oracle['questions_missing_answers']}, "
             f"sobram em {oracle['questions_extra_answers']}.", "",
             "| Relação | F1 do oráculo |", "|---|---|"]
    lines += [f"| {rel} | {100 * f1:.1f}% |" for rel, f1 in results["oracle"]["by_relation"].items()]
    for name, data in results["systems"].items():
        n = data["questions"]
        lines += ["", f"## {name.split('_', 1)[0]}", "", "| Causa | Perguntas | % |", "|---|---|---|"]
        lines += [f"| {cause} | {count} | {100 * count / n:.0f}% |" for cause, count in data["causes"].items()]
        if data["examples"]:
            lines += ["", "Exemplos:"]
            for cause, items in data["examples"].items():
                lines += [f"- **{cause}**: {item}" for item in items[:2]]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Explain the wrong answers of the graph systems on the mixed questions.")
    parser.add_argument("--dev", action="store_true", help="analyse runs on the development questions")
    parser.add_argument("--runs", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    setup_logging()
    results = run(load_settings(), args.runs, args.out, args.dev)
    logger.info("Oracle F1 %.3f; analysed %d runs", results["oracle"]["all"]["f1"], len(results["systems"]))


if __name__ == "__main__":
    main()
