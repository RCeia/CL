"""The question-answering systems compared in the project. All share one LLM (p10_qa.llm.QaLlm).

Baselines
  B0  the LLM alone, from memory.
  B1  text retrieval: BM25 + BGE embeddings over one document per film (metadata, keywords, overview), fused with
      reciprocal rank fusion; the LLM answers from the top documents.
  B2  text-to-SPARQL: the LLM writes the query from a description of the schema; rdflib runs it.
Every system sees only the question text: run_qa strips the gold fields, and the topic entity is linked from the text
(GraphView.link). Graph systems write plans in the step language of p0_commons.kg_view.
  S1  one LLM call plans the whole walk; the graph executes it [Shrestha and Kim, 2025].
  S2  Plan-on-Graph agent kept to sub-objectives, memory and reflection [Chen et al., 2024]: one step per call,
      with backtracking when a step leads nowhere.
  S3  graph-constrained reasoning [Luo et al., 2025]: every walk of 1 to qa.s3_max_hops steps that exists from the
      topic is listed and given to the LLM as a JSON-schema enum, so it can only choose real paths; a second call
      picks the answers among the entities those paths reach.
Every system returns ranked answer IRIs with a score: relevance x product of the plot-fact confidences on the path.
"""
import json
import math
import re
import threading
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from p0_commons.config import Settings, read_json, write_json
from p0_commons.kg_view import KEYWORD, TRAVERSAL, GraphView, movie_id_of
from p10_qa.llm import QaLlm

ANSWER_LIST = {"type": "object", "properties": {"answers": {"type": "array", "items": {"type": "string"}, "maxItems": 25}},
               "required": ["answers"], "additionalProperties": False}


def topic_of(question: dict[str, Any], view: GraphView) -> tuple[str | None, str]:
    """The topic entity, linked from the question text (systems never see the gold annotations)."""
    iri = view.link(question["question"])
    return iri, f"{view.label(iri)} ({view.kind(iri)})" if iri else "none found"


def resolve(view: GraphView, names: list[Any]) -> tuple[list[str], list[str]]:
    """Map answer names to graph entities; names that match nothing are kept as unresolved (possible hallucinations)."""
    answers, unresolved = [], []
    for name in names:
        if not isinstance(name, str) or not name.strip():
            continue
        iris = sorted(view.resolve_name(name))
        if iris:
            answers.extend(iri for iri in iris if iri not in answers)
        else:
            unresolved.append(name.strip())
    return answers, unresolved


def result(answers: list[str], scores: dict[str, float] | None = None, unresolved: list[str] | None = None, **trace: Any) -> dict[str, Any]:
    scores = scores or {iri: 1.0 for iri in answers}
    return {"answers": answers, "scores": {iri: round(scores.get(iri, 1.0), 4) for iri in answers},
            "unresolved": unresolved or [], "trace": trace}


# ----------------------------------------------------------------------------------------------------- B0 ----
B0_SYSTEM = (
    "You answer questions about films from your own knowledge. Reply with a JSON object {\"answers\": [...]} that lists "
    "the exact names of the films, people or genres that answer the question, most likely first. "
    "Return an empty list if you do not know."
)


