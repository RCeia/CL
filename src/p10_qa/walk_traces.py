"""How each graph system reached its answers: the walk of every mixed test question replayed step by step on the graph it
ran on, for the visual explorer docs/caminhos.html.

    python src/p10_qa/walk_traces.py

For S1, S2, S3 and S3F (base and enriched graph) and for the gold walk, each step keeps the entities it reaches and the
graph edges that lead to them; a plot filter also keeps, per entity, the fact (and its confidence) that let it through,
or the values its film has instead when it was dropped. Answers are marked against the gold, and the gold answers the
walk lost are listed with the step that lost them. B0 and B1 (no graph) only list their answers. No LLM is called: the
walks come from the stored runs (data/qa/runs) and are replayed with the views and options each system ran with; the
replayed answers are checked against the stored ones.

Writes docs/caminhos_data.js, read by docs/caminhos.html and docs/grafo3d.html (open them in a browser; no server needed),
with the whole enriched graph as well (graph_data), so the 3D page can draw every walk, not only the chosen ones.
"""
import argparse
import json
import logging
from typing import Any

from p0_commons.config import load_settings, setup_logging
from p0_commons.kg_view import KEYWORD, TRAVERSAL, GraphView, plain_system, plain_view, qa_views
from p10_qa.error_analysis import classify, walks_of
from p10_qa.qa_metrics import load_runs, question_scores
from p10_qa.run_qa import load_questions
from p10_qa.systems import path_text

logger = logging.getLogger(__name__)

GRAPH_SYSTEMS = ("S3", "S3F", "S1", "S2")
SHOWN = 30      # entities drawn per step (the ones on the way to an answer or a gold answer first)
DROPPED = 12    # entities a filter dropped, listed per step
# Questions picked to show one case each (test set, enriched graph unless said otherwise), with the reason in Portuguese.
FEATURED = {
    "M131": "3 saltos: dos filmes de Stanley Tucci aos realizadores, com o filtro da Segunda Guerra Mundial. No grafo base o "
            "S3 só tem keywords e erra; o B0 responde com um filme que nem está no grafo",
    "M068": "o S3 escolhe o caminho certo entre os que existem; o S1 planeia passos a menos e o S2 nunca aplica o filtro "
            "do enredo",
    "M001": "caminho certo, mas o extrator deu a The Dark Knight o objetivo 'success' (confiança 0.2); Interstellar, que "
            "está certo, também só tem 0.2",
    "M004": "a resposta certa Pulp Fiction perde-se no filtro: o extrator deu ao protagonista a profissão 'criminal', não "
            "'assassin'",
    "M132": "o S3 testa Nova Iorque nos filmes em que cada realizador entrou e escolhe Jon Favreau; o S3F filtra os filmes "
            "de Gwyneth Paltrow antes de passar ao realizador e acerta",
    "M008": "abstenção: Se7en tem confiança 1.0 e Gone Girl, errado, 0.2; com o limiar em 0.4 fica só a resposta certa",
}


def step_text(step: dict[str, Any]) -> str:
    if step.get("op") == "exclude":
        return "exclude " + " > ".join(step.get("path", []))
    return path_text([step])


def walk_text(steps: list[dict[str, Any]]) -> str:
    return " > ".join(step_text(step) for step in steps if isinstance(step, dict) and "op" in step)


class Nodes:
    """Every entity drawn gets a short number; the page looks up its label and kind."""

    def __init__(self, view: GraphView):
        self.view, self.index, self.items = view, {}, []

    def __call__(self, iri: str) -> int:
        if iri not in self.index:
            self.index[iri] = len(self.items)
            self.items.append({"l": self.view.label(iri), "k": self.view.kind(iri)})
        return self.index[iri]


