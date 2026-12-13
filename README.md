# Enriching a Movie Knowledge Graph with LLM-Extracted Plot Facts

Knowledge and Language 2026/2027. A base knowledge graph is built from a TMDB snapshot linked to Wikidata, then enriched with plot facts extracted from synopses by an LLM, each annotated with a self-consistency confidence. The base and enriched graphs live side by side in Apache Jena Fuseki as separate named graphs.

| Module | Content | Status |
|---|---|---|
| 1 | TMDB collection, Wikidata alignment, mapping input, throughput pilot | implemented |
| 2 | Ontology, SKOS plot vocabulary, YARRRML/RML mapping, base KG, SHACL, Fuseki | implemented |
| 3 | Plot-fact extraction with 5 samples, confidence, enriched graph | implemented |
| 4 | Annotation sampling, Cohen's kappa, precision/recall, calibration | implemented (we labelled 60 precision facts; the recall sheet was not annotated) |
| 5 | 300-question metadata benchmark with SPARQL-verified answers | implemented |
| 6 | 150 mixed metadata-plot questions, development sets, blind audit sheet | implemented (audit of 30 questions labelled) |
| 7 | QA systems B0-B2, S1-S3 and S3F on both graphs, scoring, abstention, error analysis | implemented |
| 8 | Report: figures, PDF build (`report/build_pdf.py`), annotation values (`report/fill_annotation.py`, with `report/import_md_annotation.py` and `report/merge_annotations.py` to collect our labels) | implemented |

A step-by-step guide in Portuguese, with every command and what each one produces, is in [docs/GUIA_PIPELINE.md](docs/GUIA_PIPELINE.md).

## Code layout

Each pipeline step is a folder in `src/`, numbered in pipeline order; code shared by several steps is in `p0_commons`. Every step file is run directly with the virtual environment's Python, e.g. `.venv/bin/python src/p6_extraction/run_extraction.py`, and finds `config/settings.yaml` from any working directory.

| Folder | Step | Entry point(s) |
|---|---|---|
| `p0_commons` | shared: settings, snapshot reader, SKOS vocabulary, SHACL validation, graph view for question answering | `validate_shacl.py` (steps 4 and 7) |
| `p1_collect_tmdb` | 1 TMDB snapshot | `collect_movies.py` |
| `p2_align_wikidata` | 2 Wikidata alignment | `wikidata_alignment.py` |
| `p3_prepare_mapping` | 3 mapping input | `prepare_mapping_input.py` |
| `p4_base_kg` | 4 base KG | `build_base_kg.py` |
| `p5_fuseki` | 5 load into Fuseki | `fuseki_loader.py` |
| `p6_extraction` | 6 plot-fact extraction, throughput pilot | `run_extraction.py`, `throughput_pilot.py` |
| `p7_enriched_kg` | 7 enriched KG | `build_enriched_kg.py` |
| `p8_evaluation` | 8 extraction evaluation | `annotation.py`, `extraction_metrics.py` |
| `p9_questions` | 9 template and mixed questions | `template_questions.py`, `mixed_questions.py` |
| `p10_qa` | 10–11 question answering and its evaluation | `run_qa.py`, `run_matrix.py`, `qa_metrics.py`, `error_analysis.py`, `walk_traces.py` |

## Setup

