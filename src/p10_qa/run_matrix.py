"""Run the whole experiment matrix in priority order, skipping runs already finished, until a deadline.

    python src/p10_qa/run_matrix.py [--until 08:00] [--systems S1,S3] [--graphs enriched]
    python src/p10_qa/run_matrix.py --dev --out data/qa/dev/<tag> [--systems S3]

Order: every system on the mixed questions (H1, H2) on both graphs first, then the template control set. The heavy
systems (S2, S3) use a fixed stratified subset of the template questions. With --dev the development sets are used
instead (all their questions); the systems are tuned there and the test sets are run once, at the end.
"""
import argparse
import logging
from datetime import datetime, timedelta
from pathlib import Path

from p0_commons.config import load_settings, setup_logging
from p0_commons.kg_view import qa_views
from p10_qa.llm import QaLlm
from p10_qa.run_qa import run, run_name
from p10_qa.systems import Retriever

logger = logging.getLogger(__name__)

# (system, graph, question set, subset size or None)
MATRIX = [
    ("S1", "base", "mixed", None), ("S1", "enriched", "mixed", None),
    ("B0", "base", "mixed", None), ("B1", "base", "mixed", None),
    ("S3", "base", "mixed", None), ("S3", "enriched", "mixed", None),
    ("B2", "base", "mixed", None), ("B2", "enriched", "mixed", None),
    ("S2", "base", "mixed", None), ("S2", "enriched", "mixed", None),
    ("S1", "base", "template", None), ("S1", "enriched", "template", None),
    ("B0", "base", "template", None), ("B1", "base", "template", None),
    ("S3", "base", "template", 90), ("S3", "enriched", "template", 90),
    ("B2", "base", "template", 90), ("B2", "enriched", "template", 90),
    ("S2", "base", "template", 60), ("S2", "enriched", "template", 60),
    ("S3F", "base", "mixed", None), ("S3F", "enriched", "mixed", None),  # the fine-tuned path model (path_model.py)
    ("S3F", "base", "template", 90), ("S3F", "enriched", "template", 90),
]


def plan(dev: bool, systems: set[str] | None, graphs: set[str] | None, sets: set[str] | None) -> list[tuple[str, str, str, int | None]]:
    items = [(s, g, f"{q}_dev" if dev else q, None if dev else n) for s, g, q, n in MATRIX]
    return [item for item in items
            if (not systems or item[0] in systems) and (not graphs or item[1] in graphs)
            and (not sets or item[2].removesuffix("_dev") in sets)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the question-answering experiment matrix.")
    parser.add_argument("--until", default=None, help="HH:MM; do not start a new run after this time")
    parser.add_argument("--dev", action="store_true", help="use the development question sets")
    parser.add_argument("--systems", default=None, help="comma-separated, e.g. S1,S3 (default: all)")
    parser.add_argument("--graphs", default=None, help="comma-separated: base,enriched (default: both)")
    parser.add_argument("--sets", default=None, help="comma-separated: mixed,template (default: both)")
    parser.add_argument("--out", type=Path, default=None, help="folder for the run files (default: paths.qa_runs)")
    args = parser.parse_args()
    setup_logging()
    settings = load_settings()
    deadline = None
    if args.until:
        hour, minute = map(int, args.until.split(":"))
        deadline = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
        if deadline < datetime.now():
            deadline += timedelta(days=1)
    split = lambda value: set(value.split(",")) if value else None
    items = plan(args.dev, split(args.systems), split(args.graphs), split(args.sets))
    views = qa_views(settings)
    llm = QaLlm.from_settings(settings)
    retriever = path_model = None
    for system, graph, questions, size in items:
        if deadline and datetime.now() >= deadline:
            logger.info("Deadline reached; stopping before %s", run_name(system, graph, questions))
            break
        if system == "B1" and retriever is None:
            retriever = Retriever(settings, views["base"], llm)
        if system == "S3F" and path_model is None:
            from p10_qa.path_model import PathModel

            path_model = PathModel(settings)
        context = {"retriever": retriever} if system == "B1" else {"path_model": path_model} if system == "S3F" else {}
        run(settings, system, graph, questions, size, None, view=views[graph], llm=llm, context=context, out_dir=args.out)
    logger.info("Matrix finished")


if __name__ == "__main__":
    main()
