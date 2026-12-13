"""Check extracted narrative locations against Wikidata (P840), a source independent of the extractor and the judge.

    .venv/Scripts/python.exe src/p8_evaluation/wikidata_locations.py

A fact (film, location concept) is confirmed when one of the film's P840 places is that concept (its skos:exactMatch
or the same label) or lies in it (the place's P17 country). Films without P840 are left out. Wikidata describes the
whole film while the extractor reads only the overview, so an unconfirmed fact is not necessarily wrong, and a
confirmed one may be a true fact the overview does not state. The report gives the confirmed share per model and per
confidence level, next to the LLM judge's precision on the same facts, and crosses the two.
"""
import argparse
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

import rdflib
from rdflib.namespace import SKOS

from p0_commons.config import Settings, load_settings, read_json, setup_logging, write_json
from p8_evaluation.compare_models import is_correct, load_gold

logger = logging.getLogger(__name__)

RELATION = "narrativeLocation"
# The five runs of the model comparison (first prompt, values not shuffled), smallest model first.
RUNS = {"2c1ad67d8e25": "llama3.2:3b", "2ec3ea303e97": "qwen2.5:3b", "5281a3105c9f": "gemma3:4b",
        "d34ae3ae73b9": "qwen2.5:7b", "ce4ad2feffd5": "gemma3:12b"}
FINAL_RUN = "ce4ad2feffd5"


def location_concepts(vocabulary: Path) -> dict[str, dict[str, Any]]:
    """Each location concept's Wikidata QID (skos:exactMatch) and its labels, casefolded."""
    graph = rdflib.Graph()
    graph.parse(vocabulary)
    concepts: dict[str, dict[str, Any]] = {}
    for concept in graph.subjects(SKOS.inScheme, None):
        if "/location/" not in str(concept):
            continue
        labels = {str(label).casefold() for prop in (SKOS.prefLabel, SKOS.altLabel) for label in graph.objects(concept, prop)}
        match = graph.value(concept, SKOS.exactMatch)
        concepts[str(concept)] = {"qid": str(match).rsplit("/", 1)[-1] if match else None, "labels": labels}
    return concepts


def confirmed(places: list[dict[str, Any]], concept: dict[str, Any]) -> bool:
    for place in places:
        if concept["qid"] and (place["qid"] == concept["qid"] or concept["qid"] in place.get("countries", [])):
            return True
        if place["label"].casefold() in concept["labels"]:
            return True
    return False


