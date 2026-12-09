"""Score every question-answering run and run the comparisons of the proposal.

    python src/p10_qa/qa_metrics.py

Per run: Hits@1, strict precision/recall/F1 on entity IRIs, answered rate, hallucination rate (answer names that are
not entities of the graph), unsupported rate (as the proposal defines hallucination: answers not in the graph or, for
B1, not named in the documents it retrieved), faithfulness (answers reachable from the topic entity within the
question's hops), LLM calls and seconds per question. Comparisons use a paired bootstrap over the same questions:
  H1   each graph system (and B2) on the base graph vs the enriched graph, mixed questions; template = control
       H1-no-keyword: the same pairs on the mixed questions the TMDB keywords alone cannot answer
  H2   unsupported rate of each graph system on the enriched graph vs B0 and B1 (the proposal's H2), and F1 vs B0-B2
  RQ2  S1 vs S2 vs S3 on the enriched graph
  H3   risk-coverage: answers kept only if their score (relevance x plot-fact confidences) reaches a threshold; the
       precision of the kept answers against removing as many answers at random (which keeps the precision unchanged)
Writes reports/qa/qa_results.json, qa_results.md and risk_coverage.png.
"""
import argparse
import json
import logging
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from p0_commons.config import Settings, load_settings, setup_logging, write_json
from p0_commons.kg_view import GraphView, load_view
from p10_qa.run_qa import load_questions

logger = logging.getLogger(__name__)

THRESHOLDS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def load_runs(folder: Path) -> dict[str, dict[str, dict[str, Any]]]:
    runs = {}
    for path in sorted(folder.glob("*.jsonl")):
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        runs[path.stem] = {record["id"]: record for record in records}
    return runs


def question_scores(record: dict[str, Any], question: dict[str, Any], view: GraphView, threshold: float = 0.0,
                    outside_context: int = 0) -> dict[str, float]:
    gold = {answer["iri"] for answer in question["answers"]}
    answers = [iri for iri in record["answers"] if record["scores"].get(iri, 1.0) >= threshold]
    unresolved = record.get("unresolved", []) if threshold == 0.0 else []
    predicted = len(answers) + len(unresolved)
    right = len(set(answers) & gold)
    precision = right / predicted if predicted else 0.0
    recall = right / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    topic = question["topic_entities"][0]["iri"]
    reachable = view.reach(topic, max(1, int(question.get("hops", 1))))
    grounded = sum(1 for iri in answers if iri in reachable)
    return {
        "hits1": 1.0 if answers and answers[0] in gold else 0.0,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "answered": 1.0 if predicted else 0.0,
        "predicted": predicted,
        "hallucinated": len(unresolved),
        "unsupported": len(unresolved) + outside_context,
        "grounded": grounded,
        "calls": record.get("calls", 0),
        "seconds": record.get("seconds", 0.0),
    }


def summarise(rows: list[dict[str, float]]) -> dict[str, Any]:
    n = len(rows)
    if not n:
        return {"questions": 0}
    predicted = sum(r["predicted"] for r in rows)
    return {
        "questions": n,
        "hits1": round(sum(r["hits1"] for r in rows) / n, 4),
        "f1": round(sum(r["f1"] for r in rows) / n, 4),
        "precision": round(sum(r["precision"] for r in rows) / n, 4),
        "recall": round(sum(r["recall"] for r in rows) / n, 4),
        "answered": round(sum(r["answered"] for r in rows) / n, 4),
        "hallucination_rate": round(sum(r["hallucinated"] for r in rows) / predicted, 4) if predicted else 0.0,
        "unsupported_rate": round(sum(r.get("unsupported", r["hallucinated"]) for r in rows) / predicted, 4) if predicted else 0.0,
        "faithfulness": round(sum(r["grounded"] for r in rows) / predicted, 4) if predicted else None,
        "calls_per_question": round(sum(r["calls"] for r in rows) / n, 2),
        "seconds_per_question": round(sum(r["seconds"] for r in rows) / n, 2),
    }


