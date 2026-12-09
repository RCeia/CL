"""Run one question-answering system on one graph and one question set.

    python src/p10_qa/run_qa.py --system S1 --graph enriched --questions mixed [--subset 60] [--limit 5]

Answers go to data/qa/runs/<system>_<graph>_<questions>.jsonl, one line per question, written as soon as each
question is answered; running again skips the questions already done. B0 and B1 do not use the graph (graph "none").
"""
import argparse
import json
import logging
import random
import time
import traceback
from collections import defaultdict
from pathlib import Path
from typing import Any

from p0_commons.config import Settings, load_settings, read_json, setup_logging
from p0_commons.kg_view import GraphView, plain_system, plain_view, qa_views
from p10_qa.llm import QaLlm
from p10_qa.systems import SYSTEMS, USES_GRAPH, Retriever

logger = logging.getLogger(__name__)

QUESTION_FILES = {"template": "template_questions.json", "mixed": "mixed_questions.json",
                  "template_dev": "template_dev_questions.json", "mixed_dev": "mixed_dev_questions.json"}
# The only fields a system receives: no gold answers, hops, template, plot constraint, SPARQL or topic entity.
PUBLIC_FIELDS = ("id", "question")


def load_questions(settings: Settings, name: str) -> list[dict[str, Any]]:
    return read_json(settings.path("benchmark") / QUESTION_FILES[name])["questions"]


def public(question: dict[str, Any]) -> dict[str, Any]:
    return {field: question[field] for field in PUBLIC_FIELDS}


def subset(questions: list[dict[str, Any]], size: int | None, seed: int) -> list[dict[str, Any]]:
    """A fixed, stratified subset: round-robin over templates, the same questions for every system."""
    if not size or size >= len(questions):
        return questions
    rng = random.Random(seed)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for question in questions:
        groups[question["template"]].append(question)
    for items in groups.values():
        rng.shuffle(items)
    picked: list[dict[str, Any]] = []
    while len(picked) < size:
        for name in sorted(groups):
            if groups[name] and len(picked) < size:
                picked.append(groups[name].pop(0))
    return sorted(picked, key=lambda q: q["id"])


def run_name(system: str, graph: str, questions: str) -> str:
    return f"{system}_{graph if USES_GRAPH[system] else 'none'}_{questions}"


def run(settings: Settings, system: str, graph: str, questions_name: str, size: int | None, limit: int | None,
        view: GraphView | None = None, llm: QaLlm | None = None, context: dict[str, Any] | None = None,
        out_dir: Path | None = None) -> Path:
    qa = settings["qa"]
    graph = graph if USES_GRAPH[system] else "base"  # B0/B1 only need entity names, identical in both graphs
    plain = plain_system(settings, system)
    if plain and (view is None or view.keyword_fallback):
        view = plain_view(settings, graph)
    view = view or qa_views(settings, (graph,))[graph]
    llm = llm or QaLlm.from_settings(settings)
    context = context or {}
    context.setdefault("k", qa["retrieval_k"])
    context.setdefault("listed", qa["max_listed_entities"])
    context.setdefault("max_steps", qa["s2_max_steps"])
    context.setdefault("paths", qa["s3_paths"])
    context.setdefault("max_hops", qa["s3_max_hops"])
    context.setdefault("max_walks", qa["s3_max_walks"])
    for option in ("repair", "s3_guide", "s3_sizes", "s3_select", "s3_kind"):  # improvements chosen on the development sets
        context.setdefault(option, None if plain else qa.get(option))
    context.setdefault("s3f_beams", qa.get("s3f_beams"))
    if system == "B1" and "retriever" not in context:
        context["retriever"] = Retriever(settings, view, llm)
    if system == "S3F" and "path_model" not in context:
        from p10_qa.path_model import PathModel

        context["path_model"] = PathModel(settings)

    questions = subset(load_questions(settings, questions_name), size, settings["benchmark"]["seed"])
    if limit:
        questions = questions[:limit]
    path = (out_dir or settings.path("qa_runs")) / f"{run_name(system, graph, questions_name)}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()} if path.is_file() else set()
    pending = [q for q in questions if q["id"] not in done]
    logger.info("%s: %d questions, %d already done, model %s", path.stem, len(questions), len(done), llm.model)
    started = time.perf_counter()
    with path.open("a", encoding="utf-8") as handle:
        for number, question in enumerate(pending, start=1):
            llm.reset()
            began = time.perf_counter()
            try:
                output = SYSTEMS[system](public(question), view, llm, context)
                error = None
            except Exception as exc:  # one failing question must not stop the run
                output, error = {"answers": [], "scores": {}, "unresolved": [], "trace": {}}, f"{type(exc).__name__}: {exc}"
                logger.warning("%s %s failed: %s", path.stem, question["id"], traceback.format_exc(limit=2))
            record = {
                "id": question["id"],
                "system": system,
                "graph": graph if USES_GRAPH[system] else "none",
                "questions": questions_name,
                "model": llm.model,
                "answers": output["answers"],
                "answer_labels": [view.label(iri) for iri in output["answers"]],
                "scores": output["scores"],
                "unresolved": output["unresolved"],
                "calls": llm.calls,
                "max_prompt_chars": llm.max_prompt_chars,
                "llm_seconds": round(llm.seconds, 2),
                "seconds": round(time.perf_counter() - began, 2),
                "trace": output["trace"],
                "error": error,
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            if number % 10 == 0 or number == len(pending):
                elapsed = time.perf_counter() - started
                logger.info("%s: %d/%d (%.1f s per question)", path.stem, number, len(pending), elapsed / number)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a question-answering system on a question set.")
    parser.add_argument("--system", required=True, choices=sorted(SYSTEMS))
    parser.add_argument("--graph", default="enriched", choices=["base", "enriched"])
    parser.add_argument("--questions", default="mixed", choices=sorted(QUESTION_FILES))
    parser.add_argument("--subset", type=int, default=None, help="a fixed stratified subset of this size")
    parser.add_argument("--limit", type=int, default=None, help="only the first N questions (for testing)")
    parser.add_argument("--out", type=Path, default=None, help="folder for the run file (default: paths.qa_runs)")
    args = parser.parse_args()
    setup_logging()
    run(load_settings(), args.system, args.graph, args.questions, args.subset, args.limit, out_dir=args.out)


if __name__ == "__main__":
    main()
