"""Run the whole experiment matrix in priority order, skipping runs already finished, until a deadline.

    python src/p10_qa/run_matrix.py [--until 08:00]

Order: every system on the mixed questions (H1, H2) on both graphs first, then the template control set. The heavy
systems (S2, S3) use a fixed stratified subset of the template questions.
"""
import argparse
import logging
from datetime import datetime, timedelta

from p0_commons.config import load_settings, setup_logging
from p0_commons.kg_view import load_views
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
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the question-answering experiment matrix.")
    parser.add_argument("--until", default=None, help="HH:MM; do not start a new run after this time")
    args = parser.parse_args()
    setup_logging()
    settings = load_settings()
    deadline = None
    if args.until:
        hour, minute = map(int, args.until.split(":"))
        deadline = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
        if deadline < datetime.now():
            deadline += timedelta(days=1)
    views = load_views(settings)
    llm = QaLlm.from_settings(settings)
    retriever = None
    for system, graph, questions, size in MATRIX:
        if deadline and datetime.now() >= deadline:
            logger.info("Deadline reached; stopping before %s", run_name(system, graph, questions))
            break
        if system == "B1" and retriever is None:
            retriever = Retriever(settings, views["base"], llm)
        context = {"retriever": retriever} if system == "B1" else {}
        view = views[graph]
        run(settings, system, graph, questions, size, None, view=view, llm=llm, context=context)
    logger.info("Matrix finished")


if __name__ == "__main__":
    main()