def bootstrap(a: list[float], b: list[float], samples: int, seed: int) -> dict[str, Any]:
    """Paired bootstrap of mean(b) - mean(a) over the same questions."""
    rng = random.Random(seed)
    n = len(a)
    diffs = []
    for _ in range(samples):
        idx = [rng.randrange(n) for _ in range(n)]
        diffs.append(sum(b[i] - a[i] for i in idx) / n)
    diffs.sort()
    return {
        "questions": n,
        "delta": round(sum(b) / n - sum(a) / n, 4),
        "ci95": [round(diffs[int(0.025 * samples)], 4), round(diffs[int(0.975 * samples) - 1], 4)],
        "p_b_better": round(sum(d > 0 for d in diffs) / samples, 4),
    }


def ratio_bootstrap(a: list[tuple[float, float]], b: list[tuple[float, float]], samples: int, seed: int) -> dict[str, Any]:
    """Paired bootstrap of a ratio of sums (e.g. unsupported answers / answers), b minus a, over the same questions."""
    rng = random.Random(seed)
    n = len(a)
    ratio = lambda rows, idx: (sum(rows[i][0] for i in idx) / den) if (den := sum(rows[i][1] for i in idx)) else 0.0
    every = range(n)
    diffs = sorted(ratio(b, idx) - ratio(a, idx) for idx in ([rng.randrange(n) for _ in every] for _ in range(samples)))
    return {"questions": n, "a_value": round(ratio(a, every), 4), "b_value": round(ratio(b, every), 4),
            "delta": round(ratio(b, every) - ratio(a, every), 4),
            "ci95": [round(diffs[int(0.025 * samples)], 4), round(diffs[int(0.975 * samples) - 1], 4)],
            "p_b_better": round(sum(d < 0 for d in diffs) / samples, 4)}  # better = fewer unsupported answers


def context_misses(settings: Settings, view: GraphView, record: dict[str, Any], cache: dict[str, str]) -> int:
    """B1 answers that are graph entities but are not named in the documents it retrieved (answered from memory)."""
    from p10_qa.systems import Retriever

    films = [iri for label in record.get("trace", {}).get("retrieved", []) for iri in view.resolve_name(label) if view.kind(iri) == "film"]
    text = " ".join(cache.setdefault(film, Retriever.document(settings, view, film)) for film in films).casefold()
    return sum(1 for iri in record["answers"] if view.label(iri).casefold() not in text)


def abstention(record_rows: list[tuple[dict[str, Any], dict[str, Any]]], samples: int, seed: int) -> list[dict[str, Any]]:
    """H3 as the proposal states it: does dropping the answers whose score is below a threshold raise the precision of
    the answers kept, and at what cost? Dropping the same number of answers at random keeps the precision unchanged in
    expectation, so the gain over threshold 0 is the gain over random abstention (paired bootstrap over questions)."""
    counts = []  # per question, per threshold: (right answers kept, answers kept, gold answers)
    for record, question in record_rows:
        gold = {answer["iri"] for answer in question["answers"]}
        kept = [[iri for iri in record["answers"] if record["scores"].get(iri, 1.0) >= t] for t in THRESHOLDS]
        counts.append([(len(set(k) & gold), len(k), len(gold)) for k in kept])
    n, rng = len(counts), random.Random(seed)
    precision = lambda idx, k: (sum(counts[i][k][0] for i in idx) / kept) if (kept := sum(counts[i][k][1] for i in idx)) else None
    resamples = [[rng.randrange(n) for _ in range(n)] for _ in range(samples)]
    every = range(n)
    curve = []
    for k, threshold in enumerate(THRESHOLDS):
        diffs = sorted(d for idx in resamples if (d := _gap(precision(idx, k), precision(idx, 0))) is not None)
        kept_k, kept_0 = sum(c[k][1] for c in counts), sum(c[0][1] for c in counts)
        curve.append({
            "threshold": threshold,
            "answers_kept": round(kept_k / kept_0, 4) if kept_0 else None,
            "questions_answered": round(sum(1 for c in counts if c[k][1]) / n, 4) if n else None,
            "precision_kept": None if precision(every, k) is None else round(precision(every, k), 4),
            "recall": round(sum(c[k][0] for c in counts) / max(1, sum(c[k][2] for c in counts)), 4),
            "gain_vs_random": _gap(precision(every, k), precision(every, 0), 4),
            "ci95": [round(diffs[int(0.025 * len(diffs))], 4), round(diffs[int(0.975 * len(diffs)) - 1], 4)] if diffs else None,
        })
    return curve