def b0(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    reply = llm.json(B0_SYSTEM, f"Question: {question['question']}", ANSWER_LIST)
    answers, unresolved = resolve(view, reply.get("answers", []))
    return result(answers, unresolved=unresolved, raw=reply.get("answers", []))


# ----------------------------------------------------------------------------------------------------- B1 ----
TOKEN = re.compile(r"\w+")


class Retriever:
    """One document per film; BM25 and BGE embeddings fused by reciprocal rank fusion."""

    def __init__(self, settings: Settings, view: GraphView, llm: QaLlm):
        self.films = sorted(iri for iri, kind in view.types.items() if kind == "film")
        self.docs = [self.document(settings, view, film) for film in self.films]
        self.tokens = [TOKEN.findall(doc.casefold()) for doc in self.docs]
        self.df = Counter(token for tokens in self.tokens for token in set(tokens))
        self.avg_len = sum(map(len, self.tokens)) / len(self.tokens)
        self.llm = llm
        self.vectors = self.embeddings(settings)

    @staticmethod
    def document(settings: Settings, view: GraphView, film: str) -> str:
        details = read_json(settings.path("raw_tmdb") / "movies" / f"{movie_id_of(film)}.json")
        names = lambda relation: ", ".join(sorted(view.label(p) for p in view.out[relation].get(film, ())))
        return (
            f"{details['title']} ({(details.get('release_date') or '')[:4]}). Directed by {names('directed_by')}. "
            f"Written by {names('written_by')}. Cast: {names('cast')}. Genres: {names('genre')}. "
            f"Keywords: {', '.join(sorted(view.keywords.get(film, ())))}. Overview: {details.get('overview', '')}"
        )

    def embeddings(self, settings: Settings) -> list[list[float]]:
        cache = settings.root / "data" / "qa" / "b1_embeddings.json"
        if cache.is_file():
            stored = read_json(cache)
            if stored.get("model") == self.llm.embedding_model and stored.get("docs") == len(self.docs):
                return stored["vectors"]
        vectors = []
        for start in range(0, len(self.docs), 16):
            vectors.extend(self.llm.embed(self.docs[start : start + 16]))
        write_json(cache, {"model": self.llm.embedding_model, "docs": len(self.docs), "vectors": vectors})
        return vectors

    def bm25(self, query: str, k1: float = 1.5, b: float = 0.75) -> list[float]:
        terms = TOKEN.findall(query.casefold())
        n = len(self.docs)
        scores = []
        for tokens in self.tokens:
            counts = Counter(tokens)
            score = 0.0
            for term in terms:
                if counts[term]:
                    idf = math.log(1 + (n - self.df[term] + 0.5) / (self.df[term] + 0.5))
                    score += idf * counts[term] * (k1 + 1) / (counts[term] + k1 * (1 - b + b * len(tokens) / self.avg_len))
            scores.append(score)
        return scores

    def search(self, query: str, k: int) -> list[int]:
        lexical = self.bm25(query)
        vector = self.llm.embed([query])[0]
        norm = math.sqrt(sum(x * x for x in vector)) or 1.0
        semantic = [sum(a * b for a, b in zip(vector, doc)) / (norm * (math.sqrt(sum(x * x for x in doc)) or 1.0)) for doc in self.vectors]
        fused: dict[int, float] = defaultdict(float)
        for ranking in (sorted(range(len(lexical)), key=lambda i: -lexical[i]), sorted(range(len(semantic)), key=lambda i: -semantic[i])):
            for rank, index in enumerate(ranking[:50]):
                fused[index] += 1 / (60 + rank)
        return sorted(fused, key=lambda i: -fused[i])[:k]


B1_SYSTEM = (
    "You answer questions about films using only the documents provided; each document describes one film. "
    "Reply with a JSON object {\"answers\": [...]} with the exact names of the films, people or genres that answer the "
    "question, most likely first. Return an empty list if the documents do not contain the answer."
)


def b1(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    retriever: Retriever = context["retriever"]
    hits = retriever.search(question["question"], context["k"])
    documents = "\n".join(f"[{n + 1}] {retriever.docs[i]}" for n, i in enumerate(hits))
    reply = llm.json(B1_SYSTEM, f"Documents:\n{documents}\n\nQuestion: {question['question']}", ANSWER_LIST)
    answers, unresolved = resolve(view, reply.get("answers", []))
    return result(answers, unresolved=unresolved, raw=reply.get("answers", []), retrieved=[view.label(retriever.films[i]) for i in hits])


# ----------------------------------------------------------------------------------------------------- B2 ----
PREFIXES = (
    "PREFIX schema: <http://schema.org/>\nPREFIX kl: <http://example.org/kl/ontology#>\n"
    "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\nPREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
)


def schema_text(view: GraphView) -> str:
    lines = [
        "Prefixes: schema: <http://schema.org/>, kl: <http://example.org/kl/ontology#>, skos: <http://www.w3.org/2004/02/skos/core#>.",
        "Classes: kl:Film, kl:Person, kl:Genre. Every film, person and genre has schema:name.",
        "Film properties: schema:actor (a kl:Person), schema:director (a kl:Person), kl:writer (a kl:Person), "
        "schema:genre (a kl:Genre), schema:keywords (a keyword node with schema:name, lowercase TMDB tags).",
    ]
    if view.relations:
        lines.append(
            "Plot properties of a film; their values are SKOS concepts with skos:prefLabel \"...\"@en "
            "(match them with ?c skos:prefLabel \"value\"@en):"
        )
        lines += [f"- kl:{name}: {', '.join(relation.concepts)}" for name, relation in view.relations.items()]
    return "\n".join(lines)


B2_SYSTEM = (
    "You translate a question about films into one SPARQL query over the RDF graph described below. "
    "Reply with a JSON object {\"sparql\": \"...\"}. The query must be SELECT DISTINCT ?answer WHERE { ... } and bind "
    "?answer to the IRIs of the answer entities (not their names). Start from the topic entity IRI you are given; "
    "never return the topic entity itself. Do not write PREFIX lines; they are added for you.\n"
    "Properties point from the film to the person: ?film schema:director ?person, ?film schema:actor ?person.\n"
    "Example (films directed by the topic whose protagonist is a doctor):\n"
    "SELECT DISTINCT ?answer WHERE { ?answer schema:director <TOPIC> . ?answer kl:protagonistOccupation ?c . "
    "?c skos:prefLabel \"doctor\"@en . }\n"
    "Example (actors of films directed by the topic that have a keyword containing 'dream'):\n"
    "SELECT DISTINCT ?answer WHERE { ?film schema:director <TOPIC> ; schema:actor ?answer ; schema:keywords ?k . "
    "?k schema:name ?name . FILTER(CONTAINS(?name, \"dream\")) }"
)
SPARQL_SCHEMA = {"type": "object", "properties": {"sparql": {"type": "string"}}, "required": ["sparql"], "additionalProperties": False}


def run_sparql(view: GraphView, query: str, timeout: float = 30.0) -> tuple[list[str], str | None]:
    query = PREFIXES + "\n".join(line for line in query.splitlines() if not line.strip().upper().startswith("PREFIX"))
    box: dict[str, Any] = {}

    def work() -> None:
        try:
            box["rows"] = [row for row in view.graph.query(query)]
        except Exception as error:  # parse or evaluation error goes back to the LLM
            box["error"] = f"{type(error).__name__}: {str(error)[:300]}"

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        return [], "timeout"
    if "error" in box:
        return [], box["error"]
    values = []
    for row in box["rows"]:
        bindings = row.asdict() if hasattr(row, "asdict") else {}
        value = bindings.get("answer", row[0] if len(row) else None)
        if value is not None:
            values.append(str(value))
    return values, None


def b2(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    topic, topic_text = topic_of(question, view)
    iri_text = f", IRI <{topic}>" if topic else ""
    user = f"{schema_text(view)}\n\nTopic entity: {topic_text}{iri_text}\nQuestion: {question['question']}"
    attempts = []
    for _ in range(2):
        reply = llm.json(B2_SYSTEM, user, SPARQL_SCHEMA)
        query = str(reply.get("sparql", ""))
        values, error = run_sparql(view, query)
        attempts.append({"sparql": query, "error": error, "rows": len(values)})
        if error is None and values:
            break
        problem = f"failed with: {error}" if error else "returned no results"
        user += (f"\n\nYour previous query {problem}:\n{query}\nCheck the property directions, use the exact topic IRI "
                 "and match plot values with skos:prefLabel. Write a corrected query.")
    answers = [v for v in dict.fromkeys(values) if v in view.types and v != topic]
    names, _ = resolve(view, [v for v in values if not v.startswith("http")])
    answers += [iri for iri in names if iri not in answers and iri != topic]
    return result(answers, attempts=attempts)


# ------------------------------------------------------------------------------------- step language ----
def step_schema(view: GraphView) -> dict[str, Any]:
    relations = [*TRAVERSAL, *view.filter_relations(), ""]
    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": ["follow", "filter", "exclude"]},
            "relation": {"type": "string", "enum": relations},
            "value": {"type": "string"},
            "via": {"type": "string", "enum": [*TRAVERSAL, ""]},
            "path": {"type": "array", "items": {"type": "string", "enum": list(TRAVERSAL)}, "maxItems": 4},
        },
        "required": ["op", "relation", "value", "via", "path"],
        "additionalProperties": False,
    }


STEP_HELP = (
    "Steps start at the topic entity:\n"
    "- {\"op\": \"follow\", \"relation\": R} moves to the entities linked by relation R.\n"
    "- {\"op\": \"filter\", \"relation\": F, \"value\": V, \"via\": R} keeps the current entities that match filter F = V. "
    "Filters test films; when the current entities are people, set via to the relation that leads to their films "
    "(for example starred_in), otherwise leave via empty.\n"
    "- {\"op\": \"exclude\", \"path\": [R, ...]} removes the entities reached from the topic by that path "
    "(for example films the topic directed).\n"
    "The topic entity is never an answer. Unused fields are empty strings or empty lists."
)

S1_SYSTEM = (
    "You answer questions over a film knowledge graph by planning a walk through it. Reply with a JSON object "
    "{\"steps\": [...]}; the entities left after the last step are the answer.\n" + STEP_HELP + "\n"
    "Example. Question: Which actors who worked with Jane Doe starred in a film whose protagonist is a doctor? "
    "(topic Jane Doe, a person) -> steps: follow directed; follow cast; filter protagonistOccupation = doctor via starred_in.\n"
    "Example. Question: Which films not directed by Jane Doe star actors from films directed by Jane Doe? -> steps: "
    "follow directed; follow cast; follow starred_in; exclude [directed].\n"
    "Example. Question: Which other films were directed by the director of Film X? (topic Film X, a film) -> steps: "
    "follow directed_by; follow directed.\n"
    "Each follow must fit the entities you are at: from films use cast, directed_by, written_by or genre; from people "
    "use starred_in, directed or wrote. Use only relations and filter values listed for this graph. If the graph lacks "
    "a needed plot filter, use the keyword filter."
)


def s1(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    topic, topic_text = topic_of(question, view)
    if topic is None:
        return result([], topic=None)
    schema = {"type": "object", "properties": {"steps": {"type": "array", "items": step_schema(view), "minItems": 1, "maxItems": 6}},
              "required": ["steps"], "additionalProperties": False}
    reply = llm.json(S1_SYSTEM, f"{view.catalog_text()}\n\nTopic entity: {topic_text}\nQuestion: {question['question']}", schema)
    planned = [step for step in reply.get("steps", []) if isinstance(step, dict)]
    steps = view.repaired(topic, planned) if context.get("repair") else planned
    nodes = view.run_steps(topic, steps)
    return result(view.ranked(nodes), nodes, steps=steps, **({"planned": planned} if steps != planned else {}))


# ----------------------------------------------------------------------------------------------------- S2 ----
S2_DECOMPOSE = (
    "Split the question into at most 4 short sub-objectives that a walk through a film knowledge graph must reach, "
    "in order. Reply with a JSON object {\"sub_objectives\": [...]}."
)
S2_STEP = (
    "You answer a question by exploring a film knowledge graph one step at a time. Each turn you see the "
    "sub-objectives, your memory of earlier steps and the current entities, and you choose one action:\n"
    "- follow: move to the entities linked by a relation;\n"
    "- filter: keep the current entities that match a filter value (for people, via the relation to their films);\n"
    "- backtrack: undo the last step if it went the wrong way;\n"
    "- answer: the current entities are the answer.\n"
    "Reply with a JSON object {\"thought\": \"...\", \"action\": ..., \"relation\": ..., \"value\": ..., \"via\": ...}; "
    "unused fields are empty strings. Use only the options listed; filters use only filter relations.\n"
    "Choose answer as soon as the current entities are the kind the question asks for and every condition in the "
    "question has been applied. Never apply the same filter twice."
)


def expected_kind(text: str) -> str:
    lowered = text.lower()
    if "which genres" in lowered:
        return "genres"
    if lowered.startswith(("who ", "which actors", "which people", "which directors")):
        return "people"
    return "films"


def expected_role(text: str) -> str | None:
    """The relation that reaches the people a question asks for, read from its wording (who directed -> directed_by,
    who wrote -> written_by, which actors -> cast); None when the wording does not say."""
    lowered = text.lower()
    if lowered.startswith(("who directed", "which directors")):
        return "directed_by"
    if lowered.startswith(("who wrote", "which writers")):
        return "written_by"
    if lowered.startswith("which actors"):
        return "cast"
    return None


def ends_as_asked(view: GraphView, topic: str, path: list[dict[str, Any]], text: str) -> bool:
    """The walk ends on the kind of entity the question asks for and, for people, reaches them by the asked role."""
    wanted = {"films": "film", "people": "person", "genres": "genre"}[expected_kind(text)]
    if {view.kind(n) for n in view.run_steps(topic, path)} != {wanted}:
        return False
    role = expected_role(text) if wanted == "person" else None
    last = next((step["relation"] for step in reversed(path) if step["op"] == "follow"), None)
    return role is None or last == role


def s2(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    topic, topic_text = topic_of(question, view)
    if topic is None:
        return result([], topic=None)
    limit = context["listed"]
    plan = llm.json(S2_DECOMPOSE, f"Topic entity: {topic_text}\nQuestion: {question['question']}",
                    {"type": "object", "properties": {"sub_objectives": {"type": "array", "items": {"type": "string"}, "maxItems": 4}},
                     "required": ["sub_objectives"], "additionalProperties": False})
    objectives = [str(o) for o in plan.get("sub_objectives", [])][:4]
    schema = {
        "type": "object",
        "properties": {
            "thought": {"type": "string", "maxLength": 300},
            "action": {"type": "string", "enum": ["follow", "filter", "backtrack", "answer"]},
            "relation": {"type": "string", "enum": [*TRAVERSAL, *view.filter_relations(), ""]},
            "value": {"type": "string"},
            "via": {"type": "string", "enum": [*TRAVERSAL, ""]},
        },
        "required": ["thought", "action", "relation", "value", "via"],
        "additionalProperties": False,
    }
    current: dict[str, float] = {topic: 1.0}
    history: list[dict[str, float]] = []
    memory: list[str] = []
    actions = []
    for _ in range(context["max_steps"]):
        user = s2_state(view, question, topic_text, objectives, memory, current, topic, limit)
        reply = llm.json(S2_STEP, user, schema)
        action = reply.get("action", "answer")
        actions.append({k: reply.get(k, "") for k in ("action", "relation", "value", "via")})
        if action == "answer":
            break
        if action == "backtrack":
            if history:
                current = history.pop()
                memory.append("Backtracked to the previous entities.")
            continue
        if action == "follow" and reply.get("relation") in TRAVERSAL:
            step = {"op": "follow", "relation": view.typed(current, reply["relation"]) if context.get("repair") else reply["relation"]}
        elif action == "filter" and reply.get("relation") in view.filter_relations():
            step = {"op": "filter", "relation": reply["relation"], "value": reply.get("value", ""), "via": reply.get("via", "")}
            if any(line.startswith(f"filter {step['relation']} = {step['value']}") for line in memory):
                break  # repeating an applied filter means the walk is finished
        else:
            if kind_matches(view, current, question):
                break  # an unusable action once the entities have the asked kind: stop and answer
            memory.append(f"Invalid action {action} {reply.get('relation', '')}; nothing changed.")
            continue
        nxt = run_from(view, current, step, topic)
        if not nxt:  # reflection: a dead end is undone automatically and remembered
            memory.append(f"{describe(step)} led to no entities; stayed where I was.")
            continue
        history.append(current)
        current = nxt
        memory.append(f"{describe(step)} -> {len(current)} entities, e.g. {', '.join(view.label(i) for i in view.ranked(current)[:5])}.")
    current.pop(topic, None)
    return result(view.ranked(current), current, sub_objectives=objectives, actions=actions)


def kind_matches(view: GraphView, nodes: dict[str, float], question: dict[str, Any]) -> bool:
    wanted = {"films": "film", "people": "person", "genres": "genre"}[expected_kind(question["question"])]
    return bool(nodes) and all(view.kind(n) == wanted for n in nodes)


def run_from(view: GraphView, nodes: dict[str, float], step: dict[str, Any], topic: str) -> dict[str, float]:
    if step["op"] == "follow":
        out = view.follow(nodes, step["relation"])
    elif step["relation"] in view.filter_relations():
        out = view.filter(nodes, step["relation"], str(step.get("value", "")), step.get("via") or None)
    else:
        out = {}
    out.pop(topic, None)
    return out


def describe(step: dict[str, Any]) -> str:
    if step["op"] == "follow":
        return f"follow {step['relation']}"
    via = f" via {step['via']}" if step.get("via") else ""
    return f"filter {step['relation']} = {step.get('value', '')}{via}"


def s2_state(view: GraphView, question: dict[str, Any], topic_text: str, objectives: list[str], memory: list[str],
             current: dict[str, float], topic: str, limit: int) -> str:
    kinds = Counter(view.kind(i) for i in current)
    names = ", ".join(view.label(i) for i in view.ranked(current)[:limit])
    follow = []
    for relation, spec in TRAVERSAL.items():
        reached = view.follow(current, relation)
        reached.pop(topic, None)
        if reached:
            follow.append(f"{relation} ({spec[4]}): {len(reached)} entities")
    films = [i for i in current if view.kind(i) == "film"]
    via = ""
    if not films:
        films = [f for i in current for f in view.out["starred_in"].get(i, ())]
        via = " (people: use via starred_in or directed)"
    values = Counter(pair for film in films for pair in view.plot_values(film))
    filters = [f"{relation} = {value} ({count})" for (relation, value), count in values.most_common(limit)]
    applied = [line.split(" -> ")[0] for line in memory if line.startswith("filter") and " -> " in line]
    return (
        f"Question: {question['question']}\nTopic entity: {topic_text}\n"
        f"The question asks for: {expected_kind(question['question'])}\n"
        f"Sub-objectives: {'; '.join(objectives) or '-'}\nMemory: {' | '.join(memory[-6:]) or 'nothing yet'}\n"
        f"Conditions already applied: {'; '.join(applied) or 'none'}\n"
        f"Current entities ({len(current)}; {dict(kinds)}): {names}\n"
        f"Options to follow: {'; '.join(follow) or 'none'}\n"
        f"Filter values present{via}: {'; '.join(filters) or 'none'}; keyword = <any text>\n"
        "Choose the next action."
    )


# ----------------------------------------------------------------------------------------------------- S3 ----
def path_text(steps: list[dict[str, Any]]) -> str:
    return " > ".join(describe(step) for step in steps)


def enumerate_paths(view: GraphView, topic: str, max_hops: int = 3, cap: int = 1000) -> list[list[dict[str, Any]]]:
    """Walks from the topic that exist in the graph, of every length from 1 to `max_hops` steps (the question's own
    length is not known): only follows, or follows plus one filter at the end or before the last follow. Hub-to-hub
    moves are avoided by the relation types (genre is only a final step). Shorter walks come first."""
    by_length: dict[int, list[tuple[list[str], dict[str, float]]]] = {0: [([], {topic: 1.0})]}
    for length in range(1, max_hops + 1):
        grown = []
        for relations, nodes in by_length[length - 1]:
            if relations and relations[-1] == "genre":
                continue
            for relation in TRAVERSAL:
                reached = view.follow(nodes, relation)
                reached.pop(topic, None)
                if reached:
                    grown.append(([*relations, relation], reached))
        by_length[length] = grown
    candidates: list[list[dict[str, Any]]] = []
    for hops in range(1, max_hops + 1):
        candidates += [[{"op": "follow", "relation": r} for r in relations] for relations, _ in by_length[hops]]
        for relations, nodes in by_length[hops - 1]:
            candidates += filter_variants(view, [{"op": "follow", "relation": r} for r in relations], nodes, [])
        if hops >= 2:
            for relations, nodes in by_length[hops - 2]:
                head = [{"op": "follow", "relation": r} for r in relations]
                for relation in ("directed_by", "cast", "written_by", "genre"):
                    if any(view.out[relation].get(n) for n in nodes if view.kind(n) == "film"):
                        candidates += filter_variants(view, head, nodes, [{"op": "follow", "relation": relation}], films_only=True)
    seen, paths = set(), []
    for path in candidates:
        key = path_text(path)
        if key not in seen and view.run_steps(topic, path):
            seen.add(key)
            paths.append(path)
            if len(paths) >= cap:
                break
    return paths


def filter_variants(view: GraphView, head: list[dict[str, Any]], nodes: dict[str, float], tail: list[dict[str, Any]],
                    films_only: bool = False) -> list[list[dict[str, Any]]]:
    variants = []
    kinds = {view.kind(n) for n in nodes}
    routes = [("", [n for n in nodes if view.kind(n) == "film"])] if "film" in kinds else []
    if not films_only and "person" in kinds:
        routes += [(via, [f for n in nodes for f in view.out[via].get(n, ())]) for via in ("starred_in", "directed")]
    for via, films in routes:
        values = Counter(pair for film in films for pair in view.plot_values(film))
        keywords = Counter(keyword for film in films for keyword in view.keywords.get(film, ()))
        options = [(relation, value) for (relation, value), _ in values.most_common()] + [(KEYWORD, k) for k, _ in keywords.most_common(15)]
        for relation, value in options:
            step = {"op": "filter", "relation": relation, "value": value, "via": via}
            variants.append([*head, step, *tail])
    return variants


S3_PATHS = (
    "You answer a question over a film knowledge graph. Below are walks that really exist in the graph, starting at "
    "the topic entity. Choose the walks (at most {k}, best first) whose end entities answer the question. Reply with a "
    "JSON object {{\"paths\": [...]}} copying the walks exactly."
)
S3_ANSWER = (
    "You answer a question over a film knowledge graph. You are given walks from the topic entity and the entities "
    "each walk reaches. Choose the entities that answer the question. Reply with a JSON object {\"answers\": [...]} "
    "copying entity names exactly; an empty list if none fits."
)
# Optional guidance (qa.s3_guide): what the steps mean, with examples whose names are invented.
S3_GUIDE = (
    "\nHow to read a walk: 'follow R' moves along relation R (from films: cast, directed_by, written_by, genre; from "
    "people: starred_in, directed, wrote); 'filter F = V' keeps the films whose plot fact F is V, or whose TMDB keyword "
    "contains V; 'via R' tests the films a person is linked to by R. Every condition in the question must be a step, "
    "and the walk must end on the kind of entity the question asks for. Prefer a plot filter to a keyword when both fit.\n"
    "Examples (invented names):\n"
    "- Which films directed by Jane Doe whose protagonist is a doctor? -> follow directed > filter protagonistOccupation = doctor\n"
    "- Which actors who worked with Jane Doe starred in a film set in outer space? -> follow directed > follow cast > "
    "filter settingEnvironment = outer space via starred_in\n"
    "- Who directed a film starring John Roe that is about revenge? -> follow starred_in > filter theme = revenge > follow directed_by\n"
    "- Which other films starring actors from Film X are set in World War II? -> follow cast > follow starred_in > "
    "filter timePeriod = World War II"
)


def walk_line(view: GraphView, topic: str, path: list[dict[str, Any]], sizes: bool) -> str:
    if not sizes:
        return f"- {path_text(path)}"
    reached = view.run_steps(topic, path)
    kinds = Counter(view.kind(i) for i in reached)
    sizes_text = ", ".join(f"{n} {kind}" + ("s" if n > 1 else "") for kind, n in kinds.most_common())
    return f"- {path_text(path)}  [{sizes_text}]"


def s3(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    topic, topic_text = topic_of(question, view)
    if topic is None:
        return result([], topic=None)
    paths = enumerate_paths(view, topic, context["max_hops"], context["max_walks"])
    if context.get("s3_kind"):  # keep the walks that end on the kind (and role) of entity the question's wording asks for
        paths = [p for p in paths if ends_as_asked(view, topic, p, question["question"])] or paths
    if not paths:
        return result([], walks=0)
    texts = [path_text(p) for p in paths]
    k = context["paths"]
    reply = llm.json(
        S3_PATHS.format(k=k) + (S3_GUIDE if context.get("s3_guide") else ""),
        f"Topic entity: {topic_text}\nQuestion: {question['question']}\nWalks:\n"
        + "\n".join(walk_line(view, topic, p, context.get("s3_sizes", False)) for p in paths),
        {"type": "object", "properties": {"paths": {"type": "array", "items": {"type": "string", "enum": texts}, "minItems": 1, "maxItems": k}},
         "required": ["paths"], "additionalProperties": False},
    )
    chosen = [paths[texts.index(t)] for t in dict.fromkeys(reply.get("paths", [])) if t in texts][:k]
    scores: dict[str, float] = {}
    evidence = []
    for rank, path in enumerate(chosen):
        relevance = 1.0 - 0.2 * rank
        reached = view.run_steps(topic, path)
        for iri, score in reached.items():
            scores[iri] = max(scores.get(iri, 0.0), relevance * score)
        evidence.append(f"Walk {rank + 1}: {path_text(path)} -> {', '.join(view.label(i) for i in view.ranked(reached)[: context['listed']])}")
    if not scores:
        return result([], walks=len(paths), chosen=[path_text(p) for p in chosen])
    if context.get("s3_select") == "walk1":  # no second call: every entity the best walk reaches
        top = view.run_steps(topic, chosen[0])
        return result(view.ranked(top), top, walks=len(paths), chosen=[path_text(p) for p in chosen])
    candidates = view.ranked(scores)[:60]
    labels = list(dict.fromkeys(view.label(i) for i in candidates))
    reply = llm.json(
        S3_ANSWER,
        f"Topic entity: {topic_text}\nQuestion: {question['question']}\n" + "\n".join(evidence),
        {"type": "object", "properties": {"answers": {"type": "array", "items": {"type": "string", "enum": labels}, "maxItems": 25}},
         "required": ["answers"], "additionalProperties": False},
    )
    picked = set(reply.get("answers", []))
    answers = [iri for iri in candidates if view.label(iri) in picked]
    return result(answers, scores, walks=len(paths), chosen=[path_text(p) for p in chosen])


# ---------------------------------------------------------------------------------------------------- S3F ----
def s3f(question: dict[str, Any], view: GraphView, llm: QaLlm, context: dict[str, Any]) -> dict[str, Any]:
    """S3 with the proposal's GCR variant: the fine-tuned path model (p10_qa/path_model.py) writes the walk, constrained
    to S3's closed list of existing walks; the answers are the entities of its best walk, each scored by the walk's
    probability under the model (relevance) times the plot-fact confidences on it (the proposal's path score, alpha = 1).
    The shared LLM is not called."""
    topic, topic_text = topic_of(question, view)
    if topic is None:
        return result([], topic=None)
    paths = enumerate_paths(view, topic, context["max_hops"], context["max_walks"])
    if context.get("s3_kind"):
        paths = [p for p in paths if ends_as_asked(view, topic, p, question["question"])] or paths
    if not paths:
        return result([], walks=0)
    texts = [path_text(p) for p in paths]
    ranked = context["path_model"].rank(question["question"], topic_text, texts, context.get("s3f_beams") or 5)
    if not ranked:
        return result([], walks=len(paths), chosen=[])
    best, relevance = ranked[0]
    top = view.run_steps(topic, paths[texts.index(best)])
    scores = {iri: relevance * score for iri, score in top.items()}
    return result(view.ranked(scores), scores, walks=len(paths), chosen=[w for w, _ in ranked],
                  relevance=[round(r, 6) for _, r in ranked])


SYSTEMS: dict[str, Callable[..., dict[str, Any]]] = {"B0": b0, "B1": b1, "B2": b2, "S1": s1, "S2": s2, "S3": s3, "S3F": s3f}
USES_GRAPH = {"B0": False, "B1": False, "B2": True, "S1": True, "S2": True, "S3": True, "S3F": True}
