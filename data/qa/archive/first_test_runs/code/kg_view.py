"""An in-memory view of the base or enriched graph that the question-answering systems walk.

Relations get short names (`cast`, `starred_in`, `directed_by`, ...) and plans are lists of steps:
    {"op": "follow", "relation": "directed"}
    {"op": "filter", "relation": "protagonistOccupation", "value": "journalist", "via": "starred_in"}
    {"op": "exclude", "path": ["directed"]}
Each reached node carries a score: the product of the confidences of the plot facts on its best path (metadata
edges count as 1). The base view has no plot relations; both views offer the `keyword` filter (TMDB keywords).
"""
from collections import defaultdict
from pathlib import Path
from typing import Any

import rdflib
from rdflib.namespace import RDF, SKOS

from p0_commons.config import Settings
from p0_commons.plot_schema import PlotRelation, load_relations

SCHEMA = rdflib.Namespace("http://schema.org/")

TRAVERSAL = {
    # name: (predicate local name, inverse?, from type, to type, description)
    "cast": ("actor", False, "film", "person", "film -> its actors"),
    "starred_in": ("actor", True, "person", "film", "person -> films they acted in"),
    "directed_by": ("director", False, "film", "person", "film -> its directors"),
    "directed": ("director", True, "person", "film", "person -> films they directed"),
    "written_by": ("writer", False, "film", "person", "film -> its writers"),
    "wrote": ("writer", True, "person", "film", "person -> films they wrote"),
    "genre": ("genre", False, "film", "genre", "film -> its genres"),
}
KEYWORD = "keyword"