def _gap(a: float | None, b: float | None, digits: int | None = None) -> float | None:
    if a is None or b is None:
        return None
    return round(a - b, digits) if digits else a - b


def comparisons(question_sets: list[str]) -> list[tuple[str, str, str, str]]:
    pairs = []
    for qset in question_sets:
        hypothesis = "H1" if qset.startswith("mixed") else "H1-control"
        for system in ("S1", "S2", "S3", "S3F", "B2"):
            pairs.append((hypothesis, qset, f"{system}_base_{qset}", f"{system}_enriched_{qset}"))
        for system in ("S1", "S2", "S3", "S3F"):
            for baseline in (f"B0_none_{qset}", f"B1_none_{qset}", f"B2_enriched_{qset}"):
                pairs.append(("H2", qset, baseline, f"{system}_enriched_{qset}"))
        pairs += [("RQ2", qset, f"S1_enriched_{qset}", f"S2_enriched_{qset}"), ("RQ2", qset, f"S1_enriched_{qset}", f"S3_enriched_{qset}"),
                  ("RQ2", qset, f"S2_enriched_{qset}", f"S3_enriched_{qset}"), ("RQ2", qset, f"S3_enriched_{qset}", f"S3F_enriched_{qset}")]
    return pairs


def risk_coverage(record_rows: list[tuple[dict[str, Any], dict[str, Any]]], view: GraphView) -> list[dict[str, Any]]:
    curve = []
    for threshold in THRESHOLDS:
        rows = [question_scores(record, question, view, threshold) for record, question in record_rows]
        answered = [r for r in rows if r["answered"]]
        curve.append({
            "threshold": threshold,
            "coverage": round(len(answered) / len(rows), 4) if rows else 0.0,
            "risk": round(1 - sum(r["hits1"] for r in answered) / len(answered), 4) if answered else None,
            "precision_answered": round(sum(r["precision"] for r in answered) / len(answered), 4) if answered else None,
            "f1_all": round(sum(r["f1"] for r in rows) / len(rows), 4) if rows else 0.0,
        })
    return curve