def evidence(view: GraphView, node: str, step: dict[str, Any], via: str | None) -> tuple[float, dict[str, Any]]:
    """Best match of a filter for one entity: the film that passes, the confidence, and whether a plot fact or a TMDB
    keyword let it through; for a dropped film, the values it has for that relation instead."""
    relation, value = step["relation"], str(step.get("value", ""))
    films = sorted(view.films_of(node, via))  # sorted, so ties name the same film in every run
    scored = sorted(((view.match(film, relation, value), film) for film in films), key=lambda pair: (-pair[0], pair[1]))
    best, film = scored[0] if scored else (0.0, None)
    info: dict[str, Any] = {}
    if best > 0:
        concept = view.concept(relation, value)
        fact = view.plot.get(film, {}).get(relation, {}).get(concept, 0.0) if concept else 0.0
        info["src"] = "keyword" if relation == KEYWORD or best > fact else "fact"
        info["c"] = round(best, 4)
        if film != node:
            info["film"] = film
    elif len(films) == 1 and relation != KEYWORD:
        has = view.plot.get(films[0], {}).get(relation, {})
        info["has"] = [[view.label(c), round(s, 2)] for c, s in sorted(has.items(), key=lambda item: -item[1])][:4]
    else:
        info["films"] = len(films)
    return best, info


def replay(view: GraphView, topic: str, steps: list[dict[str, Any]], pop_each: bool) -> list[dict[str, Any]]:
    """The entities after each step (run_steps semantics, or S2's run_from with the topic dropped at every step)."""
    nodes: dict[str, float] = {topic: 1.0}
    layers = []
    for step in steps:
        layer: dict[str, Any] = {"step": step, "edges": [], "evidence": {}, "dropped": []}
        op = step.get("op")
        if op == "follow" and step.get("relation") in TRAVERSAL:
            reached = view.follow(nodes, step["relation"])
            layer["edges"] = sorted((source, target) for source in nodes
                                    for target in view.out[step["relation"]].get(source, ()) if target in reached)
        elif op == "filter" and step.get("relation") in view.filter_relations():
            via = step.get("via") if step.get("via") in TRAVERSAL else None
            reached = {}
            for node, score in nodes.items():
                best, info = evidence(view, node, step, via)
                if best > 0:
                    reached[node] = score * best
                    layer["evidence"][node] = info
                else:
                    layer["dropped"].append((node, info))
            layer["edges"] = sorted((node, node) for node in reached)
        elif op == "exclude":  # S1: drop the entities the topic reaches by a path of follows
            path = [{"op": "follow", "relation": r} for r in step.get("path", []) if r in TRAVERSAL]
            excluded = set(view.run_steps(topic, path)) if path else set()
            reached = {n: s for n, s in nodes.items() if n not in excluded}
            layer["dropped"] = [(n, {"excl": True}) for n in nodes if n in excluded]
            layer["edges"] = sorted((node, node) for node in reached)
        else:
            reached = {}  # a step this graph cannot run (a filter on a relation it lacks) reaches nothing
        if pop_each:
            reached.pop(topic, None)
        nodes = reached
        layer["nodes"] = nodes
        layers.append(layer)
    if layers:
        layers[-1]["nodes"] = {n: s for n, s in nodes.items() if n != topic}
    return layers


def important(layers: list[dict[str, Any]], targets: set[str]) -> list[set[str]]:
    """Per step, the entities on the way to a target (an answer or a gold answer), walking the edges backwards."""
    marks: list[set[str]] = [set() for _ in layers]
    wanted = set(targets)
    for index in range(len(layers) - 1, -1, -1):
        layer = layers[index]
        dropped = {n for n, _ in layer["dropped"]}
        marks[index] = (set(layer["nodes"]) | dropped) & wanted
        wanted = {s for s, t in layer["edges"] if t in marks[index]} | (dropped & marks[index]) | set(targets)
    return marks


