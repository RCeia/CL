"""Figures of the final report, drawn from the JSON reports the pipeline writes (nothing is typed in by hand).

    python report/make_figures.py

fig_abstention.pdf   H3: precision of the answers kept against the share kept, per system (mixed, enriched graph);
                     the dashed line of each system is abstaining at random, which keeps its precision at threshold 0.
fig_reliability.pdf  calibration of the extraction confidence (reliability diagram with Wilson intervals): the
                     human annotation (reports/calibration/extraction_eval.json) when it has labels, otherwise the
                     Claude reference annotation of the chosen model (model_comparison.json), and the caption says so.
"""
import json
import math
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "figures"
# Categorical slots in fixed order (validated palette, light mode); one per system, never reassigned.
COLOURS = {"S1": "#257de0", "S2": "#f47230", "S3": "#00b894", "S3F": "#f2a600"}
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
EXTRACTION_MODEL = "gemma3:12b"


def style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=7, length=2)
    ax.grid(True, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def wilson(correct: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if not total:
        return 0.0, 0.0
    p = correct / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return centre - half, centre + half


def abstention() -> None:
    results = json.loads((ROOT / "reports" / "qa" / "qa_results.json").read_text(encoding="utf-8"))["abstention"]
    fig, ax = plt.subplots(figsize=(3.3, 2.3))
    lowest_kept, highest_precision = 100.0, 0.0
    for system, colour in COLOURS.items():
        # a threshold that keeps no answer has no precision (S3F at 1.0: walk probability x confidence < 1)
        rows = [r for r in results.get(f"{system}_enriched_mixed") or [] if r["precision_kept"] is not None]
        if not rows:
            continue
        kept = [100 * r["answers_kept"] for r in rows]
        precision = [100 * r["precision_kept"] for r in rows]
        lowest_kept, highest_precision = min(lowest_kept, *kept), max(highest_precision, *precision)
        ax.axhline(precision[0], color=colour, linewidth=0.8, linestyle=(0, (3, 2)), alpha=0.8)
        ax.plot(kept, precision, color=colour, linewidth=1.4, marker="o", markersize=3.5,
                markeredgecolor="white", markeredgewidth=0.6)
        ax.annotate(system, (kept[-1], precision[-1]), xytext=(-4, 4), textcoords="offset points",
                    ha="right", fontsize=7, color=INK)
    ax.set_xlim(102, min(50, 10 * math.floor(lowest_kept / 10)))  # read left to right as abstaining more
    ax.set_ylim(0, min(100, 10 * math.ceil(highest_precision / 10) + 10))
    ax.set_xlabel("answers kept (%)", fontsize=7.5, color=INK)
    ax.set_ylabel("precision of kept answers (%)", fontsize=7.5, color=INK)
    style(ax)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig_abstention.pdf")
    plt.close(fig)


MIN_HUMAN_FACTS = 100  # below this, fig_reliability stays on the judge's labels of all facts


def reliability() -> str:
    human = ROOT / "reports" / "calibration" / "extraction_eval.json"
    levels, source = None, ""
    if human.is_file():
        data = json.loads(human.read_text(encoding="utf-8"))
        rows = [r for r in ((data.get("precision") or {}).get("levels") or []) if r["annotated"]]
        # a small team sample (e.g. 12 facts per level) is reported in the text; the figure keeps the judge's labels
        if rows and sum(r["annotated"] for r in rows) >= MIN_HUMAN_FACTS:
            levels = [(r["confidence"], r["correct"], r["annotated"]) for r in rows]
            source = "human"
    if levels is None:
        runs = json.loads((ROOT / "reports" / "calibration" / "model_comparison.json").read_text(encoding="utf-8"))["runs"]
        run = next(r for r in runs if r["model"] == EXTRACTION_MODEL)
        levels = [(r["confidence"], r["correct"], r["facts"]) for r in run["levels"]]
        source = "claude"
    fig, ax = plt.subplots(figsize=(3.3, 2.1))
    ax.plot([0, 1], [0, 1], color=MUTED, linewidth=0.8, linestyle=(0, (3, 2)))
    xs = [c for c, _, _ in levels]
    ys = [k / n if n else 0 for _, k, n in levels]
    low = [y - wilson(k, n)[0] for y, (_, k, n) in zip(ys, levels)]
    high = [wilson(k, n)[1] - y for y, (_, k, n) in zip(ys, levels)]
    ax.bar(xs, ys, width=0.14, color=COLOURS["S1"], edgecolor="white", linewidth=0.6)
    ax.errorbar(xs, ys, yerr=[low, high], fmt="none", ecolor=INK, elinewidth=0.7, capsize=2)
    for x, (_, k, n) in zip(xs, levels):
        ax.annotate(f"n={n}", (x, 0.02), ha="center", fontsize=6, color="white" if k / max(n, 1) > 0.12 else INK)
    ax.set_xlim(0.05, 1.1)
    ax.set_ylim(0, 1)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{round(x * 5)}/5" for x in xs])
    ax.set_xlabel("confidence (samples agreeing)", fontsize=7.5, color=INK)
    ax.set_ylabel("share correct", fontsize=7.5, color=INK)
    style(ax)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig_reliability.pdf")
    plt.close(fig)
    return source


def pipeline() -> None:
    """The pipeline at a glance (full text width); the enrichment path is drawn in the accent colour."""
    from matplotlib.patches import FancyBboxPatch

    accent = COLOURS["S1"]
    fig, ax = plt.subplots(figsize=(7.0, 1.55))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 22)
    ax.axis("off")

    def box(x, y, w, h, title, detail, edge=MUTED):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.8", linewidth=0.8,
                                    edgecolor=edge, facecolor="white"))
        ax.text(x + w / 2, y + h - 1.6, title, ha="center", va="top", fontsize=6.6, color=INK, weight="bold")
        ax.text(x + w / 2, y + h - 4.4, detail, ha="center", va="top", fontsize=5.6, color=MUTED, linespacing=1.25)

    def arrow(x1, y1, x2, y2, colour=MUTED):
        ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="-|>", color=colour, linewidth=0.8,
                                                            shrinkA=0, shrinkB=0, mutation_scale=7))

    box(0, 12, 14, 9, "TMDB + Wikidata", "100 films, cast, crew,\nkeywords, overviews")
    box(18, 12, 16, 9, "Mapping", "YARRRML with Morph-KGC,\nschema.org + kl:")
    box(38, 12, 16, 9, "Base KG", "22,855 triples\nSHACL: 0 violations")
    box(0, 0.5, 14, 9, "Overviews", "TMDB text,\none per film", edge=accent)
    box(18, 0.5, 16, 9, "LLM extraction", "9 relations, 120 SKOS\nvalues, 5 samples", edge=accent)
    box(38, 0.5, 16, 9, "Plot facts", "964 facts, confidence\n= agreeing samples / 5", edge=accent)
    box(58, 6, 13, 9, "Enriched KG", "named graphs\nin Fuseki", edge=accent)
    box(75, 6, 12, 9, "QA systems", "B0-B2, S1-S3F\nquestion text only")
    box(90, 6, 10, 9, "Answer", "score $r\\prod c_t$,\nabstain below\na threshold")
    arrow(14, 16.5, 18, 16.5)
    arrow(34, 16.5, 38, 16.5)
    arrow(14, 5, 18, 5, accent)
    arrow(34, 5, 38, 5, accent)
    arrow(54, 16.5, 58, 12.5)
    arrow(54, 5, 58, 8.5, accent)
    arrow(71, 10.5, 75, 10.5)
    arrow(87, 10.5, 90, 10.5)
    fig.tight_layout(pad=0.1)
    fig.savefig(OUT / "fig_pipeline.pdf")
    plt.close(fig)


