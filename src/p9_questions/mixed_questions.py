"""Generate the mixed questions: a metadata walk from a named film or person plus one plot constraint.

Example: "Which actors who worked with Christopher Nolan starred in a film whose protagonist is an astronaut?"
The metadata part of the gold answer comes from the base graph; the plot part comes from a gold plot annotation
(`benchmark.mixed_plot_gold`), never from the extractor being evaluated. Each question is anchored on one entity, so
its candidates are few and can be checked by hand: mixed_audit.py writes a sample's candidates to an audit sheet.
"""
import argparse
import json
import logging
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from p0_commons.config import Settings, load_settings, read_json, setup_logging, write_json
from p0_commons.kg_view import GraphView, film_iri, load_view
from p8_evaluation.compare_models import load_gold

logger = logging.getLogger(__name__)

AN = ("a", "e", "i", "o", "u")


def article(word: str) -> str:
    return f"an {word}" if word.lower().startswith(AN) else f"a {word}"


GOAL = {"escape": "to escape", "protect someone": "to protect someone", "rescue": "to rescue someone",
        "return home": "to return home", "save the world": "to save the world", "survival": "to survive",
        "uncover the truth": "to uncover the truth"}
AGE = {"elderly": "elderly"}
ANTAGONIST = {"government": "the government", "nature": "nature"}
EVENT_NO_ARTICLE = {"time travel", "war"}
ENVIRONMENT = {"at sea": "at sea", "desert": "in the desert", "fantasy world": "in a fantasy world", "jungle": "in a jungle",
               "mountains": "in the mountains", "outer space": "in outer space", "polar": "in a polar region",
               "prison": "in a prison", "rural": "in the countryside", "school": "in a school", "small town": "in a small town",
               "suburban": "in the suburbs", "urban": "in a city"}
PERIOD = {"ancient times": "ancient times", "medieval": "medieval times", "World War I": "World War I", "World War II": "World War II"}


def constraint_text(relation: str, value: str, plural: bool) -> str:
    be = "are" if plural else "is"
    if relation == "protagonistOccupation":
        return f"whose protagonist is {article(value)}"
    if relation == "protagonistGoal":
        return f"whose protagonist wants {GOAL.get(value, value)}"
    if relation == "protagonistAgeGroup":
        return f"whose protagonist is {AGE.get(value, article(value))}"
    if relation == "antagonistType":
        return f"whose antagonist is {ANTAGONIST.get(value, article(value))}"
    if relation == "plotEvent":
        thing = value if value in EVENT_NO_ARTICLE else ("the " + value if value == "death of a loved one" else article(value))
        return f"whose plot involves {thing}"
    if relation == "theme":
        return f"that {be} about {value}"
    if relation == "narrativeLocation":
        return f"that {be} set in {value}"
    if relation == "settingEnvironment":
        return f"that {be} set {ENVIRONMENT.get(value, value)}"
    if relation == "timePeriod":
        return f"that {be} set in {PERIOD.get(value, 'the ' + value)}"
    raise ValueError(relation)


@dataclass(frozen=True)
class MixedTemplate:
    name: str
    topic: str  # "director", "actor" or "film"
    hops: int  # metadata steps + the plot step
    text: str  # {name}, {constraint}
    plural: bool
    before: list[str]  # follows before the plot filter
    via: str | None  # filter people through their films
    after: list[str]  # follows after the plot filter


TEMPLATES = [
    MixedTemplate("dir_films", "director", 2, "Which films directed by {name} {constraint}?", True, ["directed"], None, []),
    MixedTemplate("act_films", "actor", 2, "Which films starring {name} {constraint}?", True, ["starred_in"], None, []),
    MixedTemplate("film_cast_films", "film", 3, "Which other films starring actors from {name} {constraint}?", True, ["cast", "starred_in"], None, []),
    MixedTemplate("dir_actors", "director", 3, "Which actors who worked with {name} starred in a film {constraint}?", False, ["directed", "cast"], "starred_in", []),
    MixedTemplate("act_directors", "actor", 3, "Who directed a film starring {name} {constraint}?", False, ["starred_in"], None, ["directed_by"]),
]


