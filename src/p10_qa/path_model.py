"""S3F, the GCR variant of the proposal: a small model (Qwen2-0.5B-Instruct with LoRA) learns to write the walk that
answers a question, and at answer time it may only write walks that exist from the topic entity (constrained decoding
with a token trie over S3's closed list of walks, as GCR constrains decoding with a trie of KG paths).

    python src/p10_qa/path_model.py data     # training questions -> data/models/path_model/train.jsonl
    python src/p10_qa/path_model.py train    # LoRA fine-tuning -> data/models/path_model/adapter/

Training questions come from the benchmark's own templates (16 metadata templates and the 5 mixed ones, "shortest
paths from training templates" in the proposal), on topic entities that no development or test question uses with
that template. Their plot facts are the extracted ones in the enriched graph, never the gold annotation, and the
target is the walk that produces the answers. Needs torch, transformers and peft (pyproject extra "pathmodel").
"""
import argparse
import json
import logging
import math
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from p0_commons.config import Settings, load_settings, read_json, setup_logging, write_json
from p0_commons.kg_view import GraphView, load_view
from p9_questions import mixed_questions, template_questions
from p10_qa.systems import path_text

logger = logging.getLogger(__name__)

BASE_MODEL = "Qwen/Qwen2-0.5B-Instruct"
SYSTEM = "Write the walk through the film knowledge graph that answers the question."
TEST_AND_DEV = ("template_questions.json", "template_dev_questions.json", "mixed_questions.json", "mixed_dev_questions.json")

F = lambda relation: {"op": "follow", "relation": relation}
# The walk of each metadata template in the step notation of the systems. Templates that exclude the topic's own films
# ("other films") get the closest walk without exclusion, as S3's closed list has no exclusions.
TEMPLATE_WALKS = {
    "film_director": [F("directed_by")],
    "film_actors": [F("cast")],
    "film_writers": [F("written_by")],
    "film_genres": [F("genre")],
    "director_films": [F("directed")],
    "actor_films": [F("starred_in")],
    "director_actors": [F("directed"), F("cast")],
    "actor_directors": [F("starred_in"), F("directed_by")],
    "actor_costars": [F("starred_in"), F("cast")],
    "director_genres": [F("directed"), F("genre")],
    "film_same_director": [F("directed_by"), F("directed")],
    "film_actor_films": [F("cast"), F("starred_in")],
    "film_cast_directors": [F("cast"), F("starred_in"), F("directed_by")],
    "film_director_other_actors": [F("directed_by"), F("directed"), F("cast")],
    "director_actor_films": [F("directed"), F("cast"), F("starred_in")],
    "actor_costar_films": [F("starred_in"), F("cast"), F("starred_in")],
}


def model_dir(settings: Settings) -> Path:
    return settings.root / "data" / "models" / "path_model"


def topics(view: GraphView, kind: str, names: dict[str, str]) -> list[str]:
    pool = {"director": view.out["directed"], "actor": view.out["starred_in"],
            "film": [iri for iri, k in view.types.items() if k == "film"]}[kind]
    return sorted(iri for iri in pool if iri in names)


def topic_text(view: GraphView, iri: str) -> str:
    return f"{view.label(iri)} ({view.kind(iri)})"