def enrichment() -> None:
    """H1: F1 of each graph system on the base and the enriched graph, mixed and template questions."""
    runs = json.loads((ROOT / "reports" / "qa" / "qa_results.json").read_text(encoding="utf-8"))["runs"]
    systems = [s for s in ("B2", "S1", "S2", "S3", "S3F") if f"{s}_enriched_mixed" in runs]
    base_colour, enriched_colour = "#b3b3b3", COLOURS["S1"]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.0), sharey=True)
    for ax, qset, title in zip(axes, ("mixed", "template"), ("Mixed metadata-plot questions", "Template questions (control)")):
        width = 0.36
        for i, system in enumerate(systems):
            for offset, graph, colour in ((-width / 2, "base", base_colour), (width / 2, "enriched", enriched_colour)):
                run = runs.get(f"{system}_{graph}_{qset}")
                if not run:
                    continue
                value = 100 * run["f1"]
                ax.bar(i + offset, value, width=width - 0.04, color=colour, edgecolor="white", linewidth=0.6)
                ax.annotate(f"{value:.0f}", (i + offset, value), xytext=(0, 1.5), textcoords="offset points",
                            ha="center", fontsize=6, color=INK)
        run = runs.get(f"B1_none_{qset}")
        if run:
            ax.axhline(100 * run["f1"], color=MUTED, linewidth=0.8, linestyle=(0, (3, 2)))
        ax.set_xticks(range(len(systems)))
        ax.set_xticklabels(systems)
        ax.set_title(title, fontsize=7.5, color=INK)
        ax.set_ylim(0, 100)
        style(ax)
        ax.grid(False, axis="x")
    axes[0].set_ylabel("F1 (%)", fontsize=7.5, color=INK)
    handles = [plt.Rectangle((0, 0), 1, 1, color=base_colour), plt.Rectangle((0, 0), 1, 1, color=enriched_colour),
               plt.Line2D([0], [0], color=MUTED, linewidth=0.8, linestyle=(0, (3, 2)))]
    axes[0].legend(handles, ["base graph", "enriched graph", "B1 text retrieval (no graph)"], fontsize=6.5,
                   frameon=False, loc="upper left")
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig_enrichment.pdf")
    plt.close(fig)


