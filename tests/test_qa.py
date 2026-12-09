import pytest
import rdflib

from p0_commons.config import write_json
from p0_commons.kg_view import GraphView
from p0_commons.plot_schema import load_relations
from p4_base_kg.build_base_kg import build as build_base
from p7_enriched_kg.build_enriched_kg import build as build_enriched
from p10_qa import systems
from p10_qa.llm import PromptTooLong, QaLlm
from p10_qa.qa_metrics import bootstrap, question_scores, risk_coverage
from p10_qa.run_qa import public, subset

RES = "http://example.org/kl/resource/"
CONCEPT = "http://example.org/kl/concept/"


@pytest.fixture(scope="module")
def views(prepared):
    rdf = prepared.path("rdf")
    build_base(prepared, rdf / "base.ttl")
    facts = [
        {"movie_id": 900001, "title": "t", "relation": "protagonistOccupation", "relation_iri": "http://example.org/kl/ontology#protagonistOccupation",
         "concept": CONCEPT + "occupation/detective", "value": "detective", "support": 4, "samples": 5, "confidence": 0.8},
    ]
    write_json(prepared.path("extraction") / "facts.json", {"model": "fake", "run_id": "r", "facts": facts})
    build_enriched(prepared, rdf / "enriched.ttl")
    relations = load_relations(prepared.path("ontology"), prepared.path("plot_vocabulary"), prepared["iris"]["ontology"])
    graphs = {}
    for name in ("base", "enriched"):
        graph = rdflib.Graph().parse(rdf / "base.ttl").parse(prepared.path("plot_vocabulary"))
        if name == "enriched":
            graph.parse(rdf / "enriched.ttl")
        graphs[name] = GraphView(graph, relations, prepared["iris"]["ontology"], name == "enriched", name)
    return graphs


DIRECTOR = RES + "person/200"
FILM = RES + "film/900001"


def test_steps_follow_filter_and_score(views):
    steps = [{"op": "follow", "relation": "directed"}, {"op": "filter", "relation": "protagonistOccupation", "value": "detective"}]
    assert views["enriched"].run_steps(DIRECTOR, steps) == {FILM: 0.8}
    assert views["base"].run_steps(DIRECTOR, steps) == {}  # no plot relations in the base graph
    assert FILM in views["base"].run_steps(DIRECTOR, steps[:1])
    excluded = views["base"].run_steps(DIRECTOR, [{"op": "follow", "relation": "directed"}, {"op": "exclude", "path": ["directed"]}])
    assert excluded == {}


def test_person_filter_uses_their_films(views):
    view = views["enriched"]
    actors = view.run_steps(FILM, [{"op": "follow", "relation": "cast"},
                                   {"op": "filter", "relation": "protagonistOccupation", "value": "detective", "via": "starred_in"}])
    assert actors and all(view.kind(a) == "person" for a in actors)


class FakeLlm:
    def __init__(self, replies):
        self.replies = list(replies)
        self.model = "fake"
        self.calls = 0

    def json(self, system, user, schema):
        self.calls += 1
        return self.replies.pop(0)


def question(text="Which films directed by Director Person whose protagonist is a detective?", hops=2, answers=(FILM,)):
    return {"id": "M1", "question": text, "hops": hops, "template": "dir_films",
            "topic_entities": [{"iri": DIRECTOR, "label": "x"}], "answers": [{"iri": a, "label": a} for a in answers]}


def test_s1_executes_the_planned_steps(views):
    plan = {"steps": [{"op": "follow", "relation": "directed", "value": "", "via": "", "path": []},
                      {"op": "filter", "relation": "protagonistOccupation", "value": "detective", "via": "", "path": []}]}
    out = systems.s1(public(question()), views["enriched"], FakeLlm([plan]), {})
    assert out["answers"] == [FILM] and out["scores"][FILM] == 0.8


def test_s3_can_only_choose_existing_walks(views):
    view = views["enriched"]
    paths = systems.enumerate_paths(view, DIRECTOR, 3)
    texts = [systems.path_text(p) for p in paths]
    lengths = {len(p) for p in paths}
    assert "follow directed > filter protagonistOccupation = detective" in texts and {1, 2} <= lengths
    llm = FakeLlm([{"paths": ["follow directed > filter protagonistOccupation = detective", "made up walk"]},
                   {"answers": [view.label(FILM)]}])
    out = systems.s3(public(question()), view, llm, {"paths": 3, "listed": 40, "max_hops": 3, "max_walks": 1000})
    assert out["answers"] == [FILM] and llm.calls == 2


def test_systems_see_only_the_question_text(views):
    view = views["enriched"]
    seen = public(question())
    assert set(seen) == {"id", "question"}
    assert view.link(seen["question"]) == DIRECTOR
    assert view.link("Which films are about nothing in particular?") is None
    assert systems.s1({"id": "x", "question": "Which films are about nothing?"}, view, FakeLlm([]), {})["answers"] == []