def run(settings: Settings, runs_dir: Path | None = None, out: Path | None = None, dev: bool = False) -> dict[str, Any]:
    view = load_view(settings, "base")  # metadata (used for reachability) is the same in both graphs
    sets = ["mixed_dev", "template_dev"] if dev else ["mixed", "template"]
    mixed = sets[0]
    questions = {name: {q["id"]: q for q in load_questions(settings, name)} for name in sets}
    runs = load_runs(runs_dir or settings.path("qa_runs"))
    results: dict[str, Any] = {"runs": {}, "by_group": {}, "comparisons": [], "risk_coverage": {}}
    per_question: dict[str, dict[str, dict[str, float]]] = {}
    documents: dict[str, str] = {}
    for name, records in runs.items():
        qset = name.split("_", 2)[2]  # <system>_<graph>_<question set>
        if qset not in questions:
            continue
        rows = {qid: question_scores(record, questions[qset][qid], view,
                                     outside_context=context_misses(settings, view, record, documents) if name.startswith("B1_") else 0)
                for qid, record in records.items() if qid in questions[qset]}
        per_question[name] = rows
        results["runs"][name] = {**summarise(list(rows.values())), "errors": sum(1 for r in records.values() if r.get("error"))}
        groups: dict[str, list[dict[str, float]]] = defaultdict(list)
        for qid, row in rows.items():
            q = questions[qset][qid]
            groups[f"hops={q['hops']}"].append(row)
            if qset == mixed:
                groups[f"template={q['template']}"].append(row)
                groups[f"relation={q['plot_constraint']['relation']}"].append(row)
                groups[f"keyword_equivalent={q['keyword_equivalent']}"].append(row)
        results["by_group"][name] = {group: summarise(rows_) for group, rows_ in sorted(groups.items())}

    samples, seed = settings["qa"]["bootstrap_samples"], settings["benchmark"]["seed"]
    for hypothesis, qset, a, b in comparisons(sets):
        if a in per_question and b in per_question:
            shared = sorted(set(per_question[a]) & set(per_question[b]))
            if shared:
                test = bootstrap([per_question[a][q]["f1"] for q in shared], [per_question[b][q]["f1"] for q in shared], samples, seed)
                results["comparisons"].append({"hypothesis": hypothesis, "questions": qset, "a": a, "b": b, "metric": "f1", **test})
    # H1 "beyond keywords": the same base-vs-enriched pairs on the mixed questions the TMDB keywords alone cannot answer
    plot_only = {qid for qid, q in questions[mixed].items() if not q["keyword_equivalent"]}
    for system in ("S1", "S2", "S3", "S3F", "B2"):
        a, b = f"{system}_base_{mixed}", f"{system}_enriched_{mixed}"
        if a in per_question and b in per_question:
            shared = sorted(set(per_question[a]) & set(per_question[b]) & plot_only)
            if shared:
                test = bootstrap([per_question[a][q]["f1"] for q in shared], [per_question[b][q]["f1"] for q in shared], samples, seed)
                results["comparisons"].append({"hypothesis": "H1-no-keyword", "questions": mixed, "a": a, "b": b, "metric": "f1", **test})

    results["hallucination"] = []
    for qset in sets:
        for system in ("S1", "S2", "S3", "S3F"):
            for baseline in ("B0", "B1"):
                a, b = f"{baseline}_none_{qset}", f"{system}_enriched_{qset}"
                if a in per_question and b in per_question:
                    shared = sorted(set(per_question[a]) & set(per_question[b]))
                    rows_a = [(per_question[a][q]["unsupported"], per_question[a][q]["predicted"]) for q in shared]
                    rows_b = [(per_question[b][q]["unsupported"], per_question[b][q]["predicted"]) for q in shared]
                    results["hallucination"].append({"hypothesis": "H2", "questions": qset, "a": a, "b": b, "metric": "unsupported_rate",
                                                     **ratio_bootstrap(rows_a, rows_b, samples, seed)})

    results["abstention"] = {}
    for system in ("S1", "S2", "S3", "S3F"):
        name = f"{system}_enriched_{mixed}"
        if name in runs:
            pairs = [(record, questions[mixed][qid]) for qid, record in runs[name].items() if qid in questions[mixed]]
            results["risk_coverage"][name] = risk_coverage(pairs, view)
            results["abstention"][name] = abstention(pairs, samples, seed)

    out = out or settings.path("reports_qa")
    write_json(out / "qa_results.json", results)
    (out / "qa_results.md").write_text(markdown(results), encoding="utf-8")
    plot(results["risk_coverage"], out / "risk_coverage.png")
    return results


def pct(value: Any) -> str:
    return "–" if value is None else f"{100 * value:.1f}%"


def short(name: str) -> str:
    """<system>_<graph>_<question set> -> <system>_<graph>"""
    return "_".join(name.split("_", 2)[:2])