Requirements: Python 3.11+, Docker with Compose (for Fuseki), and a CUDA GPU for the LLM.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
```

Fill `TMDB_API_KEY` in `.env` with either a v3 API key or a v4 read access token; the client detects which one it is. Every other parameter lives in `config/settings.yaml`, and the variables in `.env.example` override the matching settings (`WIKIDATA_CONTACT`, `FUSEKI_URL`, `LLM_BASE_URL`). Set `KLKG_CONFIG` to use a settings file other than `config/settings.yaml`.

## Pipeline

### 1. Snapshot and alignment

```bash
.venv/bin/python src/p1_collect_tmdb/collect_movies.py
.venv/bin/python src/p2_align_wikidata/wikidata_alignment.py
```

`src/p1_collect_tmdb/collect_movies.py` pages through `/discover/movie` sorted by `vote_count.desc` within the configured years, keeps movies with an `en-US` overview, and stores one `/movie/{id}` response per candidate (with credits, keywords and external IDs) under `data/raw/tmdb/`. The candidate list is frozen in `data/raw/tmdb/manifest.json`; rerunning resumes missing downloads, and `--refresh` starts a new snapshot.

`src/p2_align_wikidata/wikidata_alignment.py` resolves Wikidata IDs in batched SPARQL queries: films by P4947 (falling back to TMDB `external_ids`), people by P4985, countries by P297, languages by P218, plus the films' P840 narrative locations for later evaluation. Results are cached in `data/raw/wikidata/` together with `alignment_report.json`.

### 2. Throughput pilot

The pilot runs the draft extraction on the first 100 synopses with 5 samples each and projects the extraction time for N = 2,000, 2,500 and 3,000.

The development laptop has an 8 GB RTX 2070 (Turing), which has no bf16 support, so the model is served as AWQ 4-bit in fp16. Install vLLM in its own environment:

```bash
python3 -m venv .venv-llm
.venv-llm/bin/pip install -e ".[llm]"
.venv-llm/bin/vllm serve Qwen/Qwen2.5-7B-Instruct-AWQ --dtype float16 --max-model-len 4096 --gpu-memory-utilization 0.90 --port 8000
```

Then, in another terminal:

```bash
.venv/bin/python src/p6_extraction/throughput_pilot.py
```

The report lands in `reports/pilot/` and the raw samples in `data/extraction/runs/`. On a 24 GB GPU, set `llm.model` to `Qwen/Qwen2.5-7B-Instruct` and serve it in bf16. The client speaks the OpenAI-compatible API with JSON-schema guided decoding, so other servers work as well: for Ollama, set `llm.base_url` to `http://localhost:11434/v1`, `llm.model` to the Ollama tag, and `llm.supports_n` to `false` (one request per sample).

### 3. Mapping input

Set `dataset.final_size` to the N chosen from the pilot (`null` keeps every candidate), then:

```bash
.venv/bin/python src/p3_prepare_mapping/prepare_mapping_input.py
```

This writes nested JSON to `data/interim/`. Every cast, crew, genre, keyword, company, country and language record carries its `movie_id`, because JSONPath cannot reach a parent element. `keyword_frequencies.json` lists the snapshot's keywords by frequency, to seed the curation of the SKOS vocabulary.

### 4. Base KG and validation

```bash
.venv/bin/python src/p4_base_kg/build_base_kg.py
.venv/bin/python src/p0_commons/validate_shacl.py
```

`src/p4_base_kg/build_base_kg.py` regenerates `mappings/base.rml.ttl` from `mappings/base.yarrrml.yml`, runs morph-kgc with `mappings/morph_kgc.ini`, and writes `data/rdf/base.ttl` plus `base_stats.json`. `src/p0_commons/validate_shacl.py` checks the graph against `ontology/shapes/base_shapes.ttl`, writes the report to `reports/shacl/`, and exits with status 1 if any violation is found (warnings, such as a film without a director, do not fail it).

### 5. Fuseki

```bash
docker compose -f fuseki/docker-compose.yml up -d --build
.venv/bin/python src/p5_fuseki/fuseki_loader.py
```

The image downloads Fuseki 6.2.0 from the Apache archive and checks its SHA-512. The TDB2 dataset `kl` has `unionDefaultGraph` enabled and listens only on `127.0.0.1:3030`. Its endpoints are `/kl/sparql` (query), `/kl/update` and `/kl/data` (Graph Store Protocol). `src/p5_fuseki/fuseki_loader.py` replaces these named graphs:

| Graph | Content |
|---|---|
| `http://example.org/graph/ontology` | `kl_ontology.ttl` and `plot_vocabulary.ttl` |
| `http://example.org/graph/base` | `data/rdf/base.ttl` |
| `http://example.org/graph/enriched` | `data/rdf/enriched.ttl` (Module 3, `src/p5_fuseki/fuseki_loader.py enriched`) |

A query without `GRAPH` sees the union of all three; the base vs. enriched ablation selects graphs explicitly with `FROM`/`GRAPH`.

### 6. Plot-fact extraction