def gold_steps(template: MixedTemplate, relation: str, value: str) -> list[dict[str, Any]]:
    steps = [{"op": "follow", "relation": r} for r in template.before]
    steps.append({"op": "filter", "relation": relation, "value": value, **({"via": template.via} if template.via else {})})
    steps += [{"op": "follow", "relation": r} for r in template.after]
    return steps


class GoldPlot:
    """Plot facts from the gold annotation (core and acceptable values count as true)."""

    def __init__(self, gold: dict[str, Any], settings: Settings):
        self.facts: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for movie_id, relations in gold["films"].items():
            for relation, cell in relations.items():
                self.facts[film_iri(settings, movie_id)][relation] = set(cell["core"]) | set(cell["acceptable"])

    def answers(self, view: GraphView, topic: str, steps: list[dict[str, Any]]) -> set[str]:
        nodes = {topic}
        for step in steps:
            if step["op"] == "follow":
                nodes = set(view.follow({n: 1.0 for n in nodes}, step["relation"]))
            else:
                keep = set()
                for node in nodes:
                    films = view.out[step["via"]].get(node, ()) if step.get("via") else (node,)
                    if any(step["value"] in self.facts.get(film, {}).get(step["relation"], ()) for film in films):
                        keep.add(node)
                nodes = keep
        return nodes - {topic}


def candidates(view: GraphView, template: MixedTemplate, topic: str) -> set[str]:
    nodes = {topic: 1.0}
    for relation in template.before + template.after:
        nodes = view.follow(nodes, relation)
    return set(nodes) - {topic}


def enumerate_questions(view: GraphView, gold: GoldPlot, unique: dict[str, str], max_answers: int) -> list[dict[str, Any]]:
    topics = {
        "director": [iri for iri in view.out["directed"] if iri in unique],
        "actor": [iri for iri in view.out["starred_in"] if iri in unique],
        "film": [iri for iri, kind in view.types.items() if kind == "film" and iri in unique],
    }
    found = []
    for template in TEMPLATES:
        for topic in sorted(topics[template.topic]):
            pool = candidates(view, template, topic)
            if len(pool) < 2:
                continue
            reached = {topic: 1.0}
            for relation in template.before:
                reached = view.follow(reached, relation)
            films = set(reached)
            if template.via:
                films = {f for person in reached for f in view.out[template.via].get(person, ())}
            values = {(relation, value) for film in films for relation, vals in gold.facts.get(film, {}).items() for value in vals}
            for relation, value in sorted(values):
                steps = gold_steps(template, relation, value)
                answers = gold.answers(view, topic, steps)
                if 1 <= len(answers) <= max_answers and answers != pool:
                    found.append({"template": template, "topic": topic, "relation": relation, "value": value,
                                  "steps": steps, "answers": answers, "candidates": len(pool)})
    return found


def select(found: list[dict[str, Any]], total: int, seed: int) -> list[dict[str, Any]]:
    """Equal share per template; within a template, round-robin over relations so all nine appear."""
    rng = random.Random(seed)
    by_template: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for item in found:
        by_template[item["template"].name][item["relation"]].append(item)
    picked: list[dict[str, Any]] = []
    share = total // len(TEMPLATES)
    for template in TEMPLATES:
        queues = by_template[template.name]
        for items in queues.values():
            rng.shuffle(items)
        order = sorted(queues)
        rng.shuffle(order)
        chosen: list[dict[str, Any]] = []
        used_topics: Counter[str] = Counter()  # keep anchors varied: at most 2 questions per entity
        while len(chosen) < share and any(queues[relation] for relation in order):
            for relation in order:
                queue = queues[relation]
                while queue and used_topics[queue[0]["topic"]] >= 2:
                    queue.pop(0)
                if queue and len(chosen) < share:
                    item = queue.pop(0)
                    chosen.append(item)
                    used_topics[item["topic"]] += 1
        picked.extend(chosen)
    return picked