def markdown(results: dict[str, Any]) -> str:
    lines = ["# Resultados de perguntas e respostas", ""]
    for qset in ("mixed", "template", "mixed_dev", "template_dev"):
        names = [name for name in sorted(results["runs"]) if name.split("_", 2)[2] == qset and results["runs"][name].get("questions")]
        if not names:
            continue
        lines += [f"## Perguntas {'mistas' if qset.startswith('mixed') else 'de template'}{' (desenvolvimento)' if qset.endswith('dev') else ''}", "",
                  "| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Sem suporte | Faithfulness | Chamadas/perg. | s/perg. |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for name in names:
            r = results["runs"][name]
            if r.get("questions"):
                lines.append(f"| {short(name)} | {r['questions']} | {pct(r['hits1'])} | {pct(r['f1'])} | {pct(r['answered'])} | "
                             f"{pct(r['hallucination_rate'])} | {pct(r.get('unsupported_rate'))} | {pct(r['faithfulness'])} | "
                             f"{r['calls_per_question']} | {r['seconds_per_question']} |")
        lines.append("")
    lines += ["## Comparações (F1, bootstrap emparelhado)", "", "| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |", "|---|---|---|---|---|---|---|"]
    for c in results["comparisons"]:
        lines.append(f"| {c['hypothesis']} | {c['questions']} | {short(c['a'])} | {short(c['b'])} | {c['delta']:+.3f} | "
                     f"[{c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}] | {c['p_b_better']:.2f} |")
    lines += ["", "## H2: respostas sem suporte (fora do grafo ou, no B1, fora dos documentos recuperados)", "",
              "| Perguntas | A | B | A | B | Δ (B−A) | IC 95% | P(B tem menos) |", "|---|---|---|---|---|---|---|---|"]
    for c in results.get("hallucination", []):
        lines.append(f"| {c['questions']} | {short(c['a'])} | {short(c['b'])} | {pct(c['a_value'])} | {pct(c['b_value'])} | "
                     f"{c['delta']:+.3f} | [{c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}] | {c['p_b_better']:.2f} |")
    lines += ["", "## H3: precisão das respostas mantidas contra abster-se ao acaso (mistas, grafo enriquecido)", "",
              "Abster-se ao acaso do mesmo número de respostas deixa a precisão igual à do limiar 0; o ganho é a diferença.", "",
              "| Corrida | Limiar | Respostas mantidas | Perguntas respondidas | Precisão | Recall | Ganho | IC 95% |", "|---|---|---|---|---|---|---|---|"]
    for name, curve in results.get("abstention", {}).items():
        for p in curve:
            ci = "" if not p["ci95"] else f"[{p['ci95'][0]:+.3f}, {p['ci95'][1]:+.3f}]"
            gain = "" if p["gain_vs_random"] is None else f"{p['gain_vs_random']:+.3f}"
            lines.append(f"| {short(name)} | {p['threshold']} | {pct(p['answers_kept'])} | {pct(p['questions_answered'])} | "
                         f"{pct(p['precision_kept'])} | {pct(p['recall'])} | {gain} | {ci} |")
    lines += ["", "## H3: risco–cobertura (perguntas mistas, grafo enriquecido)", "",
              "| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |", "|---|---|---|---|---|---|"]
    for name, curve in results["risk_coverage"].items():
        for point in curve:
            lines.append(f"| {short(name)} | {point['threshold']} | {pct(point['coverage'])} | {pct(point['risk'])} | "
                         f"{pct(point['precision_answered'])} | {pct(point['f1_all'])} |")
    return "\n".join(lines) + "\n"


def plot(curves: dict[str, list[dict[str, Any]]], path: Path) -> None:
    if not curves:
        return
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(5.4, 4.2), dpi=150)
    for name, curve in curves.items():
        points = [(p["coverage"], p["risk"]) for p in curve if p["risk"] is not None]
        axis.plot([p[0] for p in points], [p[1] for p in points], marker="o", linewidth=1.6, label=short(name))
    axis.set_xlabel("cobertura (perguntas respondidas)")
    axis.set_ylabel("risco (1 − Hits@1 nas respondidas)")
    axis.set_xlim(0, 1.02)
    axis.set_ylim(0, 1.02)
    axis.set_title("H3: abster-se abaixo de um limiar de confiança", fontsize=10)
    axis.legend(fontsize=8, frameon=False)
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the question-answering runs.")
    parser.add_argument("--dev", action="store_true", help="score runs on the development question sets")
    parser.add_argument("--runs", type=Path, default=None, help="folder with the run files (default: paths.qa_runs)")
    parser.add_argument("--out", type=Path, default=None, help="folder for the reports (default: paths.reports_qa)")
    args = parser.parse_args()
    setup_logging()
    results = run(load_settings(), args.runs, args.out, args.dev)
    logger.info("Scored %d runs, %d comparisons", len(results["runs"]), len(results["comparisons"]))


if __name__ == "__main__":
    main()