```bash
.venv/bin/python src/p6_extraction/run_extraction.py
```

Every overview of the selected movies (`dataset.final_size`, or `--limit N`) is sent to the LLM `llm.samples_per_synopsis` times with the vocabulary-constrained prompt and JSON schema. Raw samples are appended to `data/extraction/runs/samples_<run>.jsonl` as they arrive, so an interrupted run resumes; the run id hashes the model, prompt, vocabulary and sampling settings. A fact (film, relation, concept) gets confidence = samples that contain it / samples requested. Facts go to `data/extraction/facts.json` and a summary with throughput to `reports/extraction/extraction_report.json`; both are also kept per run as `facts_<run>.json` and `extraction_report_<run>.json`, so runs with different models can be compared.

Without a GPU for vLLM, Ollama works through the same client. Set in `.env`:

```bash
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=gemma3:12b
LLM_SUPPORTS_N=false
```

`LLM_MODEL=<tag>` before the command overrides the model for one run. Options: `--prompt config/prompts/extraction_prompt_v2.txt` (stricter instructions: leave relations empty unless the synopsis supports them), `--shuffle` (a different order of the allowed values in each of the 5 samples, so values picked by position stop agreeing and lose confidence) and `--label` (the run's name in comparisons). The default run keeps the same run id, so changing these options never invalidates earlier runs.

### 7. Enriched KG

```bash
.venv/bin/python src/p7_enriched_kg/build_enriched_kg.py
.venv/bin/python src/p0_commons/validate_shacl.py --enriched
.venv/bin/python src/p5_fuseki/fuseki_loader.py enriched
```

Each fact is written as a direct triple (`res:film/27205 kl:protagonistOccupation klc:occupation/spy`) and as a `kl:PlotFact`, a standard RDF reification (`rdf:subject`, `rdf:predicate`, `rdf:object`) carrying `kl:confidence`, `kl:support`, `kl:sampleCount` and `kl:extractionModel`. `enrichment.min_confidence` (default 0, keep all) drops low-confidence facts. `ontology/shapes/enriched_shapes.ttl` checks the reified facts with SHACL-SPARQL: the predicate is a plot relation, the value belongs to its SKOS scheme, the direct triple is asserted and confidence = support / samples.

### 8. Extraction evaluation

```bash
.venv/bin/python src/p8_evaluation/annotation.py
# annotate data/annotation/precision_sheet.csv and recall_sheet.csv
.venv/bin/python src/p8_evaluation/extraction_metrics.py
```

`precision_sheet.csv` holds `evaluation.precision_sample_size` facts, stratified by support level so every confidence level is represented; confidence stays hidden in `precision_key.json`. Annotators write 1 (correct) or 0 (wrong) in `annotator_1` / `annotator_2`, and `final` settles disagreements. `recall_sheet.csv` holds `evaluation.recall_sample_size` overviews x 9 relations, annotated from scratch with values from `allowed_values` (separated by `;`, `-` for none). The script refuses to overwrite existing sheets without `--force`. `src/p8_evaluation/extraction_metrics.py` writes `reports/calibration/extraction_eval.json` (population-weighted precision, per-level precision with Wilson intervals, ECE, precision vs. minimum confidence, recall by threshold, Cohen's kappa) and `reliability_diagram.png`. When `data/annotation/claude/gold_claude.json` exists it also reports how often that annotation agrees with the team's labels (`claude_vs_humans`).

The sheets can be filled in any spreadsheet or with `docs/anotar.html`, a local page (open it in a browser; no server or network) that loads a sheet, shows one item at a time with only the chosen annotator's column (`final` shows only disagreements), takes `1`/`0` keys for yes/no sheets or value chips for the recall sheet, keeps progress in the browser and saves the CSV in the same format.

To compare runs without sampling, every film can be annotated once and every run scored against it:

```bash
.venv/bin/python src/p8_evaluation/compare_models.py data/extraction/facts_<run>.json ...
```

The location facts can also be checked without any annotation, against Wikidata's narrative locations (P840) in the snapshot: `src/p8_evaluation/wikidata_locations.py` writes `reports/calibration/wikidata_locations.md` with the share of facts a P840 place confirms, per model and per agreement level, next to the share expected by chance and the judge's precision on the same facts.

The gold lists, per film and relation, the values the synopsis supports: `core` (stated or unavoidable, used for recall) and `acceptable` (defensible implications); a fact is correct when its value is in either. Values a run proposes that the annotator never saw are written to `to_review_<run>.txt`; verdicts go into the gold's `reviewed_additions`, so every model is judged on the same terms. Output: `reports/calibration/model_comparison.{json,md}`, `model_comparison_calibration.png` and per-run fact labels. The current gold, `data/annotation/claude/gold_claude.json`, was written by Claude (an AI model), not by the team.

### 9. Template questions

```bash
.venv/bin/python src/p9_questions/template_questions.py --verify-fuseki
```

Sixteen templates (6 one-hop, 6 two-hop, 4 three-hop) over directors, cast, writers, genres and films; topic entities are films or people with an unambiguous name. Each question keeps its SPARQL query and the gold answers (1 to `benchmark.max_answers` IRIs) it returns on the base graph; `--verify-fuseki` reruns every query on Fuseki. Output: `data/benchmark/template_questions.json` with `benchmark.questions_per_hop` questions per hop count.

### 10. Mixed questions

```bash
.venv/bin/python src/p9_questions/mixed_questions.py
```

`benchmark.mixed_questions` (150) questions that combine a metadata walk from a named film or person with one plot constraint, e.g. "Which actors who worked with Christopher Nolan starred in a film whose protagonist is an astronaut?". Five templates (2–3 hops: films by a director, films with an actor, other films with a film's cast, a director's actors, an actor's directors) times the nine plot relations, 30 per template, at most two questions per anchor entity, 1–25 answers, and the constraint must remove some candidates. The metadata part of the gold comes from the base graph; the plot part from `benchmark.mixed_plot_gold` (the Claude annotation of all 100 films, independent of the extractor, not a human annotation). `keyword_equivalent` marks the questions the TMDB keywords alone would answer. The audit (`src/p9_questions/mixed_audit.py`, called by `mixed_questions.py`) samples `benchmark.mixed_audit_sample` questions and writes one row per candidate film and plot statement they need (`data/annotation/mixed_audit_sheet.csv`, 187 rows for 30 questions), with Claude's label hidden in `mixed_audit_key.json`; both annotators label every row blind. `mixed_audit.py --score` recomputes those questions' answers from the team's labels and writes `reports/benchmark/mixed_audit.{json,md}`: kappa between annotators, Claude against the team, questions whose gold changes, and the F1 of every run under both golds.

### 11. Question answering

```bash
.venv/bin/python src/p10_qa/run_matrix.py --until 08:00
.venv/bin/python src/p10_qa/qa_metrics.py
```

All systems share one LLM (`qa.model`, default `qwen2.5:7b`, temperature 0) and see only the question text (`id` and `question`); the graph systems find the topic entity in the text themselves. The graph view (`p0_commons/kg_view.py`) names the relations (`cast`, `starred_in`, `directed_by`, `directed`, `written_by`, `wrote`, `genre`) and filters (the nine plot relations, only in the enriched graph, and `keyword` in both); every answer carries a score, the product of the plot-fact confidences on its path.

| System | What it does | LLM calls per question |
|---|---|---|
| B0 | the LLM alone | 1 |
| B1 | BM25 + `bge-m3` embeddings over one document per film (metadata, keywords, overview), reciprocal rank fusion, top `qa.retrieval_k` documents | 1 |
| B2 | text-to-SPARQL from a schema description; one retry on an error or an empty result | 1–2 |
| S1 | one call plans the walk (follow / filter / exclude steps); the graph executes it, turning a relation followed from the wrong kind of entity into its inverse (`qa.repair`) | 1 |
| S2 | Plan-on-Graph agent: sub-objectives, one action per call (follow, filter, backtrack, answer), memory, dead ends undone | 2–7 |
| S3 | every walk of 1 to `qa.s3_max_hops` steps that exists from the topic is offered as a JSON-schema enum (graph-constrained decoding), keeping the walks that end on the kind and role of entity the wording asks for (`qa.s3_kind`), each with the number of entities it reaches; the answers are the entities of the chosen walk | 1 |
| S3F | the GCR variant: Qwen2-0.5B-Instruct fine-tuned with LoRA (`src/p10_qa/path_model.py`) writes the walk with beam search (`qa.s3f_beams`) constrained by a token trie over S3's list of walks; relevance is the walk's probability under the model | 0 (no shared-LLM call) |

S3F needs the `pathmodel` extra (install CUDA torch from the PyTorch index first). `path_model.py data` builds the training set from the benchmark's own templates on anchors no development or test question uses with that template, with plot values from the extracted facts (never the gold); `path_model.py train` fine-tunes the adapter into `data/models/path_model/` (ignored by git). `src/p10_qa/sparql_check.py` replays every stored S1 plan as one SPARQL query (`GraphView.to_sparql`) on the same graph and checks that it returns exactly the in-memory answers (`reports/qa/s1_sparql.md`: 900 of 900 test plans identical).

**Seeing each walk.** `src/p10_qa/walk_traces.py` replays, without any LLM call, the stored walk of S1, S2, S3 and S3F on both graphs for every mixed test question: the entities each step keeps and drops, and the fact (with its confidence) or keyword behind each filter decision. It checks that the replay returns the stored answers (1,200 of 1,200 runs) and writes `docs/caminhos_data.js`. Open `docs/caminhos.html` in a browser (no server needed) to pick a question and a system and see the walk as a diagram on either graph, next to the gold walk, B0's and B1's answers, and a threshold slider for abstention. `report/make_figures.py` draws the report's walk figure (`fig_walk.pdf`) from the same data. `docs/grafo3d.html` shows the same data in 3D: the whole graph with its plot facts to browse, and, per question, every walk S3 could choose (the enumeration redone in the browser, with the same counts as the stored runs for all 300 question-graph pairs), the walk each system chose, and any walk drawn on the graph. It loads the 3d-force-graph library from a CDN.

`run_qa.py --system S1 --graph enriched --questions mixed [--subset N]` runs one cell and resumes; `run_matrix.py` runs the whole matrix in priority order (mixed questions first). `qa_metrics.py` writes `reports/qa/qa_results.{json,md}` and `risk_coverage.png`: Hits@1, strict precision/recall/F1 on IRIs, answered rate, hallucination rate (answer names that are not entities of the graph), unsupported rate (the proposal's hallucination: answers not in the graph or, for B1, not named in the documents it retrieved), faithfulness (answers reachable from the topic within the question's hops), calls and seconds per question; paired bootstrap of F1 for H1 (base vs enriched, also on the questions keywords cannot answer), H2 (graph systems vs B0–B2) and RQ2 (S1 vs S2 vs S3, S3 vs S3F); a ratio bootstrap of the unsupported rate for H2; and for H3, keeping only answers whose score reaches a threshold, the precision of the kept answers against dropping as many at random, plus the risk–coverage curve.

**Tuning without test leakage.** The options in `qa` (`repair`, `keyword_fallback`, `s3_kind`, `s3_guide`, `s3_sizes`, `s3_select`, `plain_systems`) were chosen on development sets only (`mixed_dev`, 75 questions; `template_dev`, 45; `run_matrix.py --dev`, `qa_metrics.py --dev`, `error_analysis.py --dev`), then frozen, and S1 and S3 ran once on the test sets. S2 runs without them (`plain_systems`): they made it worse on the development set.

**Results (mixed questions, 150 each, test).** The plot half of the reference answers comes from Claude's annotation (LLM as a judge); on the 187 pairs of 30 audited questions it agrees with our labels on 90% (κ 0.95 between us). F1 (base → enriched): B0 15.8%, B1 33.8%, B2 1.1% → 18.3%, S1 11.0% → 35.9%, S2 16.9% → 34.6%, S3 43.7% → 67.6%, S3F 41.2% → 68.4%. H1 holds for all five graph systems (+0.17 to +0.27, paired bootstrap, 95% CIs above zero), also on the 127 questions keywords cannot answer (+0.17 to +0.26). H2 holds: graph systems answer only with graph entities, while 49.8% of B0's answers are not in the graph and 3.2% of B1's are not in its retrieved documents (both differences with CIs below zero). In F1 only S3 and S3F beat B1 (+0.34, +0.35); S1 and S2 tie it. The gap is in 3-hop questions: S3 62% F1, B1 17%. RQ2: S3 ≈ S3F > S1 ≈ S2. S3F (trained on the benchmark's templates, on other anchors; run once after one dev run) ties S3 on the mixed questions (+0.008 [−0.037, +0.052]) and beats it on the template ones (95.5% vs 90.5%, +0.049 [+0.013, +0.095]) with no shared-LLM call, 1.3 s per question against 10.0. H3 holds for precision but not for calibration: dropping answers below a confidence threshold raises the precision of the kept answers by 8 points (S3) and 9–12 (S1) over dropping as many at random (CIs above zero), at 58–79% of answers kept (S3F, whose score also includes the walk probability: +21 to +26 at 44–56% kept), while the extraction confidence is over-confident (a 5/5 fact is right 58% of the time on the reference annotation). Control (template questions, metadata only): enrichment changes nothing for any system, so the mixed-question gain comes from the plot facts. Error analysis (`src/p10_qa/error_analysis.py`): the correct walk on the enriched graph scores 58.6% F1 and the same walk without its plot filter 46.5%; most of S3's remaining errors are extraction (46 of 81: right walk, fact missing or extra), then similar plot relations or values (21) and metadata paths (10); S1's one-call plan gets the chain length wrong (63 of 150); S2 skips the plot filter (67 of 150). Details in `docs/GUIA_PIPELINE.md` ("Respostas às perguntas: estado e resultados").

## Report

`report/final_report.tex` is the final report (IJCAI-27 style; `report/ijcai27.sty` and `report/named.bst` come from the official author kit at https://www.ijcai.org/authors_kit). `report/make_figures.py` draws its figures from the JSON reports. Values that need the team's annotation are typeset in red until `report/fill_annotation.py` has scored the three sheets (`extraction_metrics.py`, `mixed_audit.py --score`); that script then redraws the figures, writes `report/human_values.tex`, which the report reads in place of the placeholders, and rebuilds the PDF. A sheet that is not complete keeps its values red; rows nobody labelled count as outside the sample, so a labelled subset (we labelled 60 of the 200 precision facts, listed in `data/annotation/precision_subset.json`) is scored on its own. `report/import_md_annotation.py` copies our 0/1 answers from the annotation .md files into the precision sheet (P codes) or the audit sheet (A codes) and records the labels we agreed on for disagreements; `report/merge_annotations.py` joins two copies of a sheet filled in parallel with `docs/anotar.html`. `report/build_pdf.py` compiles `report/final_report.pdf` with Tectonic. Tectonic runs XeTeX, where `times.sty` has no Times, so the build copy uses TeX Gyre Termes, a Times clone. On Overleaf, compile the same files with pdfLaTeX. The report is 8 pages including references, the brief's limit.

## Model

| Namespace | IRI |
|---|---|
| resources | `http://example.org/kl/resource/` (`film/{tmdb}`, `person/{tmdb}`, `credit/{credit_id}`, `genre/`, `keyword/`, `company/`, `collection/`, `country/{iso}`, `language/{iso}`) |
| ontology | `http://example.org/kl/ontology#` |
| SKOS concepts | `http://example.org/kl/concept/` (`occupation/journalist`, ...) |

Films, people, countries and languages link to Wikidata with `owl:sameAs`, and location concepts use `skos:exactMatch`. Direct edges (`schema:actor`, `schema:director`, `kl:writer`) keep multi-hop queries short, while n-ary `kl:CastCredit` and `kl:CrewCredit` nodes keep the character name, billing order and job. The nine plot relations are sub-properties of `kl:plotRelation`, each pointing to its concept scheme through `kl:valueScheme`; the extraction schema and prompt are generated from the vocabulary, so curating `plot_vocabulary.ttl` changes the allowed values without touching code.

## Tests

```bash
.venv/bin/python -m pytest
```

The tests run the whole pipeline on a small synthetic snapshot in `tests/fixtures/`, with a fake LLM and no network or GPU.