WALK_QUESTION = "M131"  # 3 hops, H1 in one picture: the plot filter finds the answer, the keyword filter loses it


def f1_by_system() -> None:
    """F1 of every system on each graph (one column): mixed questions on top, template control below.
    B0 and B1 use no graph."""
    runs = json.loads((ROOT / "reports" / "qa" / "qa_results.json").read_text(encoding="utf-8"))["runs"]
    groups = [("B0", "LLM"), ("B1", "text"), ("B2", "SPARQL"), ("S1", "plan"), ("S2", "agent"), ("S3", "walks"),
              ("S3F", "fine-tuned")]
    no_graph, base, enriched = "#f47230", "#b3b3b3", COLOURS["S1"]
    fig, axes = plt.subplots(2, 1, figsize=(3.33, 2.4), sharex=True)
    width = 0.38
    for ax, qset, title in zip(axes, ("mixed", "template"),
                               ("Mixed metadata-plot questions (150)", "Template questions, metadata only (control)")):
        for i, (system, _) in enumerate(groups):
            bars = ([(0.0, "none", no_graph)] if system in ("B0", "B1")
                    else [(-width / 2, "base", base), (width / 2, "enriched", enriched)])
            for offset, graph, colour in bars:
                run = runs.get(f"{system}_{graph}_{qset}")
                if not run:
                    continue
                value = 100 * run["f1"]
                ax.bar(i + offset, value, width=width - 0.04, color=colour, edgecolor="white", linewidth=0.6)
                ax.annotate(f"{value:.0f}", (i + offset, value), xytext=(0, 1.5), textcoords="offset points",
                            ha="center", fontsize=5.5, color=INK)
        ax.set_ylim(0, 108)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_ylabel("F1 (%)", fontsize=6.5, color=INK)
        ax.set_title(title, fontsize=6.5, color=INK, loc="left", pad=2)
        style(ax)
        ax.tick_params(labelsize=6)
        ax.grid(False, axis="x")
    axes[1].set_xticks(range(len(groups)))
    axes[1].set_xticklabels([f"{system}\n{name}" for system, name in groups], fontsize=6)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colour) for colour in (no_graph, base, enriched)]
    axes[0].legend(handles, ["no graph", "base graph", "enriched graph"], fontsize=5.5, frameon=False,
                   loc="upper left")
    fig.tight_layout(pad=0.3, h_pad=0.6)
    fig.savefig(OUT / "fig_f1.pdf")
    plt.close(fig)