def test_direction_repair_and_confidence_threshold(views, prepared):
    view = views["enriched"]
    wrong = [{"op": "follow", "relation": "directed_by"}, {"op": "filter", "relation": "protagonistOccupation", "value": "detective"}]
    assert view.run_steps(DIRECTOR, wrong) == {}
    fixed = view.repaired(DIRECTOR, wrong)
    assert fixed[0]["relation"] == "directed" and view.run_steps(DIRECTOR, fixed) == {FILM: 0.8}
    plan = {"steps": [{**step, "value": step.get("value", ""), "via": "", "path": []} for step in wrong]}
    out = systems.s1(public(question()), view, FakeLlm([plan]), {"repair": True})
    assert out["answers"] == [FILM] and out["trace"]["planned"][0]["relation"] == "directed_by"
    strict = GraphView(view.graph, load_relations(prepared.path("ontology"), prepared.path("plot_vocabulary"), prepared["iris"]["ontology"]),
                       prepared["iris"]["ontology"], True, "enriched", min_confidence=0.9)
    assert strict.run_steps(DIRECTOR, fixed) == {}  # the 0.8 fact is below the threshold


def test_s3_options_guide_sizes_and_top_walk(views):
    view = views["enriched"]
    walk = "follow directed > filter protagonistOccupation = detective"
    assert systems.walk_line(view, DIRECTOR, [{"op": "follow", "relation": "directed"}], True).endswith("film]")
    llm = FakeLlm([{"paths": [walk]}])
    context = {"paths": 3, "listed": 40, "max_hops": 3, "max_walks": 1000, "s3_guide": True, "s3_sizes": True, "s3_select": "walk1",
               "s3_kind": True}
    out = systems.s3(public(question()), view, llm, context)
    assert out["answers"] == [FILM] and llm.calls == 1


def test_answer_type_from_the_wording(views):
    view = views["enriched"]
    assert systems.expected_role("Who directed a film starring X that is about revenge?") == "directed_by"
    assert systems.expected_role("Which actors starred alongside X?") == "cast"
    assert systems.expected_role("Which films did X direct?") is None
    film_cast = [{"op": "follow", "relation": "directed"}, {"op": "follow", "relation": "cast"}]
    film_directors = [{"op": "follow", "relation": "directed"}, {"op": "follow", "relation": "directed_by"}]
    assert systems.ends_as_asked(view, DIRECTOR, film_cast, "Which actors starred in films directed by Director Person?")
    assert not systems.ends_as_asked(view, DIRECTOR, film_cast, "Who directed films by Director Person?")
    assert not systems.ends_as_asked(view, DIRECTOR, film_directors, "Which films directed by Director Person?")


def test_long_prompts_are_refused_not_cut():
    llm = QaLlm("http://localhost:1/v1", "m", "e", 0.0, 100, 1.0, context_tokens=1000)
    with pytest.raises(PromptTooLong):
        llm.json("s", "x" * 4000, {})
    assert llm.calls == 0 and llm.max_prompt_chars == 4001


def test_b0_unknown_names_are_unresolved(views):
    out = systems.b0(question(), views["base"], FakeLlm([{"answers": ["Fixture Film One", "Not A Real Film"]}]), {})
    assert out["answers"] == [FILM] and out["unresolved"] == ["Not A Real Film"]


def test_scores_bootstrap_and_risk_coverage(views):
    view = views["base"]
    record = {"answers": [FILM], "scores": {FILM: 0.8}, "unresolved": ["Ghost"], "calls": 1, "seconds": 1.0}
    row = question_scores(record, question(), view)
    assert row["hits1"] == 1.0 and row["precision"] == 0.5 and row["recall"] == 1.0 and row["hallucinated"] == 1
    test = bootstrap([0.0, 0.0, 1.0], [1.0, 1.0, 1.0], 200, 1)
    assert test["delta"] == pytest.approx(2 / 3, abs=1e-3) and test["p_b_better"] > 0.5
    curve = risk_coverage([(record, question())], view)
    assert curve[0]["coverage"] == 1.0 and curve[-1]["coverage"] == 0.0


def test_subset_is_stratified_and_stable():
    items = [{"id": f"T{i:03d}", "template": "a" if i % 2 else "b"} for i in range(20)]
    first, second = subset(items, 6, 1), subset(items, 6, 1)
    assert first == second and {q["template"] for q in first} == {"a", "b"}


PLANS = [
    [{"op": "follow", "relation": "directed"}],
    [{"op": "follow", "relation": "directed"}, {"op": "filter", "relation": "protagonistOccupation", "value": "detective"}],
    [{"op": "follow", "relation": "directed"}, {"op": "follow", "relation": "cast"},
     {"op": "filter", "relation": "protagonistOccupation", "value": "detective", "via": "starred_in"}],
    [{"op": "follow", "relation": "directed"}, {"op": "follow", "relation": "cast"}, {"op": "follow", "relation": "starred_in"},
     {"op": "exclude", "path": ["directed"]}],
    [{"op": "follow", "relation": "directed"}, {"op": "filter", "relation": "protagonistOccupation", "value": "astronaut"}],
]