def keyword_equivalent(view: GraphView, item: dict[str, Any]) -> bool:
    """Would the TMDB keywords alone (value text inside a keyword) give exactly the gold answers?"""
    steps = [dict(step, relation="keyword") if step["op"] == "filter" else step for step in item["steps"]]
    return set(view.run_steps(item["topic"], steps)) == item["answers"]


def key_of(template: str, topic: str, relation: str, value: str) -> tuple[str, str, str, str]:
    return template, topic, relation, value


def run(settings: Settings, dev: bool = False) -> dict[str, Any]:
    """The test set (mixed_questions.json) or, with dev=True, a development set for tuning the systems: drawn with
    another seed from the same pool, never repeating a test question (template, topic and plot constraint)."""
    config = settings["benchmark"]
    view = load_view(settings, "base")
    gold_path = settings.root / config["mixed_plot_gold"]
    gold_json = load_gold(gold_path)
    gold = GoldPlot(gold_json, settings)
    from p9_questions.template_questions import unique_names

    unique = unique_names(view.graph)
    found = enumerate_questions(view, gold, unique, config["max_answers"])
    if dev:
        test = read_json(settings.path("benchmark") / "mixed_questions.json")["questions"]
        taken = {key_of(q["template"], q["topic_entities"][0]["iri"], q["plot_constraint"]["relation"], q["plot_constraint"]["value"])
                 for q in test}
        found = [item for item in found if key_of(item["template"].name, item["topic"], item["relation"], item["value"]) not in taken]
        picked = select(found, config["dev_mixed_questions"], config["dev_seed"])
    else:
        picked = select(found, config["mixed_questions"], config["seed"])
    questions = []
    for number, item in enumerate(picked, start=1):
        template, topic = item["template"], item["topic"]
        constraint = constraint_text(item["relation"], item["value"], template.plural)
        questions.append(
            {
                "id": f"{'MD' if dev else 'M'}{number:03d}",
                "template": template.name,
                "hops": template.hops,
                "question": template.text.format(name=unique[topic], constraint=constraint),
                "topic_entities": [{"iri": topic, "label": unique[topic]}],
                "plot_constraint": {"relation": item["relation"], "value": item["value"]},
                "gold_steps": item["steps"],
                "candidates": item["candidates"],
                "keyword_equivalent": keyword_equivalent(view, item),
                "answers": [{"iri": iri, "label": view.label(iri)} for iri in sorted(item["answers"], key=view.label)],
            }
        )
    summary = {
        "questions": len(questions),
        "available": len(found),
        "by_template": dict(Counter(q["template"] for q in questions)),
        "by_relation": dict(Counter(q["plot_constraint"]["relation"] for q in questions)),
        "answers_per_question_mean": round(sum(len(q["answers"]) for q in questions) / len(questions), 2),
        "keyword_equivalent": sum(q["keyword_equivalent"] for q in questions),
        "gold_plot_source": config["mixed_plot_gold"],
        "gold_plot_annotator": gold_json.get("annotator", ""),
    }
    if dev:
        test_topics = {q["topic_entities"][0]["iri"] for q in test}
        summary["topics_also_in_test"] = sum(q["topic_entities"][0]["iri"] in test_topics for q in questions)
        write_json(settings.path("benchmark") / "mixed_dev_questions.json", {"summary": summary, "questions": questions})
    else:
        write_json(settings.path("benchmark") / "mixed_questions.json", {"summary": summary, "questions": questions})
        from p9_questions.mixed_audit import write_sheet

        write_sheet(settings)
    logger.info("Wrote %d mixed %squestions (%d possible): %s", len(questions), "dev " if dev else "", len(found), summary["by_relation"])
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate mixed metadata + plot questions with gold answers.")
    parser.add_argument("--dev", action="store_true", help="write the development set (no test question repeated)")
    args = parser.parse_args()
    setup_logging()
    run(load_settings(), dev=args.dev)


if __name__ == "__main__":
    main()