class GraphView:
    def __init__(self, graph: rdflib.Graph, relations: list[PlotRelation], ontology_ns: str, enriched: bool, name: str):
        self.name = name
        self.enriched = enriched
        self.graph = graph
        kl = rdflib.Namespace(ontology_ns)
        self.relations = {relation.name: relation for relation in relations} if enriched else {}
        predicates = {"actor": SCHEMA.actor, "director": SCHEMA.director, "writer": kl.writer, "genre": SCHEMA.genre}

        self.labels: dict[str, str] = {}
        self.types: dict[str, str] = {}
        for subject, value in graph.subject_objects(SCHEMA.name):
            self.labels.setdefault(str(subject), str(value))
        for cls, kind in ((kl.Film, "film"), (kl.Person, "person"), (kl.Genre, "genre")):
            for subject in graph.subjects(RDF.type, cls):
                self.types[str(subject)] = kind
        for concept, label in graph.subject_objects(SKOS.prefLabel):
            if getattr(label, "language", None) in (None, "en"):
                self.labels.setdefault(str(concept), str(label))

        self.out: dict[str, dict[str, set[str]]] = {name: defaultdict(set) for name in TRAVERSAL}
        for name, (local, inverse, *_rest) in TRAVERSAL.items():
            for subject, obj in graph.subject_objects(predicates[local]):
                source, target = (str(obj), str(subject)) if inverse else (str(subject), str(obj))
                self.out[name][source].add(target)

        self.keywords: dict[str, set[str]] = defaultdict(set)
        for film, keyword in graph.subject_objects(SCHEMA.keywords):
            label = graph.value(keyword, SCHEMA.name)
            if label is not None:
                self.keywords[str(film)].add(str(label).casefold())

        # plot[film][relation][concept] = confidence
        self.plot: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
        if enriched:
            for relation in relations:
                for film, concept in graph.subject_objects(rdflib.URIRef(relation.iri)):
                    self.plot[str(film)][relation.name][str(concept)] = 1.0
            for fact in graph.subjects(RDF.type, kl.PlotFact):
                film, predicate, concept = (graph.value(fact, p) for p in (RDF.subject, RDF.predicate, RDF.object))
                confidence = graph.value(fact, kl.confidence)
                name = str(predicate).removeprefix(ontology_ns)
                if film is not None and name in self.relations and confidence is not None:
                    self.plot[str(film)][name][str(concept)] = float(confidence)

        self.by_name: dict[str, set[str]] = defaultdict(set)
        for iri, kind in self.types.items():
            if iri in self.labels:
                self.by_name[self.labels[iri].casefold().strip()].add(iri)

    # ---------- catalog -------------------------------------------------------------------------------------
    def filter_relations(self) -> list[str]:
        return [*self.relations, KEYWORD]

    def label(self, iri: str) -> str:
        return self.labels.get(iri, iri.rsplit("/", 1)[-1])

    def kind(self, iri: str) -> str:
        return self.types.get(iri, "entity")

    def resolve_name(self, name: str) -> set[str]:
        return set(self.by_name.get(name.casefold().strip(), set()))

    def concept(self, relation: str, value: str) -> str | None:
        plot_relation = self.relations.get(relation)
        return plot_relation.resolve(value) if plot_relation else None

    def catalog_text(self) -> str:
        lines = ["Relations to follow:"]
        lines += [f"- {name}: {spec[4]}" for name, spec in TRAVERSAL.items()]
        lines.append("Filters (keep the current entities that match; for people, use `via` to test their films):")
        lines.append(f"- {KEYWORD}: the film has a TMDB keyword containing the value (free text)")
        for name, relation in self.relations.items():
            lines.append(f"- {name} ({relation.label}): one of {', '.join(relation.concepts)}")
        return "\n".join(lines)

    # ---------- execution -----------------------------------------------------------------------------------
    def follow(self, nodes: dict[str, float], relation: str) -> dict[str, float]:
        result: dict[str, float] = {}
        for node, score in nodes.items():
            for target in self.out.get(relation, {}).get(node, ()):
                result[target] = max(result.get(target, 0.0), score)
        return result

    def match(self, film: str, relation: str, value: str) -> float:
        if relation == KEYWORD:
            needle = value.casefold().strip()
            return 1.0 if needle and any(needle in keyword for keyword in self.keywords.get(film, ())) else 0.0
        concept = self.concept(relation, value)
        if concept is None:
            return 0.0
        return self.plot.get(film, {}).get(relation, {}).get(concept, 0.0)

    def films_of(self, node: str, via: str | None) -> set[str] | tuple[str, ...]:
        """The films a filter tests for a node: the film itself, or a person's films (via the given relation, or
        every film they acted in or directed when no relation is given)."""
        if self.kind(node) == "film":
            return (node,)
        if via in TRAVERSAL:
            return self.out[via].get(node, set())
        return self.out["starred_in"].get(node, set()) | self.out["directed"].get(node, set())

    def filter(self, nodes: dict[str, float], relation: str, value: str, via: str | None = None) -> dict[str, float]:
        result: dict[str, float] = {}
        for node, score in nodes.items():
            films = self.films_of(node, via)
            best = max((self.match(film, relation, value) for film in films), default=0.0)
            if best > 0:
                result[node] = score * best
        return result

    def run_steps(self, topic: str, steps: list[dict[str, Any]]) -> dict[str, float]:
        nodes: dict[str, float] = {topic: 1.0}
        for step in steps:
            op = step.get("op")
            if op == "follow" and step.get("relation") in TRAVERSAL:
                nodes = self.follow(nodes, step["relation"])
            elif op == "filter":
                if step.get("relation") not in self.filter_relations():
                    nodes = {}  # a filter on a relation this graph lacks matches nothing
                else:
                    via = step.get("via") if step.get("via") in TRAVERSAL else None
                    nodes = self.filter(nodes, step["relation"], str(step.get("value", "")), via)
            elif op == "exclude":
                path = [{"op": "follow", "relation": r} for r in step.get("path", []) if r in TRAVERSAL]
                excluded = set(self.run_steps(topic, path)) if path else set()
                nodes = {node: score for node, score in nodes.items() if node not in excluded}
        nodes.pop(topic, None)
        return nodes

    def reach(self, topic: str, depth: int) -> set[str]:
        """Everything reachable from the topic in at most `depth` metadata hops (used for faithfulness)."""
        seen, frontier = {topic}, {topic}
        for _ in range(depth):
            frontier = {target for node in frontier for relation in TRAVERSAL for target in self.out[relation].get(node, ())} - seen
            seen |= frontier
        return seen - {topic}

    def ranked(self, nodes: dict[str, float]) -> list[str]:
        return sorted(nodes, key=lambda iri: (-nodes[iri], self.label(iri)))


def load_views(settings: Settings, names: tuple[str, ...] = ("base", "enriched")) -> dict[str, GraphView]:
    rdf = settings.path("rdf")
    relations = load_relations(settings.path("ontology"), settings.path("plot_vocabulary"), settings["iris"]["ontology"])
    views = {}
    for name in names:
        graph = rdflib.Graph()
        graph.parse(rdf / "base.ttl")
        graph.parse(settings.path("plot_vocabulary"))
        if name == "enriched":
            graph.parse(rdf / "enriched.ttl")
        views[name] = GraphView(graph, relations, settings["iris"]["ontology"], name == "enriched", name)
    return views


def load_view(settings: Settings, name: str) -> GraphView:
    return load_views(settings, (name,))[name]


def film_iri(settings: Settings, movie_id: int | str) -> str:
    return f"{settings['iris']['resource']}film/{movie_id}"


def movie_id_of(iri: str) -> str:
    return iri.rstrip("/").rsplit("/", 1)[-1]


def raw_movie(settings: Settings, movie_id: str) -> Path:
    return settings.path("raw_tmdb") / "movies" / f"{movie_id}.json"