def training_examples(settings: Settings, per_template: int = 400, seed: int = 2026) -> list[dict[str, Any]]:
    view = load_view(settings, "enriched")  # extracted plot facts only; no keyword fallback
    names = template_questions.unique_names(view.graph)
    max_answers = settings["benchmark"]["max_answers"]
    taken = set()
    for file in TEST_AND_DEV:
        path = settings.path("benchmark") / file
        if path.is_file():
            taken |= {(q["template"], q["topic_entities"][0]["iri"]) for q in read_json(path)["questions"]}
    by_template: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for template in template_questions.TEMPLATES:
        walk = TEMPLATE_WALKS[template.name]
        for topic in topics(view, template.topic, names):
            if (template.name, topic) in taken:
                continue
            if 1 <= len(view.run_steps(topic, walk)) <= max_answers:
                by_template[template.name].append({"template": template.name, "question": template.text.format(name=names[topic]),
                                                   "topic": topic, "walk": path_text(walk)})
    for template in mixed_questions.TEMPLATES:
        for topic in topics(view, template.topic, names):
            if (template.name, topic) in taken:
                continue
            pool = mixed_questions.candidates(view, template, topic)
            if len(pool) < 2:
                continue
            reached = {topic: 1.0}
            for relation in template.before:
                reached = view.follow(reached, relation)
            films = {f for person in reached for f in view.out[template.via].get(person, ())} if template.via else set(reached)
            values = {(relation, view.label(concept)) for film in films for relation, concepts in view.plot.get(film, {}).items()
                      for concept in concepts}
            for relation, value in sorted(values):
                steps = mixed_questions.gold_steps(template, relation, value)
                answers = set(view.run_steps(topic, steps))
                if 1 <= len(answers) <= max_answers and answers != pool:
                    text = template.text.format(name=names[topic], constraint=mixed_questions.constraint_text(relation, value, template.plural))
                    by_template[template.name].append({"template": template.name, "question": text, "topic": topic, "walk": path_text(steps)})
    rng = random.Random(seed)
    examples = []
    for name in sorted(by_template):
        items = by_template[name]
        rng.shuffle(items)
        examples += items[:per_template]
    for example in examples:
        example["topic_text"] = topic_text(view, example.pop("topic"))
    rng.shuffle(examples)
    return examples


def write_data(settings: Settings) -> Path:
    examples = training_examples(settings)
    out = model_dir(settings)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "train.jsonl"
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in examples), encoding="utf-8")
    counts: dict[str, int] = defaultdict(int)
    for e in examples:
        counts[e["template"]] += 1
    logger.info("%d training questions over %d templates: %s", len(examples), len(counts), dict(counts))
    return path


# ------------------------------------------------------------------------------------------------- the model ----
def prompt_ids(tokenizer: Any, question: str, topic: str) -> list[int]:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"Question: {question}\nTopic entity: {topic}"}]
    return tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=True)


def target_ids(tokenizer: Any, walk: str) -> list[int]:
    return tokenizer(walk, add_special_tokens=False)["input_ids"] + [tokenizer.convert_tokens_to_ids("<|im_end|>")]