def walk_example(scale: float = 1.0, out: Path | None = None) -> None:
    """S3's walk for one mixed question on both graphs, replayed step by step (src/p10_qa/walk_traces.py, the data of
    docs/caminhos.html): entities after each step, graph edges, what each filter kept and dropped, and the answers.
    scale enlarges the text and the rows for the slide version (same width, so labels shorten sooner)."""
    from matplotlib.patches import FancyBboxPatch

    data_file = ROOT / "docs" / "caminhos_data.js"
    text = data_file.read_text(encoding="utf-8")
    data = json.loads(text[text.index("{"):text.rstrip().rstrip(";").rindex("}") + 1])
    nodes = data["nodes"]
    question = next(q for q in data["questions"] if q["id"] == WALK_QUESTION)
    gold = set(question["gold"])
    ok, ok_bg, bad, bad_bg, warn, warn_bg = "#1E7F4F", "#E3F3EA", "#B3261E", "#FBE7E5", "#A15C00", "#FFF1D6"
    fills = {"film": "#EEF1F5", "person": "#F3ECE2"}
    s = scale
    col_x, box_w, box_h, gap = (0.95, 2.45, 3.95, 5.45), 1.35, 0.15 * s, 0.04 * s

    def step_lines(text: str) -> str:
        """The step as the explorer writes it, wrapped to the column: the filter, then the relation it checks."""
        main, _, via = text.partition(" via ")
        lines = textwrap.wrap(main, int(32 / s))
        return "\n".join(lines + ([f"via {via}"] if via else []))

    # room for two lines of step text above the first row, plus a line for each further line its steps need
    first_lines = max(step_lines(step["text"]).count("\n") + 1 for step in question["runs"]["S3/enriched"]["steps"])
    extra = max(0, first_lines - 2) * 5.6 * s * 1.15 / 72
    height = 2.2 * s + extra
    fig = plt.figure(figsize=(7.0, height))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 7.0)
    ax.set_ylim(0, height)
    ax.axis("off")
    heads = ("question entity", "step 1", "step 2", "step 3")
    for x, head in zip(col_x, heads):
        ax.text(x, height - 0.04, head, fontsize=6.8 * s, color=MUTED, va="top")

    def node(x, y, iri, face, edge, style="-", grey=False, badge=""):
        ax.add_patch(FancyBboxPatch((x, y - box_h), box_w, box_h, boxstyle="round,pad=0,rounding_size=0.03",
                                    linewidth=0.7, edgecolor=edge, facecolor=face, linestyle=style))
        badge_w = inches(badge, 5.7 * s) if badge else 0
        room = box_w - 0.1 - (badge_w + 0.06 if badge else 0) - (0.12 * s if iri in gold else 0)
        label = nodes[iri]["l"]
        while inches(label, 6.2 * s) > room:
            label = label[:-2].rstrip() + "…"
        ax.text(x + 0.05, y - box_h / 2, label, fontsize=6.2 * s, va="center", color=MUTED if grey else INK)
        if iri in gold:
            star_x = x + box_w - (0.04 + badge_w + 0.07 * s if badge else 0.07 * s)
            ax.plot(star_x, y - box_h / 2, marker="*", markersize=4.6 * s, color="#8a6d00", zorder=5)
        if badge:
            ax.text(x + box_w - 0.04, y - box_h / 2, badge, fontsize=5.7 * s, va="center", ha="right", color=MUTED)

    for row, (graph, top) in enumerate((("enriched", height - extra - 0.4 * s), ("base", height - extra - 1.42 * s))):
        run = question["runs"][f"S3/{graph}"]
        answers = {a[0]: a[2] for a in run["answers"]}
        ax.text(0.02, top - 0.02, f"S3, {graph}\ngraph", fontsize=7.0 * s, color=INK, weight="bold", va="top", linespacing=1.2)
        f1 = f"F1 {100 * run['f1']:.0f}%"
        ax.text(0.02, top - 0.3 * s, f1, fontsize=6.6 * s, color=ok if run["f1"] >= 1 else bad, va="top")
        columns = [{"nodes": [[run["topic"], 1, True]], "dropped": [], "edges": [], "ev": {}, "text": ""}] + run["steps"]
        to_answer, to_gold = backward(columns, set(answers)), backward(columns, gold)
        where: list[dict[int, float]] = []
        for ci, column in enumerate(columns):
            x, y = col_x[ci], top
            if column["text"]:
                ax.text(x, top + 0.025 * s, step_lines(column["text"]), fontsize=5.6 * s, color=MUTED, family="monospace",
                        va="bottom", linespacing=1.15)
            else:
                ax.text(x, top + 0.025 * s, "linked from the question text", fontsize=5.8 * s, color=MUTED, va="bottom")
            spots = {}
            last = ci == len(columns) - 1
            for iri, _, _ in column["nodes"]:
                ev = column["ev"].get(str(iri))
                badge = ("kw " if ev and ev["src"] == "keyword" else "") + (f"{ev['c']:.1f}" if ev else "")
                if last and iri in answers:
                    face, edge = (ok_bg, ok) if answers[iri] else (bad_bg, bad)
                else:
                    face, edge = fills.get(nodes[iri]["k"], "#EEF1F5"), MUTED
                node(x, y, iri, face, edge, badge=badge)
                spots[iri] = y - box_h / 2
                y -= box_h + gap
            lost_spots = {}
            if column["dropped"]:
                ax.text(x, y - 0.005, "dropped by the filter:", fontsize=5.6 * s, color=MUTED, va="top")
                y -= 0.1 * s
                for iri, _, _ in column["dropped"]:
                    lost = iri in gold
                    node(x, y, iri, warn_bg if lost else "white", warn if lost else "#bbbbbb", style=(0, (3, 2)), grey=not lost)
                    if lost:
                        lost_spots[iri] = y - box_h / 2
                    y -= box_h + gap
            where.append(spots)
            if not ci:
                continue
            # black: the walk to the answers; amber: the walk to a correct answer that a filter dropped; grey: the rest
            links = [(s, t, spots[t]) for s, t in column["edges"] if t in spots]
            links += [(iri, iri, spot) for iri, spot in lost_spots.items()]
            for source, target, y2 in links:
                if source not in where[ci - 1]:
                    continue
                answer_path = source in to_answer[ci - 1] and target in to_answer[ci] and target in spots
                gold_path = source in to_gold[ci - 1] and target in to_gold[ci]
                colour, width, style = ((INK, 0.75, "-") if answer_path else (warn, 0.75, (0, (3, 2))) if gold_path
                                        else ("#b5b5b5", 0.5, "-"))
                ax.plot(*bezier(col_x[ci - 1] + box_w, where[ci - 1][source], x, y2), color=colour, linewidth=width,
                        linestyle=style, alpha=0.85, zorder=1 if answer_path or gold_path else 0)
    ax.plot([0.02, 6.98], [height - extra - 1.10 * s, height - extra - 1.10 * s], color=GRID, linewidth=0.6)
    fig.savefig(out or OUT / "fig_walk.pdf", **({"dpi": 300, "facecolor": "#FBFBF8"} if out else {}))
    plt.close(fig)


