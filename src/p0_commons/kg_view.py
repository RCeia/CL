"""An in-memory view of the base or enriched graph that the question-answering systems walk.

Relations get short names (`cast`, `starred_in`, `directed_by`, ...) and plans are lists of steps:
    {"op": "follow", "relation": "directed"}
    {"op": "filter", "relation": "protagonistOccupation", "value": "journalist", "via": "starred_in"}
    {"op": "exclude", "path": ["directed"]}
Each reached node carries a score: the product of the confidences of the plot facts on its best path (metadata
edges count as 1). The base view has no plot relations; both views offer the `keyword` filter (TMDB keywords).
"""
import re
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
INVERSE = {"cast": "starred_in", "starred_in": "cast", "directed_by": "directed", "directed": "directed_by",
           "written_by": "wrote", "wrote": "written_by"}


class GraphView:
    def __init__(self, graph: rdflib.Graph, relations: list[PlotRelation], ontology_ns: str, enriched: bool, name: str,
                 min_confidence: float = 0.0, keyword_fallback: float = 0.0):
        self.name = name
        self.enriched = enriched
        self.min_confidence = min_confidence
        # A plot filter also accepts a film whose TMDB keyword has the value as a whole word, with this (low) score,
        # when the extracted facts miss it (0 = plot facts only).
        self.keyword_fallback = keyword_fallback
        self._words: dict[str, re.Pattern[str]] = {}
        self._values: dict[str, list[tuple[str, str]]] = {}
        self.graph = graph
        self.ontology_ns = ontology_ns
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
            if min_confidence > 0:  # facts below the threshold are left out of the walks
                for relations_of_film in self.plot.values():
                    for name, concepts in relations_of_film.items():
                        for concept in [c for c, conf in concepts.items() if conf < min_confidence]:
                            del concepts[concept]

        self.by_name: dict[str, set[str]] = defaultdict(set)
        for iri, kind in self.types.items():
            if iri in self.labels:
                self.by_name[self.labels[iri].casefold().strip()].add(iri)
        self._mentions: list[tuple[str, re.Pattern[str]]] | None = None

    # ---------- catalog -------------------------------------------------------------------------------------
    def filter_relations(self) -> list[str]:
        return [*self.relations, KEYWORD]

    def label(self, iri: str) -> str:
        return self.labels.get(iri, iri.rsplit("/", 1)[-1])

    def kind(self, iri: str) -> str:
        return self.types.get(iri, "entity")

    def resolve_name(self, name: str) -> set[str]:
        return set(self.by_name.get(name.casefold().strip(), set()))

    def link(self, text: str) -> str | None:
        """Entity linking from the question text alone: the longest film or person name written in the text (same
        case, whole words). Names shared by several entities are skipped, since the text cannot tell them apart."""
        if self._mentions is None:
            names: dict[str, set[str]] = defaultdict(set)
            for iri, kind in self.types.items():
                if kind in ("film", "person") and iri in self.labels and len(self.labels[iri].strip()) > 1:
                    names[self.labels[iri].strip()].add(iri)
            self._mentions = [(next(iter(iris)), re.compile(rf"(?<!\w){re.escape(name)}(?!\w)"))
                              for name, iris in sorted(names.items(), key=lambda item: -len(item[0])) if len(iris) == 1]
        for iri, pattern in self._mentions:
            if pattern.search(text):
                return iri
        return None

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
        score = self.plot.get(film, {}).get(relation, {}).get(concept, 0.0) if concept else 0.0
        if self.keyword_fallback > score and self.has_keyword_word(film, value):
            score = self.keyword_fallback
        return score

    def plot_values(self, film: str) -> list[tuple[str, str]]:
        """(relation, value) pairs a plot filter accepts for this film: its extracted facts, plus, with the keyword
        fallback, the vocabulary values written as whole words in its TMDB keywords."""
        if film not in self._values:
            pairs = [(relation, self.label(concept)) for relation, concepts in self.plot.get(film, {}).items() for concept in concepts]
            if self.keyword_fallback:
                seen = set(pairs)
                pairs += [(name, label) for name, relation in self.relations.items() for label in relation.concepts
                          if (name, label) not in seen and self.has_keyword_word(film, label)]
            self._values[film] = pairs
        return self._values[film]

    def has_keyword_word(self, film: str, value: str) -> bool:
        needle = value.casefold().strip()
        if not needle:
            return False
        if needle not in self._words:
            self._words[needle] = re.compile(rf"(?<!\w){re.escape(needle)}(?!\w)")
        return any(self._words[needle].search(keyword) for keyword in self.keywords.get(film, ()))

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

    def typed(self, nodes: dict[str, float], relation: str) -> str:
        """The relation, or its inverse when only the inverse starts from the kind of the current entities (a plan that
        says `directed_by` while standing on a person means `directed`)."""
        kinds = {self.kind(node) for node in nodes}
        if kinds and TRAVERSAL[relation][2] not in kinds and relation in INVERSE and TRAVERSAL[INVERSE[relation]][2] in kinds:
            return INVERSE[relation]
        return relation

    def repaired(self, topic: str, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The plan with every follow turned to the direction that fits the entities reached so far."""
        out, nodes = [], {topic: 1.0}
        for step in steps:
            if step.get("op") == "follow" and step.get("relation") in TRAVERSAL:
                step = {**step, "relation": self.typed(nodes, step["relation"])}
            out.append(step)
            nodes = self.run_steps(topic, out, keep_topic=True)
        return out

    def run_steps(self, topic: str, steps: list[dict[str, Any]], keep_topic: bool = False) -> dict[str, float]:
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
        if not keep_topic:
            nodes.pop(topic, None)
        return nodes

    # ---------- the same plan as SPARQL ---------------------------------------------------------------------
    def to_sparql(self, topic: str, steps: list[dict[str, Any]]) -> str | None:
        """The plan as one SPARQL SELECT over this graph, with the answers of run_steps (the scores, products of the
        plot-fact confidences, are read from the kl:PlotFact nodes apart). None when the plan reaches nothing but the
        topic, which run_steps drops."""
        predicate = {"actor": "schema:actor", "director": "schema:director", "writer": "kl:writer", "genre": "schema:genre"}
        counter = iter(range(1, 10_000))

        def edge(source: str, relation: str, target: str) -> str:
            local, inverse, *_ = TRAVERSAL[relation]
            return f"{target} {predicate[local]} {source} ." if inverse else f"{source} {predicate[local]} {target} ."

        def match(film: str, relation: str, value: str) -> str | None:
            n = next(counter)
            needle = value.casefold().strip()
            if relation == KEYWORD:
                if not needle:
                    return None
                return f'{film} schema:keywords ?k{n} . ?k{n} schema:name ?kn{n} . FILTER(CONTAINS(LCASE(STR(?kn{n})), {literal(needle)}))'
            options = []
            concept = self.concept(relation, value)
            if concept and self.min_confidence > 0:
                options.append(f"?pf{n} rdf:subject {film} ; rdf:predicate kl:{relation} ; rdf:object <{concept}> ; kl:confidence ?c{n} . "
                               f"FILTER(?c{n} >= {self.min_confidence})")
            elif concept:
                options.append(f"{film} kl:{relation} <{concept}> .")
            if self.keyword_fallback and needle:
                word = "".join("\\" + c if c in "\\.?*+{}()[]^$|" else c for c in needle)
                pattern = r"(^|\W)" + word + r"(\W|$)"
                options.append(f"{film} schema:keywords ?w{n} . ?w{n} schema:name ?wn{n} . "
                               f"FILTER(REGEX(LCASE(STR(?wn{n})), {literal(pattern)}))")
            return " UNION ".join(f"{{ {o} }}" for o in options) if options else None

        lines, current = [], f"<{topic}>"
        for step in steps:
            op = step.get("op")
            if op == "follow" and step.get("relation") in TRAVERSAL:
                target = f"?n{next(counter)}"
                lines.append(edge(current, step["relation"], target))
                current = target
            elif op == "filter":
                if step.get("relation") not in self.filter_relations():
                    lines.append("FILTER(false)")
                    continue
                relation, value = step["relation"], str(step.get("value", ""))
                via = step.get("via") if step.get("via") in TRAVERSAL else None
                film = f"?f{next(counter)}"
                if match(film, relation, value) is None:  # nothing can pass this filter
                    lines.append("FILTER(false)")
                    continue
                films = edge(current, via, film) if via else f"{{ {edge(current, 'starred_in', film)} }} UNION {{ {edge(current, 'directed', film)} }}"
                kind = f"?kind{next(counter)}"  # (rdflib mis-evaluates a NOT EXISTS nested in EXISTS, so the kinds are named)
                lines.append(f"FILTER EXISTS {{ {{ {current} a kl:Film . {match(current, relation, value)} }} UNION "
                             f"{{ {current} a {kind} . FILTER({kind} IN (kl:Person, kl:Genre)) {films} {match(film, relation, value)} }} }}")
            elif op == "exclude":
                path = [r for r in step.get("path", []) if r in TRAVERSAL]
                if path:
                    node, chain = f"<{topic}>", []
                    for i, relation in enumerate(path):
                        target = current if i == len(path) - 1 else f"?x{next(counter)}"
                        chain.append(edge(node, relation, target))
                        node = target
                    # run_steps drops the topic from the excluded set, so the topic itself is never excluded
                    lines.append(f"FILTER NOT EXISTS {{ {' '.join(chain)} FILTER({current} != <{topic}>) }}")
        if not current.startswith("?"):
            return None
        lines.append(f"FILTER({current} != <{topic}>)")
        body = "\n  ".join(lines)
        return (f"PREFIX schema: <{SCHEMA}>\nPREFIX kl: <{self.ontology_ns}>\nPREFIX rdf: <{RDF}>\n"
                f"SELECT DISTINCT {current} WHERE {{\n  {body}\n}}")

    def reach(self, topic: str, depth: int) -> set[str]:
        """Everything reachable from the topic in at most `depth` metadata hops (used for faithfulness)."""
        seen, frontier = {topic}, {topic}
        for _ in range(depth):
            frontier = {target for node in frontier for relation in TRAVERSAL for target in self.out[relation].get(node, ())} - seen
            seen |= frontier
        return seen - {topic}

    def ranked(self, nodes: dict[str, float]) -> list[str]:
        return sorted(nodes, key=lambda iri: (-nodes[iri], self.label(iri)))


def literal(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def load_views(settings: Settings, names: tuple[str, ...] = ("base", "enriched"), min_confidence: float = 0.0,
               keyword_fallback: float = 0.0) -> dict[str, GraphView]:
    rdf = settings.path("rdf")
    relations = load_relations(settings.path("ontology"), settings.path("plot_vocabulary"), settings["iris"]["ontology"])
    views = {}
    for name in names:
        graph = rdflib.Graph()
        graph.parse(rdf / "base.ttl")
        graph.parse(settings.path("plot_vocabulary"))
        if name == "enriched":
            graph.parse(rdf / "enriched.ttl")
        enriched = name == "enriched"
        views[name] = GraphView(graph, relations, settings["iris"]["ontology"], enriched, name, min_confidence,
                                keyword_fallback if enriched else 0.0)
    return views


def load_view(settings: Settings, name: str, min_confidence: float = 0.0, keyword_fallback: float = 0.0) -> GraphView:
    return load_views(settings, (name,), min_confidence, keyword_fallback)[name]


def qa_views(settings: Settings, names: tuple[str, ...] = ("base", "enriched")) -> dict[str, GraphView]:
    """The views the question-answering systems walk, with the options chosen on the development sets."""
    qa = settings["qa"]
    return load_views(settings, names, qa.get("min_confidence") or 0.0, qa.get("keyword_fallback") or 0.0)


def plain_system(settings: Settings, system: str) -> bool:
    """Systems that keep the original executor (no direction repair, no keyword fallback): qa.plain_systems, chosen on
    the development sets."""
    return system in (settings["qa"].get("plain_systems") or ())


def plain_view(settings: Settings, name: str) -> GraphView:
    return load_view(settings, name, settings["qa"].get("min_confidence") or 0.0, 0.0)


def film_iri(settings: Settings, movie_id: int | str) -> str:
    return f"{settings['iris']['resource']}film/{movie_id}"


def movie_id_of(iri: str) -> str:
    return iri.rstrip("/").rsplit("/", 1)[-1]


def raw_movie(settings: Settings, movie_id: str) -> Path:
    return settings.path("raw_tmdb") / "movies" / f"{movie_id}.json"