def trace(view: GraphView, nodes: Nodes, topic: str, steps: list[dict[str, Any]], gold: set[str], answers: list[str],
          pop_each: bool) -> dict[str, Any]:
    layers = replay(view, topic, steps, pop_each)
    marks = important(layers, gold | set(answers))
    out = []
    previous = {topic}
    for layer, mark in zip(layers, marks):
        ranked = sorted(layer["nodes"], key=lambda n: (n not in mark, -layer["nodes"][n], view.label(n)))
        shown = ranked[:SHOWN]
        shown_set = set(shown)
        dropped = sorted(layer["dropped"], key=lambda item: (item[0] not in mark, view.label(item[0])))
        out.append({
            "text": step_text(layer["step"]),
            "op": layer["step"].get("op"),
            "n": len(layer["nodes"]),
            "nodes": [[nodes(n), round(layer["nodes"][n], 4), n in mark] for n in shown],
            "edges": [[nodes(s), nodes(t)] for s, t in layer["edges"] if t in shown_set and s in previous],
            "ev": {str(nodes(n)): {**layer["evidence"][n], **({"film": nodes(layer["evidence"][n]["film"])}
                                                              if "film" in layer["evidence"][n] else {})}
                   for n in shown if n in layer["evidence"]},  # in the order shown, so every run writes the same file
            "dropped": [[nodes(n), {**info, **({"film": nodes(info["film"])} if "film" in info else {})}, n in mark]
                        for n, info in dropped[:DROPPED]],
            "dn": len(layer["dropped"]),
        })
        previous = shown_set
    final = set(layers[-1]["nodes"]) if layers else set()
    lost = []
    for iri in sorted(gold - final, key=view.label):
        where = next((i for i, layer in enumerate(layers) if any(n == iri for n, _ in layer["dropped"])), None)
        lost.append([nodes(iri), where])
    return {"steps": out, "final": sorted(nodes(n) for n in final), "lost": lost}


def graph_data(view: GraphView, nodes: Nodes) -> dict[str, Any]:
    """The whole enriched graph for docs/grafo3d.html, numbered like the walks: films, people, genres, every value of the
    plot vocabulary and the TMDB keywords, with the edges the systems follow (cast, director, writer, genre), the plot
    facts and their confidence, and each film's keywords. The page rebuilds S3's list of walks from these."""
    for iri in sorted(view.types):
        nodes(iri)
    edges = []
    for code, relation in enumerate(("cast", "directed_by", "written_by", "genre")):
        for film in sorted(view.out[relation]):
            edges += [[nodes(film), nodes(target), code] for target in sorted(view.out[relation][film])]
    vocabulary = {}
    for name, relation in view.relations.items():
        ids = []
        for label, iri in relation.concepts.items():
            node = nodes(iri)
            nodes.items[node].update({"l": label, "k": "concept", "r": name})
            ids.append(node)
        vocabulary[name] = {"label": relation.label, "concepts": ids}
    names = list(view.relations)
    facts = [[nodes(film), nodes(concept), names.index(relation), round(confidence, 2)]
             for film in sorted(view.plot) for relation, concepts in view.plot[film].items()
             for concept, confidence in sorted(concepts.items())]
    keywords = []
    for film in sorted(view.keywords):
        for label in sorted(view.keywords[film]):
            node = nodes("keyword:" + label)
            nodes.items[node].update({"l": label, "k": "keyword"})
            keywords.append([nodes(film), node])
    return {"edges": edges, "vocabulary": vocabulary, "facts": facts, "keywords": keywords,
            "fallback": view.keyword_fallback}