def inches(text: str, size: float) -> float:
    """Width of the text in the default font, in inches (to shorten labels that would leave their box)."""
    from matplotlib.textpath import TextPath

    return TextPath((0, 0), text, size=size).get_extents().width / 72


def backward(columns: list[dict], targets: set[int]) -> list[set[int]]:
    """For each column, the entities on some walk that ends in one of the targets in the last column, kept or dropped
    (as important() in src/p10_qa/walk_traces.py does when it builds the explorer's data)."""
    marks: list[set[int]] = [set() for _ in columns]
    wanted = set(targets)
    for index in reversed(range(len(columns))):
        column = columns[index]
        dropped = {item[0] for item in column["dropped"]}
        marks[index] = ({item[0] for item in column["nodes"]} | dropped) & wanted
        wanted = {s for s, t in column["edges"] if t in marks[index]} | (dropped & marks[index])
    return marks


def bezier(x1: float, y1: float, x2: float, y2: float, steps: int = 30) -> tuple[list[float], list[float]]:
    """A horizontal S-curve from (x1, y1) to (x2, y2), as in the explorer's diagram."""
    mid = (x2 - x1) / 2
    xs, ys = [], []
    for i in range(steps + 1):
        t = i / steps
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        xs.append(a * x1 + b * (x1 + mid) + c * (x2 - mid) + d * x2)
        ys.append(a * y1 + b * y1 + c * y2 + d * y2)
    return xs, ys


def main() -> None:
    OUT.mkdir(exist_ok=True)
    pipeline()
    enrichment()
    f1_by_system()
    abstention()
    walk_example()
    source = reliability()
    print(f"figures in {OUT} (reliability from the {source} annotation)")


if __name__ == "__main__":
    main()