def train(settings: Settings, epochs: int = 3, lr: float = 2e-4, batch: int = 16, micro: int = 8, seed: int = 2026) -> dict[str, Any]:
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, get_linear_schedule_with_warmup

    torch.manual_seed(seed)
    out = model_dir(settings)
    examples = [json.loads(line) for line in (out / "train.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    model = AutoModelForCausalLM.from_pretrained(BASE_MODEL, torch_dtype=torch.bfloat16).cuda()
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    rows = []
    for e in examples:
        prompt, target = prompt_ids(tokenizer, e["question"], e["topic_text"]), target_ids(tokenizer, e["walk"])
        rows.append((prompt + target, [-100] * len(prompt) + target))
    rng = random.Random(seed)
    held = set(rng.sample(range(len(rows)), max(1, len(rows) // 20)))  # 5% to watch the loss, not used for training
    train_rows = [r for i, r in enumerate(rows) if i not in held]
    check_rows = [r for i, r in enumerate(rows) if i in held]
    steps_per_epoch = math.ceil(len(train_rows) / batch)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr, weight_decay=0.0)
    schedule = get_linear_schedule_with_warmup(optimizer, int(0.05 * steps_per_epoch * epochs), steps_per_epoch * epochs)
    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id

    def collate(chunk: list[tuple[list[int], list[int]]]) -> tuple[Any, Any, Any]:
        width = max(len(ids) for ids, _ in chunk)
        ids = torch.tensor([i + [pad] * (width - len(i)) for i, _ in chunk]).cuda()
        labels = torch.tensor([l + [-100] * (width - len(l)) for _, l in chunk]).cuda()
        mask = torch.tensor([[1] * len(i) + [0] * (width - len(i)) for i, _ in chunk]).cuda()
        return ids, labels, mask

    def held_loss() -> float:
        model.eval()
        total, count = 0.0, 0
        with torch.no_grad():
            for start in range(0, len(check_rows), micro):
                ids, labels, mask = collate(check_rows[start:start + micro])
                total += model(input_ids=ids, attention_mask=mask, labels=labels).loss.item()
                count += 1
        model.train()
        return total / max(1, count)

    history = []
    model.train()
    for epoch in range(epochs):
        rng.shuffle(train_rows)
        running = 0.0
        for step in range(steps_per_epoch):
            chunk = train_rows[step * batch:(step + 1) * batch]
            for start in range(0, len(chunk), micro):
                ids, labels, mask = collate(chunk[start:start + micro])
                loss = model(input_ids=ids, attention_mask=mask, labels=labels).loss * len(chunk[start:start + micro]) / len(chunk)
                loss.backward()
                running += loss.item()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad()
        history.append({"epoch": epoch + 1, "train_loss": round(running / steps_per_epoch, 4), "held_loss": round(held_loss(), 4)})
        logger.info("epoch %d: %s", epoch + 1, history[-1])
    model.save_pretrained(out / "adapter")
    meta = {"base_model": BASE_MODEL, "examples": len(rows), "trained_on": len(train_rows), "held_out": len(check_rows),
            "epochs": epochs, "lr": lr, "batch": batch, "lora": {"r": 16, "alpha": 32, "dropout": 0.05}, "history": history}
    write_json(out / "training.json", meta)
    return meta


class PathModel:
    """The fine-tuned path model; `rank` writes the best walks from a closed list (constrained beam search)."""

    def __init__(self, settings: Settings):
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
        base = AutoModelForCausalLM.from_pretrained(BASE_MODEL, torch_dtype=torch.bfloat16).cuda()
        self.model = PeftModel.from_pretrained(base, model_dir(settings) / "adapter").eval()
        self.end = self.tokenizer.convert_tokens_to_ids("<|im_end|>")

    def rank(self, question: str, topic: str, walks: list[str], beams: int = 5) -> list[tuple[str, float]]:
        """The walks the model writes, best first, each with its probability under the model."""
        torch = self.torch
        sequences = {tuple(target_ids(self.tokenizer, w)): w for w in walks}
        trie: dict[tuple[int, ...], set[int]] = defaultdict(set)
        for seq in sequences:
            for i in range(len(seq)):
                trie[seq[:i]].add(seq[i])
        prompt = prompt_ids(self.tokenizer, question, topic)
        start = len(prompt)

        def allowed(_batch: int, ids: Any) -> list[int]:
            return sorted(trie.get(tuple(ids[start:].tolist()), {self.end}))

        beams = max(1, min(beams, len(walks)))
        with torch.no_grad():
            out = self.model.generate(
                input_ids=torch.tensor([prompt]).cuda(), attention_mask=torch.ones(1, start, dtype=torch.long).cuda(),
                max_new_tokens=max(len(s) for s in sequences) + 1, num_beams=beams, num_return_sequences=beams,
                prefix_allowed_tokens_fn=allowed, do_sample=False, output_scores=True, return_dict_in_generate=True,
                pad_token_id=self.end, eos_token_id=self.end)
            steps = self.model.compute_transition_scores(out.sequences, out.scores, getattr(out, "beam_indices", None), normalize_logits=False)
        ranked: dict[str, float] = {}
        for row, logp in zip(out.sequences.tolist(), steps):
            generated = row[start:]
            if self.end in generated:
                generated = generated[: generated.index(self.end) + 1]
            walk = sequences.get(tuple(generated))
            if walk is not None and walk not in ranked:
                ranked[walk] = math.exp(float(logp[: len(generated)].float().sum()))
        return sorted(ranked.items(), key=lambda item: -item[1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Training data and LoRA fine-tuning of the S3F path model.")
    parser.add_argument("step", choices=["data", "train"])
    parser.add_argument("--epochs", type=int, default=3)
    args = parser.parse_args()
    setup_logging()
    settings = load_settings()
    if args.step == "data":
        write_data(settings)
    else:
        train(settings, epochs=args.epochs)


if __name__ == "__main__":
    main()