def build(settings: dict[str, Any] | Any) -> dict[str, Any]:
    qa = settings["qa"]
    views = qa_views(settings)
    plain = {name: plain_view(settings, name) for name in ("base", "enriched")}
    enriched = views["enriched"]
    nodes = Nodes(enriched)
    questions = load_questions(settings, "mixed")
    runs = load_runs(settings.path("qa_runs"))
    max_steps = qa["s2_max_steps"]
    checks = {"replayed": 0, "same_answers": 0, "differ": []}
    oracle = {q["id"]: question_scores({"answers": enriched.ranked(r := enriched.run_steps(q["topic_entities"][0]["iri"], q["gold_steps"])),
                                        "scores": r, "unresolved": []}, q, views["base"])["f1"] for q in questions}
    out_questions = []
    for question in questions:
        qid = question["id"]
        gold = {a["iri"] for a in question["answers"]}
        gold_topic = question["topic_entities"][0]["iri"]
        entry: dict[str, Any] = {
            "id": qid, "q": question["question"], "template": question["template"], "hops": question["hops"],
            "plot": question["plot_constraint"], "kw": question["keyword_equivalent"],
            "gold": [nodes(a["iri"]) for a in question["answers"]], "featured": FEATURED.get(qid), "runs": {},
        }
        reached = enriched.run_steps(gold_topic, question["gold_steps"])
        entry["runs"]["GOLD/enriched"] = {
            "topic": nodes(gold_topic), "walks": [{"text": path_text(question["gold_steps"])}],
            **trace(enriched, nodes, gold_topic, question["gold_steps"], gold, enriched.ranked(reached), False),
            "answers": [[nodes(n), round(reached[n], 4), n in gold] for n in enriched.ranked(reached)],
            "f1": round(oracle[qid], 4),
        }
        for system in ("B0", "B1"):
            record = runs.get(f"{system}_none_mixed", {}).get(qid)
            if record:
                entry["runs"][f"{system}/none"] = {
                    "answers": [[nodes(a), 1.0, a in gold] for a in record["answers"]], "unresolved": record["unresolved"],
                    "f1": round(question_scores(record, question, views["base"])["f1"], 4), "seconds": record.get("seconds")}
        for system in GRAPH_SYSTEMS:
            for graph in ("base", "enriched"):
                record = runs.get(f"{system}_{graph}_mixed", {}).get(qid)
                if record is None:
                    continue
                is_plain = plain_system(settings, system)
                view = plain[graph] if is_plain else views[graph]
                topic = view.link(question["question"])
                f1 = question_scores(record, question, views["base"])["f1"]
                run: dict[str, Any] = {"f1": round(f1, 4), "calls": record.get("calls"), "seconds": record.get("seconds"),
                                       "answers": [[nodes(a), record["scores"].get(a, 1.0), a in gold] for a in record["answers"]],
                                       "topic": nodes(topic) if topic else None}
                if graph == "enriched":
                    run["cause"], _ = classify(system, record, question, view, f1, oracle[qid], max_steps,
                                               bool(qa.get("repair")) and not is_plain)
                tr = record.get("trace", {})
                walks = walks_of(record, system, view, question, topic, max_steps, bool(qa.get("repair")) and not is_plain) if topic else []
                if system in ("S3", "S3F"):
                    run["walks"] = [{"text": text, **({"p": tr["relevance"][i]} if "relevance" in tr else {})}
                                    for i, text in enumerate(tr.get("chosen", []))]
                    run["count"] = tr.get("walks")
                elif system == "S1":
                    run["walks"] = [{"text": walk_text(walks[0])}] if walks and walks[0] else []
                    if tr.get("planned"):
                        run["planned"] = walk_text(tr["planned"])
                else:
                    run["walks"] = [{"text": walk_text(walks[0])}] if walks and walks[0] else []
                    run["objectives"] = tr.get("sub_objectives", [])
                if topic and walks and walks[0]:
                    run.update(trace(view, nodes, topic, walks[0], gold, record["answers"], system == "S2"))
                    checks["replayed"] += 1
                    if set(run["final"]) == {nodes(a) for a in record["answers"]}:
                        checks["same_answers"] += 1
                    else:
                        checks["differ"].append(f"{system}_{graph} {qid}")
                entry["runs"][f"{system}/{graph}"] = run
        out_questions.append(entry)
    logger.info("Replayed %d walks; %d give exactly the stored answers; differ: %s", checks["replayed"], checks["same_answers"],
                checks["differ"][:20])
    graph = graph_data(enriched, nodes)
    return {"nodes": nodes.items, "questions": out_questions, "checks": checks, "graph": graph,
            "systems": {"S1": "one-call plan", "S2": "PoG-style agent", "S3": "LLM picks among existing walks",
                        "S3F": "fine-tuned 0.5B model picks the walk", "B0": "LLM alone", "B1": "BM25 + embeddings",
                        "GOLD": "gold walk"}}


def main() -> None:
    argparse.ArgumentParser(description="Replay the systems' walks for the visual explorer docs/caminhos.html.").parse_args()
    setup_logging()
    settings = load_settings()
    data = build(settings)
    target = settings.root / "docs" / "caminhos_data.js"
    target.write_text("window.WALKS = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    logger.info("Wrote %s (%d KB) for %d questions", target, target.stat().st_size // 1024, len(data["questions"]))


if __name__ == "__main__":
    main()