@pytest.mark.parametrize("graph", ["base", "enriched"])
def test_plans_compile_to_equivalent_sparql(views, graph):
    view = views[graph]
    for steps in PLANS:
        query = view.to_sparql(DIRECTOR, steps)
        got = {str(row[0]) for row in view.graph.query(query)} if query else set()
        assert got == set(view.run_steps(DIRECTOR, steps)), steps
    assert view.to_sparql(DIRECTOR, [{"op": "filter", "relation": "protagonistOccupation", "value": "detective"}]) is None


def test_audit_candidates_and_recomputed_answers(views):
    from p9_questions.mixed_audit import answers_with, candidate_films

    view = views["base"]
    steps = [{"op": "follow", "relation": "directed"}, {"op": "filter", "relation": "protagonistOccupation", "value": "detective"}]
    films = candidate_films(view, DIRECTOR, steps)
    assert FILM in films and films == set(view.run_steps(DIRECTOR, steps[:1]))
    assert answers_with(view, DIRECTOR, steps, lambda film: film == FILM) == {FILM}
    assert answers_with(view, DIRECTOR, steps, lambda film: False) == set()
    via = [{"op": "follow", "relation": "directed"}, {"op": "follow", "relation": "cast"},
           {"op": "filter", "relation": "protagonistOccupation", "value": "detective", "via": "starred_in"}]
    actors = answers_with(view, DIRECTOR, via, lambda film: film == FILM)
    assert actors and all(FILM in view.out["starred_in"].get(a, ()) for a in actors)
    assert candidate_films(view, DIRECTOR, via) >= {FILM}


class FakePathModel:
    def __init__(self, pick):
        self.pick = pick
        self.seen = []

    def rank(self, question, topic, walks, beams):
        self.seen = list(walks)
        return [(walk, 0.5) for walk in walks if walk == self.pick]


def test_s3f_takes_the_model_walk(views):
    view = views["enriched"]
    walk = "follow directed > filter protagonistOccupation = detective"
    model = FakePathModel(walk)
    context = {"max_hops": 3, "max_walks": 1000, "path_model": model, "s3_kind": True}
    out = systems.s3f(public(question()), view, FakeLlm([]), context)
    assert out["answers"] == [FILM] and out["scores"][FILM] == pytest.approx(0.4)  # walk probability x fact confidence
    assert walk in model.seen and "made up walk" not in model.seen
    assert systems.s3f(public(question()), view, FakeLlm([]), {**context, "path_model": FakePathModel("nothing")})["answers"] == []


def test_walk_replay_shows_what_each_step_kept(views):
    from p10_qa.walk_traces import Nodes, trace

    steps = [{"op": "follow", "relation": "directed"},
             {"op": "filter", "relation": "protagonistOccupation", "value": "detective"}]
    view = views["enriched"]
    nodes = Nodes(view)
    out = trace(view, nodes, DIRECTOR, steps, {FILM}, [FILM], pop_each=False)
    film = nodes(FILM)
    assert out["final"] == [film] and [nodes(n) for n in view.run_steps(DIRECTOR, steps)] == [film]
    follow, plot_filter = out["steps"]
    assert [film, 1.0, True] in follow["nodes"]  # on the way to the answer
    assert plot_filter["ev"][str(film)] == {"src": "fact", "c": 0.8}  # kept by the extracted fact, 4 of 5 samples
    assert out["lost"] == []
    base = views["base"]
    base_nodes = Nodes(base)
    lost = trace(base, base_nodes, DIRECTOR, steps, {FILM}, [], pop_each=False)
    assert lost["final"] == [] and lost["lost"] == [[base_nodes(FILM), None]]  # the base graph has no plot relation


def test_graph_export_has_what_the_3d_page_rebuilds_walks_from(views):
    from p10_qa.walk_traces import Nodes, graph_data

    view = views["enriched"]
    nodes = Nodes(view)
    graph = graph_data(view, nodes)
    film, director, detective = nodes(FILM), nodes(DIRECTOR), nodes(CONCEPT + "occupation/detective")
    assert [film, director, 1] in graph["edges"]  # code 1 = directed_by; the page adds the inverse (directed)
    relation = list(graph["vocabulary"]).index("protagonistOccupation")
    assert [film, detective, relation, 0.8] in graph["facts"]  # the extracted fact, 4 of 5 samples
    assert detective in graph["vocabulary"]["protagonistOccupation"]["concepts"]
    assert nodes.items[detective]["k"] == "concept" and nodes.items[detective]["l"] == "detective"
    linked = {k for f, k in graph["keywords"] if f == film}
    assert {nodes.items[k]["l"] for k in linked} == set(view.keywords.get(FILM, ()))
    assert all(nodes.items[k]["k"] == "keyword" for k in linked)
    assert graph["fallback"] == view.keyword_fallback