def share(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def run(settings: Settings) -> dict[str, Any]:
    p840 = read_json(settings.path("raw_wikidata") / "narrative_locations.json")["by_film"]
    concepts = location_concepts(settings.path("plot_vocabulary"))
    judge = load_gold(settings.root / "data" / "annotation" / "claude" / "gold_claude.json")
    extraction = settings.path("extraction")
    films = [film for film in p840 if film in judge["films"]]
    # Chance: how often the same location would be confirmed for a film drawn at random ("United States" often is).
    chance = {iri: sum(confirmed(p840[film], concept) for film in films) / len(films) for iri, concept in concepts.items()}

    per_model: dict[str, Any] = {}
    per_level: dict[int, list[tuple[bool, bool, float]]] = defaultdict(list)
    crossed: dict[str, dict[str, list]] = {"pooled": defaultdict(list), "final": defaultdict(list)}
    for run_id, model in RUNS.items():
        payload = read_json(extraction / f"facts_{run_id}.json")
        rows = []
        for fact in payload["facts"]:
            if fact["relation"] != RELATION or str(fact["movie_id"]) not in films:
                continue
            row = (confirmed(p840[str(fact["movie_id"])], concepts[fact["concept"]]), is_correct(judge, fact),
                   chance[fact["concept"]])
            rows.append((fact["support"], *row))
            per_level[fact["support"]].append(row)
            key = "judge correct" if row[1] else "judge wrong"
            crossed["pooled"][key].append(row)
            if run_id == FINAL_RUN:
                crossed["final"][key].append(row)
        majority = [row for row in rows if row[0] / payload["samples_per_synopsis"] > 0.5]
        per_model[model] = {"facts": len(rows), **summary([row[1:] for row in rows]),
                            "facts_at_majority": len(majority),
                            "at_majority": summary([row[1:] for row in majority])}
    return {"films_with_p840": len(films), "chance_per_location": {iri.rsplit("/", 1)[-1]: round(value, 4)
                                                                    for iri, value in chance.items()},
            "per_model": per_model,
            "per_level_pooled": {level: {"facts": len(rows), **summary(rows)} for level, rows in sorted(per_level.items())},
            "by_judge_label": {group: {key: {"facts": len(rows), **summary(rows)} for key, rows in groups.items()}
                               for group, groups in crossed.items()}}


def summary(rows: list[tuple[bool, bool, float]]) -> dict[str, float | None]:
    return {"wikidata_confirms": share([row[0] for row in rows]), "chance": share_float([row[2] for row in rows]),
            "judge_precision": share([row[1] for row in rows])}


def share_float(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def pct(value: float | None) -> str:
    return "—" if value is None else f"{100 * value:.1f}%"


def write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = ["# Locais extraídos contra a Wikidata (P840)", "",
             f"Fonte independente do extrator e do juiz: a P840 (*narrative location*) de {report['films_with_p840']} filmes. "
             "Um facto é confirmado quando um lugar da P840 é o conceito ou fica nele (país P17). \"Por acaso\" é a "
             "frequência com que o mesmo local seria confirmado para um filme ao calhas (\"United States\" é confirmado "
             f"em {pct(report['chance_per_location'].get('united-states'))} dos filmes). A Wikidata descreve o filme todo "
             "e o extrator só lê a sinopse: um facto não confirmado não é necessariamente errado.", "",
             "## Por modelo (as cinco corridas da comparação)", "",
             "| Modelo | Factos | Confirmados | Por acaso | Precisão segundo o juiz | Factos ≥3/5 | Confirmados ≥3/5 | Por acaso ≥3/5 |",
             "|---|---|---|---|---|---|---|---|"]
    for model, row in report["per_model"].items():
        major = row["at_majority"]
        lines.append(f"| {model} | {row['facts']} | {pct(row['wikidata_confirms'])} | {pct(row['chance'])} | "
                     f"{pct(row['judge_precision'])} | {row['facts_at_majority']} | {pct(major['wikidata_confirms'])} | "
                     f"{pct(major['chance'])} |")
    lines += ["", "## Por nível de confiança (as cinco corridas juntas)", "",
              "| Amostras de acordo | Factos | Confirmados | Por acaso | Precisão segundo o juiz |", "|---|---|---|---|---|"]
    for level, row in report["per_level_pooled"].items():
        lines.append(f"| {level}/5 | {row['facts']} | {pct(row['wikidata_confirms'])} | {pct(row['chance'])} | "
                     f"{pct(row['judge_precision'])} |")
    for title, key in (("as cinco corridas juntas", "pooled"), ("gemma3:12b, a corrida final", "final")):
        lines += ["", f"## Juiz contra Wikidata ({title})", "", "| Etiqueta do juiz | Factos | Confirmados | Por acaso |",
                  "|---|---|---|---|"]
        for label, row in sorted(report["by_judge_label"][key].items()):
            lines.append(f"| {label} | {row['facts']} | {pct(row['wikidata_confirms'])} | {pct(row['chance'])} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check extracted narrative locations against Wikidata P840.")
    parser.parse_args()
    setup_logging()
    settings = load_settings()
    report = run(settings)
    out = settings.path("reports_evaluation")
    write_json(out / "wikidata_locations.json", report)
    write_markdown(report, out / "wikidata_locations.md")
    logger.info("Wrote %s", out / "wikidata_locations.md")


if __name__ == "__main__":
    main()
