"""S1 as the proposal states it ("one LLM call plans the relation path, SPARQL runs it"): every plan S1 executed is
compiled to one SPARQL query (GraphView.to_sparql) and run with rdflib's SPARQL engine on the same graph; its answers
must be exactly those of the in-memory executor that produced the run.

    python src/p10_qa/sparql_check.py [--runs DIR]

The stored plans are replayed; no LLM is called, so this is not a new run on the test set.
Writes reports/qa/s1_sparql.{json,md}.
"""
import argparse
import logging
import time
from pathlib import Path
from typing import Any

from p0_commons.config import Settings, load_settings, setup_logging, write_json
from p0_commons.kg_view import qa_views
from p10_qa.qa_metrics import load_runs
from p10_qa.run_qa import load_questions

logger = logging.getLogger(__name__)


def run(settings: Settings, runs_dir: Path | None = None) -> dict[str, Any]:
    views = qa_views(settings)
    runs = load_runs(runs_dir or settings.path("qa_runs"))
    questions = {name: {q["id"]: q for q in load_questions(settings, name)} for name in ("mixed", "template")}
    report: dict[str, Any] = {"runs": {}, "differences": [], "example": None}
    for name, records in sorted(runs.items()):
        system, graph, qset = name.split("_", 2)
        if system != "S1" or qset not in questions:
            continue
        view = views[graph]
        same = differ = empty = 0
        seconds = 0.0
        for qid, record in sorted(records.items()):
            steps = record.get("trace", {}).get("steps")
            topic = view.link(questions[qset][qid]["question"])
            if topic is None or steps is None:
                continue
            expected = set(view.run_steps(topic, steps))
            query = view.to_sparql(topic, steps)
            began = time.perf_counter()
            got = {str(row[0]) for row in view.graph.query(query)} if query else set()
            seconds += time.perf_counter() - began
            if got == expected:
                same += 1
                empty += not got
                if report["example"] is None and got and any(s.get("op") == "filter" for s in steps):
                    report["example"] = {"run": name, "id": qid, "question": questions[qset][qid]["question"], "query": query}
            else:
                differ += 1
                report["differences"].append({"run": name, "id": qid, "steps": steps, "in_memory": sorted(expected), "sparql": sorted(got)})
        total = same + differ
        report["runs"][name] = {"plans": total, "same_answers": same, "different": differ, "empty_both": empty,
                                "sparql_seconds_per_plan": round(seconds / total, 3) if total else None}
        logger.info("%s: %d/%d plans give the same answers in SPARQL", name, same, total)
    out = settings.path("reports_qa")
    write_json(out / "s1_sparql.json", report)
    (out / "s1_sparql.md").write_text(markdown(report), encoding="utf-8")
    return report


def markdown(report: dict[str, Any]) -> str:
    lines = ["# S1: o plano corrido em SPARQL", "",
             "Cada plano que o S1 executou foi compilado numa consulta SPARQL e corrido no mesmo grafo (rdflib).", "",
             "| Corrida | Planos | Mesmas respostas | Diferentes | Vazios nos dois | s por consulta |", "|---|---|---|---|---|---|"]
    for name, r in report["runs"].items():
        lines.append(f"| {name} | {r['plans']} | {r['same_answers']} | {r['different']} | {r['empty_both']} | {r['sparql_seconds_per_plan']} |")
    if report["example"]:
        e = report["example"]
        lines += ["", f"Exemplo ({e['run']}, {e['id']}): {e['question']}", "", "```sparql", e["query"], "```"]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run every stored S1 plan as SPARQL and compare the answers.")
    parser.add_argument("--runs", type=Path, default=None)
    args = parser.parse_args()
    setup_logging()
    report = run(load_settings(), args.runs)
    logger.info("Different: %d plans", len(report["differences"]))


if __name__ == "__main__":
    main()
